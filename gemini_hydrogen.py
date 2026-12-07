"""Paid Gemini 4 Hydrogen request budgeting using Google's CountTokens API."""
from decimal import Decimal, ROUND_UP
import json

import httpx

MODEL = "gemini-4-hydrogen"
INPUT_USD_PER_MILLION = Decimal("1.50")
OUTPUT_USD_PER_MILLION = Decimal("7.50")
MAX_OUTPUT_TOKENS = 4096
COUNT_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:countTokens"


class HydrogenBudgetError(RuntimeError):
    pass


def _schema(value):
    """Keep the JSON-schema subset accepted by Gemini function declarations."""
    if isinstance(value, dict):
        allowed = {"type", "description", "properties", "required", "items", "enum",
                    "format", "nullable", "minimum", "maximum", "minItems", "maxItems"}
        return {key: (item.upper() if key == "type" and isinstance(item, str) else _schema(item))
                for key, item in value.items() if key in allowed}
    if isinstance(value, list):
        return [_schema(item) for item in value]
    return value


def _contents(messages):
    system = []
    contents = []
    tool_names = {}
    for message in messages:
        role = message.get("role")
        if role == "system":
            if isinstance(message.get("content"), str):
                system.append(message["content"])
            continue
        if role == "tool":
            name = tool_names.get(message.get("tool_call_id"))
            if not name:
                raise HydrogenBudgetError("Cannot count an unpaired function response.")
            contents.append({"role": "user", "parts": [{
                "functionResponse": {"name": name, "response": {"result": message.get("content", "")}}
            }]})
            continue
        parts = []
        value = message.get("content")
        if isinstance(value, str) and value:
            parts.append({"text": value})
        if role == "assistant":
            for call in message.get("tool_calls") or []:
                function = call.get("function") or {}
                name = function.get("name")
                if not isinstance(name, str) or not name:
                    raise HydrogenBudgetError("Cannot count an invalid function call.")
                try:
                    args = json.loads(function.get("arguments") or "{}")
                except (TypeError, ValueError) as exc:
                    raise HydrogenBudgetError("Cannot count malformed function arguments.") from exc
                tool_names[call.get("id")] = name
                parts.append({"functionCall": {"name": name, "args": args}})
        if parts:
            contents.append({"role": "model" if role == "assistant" else "user", "parts": parts})
    return system, contents


def _tool_declarations(tools):
    declarations = []
    for item in tools or []:
        function = item.get("function") or {}
        if not function.get("name"):
            continue
        declaration = {"name": function["name"]}
        if function.get("description"):
            declaration["description"] = function["description"]
        if function.get("parameters"):
            declaration["parameters"] = _schema(function["parameters"])
        declarations.append(declaration)
    return [{"functionDeclarations": declarations}] if declarations else []


def count_request_tokens(api_key, messages, tools):
    system, contents = _contents(messages)
    body = {"contents": contents}
    if system:
        body["systemInstruction"] = {"parts": [{"text": "\\n\\n".join(system)}]}
    declarations = _tool_declarations(tools)
    if declarations:
        body["tools"] = declarations
    try:
        response = httpx.post(COUNT_URL, headers={"x-goog-api-key": api_key},
                              json=body, timeout=20, follow_redirects=False)
        response.raise_for_status()
        total = response.json().get("totalTokens")
        if not isinstance(total, int) or total < 0:
            raise HydrogenBudgetError("Google returned an invalid token-count response.")
        return total
    except HydrogenBudgetError:
        raise
    except Exception as exc:
        raise HydrogenBudgetError(
            "Could not verify Gemini 4 Hydrogen input tokens; paid inference was blocked."
        ) from exc


class HydrogenBudget:
    """Reserve input plus maximum output cost before each paid inference request."""
    def __init__(self, api_key, limit_usd):
        self.api_key = api_key
        self.limit = Decimal(str(limit_usd))
        self.spent = Decimal("0")
        self.reserved = Decimal("0")
        self.reserved_input_tokens = 0
        self.overrun = False
        if not isinstance(api_key, str) or not api_key.strip():
            raise HydrogenBudgetError("Configure a Gemini API key before selecting Gemini 4 Hydrogen.")
        if not self.limit.is_finite() or self.limit <= 0:
            raise HydrogenBudgetError("A positive paid-use budget is required.")

    @staticmethod
    def _cost(input_tokens, output_tokens):
        return (Decimal(input_tokens) * INPUT_USD_PER_MILLION
                + Decimal(output_tokens) * OUTPUT_USD_PER_MILLION) / Decimal(1_000_000)

    def reserve(self, messages, tools):
        input_tokens = count_request_tokens(self.api_key, messages, tools)
        estimate = self._cost(input_tokens, MAX_OUTPUT_TOKENS)
        if self.overrun or self.reserved or self.spent + estimate > self.limit:
            return False
        self.reserved = estimate
        self.reserved_input_tokens = input_tokens
        return True

    def settle(self, input_tokens, output_tokens):
        actual = self._cost(input_tokens, output_tokens)
        self.spent += actual
        self.overrun = (input_tokens > self.reserved_input_tokens
                        or output_tokens > MAX_OUTPUT_TOKENS or self.spent > self.limit)
        self.reserved = Decimal("0")
        self.reserved_input_tokens = 0
        return float(self.spent)

    def release(self):
        self.reserved = Decimal("0")
        self.reserved_input_tokens = 0

    def settle_reserved_maximum(self):
        self.spent += self.reserved
        self.reserved = Decimal("0")
        self.reserved_input_tokens = 0
        self.overrun = True
        return float(self.spent)

    def report(self):
        return {
            "spent_usd": float(self.spent.quantize(Decimal("0.000001"), rounding=ROUND_UP)),
            "limit_usd": float(self.limit),
            "remaining_usd": float(max(Decimal("0"), self.limit - self.spent).quantize(
                Decimal("0.000001"), rounding=ROUND_UP)),
        }
