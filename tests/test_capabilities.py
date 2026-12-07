import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

import app
import storage
from provider_ranking import evaluate, groq_limits, router_limit
from providers import (
    PROVIDERS, discover_free_models, free_chat_models, free_plan_ids,
    get_available_models, is_non_chat_model, is_supported_chat_model, rank_models,
 )


class CapabilityTests(unittest.TestCase):
    def test_only_free_text_chat_models_are_offered(self):
        model = {"id": "example:free", "pricing": {"prompt": "0", "completion": "0"},
                 "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
                 "context_length": 32000, "supported_parameters": ["tools"]}
        results = free_chat_models([model, {**model, "pricing": {"prompt": "0"}},
                                    {**model, "pricing": {**model["pricing"], "request": "1"}},
                                    {**model, "architecture": {"output_modalities": ["image"]}},
                                    {**model, "id": "no-tools:free", "supported_parameters": []}])
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]["capabilities"]["tools"])
        self.assertTrue(results[0]["capabilities"]["image"])
        self.assertEqual(results[0]["context_length"], 32000)

    def test_gemini_requires_both_free_input_and_output(self):
        section = "## Example\n*[`gemini-example`](/model)*\n* Free Tier\n* Input price\n* Free of charge\n* Output price\n* Free of charge\n"
        paid = section.replace("gemini-example", "paid").replace("Output price\n* Free of charge", "Output price\n* Not available")
        self.assertEqual(free_plan_ids("gemini", paid + section), ["gemini-example"])

    def test_gemini_catalog_hides_unavailable_and_non_chat_models(self):
        class Response:
            def raise_for_status(self):
                return None

            def json(self):
                return {"models": [
                    {"name": "models/gemini-3.5-flash-lite",
                     "displayName": "Gemini 3.5 Flash-Lite",
                     "inputTokenLimit": 100000,
                     "supportedGenerationMethods": ["generateContent"]},
                    {"name": "models/gemini-3.6-flash",
                     "displayName": "Gemini 3.6 Flash",
                     "inputTokenLimit": 100000,
                     "supportedGenerationMethods": ["generateContent"]},
                    {"name": "models/gemini-3.8-flash",
                     "supportedGenerationMethods": ["generateContent"]},
                    {"name": "models/gemini-3.7-flash",
                     "supportedGenerationMethods": ["generateContent"]},
                    {"name": "models/gemini-embedding-001",
                     "supportedGenerationMethods": ["generateContent"]},
                    {"name": "models/gemini-3.8-flash-tts",
                     "supportedGenerationMethods": ["generateContent"]},
                    {"name": "models/gemma-4-26b-it",
                     "supportedGenerationMethods": ["generateContent"]},
                    {"name": "models/gemini-2.5-flash",
                     "supportedGenerationMethods": ["countTokens"]},
                ]}

        with (
            patch("providers.provider_enabled", return_value=True),
            patch("providers.provider_key", return_value="test-key"),
            patch("providers.httpx.get", return_value=Response()),
        ):
            models = get_available_models("gemini")

        ids = [model["id"] for model in models]
        self.assertEqual(ids, [
            "gemini-3.5-flash-lite", "gemini-3.6-flash"
        ])
        self.assertTrue(models[0]["capabilities"]["text"])
        self.assertTrue(models[0]["capabilities"]["tools"])
        self.assertTrue(models[0]["capabilities"]["image"])
        self.assertTrue(is_non_chat_model("gemini-3.8-flash-tts"))
        self.assertTrue(is_non_chat_model("text-embedding-model"))

    def test_provider_picker_uses_reviewed_agent_chat_models(self):
        self.assertEqual(
            PROVIDERS["gemini"]["default_model"],
            "gemini-3.5-flash-lite",
        )
        self.assertTrue(is_supported_chat_model("gemini", "gemini-3.5-flash-lite"))
        self.assertTrue(is_supported_chat_model("gemini", "gemini-3.6-flash"))
        self.assertFalse(is_supported_chat_model("gemini", "gemini-3.8-flash"))
        self.assertFalse(is_supported_chat_model("gemini", "gemini-3.7-flash"))
        self.assertFalse(is_supported_chat_model("gemini", "gemini-4-hydrogen"))
        self.assertFalse(is_supported_chat_model("gemini", "gemini-3.1-flash-image"))
        self.assertTrue(is_supported_chat_model("groq", "openai/gpt-oss-120b"))
        self.assertFalse(is_supported_chat_model("groq", "meta-llama/llama-3.3-70b-versatile"))

    def test_unconfigured_gemini_free_discovery_uses_reviewed_models_only(self):
        page = "\\n".join(
            f"## {model}\\n*[" + chr(96) + model + chr(96) + "](/model)*\\n* Free Tier\\n"
            "* Input price\\n* Free of charge\\n"
            "* Output price\\n* Free of charge"
            for model in (
                "gemini-3.5-flash-lite", "gemini-3.6-flash",
                "gemini-3.8-flash", "gemini-3.7-flash",
                "gemini-3.1-flash-image", "gemini-4-hydrogen",
            )
        )

        class Page:
            text = page

        with (
            patch("providers.public_catalog", return_value=Page()),
            patch("providers.provider_key", return_value=""),
        ):
            models = discover_free_models("gemini")

        ids = [model["id"] for model in models]
        self.assertEqual(ids, ["gemini-3.5-flash-lite", "gemini-3.6-flash"])
        self.assertTrue(all(model["capabilities"]["tools"] for model in models))

    def test_groq_uses_free_limits_table_and_excludes_audio(self):
        page = "<table><tr><th>Free Plan Limits</th></tr></table><table><tr><td>chat</td></tr><tr><td>whisper-large</td></tr></table><table><tr><td>paid</td></tr></table>"
        self.assertEqual(free_plan_ids("groq", page), ["chat"])

    def test_practical_default_prefers_tools_over_context_size(self):
        text = {"id": "large", "context_length": 200000, "capabilities": {"text": True}}
        agent = {"id": "agent", "context_length": 32000, "capabilities": {"tools": True}}
        self.assertEqual(rank_models([text, agent], "openrouter")[0]["id"], "agent")

    def test_provider_score_balances_features_and_the_tighter_daily_limit(self):
        model = {"tool_call": True, "reasoning": True}
        limited, _ = evaluate(model, 1000, 10000)
        equivalent, _ = evaluate(model, 5, None)
        generous, _ = evaluate(model, 1000, None)
        unknown, _ = evaluate(model, None, None)
        plain, _ = evaluate({}, 1000, None)
        self.assertEqual(limited, equivalent)
        self.assertGreater(generous, limited)
        self.assertGreater(generous, plain)
        self.assertFalse(unknown[0])

    def test_quota_parsing_uses_named_columns_and_no_purchase_tier(self):
        page = "<table><tr><th>Free Plan Limits</th></tr><tr><th>MODEL ID</th><th>TPD</th><th>RPD</th></tr></table><table><tr><td>demo</td><td>2.5K</td><td>100</td></tr></table>"
        self.assertEqual(groq_limits(page)["demo"], (100, 2500))
        self.assertEqual(router_limit("| Less than 10 | 20 | 50 |\n| At least 10 | 20 | 1000 |"), 50)
        self.assertIsNone(router_limit("missing table"))

    def test_document_navigation_preserves_dotted_folders(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, "DOCUMENTS_ROOT", Path(folder).resolve()):
            (Path(folder) / "Drafts.v2" / "Notes").mkdir(parents=True)
            self.assertEqual(app.browse_documents("Drafts.v2/Notes")["parent"], "Drafts.v2")
            self.assertEqual(app.browse_documents("Drafts.v2")["parent"], "")
            self.assertIsNone(app.browse_documents()["parent"])

    def test_legacy_disabled_tools_remain_available(self):
        definitions = [{"function": {"name": n}} for n in ("first", "second")]
        with tempfile.TemporaryDirectory() as directory, patch.object(
            storage, "DB_PATH", Path(directory) / "test.db"
        ), patch.object(app, "get_all_tool_definitions", return_value=definitions):
            storage.init_db()
            storage.set_tools_enabled(["first", "second"], False)
            self.assertTrue(all(tool["enabled"] for tool in app.tools_status()))
