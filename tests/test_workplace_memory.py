"""Offline tests for project-scoped workplace memory retrieval."""
import unittest
from unittest.mock import patch
from workplace_memory import search_project_memory


class WorkplaceMemoryTests(unittest.TestCase):
    @patch("workplace_memory.list_project_memory_messages")
    def test_returns_only_project_conversations_and_redacts_secrets(self, list_project_memory_messages):
        list_project_memory_messages.return_value = [{
            "conversation_id": "project",
            "role": "user",
            "created_at": "2026-12-01",
            "content": (
                "My AI Agent coding issue #154 needs a GitHub integration. "
                "Token: github_pat_abcdefghijklmno1234567890. Keep writes on branches."
            ),
        }]
        result = search_project_memory("GitHub integration", issue_number=154)
        self.assertEqual(len(result["results"]), 1)
        rendered = str(result)
        self.assertNotIn("github_pat_abcdefghijklmno1234567890", rendered)
        self.assertIn("[REDACTED_GITHUB_TOKEN]", rendered)

    @patch("workplace_memory.list_project_memory_messages", return_value=[])
    def test_empty_memory_returns_empty_results(self, _):
        result = search_project_memory("coding architecture")
        self.assertEqual(result["results"], [])


if __name__ == "__main__":
    unittest.main()
