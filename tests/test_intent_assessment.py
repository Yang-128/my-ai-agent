import unittest

from intent_assessment import (
    INTENT_CLARIFICATION_MARKER,
    assess_intent,
    assess_intent_with_model,
    _assessment_history,
)


def marked(question):
    return INTENT_CLARIFICATION_MARKER + question


class IntentAssessmentTests(unittest.TestCase):
    def test_new_request_is_not_classified_by_hardcoded_examples(self):
        for request in (
            "Correct my essay.",
            "Help me plan my weekend.",
            "What is 15% of 80?",
        ):
            with self.subTest(request=request):
                result = assess_intent(request)
                self.assertFalse(result["needs_clarification"])
                self.assertEqual(result["intent_type"], "direct")

    def test_unmarked_assistant_question_is_not_pending(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": "What role are you interviewing for?"},
        ]
        result = assess_intent("Software engineering internship.", history)
        self.assertIsNone(result["clarification_context"])

    def test_marked_clarification_accepts_option_answer(self):
        history = [
            {"role": "user", "content": "Correct my essay."},
            {
                "role": "assistant",
                "content": marked(
                    "Would you prefer a full revision or targeted suggestions?"
                    "\n\n- Full revision\n- Targeted suggestions"
                ),
            },
        ]
        result = assess_intent("Targeted suggestions, please.", history)
        self.assertEqual(result["intent_type"], "clarification_answer")
        self.assertEqual(
            result["clarification_context"]["original_request"],
            "Correct my essay.",
        )
        self.assertEqual(
            result["clarification_context"]["answer"],
            "Targeted suggestions, please.",
        )

    def test_marked_material_request_accepts_attached_content(self):
        history = [
            {"role": "user", "content": "Review my document."},
            {"role": "assistant", "content": marked("Please paste the document.")},
        ]
        content = "The document begins with a unique sentence."
        result = assess_intent(content, history)
        self.assertEqual(result["intent_type"], "clarification_continuation")
        self.assertEqual(
            result["clarification_context"]["original_request"],
            "Review my document.",
        )
        self.assertEqual(result["clarification_context"]["answer"], content)

    def test_multiple_marked_clarifications_preserve_original_request(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": marked("What role is it for?")},
            {"role": "user", "content": "Software engineering."},
            {"role": "assistant", "content": marked("What level is the position?")},
        ]
        result = assess_intent("Internship.", history)
        context = result["clarification_context"]
        self.assertEqual(context["original_request"], "Help me prepare for an interview.")
        self.assertEqual(context["answers"], ["Software engineering."])
        self.assertEqual(context["answer"], "Internship.")

    def test_new_task_does_not_continue_pending_clarification(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": marked("What role is it for?")},
        ]
        result = assess_intent("What is the capital of France?", history)
        self.assertIsNone(result["clarification_context"])

    def test_cancellation_does_not_continue_pending_clarification(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": marked("What role is it for?")},
        ]
        result = assess_intent("Never mind.", history)
        self.assertIsNone(result["clarification_context"])

    def test_marker_is_removed_from_assessment_history(self):
        history = [
            {"role": "assistant", "content": marked("Which option do you prefer?")},
        ]
        result = _assessment_history(history)
        self.assertEqual(result[0]["content"], "Which option do you prefer?")
        self.assertNotIn(INTENT_CLARIFICATION_MARKER, result[0]["content"])

    def test_assessor_proceeds_on_valid_proceed_response(self):
        completion = type("Completion", (), {
            "choices": [type("Choice", (), {
                "message": type("Message", (), {
                    "content": '{"decision":"proceed","confidence":"high"}'
                })()
            })()],
            "usage": type("Usage", (), {
                "prompt_tokens": 10, "completion_tokens": 4
            })(),
        })()
        response = type("Response", (), {
            "headers": {},
            "parse": lambda self: completion,
        })()
        client = type("Client", (), {})()
        client.with_options = lambda **kwargs: client
        client.chat = type("Chat", (), {})()
        client.chat.completions = type("Completions", (), {})()
        client.chat.completions.with_raw_response = type("Raw", (), {})()
        client.chat.completions.with_raw_response.create = lambda **kwargs: response

        result = assess_intent_with_model("What is 2 + 2?", [], client, "test-model")
        self.assertFalse(result["needs_clarification"])
        self.assertEqual(result["intent_type"], "direct")
        self.assertEqual(result["_usage"]["input_tokens"], 10)
        self.assertEqual(result["_usage"]["output_tokens"], 4)

    def test_assessor_returns_one_material_clarification(self):
        completion = type("Completion", (), {
            "choices": [type("Choice", (), {
                "message": type("Message", (), {
                    "content": (
                        '{"decision":"clarify","confidence":"high",'
                        '"question":"Which document should I review?",'
                        '"options":["The attached document","A different document"]}'
                    )
                })()
            })()],
            "usage": None,
        })()
        response = type("Response", (), {
            "headers": {},
            "parse": lambda self: completion,
        })()
        client = type("Client", (), {})()
        client.with_options = lambda **kwargs: client
        client.chat = type("Chat", (), {})()
        client.chat.completions = type("Completions", (), {})()
        client.chat.completions.with_raw_response = type("Raw", (), {})()
        client.chat.completions.with_raw_response.create = lambda **kwargs: response

        result = assess_intent_with_model("Review this.", [], client, "test-model")
        self.assertTrue(result["needs_clarification"])
        self.assertEqual(result["question"], "Which document should I review?")
        self.assertEqual(len(result["options"]), 2)

    def test_low_confidence_clarification_fails_open_to_proceed(self):
        completion = type("Completion", (), {
            "choices": [type("Choice", (), {
                "message": type("Message", (), {
                    "content": (
                        '{"decision":"clarify","confidence":"low",'
                        '"question":"Which one?"}'
                    )
                })()
            })()],
            "usage": None,
        })()
        response = type("Response", (), {
            "headers": {},
            "parse": lambda self: completion,
        })()
        client = type("Client", (), {})()
        client.with_options = lambda **kwargs: client
        client.chat = type("Chat", (), {})()
        client.chat.completions = type("Completions", (), {})()
        client.chat.completions.with_raw_response = type("Raw", (), {})()
        client.chat.completions.with_raw_response.create = lambda **kwargs: response

        result = assess_intent_with_model("Do the task.", [], client, "test-model")
        self.assertFalse(result["needs_clarification"])


    def test_supported_cancellation_phrases_do_not_continue_pending_clarification(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": marked("What role is it for?")},
        ]
        for message in (
            "Actually, cancel the request.",
            "Forget the previous request.",
            "Skip that.",
            "Not anymore.",
        ):
            with self.subTest(message=message):
                result = assess_intent(message, history)
                self.assertIsNone(result["clarification_context"])

    def test_uppercase_historical_new_task_does_not_leave_clarification_pending(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": marked("What role is it for?")},
            {"role": "user", "content": "WHAT IS THE CAPITAL OF FRANCE?"},
        ]
        result = assess_intent("Software engineering internship.", history)
        self.assertIsNone(result["clarification_context"])



if __name__ == "__main__":
    unittest.main()
