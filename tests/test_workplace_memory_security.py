import unittest
from unittest.mock import patch

from workplace_memory import _redact, search_project_memory


class WorkplaceMemorySecurityTests(unittest.TestCase):
    def test_redacts_authorization_headers_and_jwts(self):
        jwt = "eyJhbGciOiJIUzI1NiJ9.payloadsegment123.signaturesegment123"
        basic = "dXNlcjpwYXNzd29yZDEyMzQ1Njc4OTA="
        result = _redact(f"Authorization: Bearer {jwt}\nAuthorization: Basic {basic}")
        self.assertNotIn(jwt, result)
        self.assertNotIn(basic, result)
        self.assertIn("[REDACTED_AUTH_CREDENTIAL]", result)

    def test_redacts_quoted_json_and_yaml_credentials(self):
        api_secret = "json-secret-value-123456"
        refresh_secret = "yaml-refresh-secret-123456"
        source = ('{"api_key": "' + api_secret + '"}\\nrefresh_token: ' + refresh_secret)
        result = _redact(source)
        self.assertNotIn(api_secret, result)
        self.assertNotIn(refresh_secret, result)

    def test_redacts_common_cloud_and_provider_credentials(self):
        secrets = [
            "AIzaSyDUMMY0123456789abcdefghijkl",
            "GOCSPX-dummy-client-secret-12345",
            "AKIA1234567890ABCDEF",
            "github_pat_abcdefghijklmno1234567890",
            "ghp_abcdefghijklmnopqrstuvwxyz123456",
            "sk-live-abcdefghijklmnop123456",
        ]
        slack_token = "xoxb" + "-1234567890-abcdefghijklmnop"
        result = _redact(" ".join(secrets + [slack_token]))
        for secret in secrets + [slack_token]:
            self.assertNotIn(secret, result)

    def test_redacts_private_key_blocks(self):
        private_key = (
            "-----BEGIN RSA PRIVATE KEY-----\n"
            "MIIEowIBAAKCAQEAsecretmaterial\n"
            "-----END RSA PRIVATE KEY-----"
        )
        result = _redact(private_key)
        self.assertNotIn("secretmaterial", result)
        self.assertIn("[REDACTED_PRIVATE_KEY]", result)

    @patch("workplace_memory.list_conversations")
    @patch("workplace_memory.get_conversation")
    def test_final_memory_excerpt_contains_no_bearer_or_json_secret(self, get_conversation, list_conversations):
        jwt = "eyJhbGciOiJIUzI1NiJ9.payloadsegment123.signaturesegment123"
        api_secret = "quoted-json-secret-987654"
        list_conversations.return_value = [{"id": "project"}]
        get_conversation.return_value = {
            "title": "My AI Agent mixed discussion", "updated_at": "2026-12-07",
            "messages": [{
                "role": "user",
                "content": (
                    "my-ai-agent deployment architecture notes. "
                    "Authorization: Bearer " + jwt +
                    ' {"api_key": "' + api_secret + '"} '
                    "Deployment architecture should use isolated workers."
                ),
            }],
        }
        result = search_project_memory("deployment architecture")
        rendered = str(result)
        self.assertNotIn(jwt, rendered)
        self.assertNotIn(api_secret, rendered)

    @patch("workplace_memory.list_conversations")
    @patch("workplace_memory.get_conversation")
    def test_title_marker_does_not_admit_unrelated_messages(self, get_conversation, list_conversations):
        list_conversations.return_value = [{"id": "mixed"}]
        get_conversation.return_value = {
            "title": "My AI Agent project", "updated_at": "2026-12-07",
            "messages": [
                {"role": "user", "content": "my-ai-agent checkpoint recovery design"},
                {"role": "user", "content": "My salary planning and personal finances"},
            ],
        }
        result = search_project_memory("salary planning")
        self.assertEqual(result["results"], [])

    @patch("workplace_memory.list_conversations")
    @patch("workplace_memory.get_conversation")
    def test_explicit_project_message_in_generic_conversation_is_retrievable(self, get_conversation, list_conversations):
        list_conversations.return_value = [{"id": "generic"}]
        get_conversation.return_value = {
            "title": "General notes", "updated_at": "2026-12-07",
            "messages": [{
                "role": "user",
                "content": "For my-ai-agent, checkpoint recovery must preserve the run identifier.",
            }],
        }
        result = search_project_memory("checkpoint recovery")
        self.assertEqual(len(result["results"]), 1)
        self.assertIn("checkpoint recovery", result["results"][0]["excerpts"][0])


if __name__ == "__main__":
    unittest.main()
