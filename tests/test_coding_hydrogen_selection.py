"""Tests for the paid-model boundary in coding model selection."""
import unittest
from unittest.mock import patch

from coding_chain import authorize, free_candidates, paid_candidates
from terminal_runner import CodingError


HYDROGEN = {
    "id": "gemini-4-hydrogen",
    "name": "Gemini 4 Hydrogen",
    "context_length": 1_048_576,
    "capabilities": {"text": True, "tools": True},
}


class GeminiHydrogenSelectionTests(unittest.TestCase):
    @patch("providers.get_available_models", return_value=[HYDROGEN])
    @patch("providers.provider_key", return_value="fixture-key")
    @patch("providers.provider_enabled", return_value=True)
    def test_hydrogen_is_a_paid_candidate_not_a_free_candidate(self, enabled, key, available):
        self.assertEqual(paid_candidates()[0]["model"], "gemini-4-hydrogen")
        available.assert_called_once_with("gemini", strict=True, include_paid_hydrogen=True)
        with patch("providers.discover_free_models", return_value=[{
            **HYDROGEN, "free": False, "capabilities": {"tools": True}
        }]):
            self.assertEqual(free_candidates("gemini"), [])

    def test_hydrogen_requires_explicit_paid_approval(self):
        with self.assertRaisesRegex(CodingError, "explicitly approve paid use"):
            authorize({"provider": "gemini", "model": "gemini-4-hydrogen"})

    @patch("coding_chain.paid_candidates", return_value=[{
        "provider": "gemini", "model": "gemini-4-hydrogen"
    }])
    def test_hydrogen_is_authorized_only_when_paid_route_is_enabled(self, available):
        authorize({"provider": "gemini", "model": "gemini-4-hydrogen"}, allow_paid=True)

    @patch("coding_chain.paid_candidates", return_value=[])
    def test_hydrogen_requires_current_model_availability(self, available):
        with self.assertRaisesRegex(CodingError, "not currently available"):
            authorize({"provider": "gemini", "model": "gemini-4-hydrogen"}, allow_paid=True)


if __name__ == "__main__":
    unittest.main()
