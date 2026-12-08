import json
import unittest
from types import SimpleNamespace

from intent_assessment import (
    assess_intent,
    assess_intent_with_model,
    validated_clarification_context,
    _validated_options,
    _is_single_pending_question,
    _is_binary_question,
)


def completion(content, usage=None):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=usage,
    )


class FakeClient:
    def __init__(self, response):
        self.response = response
        self.calls = []
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self.create)
        )

    def with_options(self, **kwargs):
        self.options = kwargs
        return self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


class IntentRecoveryTests(unittest.TestCase):
    def test_no_pending_question_proceeds_without_classifying_new_intent(self):
        history = [
            {"role": "user", "content": "What is 15% of 80?"},
            {"role": "assistant", "content": "12."},
        ]
        result = assess_intent("Thanks.", history)
        self.assertEqual(result["intent_type"], "direct")
        self.assertIsNone(result["clarification_context"])

    def test_multiword_answer_falls_through_to_model_assessment(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": "What role is the interview for?"},
        ]
        result = assess_intent("Software engineering internship.", history)
        self.assertEqual(result["intent_type"], "direct")
        self.assertIsNone(result["clarification_context"])

    def test_single_token_answer_fragment_recovers_original_request(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": "What role is the interview for?"},
        ]
        result = assess_intent("Internship.", history)
        context = result["clarification_context"]
        self.assertEqual(result["intent_type"], "clarification_answer")
        self.assertEqual(context["original_request"], "Help me prepare for an interview.")
        self.assertEqual(context["clarification_question"], "What role is the interview for?")
        self.assertEqual(context["answers"], ["Internship."])
        self.assertEqual(context["answer"], "Internship.")
    def test_multiple_clarifications_preserve_all_prior_answers(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": "What role is the interview for?"},
            {"role": "user", "content": "Software engineering."},
            {"role": "assistant", "content": "What level is the position?"},
            {"role": "user", "content": "Internship."},
            {"role": "assistant", "content": "Which programming language should we focus on?"},
        ]
        result = assess_intent("Python.", history)
        context = result["clarification_context"]
        self.assertEqual(context["original_request"], "Help me prepare for an interview.")
        self.assertEqual(
            context["answers"],
            ["Software engineering.", "Internship.", "Python."],
        )
        self.assertEqual(
            context["clarification_questions"],
            [
                "What role is the interview for?",
                "What level is the position?",
                "Which programming language should we focus on?",
            ],
        )

    def test_options_bearing_question_recovers_answer(self):
        history = [
            {"role": "user", "content": "Correct my essay."},
            {
                "role": "assistant",
                "content": "Would you like a full revision or targeted suggestions?\n"
                           "Options: Full revision / Targeted suggestions",
            },
        ]
        result = assess_intent("Targeted suggestions", history)
        self.assertEqual(result["intent_type"], "clarification_answer")
        self.assertEqual(
            result["clarification_context"]["original_request"],
            "Correct my essay.",
        )
        self.assertEqual(
            result["clarification_context"]["clarification_question"],
            "Would you like a full revision or targeted suggestions?",
        )
        self.assertEqual(
            result["clarification_context"]["answers"],
            ["Targeted suggestions"],
        )

    def test_new_imperative_requests_are_not_attached_to_pending_context(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": "What role is the interview for?"},
        ]
        for message in (
            "Book a flight to Paris.",
            "Schedule a dentist appointment.",
            "Translate this paragraph into French.",
            "Calculate the monthly payment.",
            "Find a nearby pharmacy.",
            "Remind me to call Sam tomorrow.",
            "Need to book a flight to Paris.",
            "I'd love to book a flight to Paris.",
            "Arrange a taxi for tomorrow.",
            "A flight to Paris, please.",
            "A hotel in Paris, please.",
            "A flight to Paris",
        ):
            with self.subTest(message=message):
                result = assess_intent(message, history)
                self.assertEqual(result["intent_type"], "direct")
                self.assertIsNone(result["clarification_context"])

    def test_unrecognized_long_declarative_request_is_not_attached(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": "What role is the interview for?"},
        ]
        result = assess_intent(
            "I am looking for a new apartment in Vancouver.", history
        )
        self.assertEqual(result["intent_type"], "direct")
        self.assertIsNone(result["clarification_context"])

    def test_new_question_is_not_attached_to_pending_context(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": "What role is the interview for?"},
        ]
        result = assess_intent("What is the capital of France?", history)
        self.assertEqual(result["intent_type"], "direct")
        self.assertIsNone(result["clarification_context"])

    def test_cancellation_is_not_attached_to_pending_context(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": "What role is the interview for?"},
        ]
        for message in (
            "Never mind.", "Cancel that", "Forget it",
            "Stop working on that.", "I don't need this anymore.",
            "I no longer need that.", "Drop this.",
        ):
            with self.subTest(message=message):
                result = assess_intent(message, history)
                self.assertEqual(result["intent_type"], "direct")
                self.assertIsNone(result["clarification_context"])

    def test_long_or_multi_question_assistant_message_is_not_pending(self):
        history = [
            {"role": "user", "content": "Help me prepare."},
            {
                "role": "assistant",
                "content": "I can help with that. What role is it for? What level?",
            },
        ]
        result = assess_intent("Software engineering.", history)
        self.assertIsNone(result["clarification_context"])

    def test_memo_format_answer_does_not_match_unrelated_report_question(self):
        history = [
            {"role": "user", "content": "Help me identify the document."},
            {"role": "assistant", "content": "Which report are you referring to?"},
        ]
        result = assess_intent("Please write it as a short memo.", history)
        self.assertEqual(result["intent_type"], "direct")
        self.assertIsNone(result["clarification_context"])

    def test_broader_cancellation_phrases_do_not_continue_pending_task(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": "What role is the interview for?"},
        ]
        for message in ("Stop working on that.", "I don't need this anymore."):
            with self.subTest(message=message):
                result = assess_intent(message, history)
                self.assertEqual(result["intent_type"], "direct")
                self.assertIsNone(result["clarification_context"])

    def test_generic_assistant_closing_question_is_not_pending(self):
        history = [
            {"role": "user", "content": "What is 15% of 80?"},
            {"role": "assistant", "content": "Anything else?"},
        ]
        result = assess_intent("No, thanks.", history)
        self.assertEqual(result["intent_type"], "direct")
        self.assertIsNone(result["clarification_context"])

    def test_non_assistant_latest_message_is_not_pending(self):
        history = [
            {"role": "user", "content": "Help me prepare."},
            {"role": "assistant", "content": "What role is it for?"},
            {"role": "user", "content": "Software engineering."},
        ]
        result = assess_intent("Internship.", history)
        self.assertIsNone(result["clarification_context"])


    def test_nonprofit_or_charitable_status_is_a_polar_question(self):
        self.assertTrue(_is_binary_question(
            "Does the group have formal nonprofit or charitable status?"
        ))
        self.assertTrue(_is_binary_question(
            "Does the group have charitable or nonprofit status?"
        ))
        self.assertFalse(_is_binary_question(
            "Would you prefer an email or a memo?"
        ))
        self.assertFalse(_is_binary_question(
            "Should I create a PDF or a spreadsheet?"
        ))

    def test_exact_multiturn_document_incident_preserves_task_and_both_answers(self):
        original = (
            "Research and compare project-management tools for a volunteer group "
            "of 8–12 people. Include current pricing and documentation, free-plan "
            "limits, adoption, privacy, export and vendor lock-in considerations, "
            "and a recommendation with citations. Create a polished PDF and an "
            "editable comparison spreadsheet."
        )
        history = [
            {"role": "user", "content": original},
            {"role": "assistant", "content": "What is the maximum budget for the group?"},
            {"role": "user", "content": "Prefer a completely free solution."},
            {
                "role": "assistant",
                "content": "Does the group have formal nonprofit or charitable status?",
            },
        ]
        assessed = assess_intent("no", history)
        self.assertEqual(assessed["intent_type"], "clarification_answer")
        context = validated_clarification_context("no", history, assessed)
        self.assertIsNotNone(context)
        self.assertEqual(context["original_request"], original)
        self.assertEqual(
            context["answers"],
            ["Prefer a completely free solution.", "no"],
        )
        effective = (
            original
            + "\n\nClarification answers (preserve all constraints):\n"
            + "\n".join(f"- {answer}" for answer in context["answers"])
        )
        for required in (
            "8–12 people", "current pricing and documentation", "free-plan limits",
            "adoption", "privacy", "export", "vendor lock-in",
            "recommendation with citations", "polished PDF",
            "editable comparison spreadsheet", "Prefer a completely free solution.", "- no",
        ):
            self.assertIn(required, effective)
        from document_contract import document_request_contract
        contract = document_request_contract(effective)
        self.assertTrue(contract["requested"], contract)
        self.assertEqual(contract["formats"], ("pdf", "xlsx"), contract)
        self.assertEqual(contract["artifacts"], ("pdf", "xlsx"), contract)

    def test_yes_and_no_resolve_the_exact_pending_polar_question(self):
        for answer in ("yes", "no"):
            history = [
                {"role": "user", "content": "Create a PDF report about the group."},
                {
                    "role": "assistant",
                    "content": "Does the group have formal nonprofit or charitable status?",
                },
            ]
            assessed = assess_intent(answer, history)
            context = validated_clarification_context(answer, history, assessed)
            with self.subTest(answer=answer):
                self.assertIsNotNone(context)
                self.assertEqual(context["answers"], [answer])

    def test_unrelated_task_breaks_old_document_clarification_scope(self):
        history = [
            {"role": "user", "content": "Create a PDF report comparing volunteer tools."},
            {"role": "assistant", "content": "What is the maximum budget?"},
            {"role": "user", "content": "Please explain how privacy settings work in Asana."},
            {"role": "assistant", "content": "Which privacy aspect should I focus on?"},
        ]
        client = FakeClient(completion(
            '{"decision":"answer","confidence":"high"}'
        ))
        assessed = assess_intent_with_model(
            "data access", history, client, "selected-model"
        )
        context = validated_clarification_context("data access", history, assessed)
        self.assertIsNotNone(context)
        self.assertEqual(
            context["original_request"],
            "Please explain how privacy settings work in Asana.",
        )
        self.assertNotIn("Create a PDF report", context["original_request"])
        from document_contract import document_request_contract
        effective = context["original_request"] + "\n\nClarification answers:\n- data access"
        self.assertFalse(document_request_contract(effective)["requested"])

    def test_unrelated_no_cannot_recover_authorization_from_old_document_request(self):
        history = [
            {"role": "user", "content": "Create a PDF report about the group."},
            {"role": "assistant", "content": "What is the maximum budget?"},
            {"role": "user", "content": "no"},
            {
                "role": "assistant",
                "content": "Does the group have formal nonprofit or charitable status?",
            },
        ]
        assessed = assess_intent("yes", history)
        context = validated_clarification_context("yes", history, assessed)
        self.assertIsNotNone(context)
        self.assertEqual(context["original_request"], "no")
        from document_contract import document_request_contract
        self.assertFalse(document_request_contract(
            context["original_request"] + "\n\nClarification answers:\n- yes"
        )["requested"])

    def test_yes_no_to_genuine_either_or_is_not_a_clarification_answer(self):
        history = [
            {"role": "user", "content": "Create the requested document."},
            {"role": "assistant", "content": "Would you prefer an email or a memo?"},
        ]
        deterministic = assess_intent("no", history)
        self.assertEqual(deterministic["intent_type"], "direct")
        model = FakeClient(completion(
            '{"decision":"answer","confidence":"high"}'
        ))
        assessed = assess_intent_with_model(
            "no", history, model, "selected-model"
        )
        self.assertEqual(assessed["intent_type"], "direct")
        self.assertIsNone(validated_clarification_context("no", history, assessed))

    def test_cancellation_between_clarifications_terminates_the_old_chain(self):
        history = [
            {"role": "user", "content": "Create a PDF report."},
            {"role": "assistant", "content": "What is the budget?"},
            {"role": "user", "content": "Cancel that."},
            {"role": "assistant", "content": "Does the group have nonprofit status?"},
        ]
        assessed = assess_intent("yes", history)
        self.assertEqual(assessed["intent_type"], "direct")
        self.assertIsNone(assessed["clarification_context"])

    def test_stale_or_mutated_assessment_context_is_rejected(self):
        history = [
            {"role": "user", "content": "Create a PDF report."},
            {"role": "assistant", "content": "Does the group have nonprofit status?"},
        ]
        assessed = assess_intent("yes", history)
        altered = dict(assessed)
        altered["clarification_context"] = dict(assessed["clarification_context"])
        altered["clarification_context"]["original_request"] = "Create a spreadsheet."
        self.assertIsNone(validated_clarification_context("yes", history, altered))
        altered = dict(assessed)
        altered["clarification_context"] = dict(assessed["clarification_context"])
        altered["clarification_context"]["answers"] = ["no", "yes"]
        self.assertIsNone(validated_clarification_context("yes", history, altered))


