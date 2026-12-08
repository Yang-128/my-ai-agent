import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import storage


class ConversationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        database = patch.object(storage, "DB_PATH", Path(directory.name) / "test.db")
        database.start()
        self.addCleanup(database.stop)
        storage.init_db()

    def test_saved_conversation_retains_title_and_message_order(self):
        conversation = storage.create_conversation()
        storage.save_message(conversation, "user", "First question")
        storage.save_message(conversation, "assistant", "First answer")
        storage.save_message(conversation, "user", "Follow-up")

        result = storage.get_conversation(conversation)
        self.assertEqual(result["title"], "First question")
        self.assertEqual(
            [(m["role"], m["content"]) for m in result["messages"]],
            [("user", "First question"), ("assistant", "First answer"), ("user", "Follow-up")],
        )
        self.assertEqual([c["id"] for c in storage.list_conversations()], [conversation])

    def test_legacy_opening_prompts_migrate_to_concise_titles(self):
        text = "A long opening question " * 8 + "\n最後の質問"
        compact = " ".join(text.split()).split(".")[0]
        if len(compact) > 60:
            compact = compact[:57].rstrip() + "…"
        legacy = storage.create_conversation()
        custom = storage.create_conversation()
        for cid in (legacy, custom):
            storage.save_message(cid, "user", text)
        with storage.connect() as db:
            db.execute("UPDATE conversations SET title = ? WHERE id = ?", (" ".join(text.split())[:45], legacy))
            db.execute("UPDATE conversations SET title = ? WHERE id = ?", ("x" * 45, custom))
            db.execute("PRAGMA user_version = 0")
        storage.init_db()
        storage.init_db()
        self.assertEqual(storage.get_conversation(legacy)["title"], compact)
        self.assertEqual(storage.get_conversation(custom)["title"], "x" * 45)

    def test_model_summary_updates_conversation_title(self):
        conversation = storage.create_conversation()
        storage.save_message(conversation, "user", "Help me plan a study routine.",
                             title="Create a study routine")
        storage.save_message(conversation, "assistant", "Here is a weekly plan.")
        storage.save_message(conversation, "user", "Add exam preparation too.",
                             title="Plan study and exam preparation")
        self.assertEqual(
            storage.get_conversation(conversation)["title"],
            "Plan study and exam preparation",
        )

    def test_list_history_removes_only_empty_refresh_placeholders(self):
        empty = storage.create_conversation()
        real = storage.create_conversation()
        storage.save_message(real, "user", "Keep this conversation")
        self.assertEqual(
            [item["id"] for item in storage.list_conversations()],
            [real],
        )
        self.assertIsNone(storage.get_conversation(empty))

    def test_clarification_provenance_persists_and_binds_exact_message_ids(self):
        conversation = storage.create_conversation()
        original = "Create a PDF report comparing volunteer tools."
        origin_id = storage.save_message(conversation, "user", original)
        initial = {
            "version": 1,
            "task_id": "c" * 32,
            "conversation_id": conversation,
            "originating_user_message_id": origin_id,
            "original_request": original,
            "question_history": [],
            "answer_history": [],
        }
        first_question = "What is the maximum budget?"
        first_question_id = storage.save_message(
            conversation,
            "assistant",
            first_question,
            clarification_provenance=initial,
        )
        first_answer = "Prefer a completely free solution."
        first_answer_id = storage.save_message(
            conversation, "user", first_answer
        )

        prior = storage.get_conversation(
            conversation, include_clarification=True
        )["messages"][-2]["clarification_provenance"]
        continued = dict(prior)
        continued["answer_history"] = [
            {"message_id": first_answer_id, "content": first_answer}
        ]
        second_question = "Does the group have nonprofit status?"
        second_question_id = storage.save_message(
            conversation,
            "assistant",
            second_question,
            clarification_provenance=continued,
        )

        from intent_assessment import assess_intent, validated_clarification_context

        internal_history = storage.get_conversation(
            conversation, include_clarification=True
        )["messages"]
        assessed = assess_intent(
            "no", internal_history, conversation_id=conversation
        )
        context = validated_clarification_context(
            "no", internal_history, assessed, conversation_id=conversation
        )
        self.assertIsNotNone(context)
        self.assertEqual(context["original_request"], original)
        self.assertEqual(
            context["answers"],
            [first_answer, "no"],
        )

        public_messages = storage.get_conversation(conversation)["messages"]
        self.assertNotIn("clarification_provenance", public_messages[-1])
        self.assertNotIn("clarification_digest", public_messages[-1])

        internal_messages = storage.get_conversation(
            conversation, include_clarification=True
        )["messages"]
        latest = internal_messages[-1]
        provenance = latest["clarification_provenance"]
        self.assertEqual(latest["id"], second_question_id)
        self.assertEqual(provenance["task_id"], "c" * 32)
        self.assertEqual(provenance["conversation_id"], conversation)
        self.assertEqual(provenance["originating_user_message_id"], origin_id)
        self.assertEqual(provenance["original_request"], original)
        self.assertEqual(
            provenance["question_history"],
            [
                {"message_id": first_question_id, "content": first_question},
                {"message_id": second_question_id, "content": second_question},
            ],
        )
        self.assertEqual(
            provenance["answer_history"],
            [{"message_id": first_answer_id, "content": first_answer}],
        )
        self.assertEqual(
            latest["clarification_digest"],
            storage.clarification_provenance_digest(provenance),
        )

    def test_document_attachment_persists_privately_across_conversation_reads(self):
        conversation = storage.create_conversation()
        document = {
            "path": "essays/draft.txt",
            "content": "Original essay text.",
        }
        storage.save_message(
            conversation, "user", "Correct my essay.", document=document
        )

        public_result = storage.get_conversation(conversation)
        self.assertNotIn("document", public_result["messages"][0])

        execution_result = storage.get_conversation(
            conversation, include_documents=True
        )
        self.assertEqual(execution_result["messages"][0]["document"], document)

    def test_unknown_conversation(self):
        self.assertIsNone(storage.get_conversation("missing"))

    def test_usage_distinguishes_reference_api_and_unknown_limits(self):
        storage.record_provider_request("gemini", "gemini-3.5-flash-lite", input_tokens=10)
        storage.record_usage("gemini", "unlisted-model", tokens_used=10)
        storage.record_usage("groq", "openai/gpt-oss-120b", requests_limit=1000, tokens_limit=8000)
        rows = {item["model"]: item for item in storage.get_daily_usage()}
        self.assertEqual(rows["gemini-3.5-flash-lite"]["quota_sources"]["rpd"], "Free-plan reference")
        self.assertEqual(rows["unlisted-model"]["quota_sources"]["rpd"], "Limit unknown")
        groq = rows["openai/gpt-oss-120b"]["quota_sources"]
        self.assertEqual(groq["rpd"], "Provider API")
        self.assertEqual(groq["tpd"], "Free-plan reference")
