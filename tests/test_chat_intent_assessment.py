import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import chat
import storage
from intent_assessment import INTENT_CLARIFICATION_MARKER


def response(content, usage=None):
    message = SimpleNamespace(content=content, tool_calls=[])
    completion = SimpleNamespace(
        choices=[SimpleNamespace(message=message)],
        usage=usage,
    )
    return SimpleNamespace(headers={}, parse=lambda: completion)


def make_client(*responses):
    client = SimpleNamespace()
    client.with_options = Mock(return_value=client)
    create = Mock(side_effect=list(responses))
    client.chat = SimpleNamespace(
        completions=SimpleNamespace(
            with_raw_response=SimpleNamespace(create=create)
        )
    )
    client.create_mock = create
    return client


async def collect_body(result):
    chunks = []
    async for chunk in result.body_iterator:
        chunks.append(chunk.decode() if isinstance(chunk, bytes) else str(chunk))
    return "".join(chunks)


class ChatIntentIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_patch = patch.object(
            storage, "DB_PATH", Path(self.temp_dir.name) / "agent.sqlite3"
        )
        self.db_patch.start()
        storage.init_db()
        self.conversation_id = storage.create_conversation()
        self.model_patch = patch.object(
            chat, "get_provider_model", return_value="test-model"
        )
        self.model_patch.start()

    def tearDown(self):
        self.model_patch.stop()
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def common_patches(self, client):
        return (
            patch.object(chat, "get_provider_client", return_value=client),
            patch.object(chat, "get_all_tool_definitions", return_value=[]),
            patch.object(chat, "select_initial_tools", return_value=([], "none")),
            patch.object(chat, "execute_tool", return_value="No tool result"),
            patch.object(chat, "is_daily_digest", return_value=False),
            patch.object(chat, "save_provider_headers"),
            patch.object(chat, "record_provider_request"),
        )

    def test_semantic_clarification_is_persisted_without_execution(self):
        assessment = response(json.dumps({
            "decision": "clarify",
            "confidence": "high",
            "question": "Which outcome do you want?",
            "options": ["A concise summary", "A detailed analysis"],
        }))
        client = make_client(assessment)

        with (
            patch.object(chat, "get_provider_client", return_value=client),
            patch.object(chat, "save_provider_headers"),
            patch.object(chat, "record_provider_request"),
            patch.object(chat, "record_usage"),
            patch.object(chat, "record_turn_usage"),
        ):
            result = chat.chat(chat.ChatRequest(
                conversation_id=self.conversation_id,
                message="Help me understand this report.",
            ))
            body = asyncio.run(collect_body(result))

        self.assertIn("Which outcome do you want?", body)
        self.assertNotIn(INTENT_CLARIFICATION_MARKER, body)
        self.assertNotIn("X-Run-ID", result.headers)
        client.create_mock.assert_called_once()

        messages = storage.get_conversation(self.conversation_id)["messages"]
        self.assertEqual(messages[0]["content"], "Help me understand this report.")
        self.assertTrue(messages[1]["content"].startswith(INTENT_CLARIFICATION_MARKER))
        self.assertIsNone(storage.get_latest_execution(self.conversation_id))

    def test_clarification_answer_reaches_provider_without_marker(self):
        storage.save_message(self.conversation_id, "user", "Help me understand this report.")
        storage.save_message(
            self.conversation_id,
            "assistant",
            INTENT_CLARIFICATION_MARKER + "Which outcome do you want?\\n\\n"
            "- A concise summary\\n- A detailed analysis",
        )
        client = make_client(response("Here is a concise summary."))

        with (
            patch.object(chat, "get_provider_client", return_value=client),
            patch.object(chat, "get_all_tool_definitions", return_value=[]),
            patch.object(chat, "select_initial_tools", return_value=([], "none")),
            patch.object(chat, "execute_tool", return_value="No tool result"),
            patch.object(chat, "is_daily_digest", return_value=False),
            patch.object(chat, "save_provider_headers"),
            patch.object(chat, "record_provider_request"),
        ):
            result = chat.chat(chat.ChatRequest(
                conversation_id=self.conversation_id,
                message="A concise summary, please.",
            ))
            body = asyncio.run(collect_body(result))

        self.assertIn("concise summary", body.lower())
        self.assertIn("X-Run-ID", result.headers)
        provider_messages = client.create_mock.call_args.kwargs["messages"]
        combined = "\\n".join(
            item.get("content", "")
            for item in provider_messages
            if isinstance(item.get("content", ""), str)
        )
        self.assertIn("Help me understand this report.", combined)
        self.assertIn("A concise summary, please.", combined)
        self.assertNotIn(INTENT_CLARIFICATION_MARKER, combined)

    def test_assessment_failure_fails_open_to_normal_chat(self):
        client = make_client(response("The answer is 12."))
        client.with_options.side_effect = RuntimeError("assessment timeout")

        with (
            patch.object(chat, "get_provider_client", return_value=client),
            patch.object(chat, "get_all_tool_definitions", return_value=[]),
            patch.object(chat, "select_initial_tools", return_value=([], "none")),
            patch.object(chat, "execute_tool", return_value="No tool result"),
            patch.object(chat, "is_daily_digest", return_value=False),
            patch.object(chat, "save_provider_headers"),
            patch.object(chat, "record_provider_request"),
        ):
            result = chat.chat(chat.ChatRequest(
                conversation_id=self.conversation_id,
                message="What is 15% of 80?",
            ))
            body = asyncio.run(collect_body(result))

        self.assertIn("X-Run-ID", result.headers)
        self.assertIn("12", body)
        client.create_mock.assert_called_once()

    def test_document_content_survives_clarification_and_continuation(self):
        document = {
            "path": "report.txt",
            "content": "UNIQUE REPORT CONTENT FOR TEST",
        }
        assessment = response(json.dumps({
            "decision": "clarify",
            "confidence": "high",
            "question": "Would you like a summary or a critique?",
            "options": ["Summary", "Critique"],
        }))
        execution = response("Here is the summary.")
        client = make_client(assessment, execution)

        with (
            patch("app.read_document_content", return_value=document),
            patch.object(chat, "get_provider_client", return_value=client),
            patch.object(chat, "get_all_tool_definitions", return_value=[]),
            patch.object(chat, "select_initial_tools", return_value=([], "none")),
            patch.object(chat, "execute_tool", return_value="No tool result"),
            patch.object(chat, "is_daily_digest", return_value=False),
            patch.object(chat, "save_provider_headers"),
            patch.object(chat, "record_provider_request"),
        ):
            first = chat.chat(chat.ChatRequest(
                conversation_id=self.conversation_id,
                message="Review this report.",
                document_path="report.txt",
            ))
            first_body = asyncio.run(collect_body(first))
            self.assertNotIn("X-Run-ID", first.headers)
            self.assertIn("summary or a critique", first_body.lower())

            second = chat.chat(chat.ChatRequest(
                conversation_id=self.conversation_id,
                message="A summary, please.",
                document_path="report.txt",
            ))
            second_body = asyncio.run(collect_body(second))

        self.assertIn("summary", second_body.lower())
        self.assertEqual(client.create_mock.call_count, 2)
        provider_messages = client.create_mock.call_args.kwargs["messages"]
        combined = "\\n".join(
            item.get("content", "")
            for item in provider_messages
            if isinstance(item.get("content", ""), str)
        )
        self.assertIn("UNIQUE REPORT CONTENT FOR TEST", combined)
        self.assertNotIn(INTENT_CLARIFICATION_MARKER, combined)


    def test_retry_without_saving_executes_without_duplicate_user_message(self):
        message = "What is 15% of 80?"
        storage.save_message(self.conversation_id, "user", message)
        client = make_client(response("The answer is 12."))

        with (
            patch.object(chat, "get_provider_client", return_value=client),
            patch.object(chat, "get_all_tool_definitions", return_value=[]),
            patch.object(chat, "select_initial_tools", return_value=([], "none")),
            patch.object(chat, "execute_tool", return_value="No tool result"),
            patch.object(chat, "is_daily_digest", return_value=False),
            patch.object(chat, "save_provider_headers"),
            patch.object(chat, "record_provider_request"),
        ):
            result = chat.chat(chat.ChatRequest(
                conversation_id=self.conversation_id,
                message=message,
                retry_without_saving=True,
            ))
            body = asyncio.run(collect_body(result))

        self.assertIn("X-Run-ID", result.headers)
        self.assertIn("12", body)
        client.create_mock.assert_called_once()

        messages = storage.get_conversation(self.conversation_id)["messages"]
        matching_user_messages = [
            item for item in messages
            if item["role"] == "user" and item["content"] == message
        ]
        self.assertEqual(len(matching_user_messages), 1)
        self.assertIsNotNone(storage.get_latest_execution(self.conversation_id))



if __name__ == "__main__":
    unittest.main()