class ModelAssessmentTests(unittest.TestCase):
    def test_proceed_uses_selected_model_once_without_tools_or_streaming(self):
        client = FakeClient(completion(
            '{"decision":"proceed","confidence":"high"}',
            SimpleNamespace(prompt_tokens=12, completion_tokens=3),
        ))
        result = assess_intent_with_model(
            "What is 2 + 2?", [], client, "selected-model"
        )
        self.assertFalse(result["needs_clarification"])
        self.assertEqual(result["_usage"], {"input_tokens": 12, "output_tokens": 3})
        self.assertEqual(client.options, {"timeout": 4.0, "max_retries": 0})
        self.assertEqual(len(client.calls), 1)
        call = client.calls[0]
        self.assertEqual(call["model"], "selected-model")
        self.assertEqual(call["temperature"], 0)
        self.assertEqual(call["max_tokens"], 220)
        self.assertNotIn("tools", call)
        self.assertNotIn("stream", call)

    def test_clarification_has_one_question_and_bounded_options(self):
        client = FakeClient(completion(
            json.dumps({
                "decision": "clarify",
                "confidence": "high",
                "question": "Would you like a full revision or targeted suggestions?",
                "options": ["Full revision", "Targeted suggestions"],
            })
        ))
        result = assess_intent_with_model(
            "Correct my essay.", [], client, "selected-model"
        )
        self.assertTrue(result["needs_clarification"])
        self.assertEqual(result["intent_type"], "semantic_clarification")
        self.assertEqual(result["question"], "Would you like a full revision or targeted suggestions?")
        self.assertEqual(result["options"], ["Full revision", "Targeted suggestions"])
        self.assertIsNone(result["clarification_context"])

    def test_missing_usage_metadata_does_not_fail_assessment(self):
        client = FakeClient(completion(
            '{"decision":"proceed","confidence":"medium"}'
        ))
        result = assess_intent_with_model(
            "Summarize this.", [], client, "selected-model"
        )
        self.assertFalse(result["needs_clarification"])
        self.assertNotIn("_usage", result)

    def test_malformed_optional_usage_is_best_effort(self):
        client = FakeClient(completion(
            '{"decision":"clarify","confidence":"high",'
            '"question":"Which section should I focus on?"}',
            SimpleNamespace(prompt_tokens="not-a-number", completion_tokens=-4),
        ))
        result = assess_intent_with_model(
            "Correct my essay.", [], client, "selected-model"
        )
        self.assertTrue(result["needs_clarification"])
        self.assertEqual(result["_usage"], {"input_tokens": 0, "output_tokens": 0})

    def test_options_require_two_to_four_distinct_serializable_choices(self):
        self.assertEqual(_validated_options(["Memo", "Email"]), ["Memo", "Email"])
        for options in (
            ["Memo"],
            ["Memo", "Memo"],
            ["Memo / Email", "Report"],
            ["One", "Two", "Three", "Four", "Five"],
        ):
            with self.subTest(options=options):
                with self.assertRaises(ValueError):
                    _validated_options(options)

    def test_options_validator_enforces_exact_persisted_aggregate_boundary(self):
        exactly_180 = ["A" * 40, "B" * 40, "C" * 40, "D" * 42]
        serialized_180 = "Options: " + " / ".join(exactly_180)
        self.assertEqual(len(serialized_180), 180)
        self.assertEqual(_validated_options(exactly_180), exactly_180)
        self.assertTrue(_is_single_pending_question(
            "Which approach should I use?\n" + serialized_180
        ))

        exactly_181 = ["A" * 40, "B" * 40, "C" * 40, "D" * 43]
        serialized_181 = "Options: " + " / ".join(exactly_181)
        self.assertEqual(len(serialized_181), 181)
        with self.assertRaises(ValueError):
            _validated_options(exactly_181)
        self.assertFalse(_is_single_pending_question(
            "Which approach should I use?\n" + serialized_181
        ))

    def test_model_can_confirm_pending_clarification_answer(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": "What role is the interview for?"},
        ]
        client = FakeClient(completion(
            '{"decision":"answer","confidence":"high"}'
        ))
        result = assess_intent_with_model(
            "Software engineering internship.", history, client, "selected-model"
        )
        self.assertEqual(result["intent_type"], "clarification_answer")
        self.assertEqual(
            result["clarification_context"]["answers"],
            ["Software engineering internship."],
        )

    def test_model_rejects_memo_instruction_as_answer_to_report_identity_question(self):
        history = [
            {"role": "user", "content": "Help me identify the document."},
            {"role": "assistant", "content": "Which report are you referring to?"},
        ]
        client = FakeClient(completion(
            '{"decision":"proceed","confidence":"high"}'
        ))
        result = assess_intent_with_model(
            "Please write it as a short memo.", history, client, "selected-model"
        )
        self.assertEqual(result["intent_type"], "direct")
        self.assertIsNone(result["clarification_context"])

    def test_model_confirmed_answer_preserves_accumulated_clarification_answers(self):
        history = [
            {"role": "user", "content": "Help me prepare for an interview."},
            {"role": "assistant", "content": "What role is the interview for?"},
            {"role": "user", "content": "Software engineering."},
            {"role": "assistant", "content": "What level is the position?"},
            {"role": "user", "content": "Internship."},
            {"role": "assistant", "content": "Which programming language should we focus on?"},
        ]
        client = FakeClient(completion(
            '{"decision":"answer","confidence":"high"}'
        ))
        result = assess_intent_with_model(
            "Python.", history, client, "selected-model"
        )
        self.assertEqual(result["intent_type"], "clarification_answer")
        self.assertEqual(
            result["clarification_context"]["answers"],
            ["Software engineering.", "Internship.", "Python."],
        )
        self.assertEqual(
            result["clarification_context"]["clarification_questions"],
            [
                "What role is the interview for?",
                "What level is the position?",
                "Which programming language should we focus on?",
            ],
        )

    def test_model_confirmed_substantive_budget_answer_preserves_prior_answers(self):
        history = [
            {"role": "user", "content": "Compare volunteer management tools and create a PDF."},
            {"role": "assistant", "content": "Which country should the research cover?"},
            {"role": "user", "content": "Canada."},
            {"role": "assistant", "content": "What budget should I use?"},
        ]
        client = FakeClient(completion(
            '{"decision":"answer","confidence":"high"}'
        ))
        assessed = assess_intent_with_model(
            "free only", history, client, "selected-model"
        )
        context = validated_clarification_context("free only", history, assessed)
        self.assertIsNotNone(context)
        self.assertEqual(context["answers"], ["Canada.", "free only"])
        self.assertEqual(
            context["original_request"],
            "Compare volunteer management tools and create a PDF.",
        )


    def test_model_answer_decision_without_pending_question_proceeds(self):
        client = FakeClient(completion(
            '{"decision":"answer","confidence":"high"}'
        ))
        result = assess_intent_with_model(
            "Software engineering internship.", [], client, "selected-model"
        )
        self.assertEqual(result["intent_type"], "direct")
        self.assertIsNone(result["clarification_context"])

    def test_low_confidence_clarification_proceeds(self):
        client = FakeClient(completion(
            '{"decision":"clarify","confidence":"low","question":"Which one?"}'
        ))
        result = assess_intent_with_model(
            "Do the task.", [], client, "selected-model"
        )
        self.assertFalse(result["needs_clarification"])

    def test_malformed_response_raises_for_caller_fail_open_boundary(self):
        client = FakeClient(completion("not json"))
        with self.assertRaises(ValueError):
            assess_intent_with_model("Do the task.", [], client, "selected-model")

    def test_invalid_multiple_questions_are_rejected(self):
        client = FakeClient(completion(
            json.dumps({
                "decision": "clarify",
                "confidence": "high",
                "question": "Which file should I review? What format?",
            })
        ))
        with self.assertRaises(ValueError):
            assess_intent_with_model("Review this.", [], client, "selected-model")


    def test_model_assessment_returns_concise_conversation_title(self):
        client = FakeClient(completion(json.dumps({
            "decision": "proceed",
            "confidence": "high",
            "title": "Plan a weekly study routine",
        })))
        result = assess_intent_with_model(
            "Help me plan my week.", [], client, "selected-model"
        )
        self.assertEqual(result["title"], "Plan a weekly study routine")

    def test_invalid_model_title_is_ignored_without_failing_assessment(self):
        client = FakeClient(completion(json.dumps({
            "decision": "proceed",
            "confidence": "high",
            "title": "x" * 65,
        })))
        result = assess_intent_with_model(
            "Help me plan my week.", [], client, "selected-model"
        )
        self.assertNotIn("title", result)

if __name__ == "__main__":
    unittest.main()
