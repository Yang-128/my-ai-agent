"""Offline tests for the Gemini 4 Hydrogen paid API guard."""
import unittest
from unittest.mock import Mock, patch

from gemini_hydrogen import (
    HydrogenBudget, HydrogenBudgetError, _contents, _tool_declarations,
    count_request_tokens,
)


class GeminiHydrogenTests(unittest.TestCase):
    def test_count_request_tokens_uses_gemini_native_count_endpoint(self):
        response = Mock()
        response.json.return_value = {"totalTokens": 1234}
        with patch("gemini_hydrogen.httpx.post", return_value=response) as post:
            count = count_request_tokens("fixture-key", [
                {"role": "system", "content": "system rules"},
                {"role": "user", "content": "inspect the repository"},
            ], [])
        self.assertEqual(count, 1234)
        args, kwargs = post.call_args
        self.assertIn("gemini-4-hydrogen:countTokens", args[0])
        self.assertEqual(kwargs["headers"]["x-goog-api-key"], "fixture-key")
        self.assertEqual(kwargs["json"]["contents"][0]["role"], "user")
        self.assertEqual(kwargs["json"]["systemInstruction"]["parts"][0]["text"], "system rules")
        self.assertNotIn("model", kwargs["json"])

    def test_multiple_system_instructions_use_actual_newline_separator(self):
        response = Mock()
        response.json.return_value = {"totalTokens": 7}
        with patch("gemini_hydrogen.httpx.post", return_value=response) as post:
            count_request_tokens("fixture-key", [
                {"role": "system", "content": "first rule"},
                {"role": "system", "content": "second rule"},
            ], [])
        system_text = post.call_args.kwargs["json"]["systemInstruction"]["parts"][0]["text"]
        self.assertEqual(system_text, "first rule\n\nsecond rule")

    def test_count_tokens_rejects_boolean_missing_and_malformed_values(self):
        invalid_values = [
            None, [], "not-json-object", {}, {"totalTokens": None},
            {"totalTokens": True}, {"totalTokens": False}, {"totalTokens": -1},
            {"totalTokens": 1.5}, {"totalTokens": "123"},
        ]
        for payload in invalid_values:
            with self.subTest(payload=payload):
                response = Mock()
                response.json.return_value = payload
                with patch("gemini_hydrogen.httpx.post", return_value=response):
                    with self.assertRaises(HydrogenBudgetError):
                        count_request_tokens("fixture-key", [], [])

    def test_tool_calls_and_responses_are_counted_as_function_parts(self):
        messages = [
            {"role": "assistant", "content": None, "tool_calls": [{
                "id": "call-1", "function": {"name": "coding_search", "arguments": "{\"query\":\"needle\"}"}
            }]},
            {"role": "tool", "tool_call_id": "call-1", "content": "found one match"},
        ]
        _, contents = _contents(messages)
        self.assertEqual(contents[0]["role"], "model")
        self.assertEqual(contents[0]["parts"][0]["functionCall"]["name"], "coding_search")
        self.assertEqual(contents[1]["parts"][0]["functionResponse"]["name"], "coding_search")
        declarations = _tool_declarations([{"type": "function", "function": {
            "name": "coding_search", "description": "Search source",
            "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}
        }}])
        self.assertEqual(declarations[0]["functionDeclarations"][0]["name"], "coding_search")
        self.assertEqual(declarations[0]["functionDeclarations"][0]["parameters"]["type"], "OBJECT")

    @patch("gemini_hydrogen.count_request_tokens", return_value=1000)
    def test_budget_reserves_maximum_output_then_settles_actual_usage(self, count_tokens):
        budget = HydrogenBudget("fixture-key", 0.05)
        self.assertTrue(budget.reserve([{"role": "user", "content": "hello"}], []))
        report = budget.report()
        self.assertEqual(report["spent_usd"], 0)
        self.assertEqual(report["limit_usd"], 0.05)
        spent = budget.settle(1000, 100)
        self.assertAlmostEqual(spent, 0.00225)
        self.assertGreater(budget.report()["remaining_usd"], 0.047)
        self.assertFalse(budget.reservation_active)

    @staticmethod
    def state(budget):
        return (budget.spent, budget.reserved, budget.reserved_input_tokens,
                budget.reservation_active, budget.overrun)

    @patch("gemini_hydrogen.count_request_tokens", return_value=1000)
    def test_invalid_settlement_counts_do_not_change_any_budget_state(self, count_tokens):
        invalid_values = [-1, True, False, 1.5, "10", None]
        for input_tokens in invalid_values:
            with self.subTest(input_tokens=input_tokens):
                budget = HydrogenBudget("fixture-key", 0.10)
                self.assertTrue(budget.reserve([], []))
                before = self.state(budget)
                with self.assertRaises(HydrogenBudgetError):
                    budget.settle(input_tokens, 1)
                self.assertEqual(self.state(budget), before)
        for output_tokens in invalid_values:
            with self.subTest(output_tokens=output_tokens):
                budget = HydrogenBudget("fixture-key", 0.10)
                self.assertTrue(budget.reserve([], []))
                before = self.state(budget)
                with self.assertRaises(HydrogenBudgetError):
                    budget.settle(1, output_tokens)
                self.assertEqual(self.state(budget), before)

    @patch("gemini_hydrogen.count_request_tokens", return_value=1000)
    def test_settlement_requires_one_outstanding_reservation(self, count_tokens):
        budget = HydrogenBudget("fixture-key", 0.10)
        before = self.state(budget)
        with self.assertRaisesRegex(HydrogenBudgetError, "without an outstanding reservation"):
            budget.settle(10, 10)
        self.assertEqual(self.state(budget), before)
        self.assertTrue(budget.reserve([], []))
        budget.settle(1000, 100)
        after_first = self.state(budget)
        with self.assertRaises(HydrogenBudgetError):
            budget.settle(1000, 100)
        self.assertEqual(self.state(budget), after_first)

    @patch("gemini_hydrogen.count_request_tokens", return_value=1000)
    def test_release_requires_and_clears_an_outstanding_reservation(self, count_tokens):
        budget = HydrogenBudget("fixture-key", 0.10)
        with self.assertRaises(HydrogenBudgetError):
            budget.release()
        self.assertTrue(budget.reserve([], []))
        reserved = self.state(budget)
        budget.release()
        self.assertEqual(budget.spent, reserved[0])
        self.assertEqual(budget.reserved, 0)
        self.assertEqual(budget.reserved_input_tokens, 0)
        self.assertFalse(budget.reservation_active)
        released = self.state(budget)
        with self.assertRaises(HydrogenBudgetError):
            budget.settle(1000, 100)
        self.assertEqual(self.state(budget), released)
        with self.assertRaises(HydrogenBudgetError):
            budget.release()
        # A known-rejected request (HTTP 429) may release its reservation and
        # reserve again for the bounded retry without carrying stale state.
        self.assertTrue(budget.reserve([], []))
        budget.settle(1000, 100)
        self.assertFalse(budget.reservation_active)

    @patch("gemini_hydrogen.count_request_tokens", return_value=1000)
    def test_maximum_settlement_charges_reservation_once_and_marks_overrun(self, count_tokens):
        budget = HydrogenBudget("fixture-key", 0.10)
        self.assertTrue(budget.reserve([], []))
        maximum = budget.reserved
        spent = budget.settle_reserved_maximum()
        self.assertEqual(budget.spent, maximum)
        self.assertAlmostEqual(spent, float(maximum))
        self.assertEqual(budget.reserved, 0)
        self.assertEqual(budget.reserved_input_tokens, 0)
        self.assertFalse(budget.reservation_active)
        self.assertTrue(budget.overrun)
        state = self.state(budget)
        with self.assertRaises(HydrogenBudgetError):
            budget.settle_reserved_maximum()
        self.assertEqual(self.state(budget), state)
        self.assertFalse(budget.reserve([], []))

    @patch("gemini_hydrogen.count_request_tokens", side_effect=[1000, 2000])
    def test_sequential_reservations_settle_cumulative_spending(self, count_tokens):
        budget = HydrogenBudget("fixture-key", 0.10)
        self.assertTrue(budget.reserve([], []))
        first = budget.settle(1000, 100)
        self.assertAlmostEqual(first, 0.00225)
        self.assertTrue(budget.reserve([], []))
        second = budget.settle(2000, 200)
        self.assertAlmostEqual(second, 0.00675)
        self.assertEqual(count_tokens.call_count, 2)
        self.assertFalse(budget.reservation_active)
        self.assertFalse(budget.overrun)

    @patch("gemini_hydrogen.count_request_tokens", return_value=1000)
    def test_actual_usage_over_reservation_blocks_further_requests(self, count_tokens):
        for input_tokens, output_tokens in ((1001, 100), (1000, 4097)):
            with self.subTest(input_tokens=input_tokens, output_tokens=output_tokens):
                budget = HydrogenBudget("fixture-key", 0.10)
                self.assertTrue(budget.reserve([], []))
                budget.settle(input_tokens, output_tokens)
                self.assertTrue(budget.overrun)
                self.assertFalse(budget.reservation_active)
                self.assertFalse(budget.reserve([], []))
        self.assertEqual(count_tokens.call_count, 2)

    @patch("gemini_hydrogen.count_request_tokens", return_value=True)
    def test_reserve_defensively_rejects_boolean_count_result(self, count_tokens):
        budget = HydrogenBudget("fixture-key", 0.10)
        before = self.state(budget)
        with self.assertRaises(HydrogenBudgetError):
            budget.reserve([], [])
        self.assertEqual(self.state(budget), before)

    @patch("gemini_hydrogen.count_request_tokens", return_value=100000)
    def test_budget_blocks_request_before_paid_inference(self, count_tokens):
        budget = HydrogenBudget("fixture-key", 0.10)
        self.assertFalse(budget.reserve([{"role": "user", "content": "large prompt"}], []))
        self.assertEqual(budget.report()["spent_usd"], 0)

    @patch("gemini_hydrogen.count_request_tokens", return_value=1000)
    def test_missing_usage_settles_reservation_and_blocks_future_requests(self, count_tokens):
        budget = HydrogenBudget("fixture-key", 0.10)
        self.assertTrue(budget.reserve([{"role": "user", "content": "hello"}], []))
        budget.settle_reserved_maximum()
        self.assertFalse(budget.reserve([{"role": "user", "content": "again"}], []))
        self.assertGreater(budget.report()["spent_usd"], 0)

    def test_invalid_budget_rejected(self):
        for value in (0, -1, "NaN"):
            with self.assertRaises(HydrogenBudgetError):
                HydrogenBudget("fixture-key", value)
        with self.assertRaisesRegex(HydrogenBudgetError, "Configure a Gemini API key"):
            HydrogenBudget("", 1)


if __name__ == "__main__":
    unittest.main()
