"""Offline tests for the Gemini 4 Hydrogen paid API guard."""
import unittest
from unittest.mock import Mock, patch

from gemini_hydrogen import (
    HydrogenBudget, HydrogenBudgetError, _contents, _tool_declarations,
    count_request_tokens,
)


class GeminiHydrogenTests(unittest.TestCase):
    def test_count_request_tokens_uses_gemini_native_count_endpoint(self):
        response = Mock()
        response.json.return_value = {"totalTokens": 1234}
        with patch("gemini_hydrogen.httpx.post", return_value=response) as post:
            count = count_request_tokens("fixture-key", [
                {"role": "system", "content": "system rules"},
                {"role": "user", "content": "inspect the repository"},
            ], [])
        self.assertEqual(count, 1234)
        args, kwargs = post.call_args
        self.assertIn("gemini-4-hydrogen:countTokens", args[0])
        self.assertEqual(kwargs["headers"]["x-goog-api-key"], "fixture-key")
        self.assertEqual(kwargs["json"]["contents"][0]["role"], "user")
        self.assertEqual(kwargs["json"]["systemInstruction"]["parts"][0]["text"], "system rules")
        self.assertNotIn("model", kwargs["json"])

    def test_tool_calls_and_responses_are_counted_as_function_parts(self):
        messages = [
            {"role": "assistant", "content": None, "tool_calls": [{
                "id": "call-1", "function": {"name": "coding_search", "arguments": "{\"query\":\"needle\"}"}
            }]},
            {"role": "tool", "tool_call_id": "call-1", "content": "found one match"},
        ]
        _, contents = _contents(messages)
        self.assertEqual(contents[0]["role"], "model")
        self.assertEqual(contents[0]["parts"][0]["functionCall"]["name"], "coding_search")
        self.assertEqual(contents[1]["parts"][0]["functionResponse"]["name"], "coding_search")
        declarations = _tool_declarations([{"type": "function", "function": {
            "name": "coding_search", "description": "Search source",
            "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}
        }}])
        self.assertEqual(declarations[0]["functionDeclarations"][0]["name"], "coding_search")
        self.assertEqual(declarations[0]["functionDeclarations"][0]["parameters"]["type"], "OBJECT")

    @patch("gemini_hydrogen.count_request_tokens", return_value=1000)
    def test_budget_reserves_maximum_output_then_settles_actual_usage(self, count_tokens):
        budget = HydrogenBudget("fixture-key", 0.05)
        self.assertTrue(budget.reserve([{"role": "user", "content": "hello"}], []))
        report = budget.report()
        self.assertEqual(report["spent_usd"], 0)
        self.assertEqual(report["limit_usd"], 0.05)
        spent = budget.settle(1000, 100)
        self.assertAlmostEqual(spent, 0.00225)
        self.assertGreater(budget.report()["remaining_usd"], 0.047)

    @patch("gemini_hydrogen.count_request_tokens", return_value=100000)
    def test_budget_blocks_request_before_paid_inference(self, count_tokens):
        budget = HydrogenBudget("fixture-key", 0.10)
        self.assertFalse(budget.reserve([{"role": "user", "content": "large prompt"}], []))
        self.assertEqual(budget.report()["spent_usd"], 0)

    @patch("gemini_hydrogen.count_request_tokens", return_value=1000)
    def test_missing_usage_settles_reservation_and_blocks_future_requests(self, count_tokens):
        budget = HydrogenBudget("fixture-key", 0.10)
        self.assertTrue(budget.reserve([{"role": "user", "content": "hello"}], []))
        budget.settle_reserved_maximum()
        self.assertFalse(budget.reserve([{"role": "user", "content": "again"}], []))
        self.assertGreater(budget.report()["spent_usd"], 0)

    def test_invalid_budget_rejected(self):
        for value in (0, -1, "NaN"):
            with self.assertRaises(HydrogenBudgetError):
                HydrogenBudget("fixture-key", value)
        with self.assertRaisesRegex(HydrogenBudgetError, "Configure a Gemini API key"):
            HydrogenBudget("", 1)


if __name__ == "__main__":
    unittest.main()
