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

    def test_redacts_escaped_json_and_yaml_block_scalars(self):
        source = '{"api_key": "json-secret-prefix\\"-suffix-123456789"}'
        yaml_first = "yaml-block-secret-line-one-123456"
        yaml_second = "yaml-block-secret-line-two-abcdef"
        source += "\nAWS_SECRET_ACCESS_KEY: >-\n  " + yaml_first + "\n  " + yaml_second
        result = _redact(source)
        self.assertNotIn("json-secret-prefix", result)
        self.assertNotIn("suffix-123456789", result)
        self.assertNotIn(yaml_first, result)
        self.assertNotIn(yaml_second, result)
        self.assertIn("[REDACTED_YAML_BLOCK]", result)

    def test_redacts_yaml_numeric_indentation_and_chomping_indicators(self):
        cases = [
            ("AWS_SECRET_ACCESS_KEY: |2-", "yaml-secret-pipe-2-minus-123456"),
            ("api_key: >4+", "yaml-secret-fold-4-plus-abcdef"),
            ("refresh_token: |-2", "yaml-secret-pipe-minus-2-987654"),
            ("client_secret: >+4", "yaml-secret-fold-plus-4-fedcba"),
        ]
        for header, secret in cases:
            with self.subTest(header=header):
                result = _redact(
                    "deployment architecture notes\n" + header +
                    "\n    " + secret + "\n    second-line-secret-123456\n"
                    "next unindented paragraph"
                )
                self.assertNotIn(secret, result)
                self.assertNotIn("second-line-secret-123456", result)
                self.assertIn("[REDACTED_YAML_BLOCK]", result)

    @patch("workplace_memory.list_conversations")
    @patch("workplace_memory.get_conversation")
    def test_yaml_numeric_indicators_do_not_leak_into_final_memory_results(
        self, get_conversation, list_conversations
    ):
        cases = [
            ("AWS_SECRET_ACCESS_KEY: |2-", "yaml-final-pipe-2-secret-123456"),
            ("api_key: >4+", "yaml-final-fold-4-secret-abcdef"),
            ("refresh_token: |-2", "yaml-final-pipe-minus-secret-987654"),
            ("client_secret: >+4", "yaml-final-fold-plus-secret-fedcba"),
        ]
        list_conversations.return_value = [{"id": "project"}]
        for header, secret in cases:
            with self.subTest(header=header):
                get_conversation.return_value = {
                    "title": "Deployment architecture",
                    "updated_at": "2026-12-07",
                    "messages": [{
                        "role": "user",
                        "project_key": "my-ai-agent",
                        "content": (
                            "Deployment architecture details\n" + header + "\n"
                            "    " + secret + "\n"
                            "    second-line-secret-987654\n"
                            "Continuation of deployment architecture notes."
                        ),
                    }],
                }
                result = search_project_memory("deployment architecture")
                rendered = str(result)
                self.assertNotIn(secret, rendered)
                self.assertNotIn("second-line-secret-987654", rendered)

    def test_yaml_block_scalar_chomping_indicator_without_indent_number(self):
        result = _redact(
            "AWS_SECRET_ACCESS_KEY: |+\n"
            "  yaml-secret-without-numeric-indent-123456\n"
            "  second-line-secret-123456\n"
            "following unindented text"
        )
        self.assertNotIn("yaml-secret-without-numeric-indent-123456", result)
        self.assertNotIn("second-line-secret-123456", result)

    def test_redacts_quoted_yaml_keys_and_scalar_node_properties(self):
        cases = [
            ('"api_key": |', "quoted-yaml-key-secret-123456", "quoted-yaml-second-line-123456"),
            ("api_key: &secret |", "anchored-yaml-secret-123456", "anchored-yaml-second-line-123456"),
            ("api_key: !!str |", "tagged-yaml-secret-123456", "tagged-yaml-second-line-123456"),
            ("refresh_token: &secret !!str >2-", "anchor-tag-yaml-secret-123456", "anchor-tag-yaml-second-line-123456"),
            ("client_secret: !!str &secret |-2", "tag-anchor-yaml-secret-123456", "tag-anchor-yaml-second-line-123456"),
        ]
        for header, secret, second_line in cases:
            with self.subTest(header=header):
                result = _redact(
                    "Deployment architecture notes\\n" + header + "\\n"
                    "  " + secret + "\\n"
                    "  " + second_line + "\\n"
                    "following unindented paragraph"
                )
                self.assertNotIn(secret, result)
                self.assertNotIn(second_line, result)
                self.assertIn("[REDACTED_YAML_BLOCK]", result)

    def test_redacts_aws_secret_access_key_assignments(self):
        aws_secret = "aws-secret-access-key-value-123456789"
        result = _redact("AWS_SECRET_ACCESS_KEY=" + aws_secret)
        self.assertNotIn(aws_secret, result)
        self.assertIn("[REDACTED]", result)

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

    def test_redacts_complete_and_unterminated_private_key_blocks(self):
        complete = (
            "-----BEGIN RSA PRIVATE KEY-----\n"
            "MIIEowIBAAKCAEAcomplete-secret-material\n"
            "-----END RSA PRIVATE KEY-----"
        )
        unterminated = (
            "-----BEGIN OPENSSH PRIVATE KEY-----\n"
            + ("unterminated-private-key-material-" * 80)
        )
        result = _redact(complete + "\n" + unterminated)
        self.assertNotIn("complete-secret-material", result)
        self.assertNotIn("unterminated-private-key-material", result)
        self.assertEqual(result.count("[REDACTED_PRIVATE_KEY]"), 2)

    @patch("workplace_memory.list_conversations")
    @patch("workplace_memory.get_conversation")
    def test_quoted_and_property_yaml_scalars_do_not_leak_into_final_memory_results(
        self, get_conversation, list_conversations
    ):
        cases = [
            ('"api_key": |', "final-quoted-yaml-secret-123456"),
            ("api_key: &secret |", "final-anchored-yaml-secret-123456"),
            ("api_key: !!str |", "final-tagged-yaml-secret-123456"),
            ("refresh_token: &secret !!str >2-", "final-anchor-tag-secret-123456"),
            ("client_secret: !!str &secret |-2", "final-tag-anchor-secret-123456"),
        ]
        list_conversations.return_value = [{"id": "project"}]
        for header, secret in cases:
            with self.subTest(header=header):
                get_conversation.return_value = {
                    "title": "Deployment architecture",
                    "updated_at": "2026-12-07",
                    "messages": [{
                        "role": "user",
                        "project_key": "my-ai-agent",
                        "content": (
                            "Deployment architecture notes\\n" + header + "\\n"
                            "  " + secret + "\\n"
                            "  second-line-secret-123456\\n"
                            "Further deployment architecture details."
                        ),
                    }],
                }
                result = search_project_memory("deployment architecture")
                rendered = str(result)
                self.assertNotIn(secret, rendered)
                self.assertNotIn("second-line-secret-123456", rendered)

    @patch("workplace_memory.list_conversations")
    @patch("workplace_memory.get_conversation")
    def test_final_memory_object_redacts_title_query_and_clipped_pem(self, get_conversation, list_conversations):
        title_secret = "private-title-secret-123456789"
        pem_secret = "LONG_PRIVATE_KEY_MATERIAL_"
        long_pem = "-----BEGIN RSA PRIVATE KEY-----\n" + (pem_secret * 80) + "\n-----END RSA PRIVATE KEY-----"
        list_conversations.return_value = [{"id": "project"}]
        get_conversation.return_value = {
            "title": "Project notes api_key=" + title_secret,
            "updated_at": "2026-12-07",
            "messages": [{
                "role": "user",
                "project_key": "my-ai-agent",
                "content": "my-ai-agent deployment architecture " + long_pem +
                           " release deployment architecture details",
            }],
        }
        query_secret = "query-secret-credential-123456"
        result = search_project_memory("deployment architecture api_key=" + query_secret)
        rendered = str(result)
        for secret in (title_secret, pem_secret, query_secret):
            self.assertNotIn(secret, rendered)

    @patch("workplace_memory.list_conversations")
    @patch("workplace_memory.get_conversation")
    def test_title_marker_does_not_admit_unassociated_messages(self, get_conversation, list_conversations):
        list_conversations.return_value = [{"id": "mixed"}]
        get_conversation.return_value = {
            "title": "My AI Agent project",
            "updated_at": "2026-12-07",
            "messages": [
                {"role": "user", "content": "my-ai-agent checkpoint recovery design"},
                {"role": "user", "content": "My salary planning and personal finances"},
            ],
        }
        result = search_project_memory("salary planning")
        self.assertEqual(result["results"], [])

    @patch("workplace_memory.list_conversations")
    @patch("workplace_memory.get_conversation")
    def test_quoted_project_marker_does_not_qualify_personal_message(self, get_conversation, list_conversations):
        list_conversations.return_value = [{"id": "personal"}]
        get_conversation.return_value = {
            "title": "Personal finance",
            "updated_at": "2026-12-07",
            "messages": [{
                "role": "user",
                "content": 'My salary and savings plan includes a copied string: "my-ai-agent".',
            }],
        }
        result = search_project_memory("salary savings")
        self.assertEqual(result["results"], [])

    @patch("workplace_memory.list_conversations")
    @patch("workplace_memory.get_conversation")
    def test_structured_association_qualifies_message_without_text_marker(self, get_conversation, list_conversations):
        list_conversations.return_value = [{"id": "generic"}]
        get_conversation.return_value = {
            "title": "General notes",
            "updated_at": "2026-12-07",
            "messages": [{
                "role": "user",
                "project_key": "my-ai-agent",
                "content": "Checkpoint recovery must preserve the run identifier.",
            }],
        }
        result = search_project_memory("checkpoint recovery")
        self.assertEqual(len(result["results"]), 1)
        self.assertIn("checkpoint recovery", result["results"][0]["excerpts"][0].casefold())


if __name__ == "__main__":
    unittest.main()
