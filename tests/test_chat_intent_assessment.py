import unittest
from unittest.mock import patch

import chat


class ChatIntentAssessmentIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.conversation = {"id": "conversation-1", "messages": []}
        self.request = chat.ChatRequest(
            conversation_id="conversation-1",
            message="Correct my essay.",
            provider="groq",
            model="selected-model",
        )

    def _common_patches(self):
        return (
            patch.object(chat, "get_conversation", return_value=self.conversation),
            patch.object(chat, "validate_images", return_value=[]),
            patch.object(chat, "get_provider_client", return_value=object()),
            patch.object(chat, "save_message"),
            patch.object(chat, "start_execution"),
            patch.object(chat, "assess_intent", return_value={
                "needs_clarification": False,
                "intent_type": "direct",
                "clarification_context": None,
            }),
        )

    def test_clarification_is_persisted_without_starting_execution(self):
        patches = self._common_patches()
        with patches[0], patches[1], patches[2], patches[3] as save, patches[4] as start, patches[5], patch.object(
            chat,
            "assess_intent_with_model",
            return_value={
                "needs_clarification": True,
                "question": "Which section should I focus on?",
                "options": ["Introduction", "Conclusion"],
                "intent_type": "semantic_clarification",
            },
        ):
            response = chat.chat(self.request)

        self.assertEqual(response.media_type, "text/plain")
        start.assert_not_called()
        self.assertEqual(save.call_count, 2)
        self.assertEqual(save.call_args_list[0].args[1:3], ("user", "Correct my essay."))
        self.assertEqual(
            save.call_args_list[1].args[1:3],
            ("assistant", "Which section should I focus on?\\nOptions: Introduction / Conclusion"),
        )

    def test_assessment_failure_fails_open_to_normal_execution_path(self):
        patches = self._common_patches()
        with patches[0], patches[1], patches[2], patches[3] as save, patches[4] as start, patches[5], patch.object(
            chat,
            "assess_intent_with_model",
            side_effect=RuntimeError("assessment unavailable"),
        ):
            response = chat.chat(self.request)

        self.assertEqual(response.media_type, "text/plain")
        start.assert_called_once()
        self.assertEqual(save.call_count, 1)
        self.assertEqual(save.call_args.args[1:3], ("user", "Correct my essay."))


if __name__ == "__main__":
    unittest.main()
