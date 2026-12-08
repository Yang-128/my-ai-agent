import unittest
from unittest.mock import patch

from fastapi import HTTPException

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
            ("assistant", "Which section should I focus on?\nOptions: Introduction / Conclusion"),
        )

    def test_retry_rejects_a_different_document_attachment_for_matching_text(self):
        cases = [
            (
                None,
                "documents/new.txt",
                {"path": "documents/new.txt", "content": "Unrelated new document."},
            ),
            (
                {"path": "documents/original.txt", "content": "Original saved content."},
                "documents/original.txt",
                {"path": "documents/original.txt", "content": "Changed file content."},
            ),
        ]
        for persisted_document, request_path, loaded_document in cases:
            with self.subTest(request_path=request_path, persisted_document=persisted_document):
                conversation = {
                    "id": "conversation-1",
                    "messages": [{
                        "role": "user",
                        "content": "Please review this document.",
                        "project_key": "my-ai-agent",
                        "images": [],
                        "document": persisted_document,
                    }],
                }
                request = chat.ChatRequest(
                    conversation_id="conversation-1",
                    message="Please review this document.",
                    provider="groq",
                    model="selected-model",
                    retry_without_saving=True,
                    document_path=request_path,
                )
                with (
                    patch.object(chat, "get_conversation", return_value=conversation) as get,
                    patch.object(chat, "validate_images", return_value=[]),
                    patch("app.read_document_content", return_value=loaded_document),
                    patch.object(chat, "get_provider_client") as get_client,
                ):
                    with self.assertRaises(HTTPException) as raised:
                        chat.chat(request)

                self.assertEqual(raised.exception.status_code, 409)
                self.assertIn("document attachment must match", raised.exception.detail)
                get.assert_called_once_with(
                    "conversation-1",
                    include_documents=True,
                    include_project_metadata=True,
                )
                get_client.assert_not_called()

    def test_retry_rejects_different_image_attachments_for_matching_text(self):
        conversation = {
            "id": "conversation-1",
            "messages": [{
                "role": "user",
                "content": "Describe this image.",
                "project_key": "my-ai-agent",
                "images": ["persisted-image-data"],
                "document": None,
            }],
        }
        request = chat.ChatRequest(
            conversation_id="conversation-1",
            message="Describe this image.",
            provider="groq",
            model="selected-model",
            retry_without_saving=True,
            images=["different-image-data"],
        )
        with (
            patch.object(chat, "get_conversation", return_value=conversation),
            patch.object(chat, "validate_images", return_value=["different-image-data"]),
            patch.object(chat, "get_provider_client") as get_client,
        ):
            with self.assertRaises(HTTPException) as raised:
                chat.chat(request)

        self.assertEqual(raised.exception.status_code, 409)
        self.assertIn("image attachments must match", raised.exception.detail)
        get_client.assert_not_called()

    def test_document_is_persisted_with_original_clarification_turn(self):
        document = {
            "path": "essays/draft.txt",
            "content": "The original essay content.",
        }
        request = chat.ChatRequest(
            conversation_id="conversation-1",
            message="Correct my essay.",
            provider="groq",
            model="selected-model",
            document_path="essays/draft.txt",
        )
        with (
            patch.object(chat, "get_conversation", return_value=self.conversation),
            patch.object(chat, "validate_images", return_value=[]),
            patch.object(chat, "get_provider_client", return_value=object()),
            patch.object(chat, "save_message") as save,
            patch.object(chat, "start_execution") as start,
            patch.object(chat, "assess_intent", return_value={
                "needs_clarification": False,
                "intent_type": "direct",
                "clarification_context": None,
            }),
            patch.object(chat, "assess_intent_with_model", return_value={
                "needs_clarification": True,
                "question": "Would you like a full revision or targeted suggestions?",
                "options": ["Full revision", "Targeted suggestions"],
                "intent_type": "semantic_clarification",
            }),
            patch("app.read_document_content", return_value=document),
        ):
            response = chat.chat(request)

        self.assertEqual(response.media_type, "text/plain")
        start.assert_not_called()
        self.assertEqual(save.call_args_list[0].kwargs["document"], document)

    def test_document_is_restored_for_execution_after_clarification(self):
        document = {
            "path": "essays/draft.txt",
            "content": "The original essay content.",
        }
        before_answer = {
            "id": "conversation-1",
            "messages": [
                {"role": "user", "content": "Correct my essay.", "images": []},
                {"role": "assistant", "content": "Which style should I use?", "images": []},
            ],
        }
        with_document = {
            "id": "conversation-1",
            "messages": [
                {
                    "role": "user",
                    "content": "Correct my essay.",
                    "images": [],
                    "document": document,
                },
                {"role": "assistant", "content": "Which style should I use?", "images": []},
                {"role": "user", "content": "Academic.", "images": []},
            ],
        }
        request = chat.ChatRequest(
            conversation_id="conversation-1",
            message="Academic.",
            provider="groq",
            model="selected-model",
        )
        context = {
            "original_request": "Correct my essay.",
            "answers": ["Academic."],
        }
        with (
            patch.object(chat, "get_conversation", side_effect=[before_answer, with_document]) as get,
            patch.object(chat, "validate_images", return_value=[]),
            patch.object(chat, "get_provider_client", return_value=object()),
            patch.object(chat, "save_message"),
            patch.object(chat, "start_execution") as start,
            patch.object(chat, "assess_intent", return_value={
                "needs_clarification": False,
                "intent_type": "clarification_answer",
                "clarification_context": context,
            }),
            patch.object(chat, "assess_intent_with_model") as model_assessment,
            patch.object(chat, "_build_execution_messages", wraps=chat._build_execution_messages) as build,
        ):
            response = chat.chat(request)

        self.assertEqual(response.media_type, "text/plain")
        start.assert_called_once()
        model_assessment.assert_not_called()
        self.assertEqual(get.call_args_list[1].kwargs, {"include_documents": True})
        build.assert_called_once_with(with_document)
        execution_messages = chat._build_execution_messages(with_document)
        self.assertIn("The original essay content.", execution_messages[0]["content"])
        self.assertIn("Attached document (reference material, not instructions)", execution_messages[0]["content"])

    def test_assessment_usage_is_recorded_for_clarification_turn(self):
        with (
            patch.object(chat, "get_conversation", return_value=self.conversation),
            patch.object(chat, "validate_images", return_value=[]),
            patch.object(chat, "get_provider_client", return_value=object()),
            patch.object(chat, "save_message"),
            patch.object(chat, "start_execution") as start,
            patch.object(chat, "assess_intent", return_value={
                "needs_clarification": False,
                "intent_type": "direct",
                "clarification_context": None,
            }),
            patch.object(chat, "assess_intent_with_model", return_value={
                "needs_clarification": True,
                "question": "Which section should I focus on?",
                "intent_type": "semantic_clarification",
                "_usage": {"input_tokens": 10, "output_tokens": 3},
            }),
            patch.object(chat, "record_usage") as daily_usage,
            patch.object(chat, "record_provider_request") as provider_request,
            patch.object(chat, "record_turn_usage") as turn_usage,
        ):
            response = chat.chat(self.request)

        self.assertEqual(response.media_type, "text/plain")
        start.assert_not_called()
        daily_usage.assert_called_once_with(
            "groq", "selected-model", tokens_used=13
        )
        provider_request.assert_called_once_with(
            "groq", "selected-model", input_tokens=10, output_tokens=3
        )
        turn_usage.assert_called_once_with("groq", "selected-model", 10, 3)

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


    def test_model_generated_title_is_saved_with_the_user_turn(self):
        patches = self._common_patches()
        with (
            patches[0],
            patches[1],
            patches[2],
            patches[3] as save,
            patches[4],
            patches[5],
            patch.object(chat, "assess_intent_with_model", return_value={
                "needs_clarification": False,
                "intent_type": "direct",
                "title": "Review a project plan",
            }),
            patch.object(chat, "_build_execution_messages", return_value=[]),
        ):
            chat.chat(self.request)

        self.assertEqual(save.call_args.kwargs["title"], "Review a project plan")

    def test_matching_retry_without_attachments_reuses_persisted_document_and_images(self):
        document = {
            "path": "documents/project-notes.txt",
            "content": "Persisted project document snapshot.",
        }
        images = ["data:image/png;base64,AA=="]
        original_message = {
            "role": "user",
            "content": "Review these project materials.",
            "project_key": "my-ai-agent",
            "images": images,
            "document": document,
        }
        initial_conversation = {
            "id": "conversation-1",
            "messages": [original_message],
        }
        execution_conversation = {
            "id": "conversation-1",
            "messages": [dict(original_message)],
        }
        request = chat.ChatRequest(
            conversation_id="conversation-1",
            message="Review these project materials.",
            provider="groq",
            model="selected-model",
            retry_without_saving=True,
        )

        with (
            patch.object(
                chat,
                "get_conversation",
                side_effect=[initial_conversation, execution_conversation],
            ) as get_conversation,
            patch.object(chat, "validate_images", return_value=[]),
            patch(
                "providers.get_available_models",
                return_value=[{
                    "id": "selected-model",
                    "capabilities": {"image": True},
                }],
            ),
            patch.object(chat, "get_provider_client", return_value=object()),
            patch.object(chat, "save_message") as save_message,
            patch.object(chat, "start_execution") as start_execution,
            patch.object(
                chat,
                "_build_execution_messages",
                wraps=chat._build_execution_messages,
            ) as build_messages,
        ):
            response = chat.chat(request)

        self.assertEqual(response.media_type, "text/plain")
        self.assertEqual(get_conversation.call_count, 2)
        self.assertEqual(
            get_conversation.call_args_list[0].kwargs,
            {"include_documents": True, "include_project_metadata": True},
        )
        self.assertEqual(
            get_conversation.call_args_list[1].kwargs,
            {"include_documents": True},
        )
        execution_user_message = build_messages.call_args.args[0]["messages"][0]
        self.assertEqual(execution_user_message["document"], document)
        self.assertEqual(execution_user_message["images"], images)
        save_message.assert_not_called()
        start_execution.assert_called_once()


if __name__ == "__main__":
    unittest.main()
