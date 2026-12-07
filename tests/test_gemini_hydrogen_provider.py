"""Ensure paid Gemini Hydrogen is hidden from ordinary provider discovery."""
import unittest
from unittest.mock import Mock, patch

from providers import get_available_models


class GeminiHydrogenProviderTests(unittest.TestCase):
    @patch("providers.httpx.get")
    @patch("providers.provider_key", return_value="fixture-key")
    @patch("providers.provider_enabled", return_value=True)
    def test_hydrogen_is_hidden_by_default_and_explicitly_discoverable(self, enabled, key, get):
        response = Mock()
        response.json.return_value = {"models": [
            {"name": "models/gemini-4-hydrogen", "displayName": "Gemini 4 Hydrogen",
             "supportedGenerationMethods": ["generateContent"], "inputTokenLimit": 1_048_576},
            {"name": "models/gemini-3.5-flash-lite", "displayName": "Gemini 3.5 Flash-Lite",
             "supportedGenerationMethods": ["generateContent"], "inputTokenLimit": 1_000_000},
        ]}
        get.return_value = response
        ordinary = get_available_models("gemini", strict=True)
        self.assertNotIn("gemini-4-hydrogen", {model["id"] for model in ordinary})
        coding = get_available_models("gemini", strict=True, include_paid_hydrogen=True)
        hydrogen = next(model for model in coding if model["id"] == "gemini-4-hydrogen")
        self.assertTrue(hydrogen["capabilities"]["tools"])
        self.assertEqual(hydrogen["context_length"], 1_048_576)


if __name__ == "__main__":
    unittest.main()
