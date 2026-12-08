import asyncio
import json
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

import app
import chat
import mcp_server
from storage import clarification_provenance_digest
from intent_assessment import assess_intent_with_model, validated_clarification_context
from document_contract import (
    build_document_completion_reply,
    document_request_contract,
    execute_tracked_document_tool,
    verify_document_artifact,
    _explicit_overwrite_target,
)



class FakeIntentAssessmentClient:
    def __init__(self, content):
        self.content = content
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self.create)
        )

    def with_options(self, **kwargs):
        return self

    def create(self, **kwargs):
        return SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content=self.content)
            )],
            usage=None,
        )



class FakeToolCall:
    def __init__(self, name, arguments, call_id="document-call"):
        self.id = call_id
        self.function = SimpleNamespace(name=name, arguments=json.dumps(arguments))


class FakeMessage:
    def __init__(self, content=None, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls or []

    def model_dump(self, exclude_none=True):
        return {
            "role": "assistant",
            "content": self.content,
            "tool_calls": [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.function.name,
                        "arguments": call.function.arguments,
                    },
                }
                for call in self.tool_calls
            ],
        }


class FakeRawResponse:
    def __init__(self, message):
        self.headers = {}
        self.message = message

    def parse(self):
        return SimpleNamespace(
            choices=[SimpleNamespace(message=self.message)],
            usage=None,
        )


def consume_stream(response):
    async def collect():
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk if isinstance(chunk, bytes) else chunk.encode("utf-8"))
        return b"".join(chunks).decode("utf-8")

    return asyncio.run(collect())


def _bind_pending_clarification(history, conversation_id):
    """Attach the persisted clarification metadata required by the chat route."""
    bound = [dict(item) for item in history]
    for message_id, item in enumerate(bound, 1):
        item["id"] = message_id
    questions = []
    answers = []
    want = "assistant"
    for item in bound[1:]:
        if item.get("role") != want:
            raise AssertionError("history must alternate clarification questions and answers")
        record = {"message_id": item["id"], "content": item["content"]}
        if want == "assistant":
            questions.append(record)
            want = "user"
        else:
            answers.append(record)
            want = "assistant"
    if want != "user" or len(questions) != len(answers) + 1:
        raise AssertionError("history must end with one pending assistant question")
    provenance = {
        "version": 1,
        "task_id": "b" * 32,
        "conversation_id": conversation_id,
        "originating_user_message_id": bound[0]["id"],
        "original_request": bound[0]["content"],
        "question_history": questions,
        "answer_history": answers,
        "pending_question_message_id": questions[-1]["message_id"],
        "pending_question_content": questions[-1]["content"],
    }
    bound[-1]["clarification_provenance"] = provenance
    bound[-1]["clarification_digest"] = clarification_provenance_digest(provenance)
    return bound


class DocumentRequestContractTests(unittest.TestCase):
    def test_source_url_punctuation_changes_are_not_accepted_as_preserved_citations(self):
        from document_contract import _require_expected_values

        with self.assertRaisesRegex(ValueError, "changed or omitted"):
            _require_expected_values(
                ["Source: https://example.org/a-b"],
                "Source: https://example.org/a.b",
                "txt",
            )

    def test_research_source_references_are_collected_from_search_and_fetch_results(self):
        from document_contract import extract_research_source_references

        search = extract_research_source_references(
            "mcp_web_search",
            json.dumps({
                "results": [
                    {"title": "Official School Calendar", "url": "https://school.example/calendar.pdf"},
                    {"title": "Education Notice", "url": "https://edu.example/notices/2026"},
                ],
            }),
        )
        fetched = extract_research_source_references(
            "mcp_web_fetch",
            json.dumps({
                "title": "Official Calendar PDF",
                "url": "https://school.example/calendar.pdf",
                "links": [
                    {"text": "District Notices", "url": "https://edu.example/notices/2026"},
                    {"text": "Unrelated Link", "url": "https://school.example/other"},
                ],
            }),
        )
        self.assertEqual(search[0], {
            "url": "https://school.example/calendar.pdf",
            "title": "Official School Calendar",
        })
        self.assertEqual(
            fetched,
            [{
                "url": "https://school.example/calendar.pdf",
                "title": "Official Calendar PDF",
            }],
        )

    def test_research_document_rejects_fabricated_citation_before_writer_runs(self):
        from document_contract import extract_research_source_references

        sources = extract_research_source_references(
            "mcp_web_search",
            json.dumps({
                "results": [{
                    "title": "Official Calendar",
                    "url": "https://official.example/calendar.pdf",
                }],
            }),
        )
        prompt = "Research the school year and create a cited PDF report."
        contract = document_request_contract(prompt)
        outcomes = []
        writer = Mock(side_effect=AssertionError("writer must not run"))
        arguments = {
            "filename": "research-report",
            "content": (
                "# Research report\n\n"
                "## Sources\n\n"
                "[Official Calendar](https://fabricated.example/not-a-source)"
            ),
            "format": "pdf",
            "folder": "Documents/My AI Agent",
        }

        with self.assertRaisesRegex(ValueError, "not present"):
            execute_tracked_document_tool(
                writer,
                "mcp_mac_create_document",
                arguments,
                prompt,
                None,
                contract,
                outcomes,
                sources,
            )
        writer.assert_not_called()
        self.assertEqual(len(outcomes), 1)
        self.assertFalse(outcomes[0]["success"])
        self.assertIn("fabricated.example", outcomes[0]["error"])

    def test_research_document_accepts_retrieved_and_user_supplied_urls(self):
        from document_contract import (
            extract_research_source_references,
            validate_research_document_sources,
        )

        sources = extract_research_source_references(
            "mcp_web_fetch",
            json.dumps({
                "title": "Official Calendar",
                "url": "https://official.example/calendar.pdf",
            }),
        )
        validate_research_document_sources(
            (
                "# Research report\n\n"
                "## Sources\n\n"
                "[Official Calendar](https://official.example/calendar.pdf)\n"
                "[User reference](https://user.example/context)"
            ),
            "Research the school year and use [User reference](https://user.example/context).",
            sources,
        )

    def test_research_citation_rejects_a_title_that_does_not_match_retrieved_source(self):
        from document_contract import (
            extract_research_source_references,
            validate_research_document_sources,
        )

        sources = extract_research_source_references(
            "mcp_web_search",
            json.dumps({
                "results": [{
                    "title": "Official District Calendar",
                    "url": "https://district.example/calendar",
                }],
            }),
        )
        content = (
            "# Research report\n\n"
            "## Sources\n\n"
            "[Official 2027 Regulations](https://district.example/calendar)"
        )
        with self.assertRaisesRegex(ValueError, "does not match the retrieved title"):
            validate_research_document_sources(
                content,
                "Research the school year and create a cited report.",
                sources,
            )

    def test_unfetched_outgoing_link_is_not_accepted_as_a_citation_source(self):
        from document_contract import (
            extract_research_source_references,
            validate_research_document_sources,
        )

        fetched = extract_research_source_references(
            "mcp_web_fetch",
            json.dumps({
                "title": "Official District Calendar",
                "url": "https://district.example/calendar",
                "links": [{
                    "text": "Regulations",
                    "url": "https://district.example/regulations-2027",
                }],
            }),
        )
        self.assertEqual(
            fetched,
            [{
                "url": "https://district.example/calendar",
                "title": "Official District Calendar",
            }],
        )
        with self.assertRaisesRegex(ValueError, "actual search/fetch results"):
            validate_research_document_sources(
                (
                    "# Research report\n\n"
                    "## Sources\n\n"
                    "[Regulations](https://district.example/regulations-2027)"
                ),
                "Research this topic and cite sources.",
                fetched,
            )

    def test_research_source_url_without_displayed_title_is_rejected(self):
        from document_contract import (
            extract_research_source_references,
            validate_research_document_sources,
        )

        sources = extract_research_source_references(
            "mcp_web_search",
            json.dumps({
                "results": [{
                    "title": "Official District Calendar",
                    "url": "https://district.example/calendar",
                }],
            }),
        )
        with self.assertRaisesRegex(ValueError, "titled Markdown citation link"):
            validate_research_document_sources(
                (
                    "# Research report\n\n"
                    "## Sources\n\n"
                    "https://district.example/calendar"
                ),
                "Research the district calendar and create a cited report.",
                sources,
            )

    def test_user_supplied_url_requires_a_matching_explicit_source_title(self):
        from document_contract import validate_research_document_sources

        prompt = (
            "Research this topic using "
            "[Official District Calendar](https://district.example/calendar)."
        )
        with self.assertRaisesRegex(ValueError, "does not match the title supplied"):
            validate_research_document_sources(
                (
                    "# Report\n\n## Sources\n\n"
                    "[Official 2027 Regulations](https://district.example/calendar)"
                ),
                prompt,
                [],
            )

    def test_unicode_retrieved_source_titles_match_exactly(self):
        from document_contract import (
            extract_research_source_references,
            validate_research_document_sources,
        )

        cases = (
            ("官方學校日曆", "https://district.example/chinese-calendar"),
            ("公式学校カレンダー", "https://district.example/japanese-calendar"),
        )
        for title, url in cases:
            with self.subTest(title=title):
                sources = extract_research_source_references(
                    "mcp_web_search",
                    json.dumps({"results": [{"title": title, "url": url}]}),
                )
                validate_research_document_sources(
                    f"# Report\n\n## Sources\n\n[{title}]({url})",
                    "Research the school calendar and create a cited report.",
                    sources,
                )

    def test_mismatched_chinese_and_japanese_source_titles_are_rejected(self):
        from document_contract import (
            extract_research_source_references,
            validate_research_document_sources,
        )

        cases = (
            ("官方學校日曆", "假冒法規", "https://district.example/chinese-calendar"),
            ("公式学校カレンダー", "偽の規則", "https://district.example/japanese-calendar"),
        )
        for retrieved_title, incorrect_label, url in cases:
            with self.subTest(retrieved_title=retrieved_title):
                sources = extract_research_source_references(
                    "mcp_web_search",
                    json.dumps({"results": [{"title": retrieved_title, "url": url}]}),
                )
                with self.assertRaisesRegex(ValueError, "does not match the retrieved title"):
                    validate_research_document_sources(
                        f"# Report\n\n## Sources\n\n[{incorrect_label}]({url})",
                        "Research the school calendar and create a cited report.",
                        sources,
                    )

    def test_citation_labels_and_retrieved_titles_cannot_normalize_to_empty(self):
        from document_contract import (
            extract_research_source_references,
            validate_research_document_sources,
        )

        url = "https://district.example/empty-title"
        valid_sources = extract_research_source_references(
            "mcp_web_search",
            json.dumps({"results": [{"title": "官方學校日曆", "url": url}]}),
        )
        with self.assertRaisesRegex(ValueError, "at least one Unicode letter or number"):
            validate_research_document_sources(
                f"# Report\n\n## Sources\n\n[!!!]({url})",
                "Research the school calendar and create a cited report.",
                valid_sources,
            )

        empty_title_sources = extract_research_source_references(
            "mcp_web_search",
            json.dumps({"results": [{"title": "!!!", "url": url}]}),
        )
        with self.assertRaisesRegex(ValueError, "contains no Unicode letters or numbers"):
            validate_research_document_sources(
                f"# Report\n\n## Sources\n\n[official]({url})",
                "Research the school calendar and create a cited report.",
                empty_title_sources,
            )

    def test_partial_multi_format_completion_reports_only_missing_artifact(self):
        contract = document_request_contract("Create this report as PDF and DOCX.")
        reply = build_document_completion_reply(contract, [
            {
                "success": True, "format": "pdf",
                "path": str(Path.home() / "Documents" / "My AI Agent" / "report.pdf"),
                "size": 1234, "library_path": "report.pdf",
            },
            {
                "success": False, "format": "docx",
                "error": "Document creation failed: PermissionError: denied",
            },
        ])
        self.assertIn("Created and verified", reply)
        self.assertIn("report.pdf", reply)
        self.assertIn("Word document", reply)
        self.assertIn("PermissionError: denied", reply)
        self.assertNotIn("report.docx", reply)

    def test_informational_and_negative_write_requests_never_execute_document_writer(self):
        cases = {
            "Can you write about why PDF documents are hard to read?": False,
            "Can you not create a PDF?": True,
            "I prefer not to create a PDF.": True,
        }
        for prompt, prohibited in cases.items():
            with self.subTest(prompt=prompt):
                request = document_request_contract(prompt)
                self.assertFalse(request["requested"], request)
                self.assertEqual(request.get("prohibited", False), prohibited, request)

                outcomes = []
                writer = Mock(side_effect=AssertionError("writer must not run"))
                with self.assertRaises(ValueError):
                    execute_tracked_document_tool(
                        writer,
                        "mcp_mac_create_document",
                        {
                            "filename": "unauthorized",
                            "content": "Not permitted.",
                            "format": "pdf",
                            "folder": "Documents/My AI Agent",
                        },
                        prompt,
                        None,
                        request,
                        outcomes,
                    )
                writer.assert_not_called()
                self.assertEqual(len(outcomes), 1)
                self.assertFalse(outcomes[0]["success"])

    def test_advisory_questions_about_creation_never_execute_document_writer(self):
        prompts = (
            "Should I create a PDF report?",
            "Can I create a PDF report?",
            "I should create a PDF report.",
            "I can create a PDF report.",
            "I need to create a PDF report.",
            "Tell me whether I should create a PDF report.",
            "I am researching whether to create a PDF report.",
            "I'm going to create a PDF report.",
            "I am about to create a PDF report.",
            "I would like to create a PDF report.",
            "Would it be a good idea for me to create a PDF report?",
            "We are planning to create a PDF report.",
            "I'd like to create a PDF report.",
            "We're planning to create a PDF report.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                request = document_request_contract(prompt)
                self.assertFalse(request["requested"], request)

                outcomes = []
                writer = Mock(side_effect=AssertionError("writer must not run"))
                with self.assertRaises(ValueError):
                    execute_tracked_document_tool(
                        writer,
                        "mcp_mac_create_document",
                        {
                            "filename": "advisory",
                            "content": "Not permitted.",
                            "format": "pdf",
                            "folder": "Documents/My AI Agent",
                        },
                        prompt,
                        None,
                        request,
                        outcomes,
                    )
                writer.assert_not_called()
                self.assertEqual(len(outcomes), 1)
                self.assertFalse(outcomes[0]["success"])

    def test_assistant_directed_creation_request_remains_authorized(self):
        self.assertTrue(
            document_request_contract("Can you create a PDF report?")["requested"]
        )
        self.assertTrue(
            document_request_contract("Please create a PDF report.")["requested"]
        )

    def test_mixed_advisory_clause_preserves_subsequent_assistant_instruction(self):
        prompt = "Should I create a PDF report, or can you create a PDF report for me?"
        request = document_request_contract(prompt)
        self.assertTrue(request["requested"], request)
        self.assertEqual(request["formats"], ("pdf",), request)
        self.assertEqual(request["artifacts"], ("pdf",), request)

    def test_empty_and_unicode_user_supplied_source_titles_are_validated(self):
        from document_contract import validate_research_document_sources

        empty_url = "https://example.org/source"
        empty_prompt = f"Research this topic using [!!!]({empty_url})."
        with self.assertRaisesRegex(ValueError, "contains no Unicode letters or numbers"):
            validate_research_document_sources(
                f"# Report\n\n## Sources\n\n[Official]({empty_url})",
                empty_prompt,
                [],
            )

        unicode_references = (
            ("官方學校日曆", "https://example.org/chinese-source"),
            ("公式学校カレンダー", "https://example.org/japanese-source"),
        )
        for title, url in unicode_references:
            with self.subTest(title=title):
                validate_research_document_sources(
                    f"# Report\n\n## Sources\n\n[{title}]({url})",
                    f"Research this topic using [{title}]({url}).",
                    [],
                )

    def test_write_file_request_requires_an_explicit_file_target(self):
        self.assertEqual(
            document_request_contract("Write about why PDF documents are hard to read."),
            {"requested": False, "formats": (), "artifacts": ()},
        )
        self.assertEqual(
            document_request_contract("Write a short PDF report about PDF readability."),
            {"requested": True, "formats": ("pdf",), "artifacts": ("pdf",)},
        )
        self.assertEqual(
            document_request_contract("Write this as a PDF."),
            {"requested": True, "formats": ("pdf",), "artifacts": ("pdf",)},
        )

    def test_request_detection_and_explicit_formats(self):
        self.assertEqual(
            document_request_contract("Please create a PDF report."),
            {"requested": True, "formats": ("pdf",), "artifacts": ("pdf",)},
        )
        self.assertEqual(
            document_request_contract("Create a PDF and DOCX copy."),
            {"requested": True, "formats": ("pdf", "docx"), "artifacts": ("pdf", "docx")},
        )
        self.assertEqual(
            document_request_contract("Create a PDF report from this DOCX."),
            {"requested": True, "formats": ("pdf",), "artifacts": ("pdf",)},
        )
        self.assertEqual(
            document_request_contract("Convert this DOCX to PDF."),
            {"requested": True, "formats": ("pdf",), "artifacts": ("pdf",)},
        )
        self.assertEqual(
            document_request_contract("Create a report from this DOCX."),
            {"requested": True, "formats": (), "artifacts": ()},
        )
        self.assertEqual(
            document_request_contract("Do not create a PDF."),
            {"requested": False, "formats": (), "artifacts": (), "prohibited": True},
        )
        self.assertEqual(
            document_request_contract("What is a PDF?"),
            {"requested": False, "formats": (), "artifacts": ()},
        )
        self.assertEqual(
            document_request_contract("How do I create a PDF?"),
            {"requested": False, "formats": (), "artifacts": ()},
        )


    def test_standalone_spreadsheet_aliases_authorize_xlsx(self):
        for prompt in (
            "Create a spreadsheet.",
            "Create an editable comparison spreadsheet.",
            "Create an Excel workbook.",
            "Create an XLSX workbook.",
        ):
            with self.subTest(prompt=prompt):
                contract = document_request_contract(prompt)
                self.assertTrue(contract["requested"], contract)
                self.assertEqual(contract["formats"], ("xlsx",), contract)
                self.assertEqual(contract["artifacts"], ("xlsx",), contract)

    def test_multi_output_execution_matrix_keeps_expected_outputs_independent(self):
        prompt = "Create a polished PDF and an editable comparison spreadsheet."
        contract = document_request_contract(prompt)
        pdf_path = str(Path.home() / "Documents" / "My AI Agent" / "comparison.pdf")
        xlsx_path = str(Path.home() / "Documents" / "My AI Agent" / "comparison.xlsx")

        def verified(fmt, path):
            return {
                "success": True, "status": "verified", "format": fmt,
                "path": path, "size": 1024,
            }

        # Both writers and both independent verification steps succeed.
        outcomes = []
        writer = Mock(side_effect=[
            "Document created successfully: comparison.pdf",
            "Document created successfully: comparison.xlsx",
        ])
        with patch(
            "document_contract.verify_document_artifact",
            side_effect=[verified("pdf", pdf_path), verified("xlsx", xlsx_path)],
        ) as verifier:
            for fmt in ("pdf", "xlsx"):
                execute_tracked_document_tool(
                    writer,
                    "mcp_mac_create_document",
                    {"filename": "comparison", "format": fmt, "content": "content"},
                    prompt, None, contract, outcomes,
                )
        self.assertEqual([item["status"] for item in outcomes], ["verified", "verified"])
        self.assertEqual(writer.call_count, 2)
        self.assertEqual(verifier.call_count, 2)
        complete = build_document_completion_reply(contract, outcomes)
        self.assertIn("Created and verified:", complete)
        self.assertIn("PDF", complete)
        self.assertIn("Excel workbook", complete)
        self.assertNotIn("not yet complete", complete)

        # PDF succeeds while the XLSX writer fails; the PDF remains reported.
        outcomes = []
        calls = []
        def pdf_then_xlsx_fails(name, arguments, user_message, reference_time):
            calls.append(arguments["format"])
            if arguments["format"] == "xlsx":
                raise PermissionError("XLSX writer denied")
            return "Document created successfully: comparison.pdf"
        with patch(
            "document_contract.verify_document_artifact",
            return_value=verified("pdf", pdf_path),
        ) as verifier:
            for fmt in ("pdf", "xlsx"):
                try:
                    execute_tracked_document_tool(
                        pdf_then_xlsx_fails,
                        "mcp_mac_create_document",
                        {"filename": "comparison", "format": fmt, "content": "content"},
                        prompt, None, contract, outcomes,
                    )
                except PermissionError:
                    pass
        self.assertEqual(calls, ["pdf", "xlsx"])
        self.assertEqual(outcomes[0]["status"], "verified")
        self.assertEqual(outcomes[1]["status"], "writer_failed")
        self.assertEqual(verifier.call_count, 1)
        partial = build_document_completion_reply(contract, outcomes)
        self.assertIn("PDF", partial)
        self.assertIn("Excel workbook", partial)
        self.assertIn("XLSX writer denied", partial)
        self.assertIn("full request is not yet complete", partial)

        # XLSX succeeds while the PDF writer fails.
        outcomes = []
        def pdf_fails_xlsx_succeeds(name, arguments, user_message, reference_time):
            if arguments["format"] == "pdf":
                raise OSError("PDF writer failed")
            return "Document created successfully: comparison.xlsx"
        with patch(
            "document_contract.verify_document_artifact",
            return_value=verified("xlsx", xlsx_path),
        ) as verifier:
            for fmt in ("pdf", "xlsx"):
                try:
                    execute_tracked_document_tool(
                        pdf_fails_xlsx_succeeds,
                        "mcp_mac_create_document",
                        {"filename": "comparison", "format": fmt, "content": "content"},
                        prompt, None, contract, outcomes,
                    )
                except OSError:
                    pass
        self.assertEqual([item["status"] for item in outcomes], ["writer_failed", "verified"])
        self.assertEqual(verifier.call_count, 1)
        partial = build_document_completion_reply(contract, outcomes)
        self.assertIn("Excel workbook", partial)
        self.assertIn("PDF", partial)
        self.assertIn("PDF writer failed", partial)
        self.assertIn("full request is not yet complete", partial)

        # A requested output that was never attempted stays missing in the report.
        outcomes = []
        with patch(
            "document_contract.verify_document_artifact",
            return_value=verified("pdf", pdf_path),
        ):
            execute_tracked_document_tool(
                lambda *args: "Document created successfully: comparison.pdf",
                "mcp_mac_create_document",
                {"filename": "comparison", "format": "pdf", "content": "content"},
                prompt, None, contract, outcomes,
            )
        unattempted = build_document_completion_reply(contract, outcomes)
        self.assertIn("PDF", unattempted)
        self.assertIn("Excel workbook", unattempted)
        self.assertIn("This requested output was not attempted.", unattempted)
        self.assertIn("full request is not yet complete", unattempted)

        # A failed PDF must not be reported as the reason an unattempted
        # spreadsheet is missing.
        outcomes = []
        with patch("document_contract.verify_document_artifact") as verifier:
            with self.assertRaises(OSError):
                execute_tracked_document_tool(
                    Mock(side_effect=OSError("PDF writer failed")),
                    "mcp_mac_create_document",
                    {"filename": "comparison", "format": "pdf", "content": "content"},
                    prompt, None, contract, outcomes,
                )
        verifier.assert_not_called()
        partial = build_document_completion_reply(contract, outcomes)
        pdf_failure = next(
            line for line in partial.splitlines() if "**PDF**" in line
        )
        xlsx_missing = next(
            line for line in partial.splitlines() if "**Excel workbook**" in line
        )
        self.assertIn("PDF writer failed", pdf_failure)
        self.assertIn("This requested output was not attempted.", xlsx_missing)
        self.assertNotIn("PDF writer failed", xlsx_missing)


    def test_third_format_rejection_is_never_attributed_to_both_requested_outputs(self):
        prompt = "Create a polished PDF and an editable comparison spreadsheet."
        contract = document_request_contract(prompt)
        pdf_path = str(Path.home() / "Documents" / "My AI Agent" / "comparison.pdf")
        xlsx_path = str(Path.home() / "Documents" / "My AI Agent" / "comparison.xlsx")

        def verified(fmt, path):
            return {
                "success": True,
                "status": "verified",
                "format": fmt,
                "path": path,
                "size": 1024,
            }

        def attempt(fmt, writer, outcomes):
            try:
                return execute_tracked_document_tool(
                    writer,
                    "mcp_mac_create_document",
                    {"filename": "comparison", "format": fmt, "content": "content"},
                    prompt,
                    None,
                    contract,
                    outcomes,
                )
            except (ValueError, OSError):
                return None

        # (1) PPTX alone: neither requested output was attempted.
        outcomes = []
        writer = Mock()
        with patch("document_contract.verify_document_artifact") as verifier:
            attempt("pptx", writer, outcomes)
            reply = build_document_completion_reply(contract, outcomes)
        writer.assert_not_called()
        verifier.assert_not_called()
        pdf_line = next(line for line in reply.splitlines() if "**PDF**" in line)
        xlsx_line = next(line for line in reply.splitlines() if "**Excel workbook**" in line)
        self.assertIn("not attempted", pdf_line)
        self.assertIn("not attempted", xlsx_line)
        self.assertIn("Rejected additional format attempts", reply)
        self.assertIn("PowerPoint", reply)
        self.assertNotIn("refusing to create a PowerPoint substitute", pdf_line)
        self.assertNotIn("refusing to create a PowerPoint substitute", xlsx_line)

        # (2) PDF verified, PPTX rejected, XLSX never attempted.
        outcomes = []
        pdf_writer = Mock(return_value="Document created successfully: comparison.pdf")
        with patch(
            "document_contract.verify_document_artifact",
            return_value=verified("pdf", pdf_path),
        ) as verifier:
            attempt("pdf", pdf_writer, outcomes)
            attempt("pptx", pdf_writer, outcomes)
            reply = build_document_completion_reply(contract, outcomes)
        self.assertEqual(pdf_writer.call_count, 1)
        self.assertEqual(verifier.call_count, 1)
        self.assertIn("Created and verified", reply)
        self.assertIn("This requested output was not attempted.", reply)
        self.assertIn("PowerPoint", reply)
        self.assertNotIn("refusing to create a PowerPoint substitute", next(
            line for line in reply.splitlines() if "**Excel workbook**" in line
        ))

        # (3) XLSX verified, PPTX rejected, PDF never attempted.
        outcomes = []
        xlsx_writer = Mock(return_value="Document created successfully: comparison.xlsx")
        with patch(
            "document_contract.verify_document_artifact",
            return_value=verified("xlsx", xlsx_path),
        ) as verifier:
            attempt("xlsx", xlsx_writer, outcomes)
            attempt("pptx", xlsx_writer, outcomes)
            reply = build_document_completion_reply(contract, outcomes)
        self.assertEqual(xlsx_writer.call_count, 1)
        self.assertEqual(verifier.call_count, 1)
        self.assertIn("Created and verified", reply)
        self.assertIn("This requested output was not attempted.", reply)
        self.assertIn("PowerPoint", reply)
        self.assertNotIn("refusing to create a PowerPoint substitute", next(
            line for line in reply.splitlines() if "**PDF**" in line
        ))

        # (4) PDF writer failed, PPTX rejected, XLSX never attempted.
        outcomes = []
        failed_writer = Mock(side_effect=OSError("PDF writer failed"))
        with patch("document_contract.verify_document_artifact") as verifier:
            attempt("pdf", failed_writer, outcomes)
            attempt("pptx", failed_writer, outcomes)
            reply = build_document_completion_reply(contract, outcomes)
        self.assertEqual(failed_writer.call_count, 1)
        verifier.assert_not_called()
        pdf_line = next(line for line in reply.splitlines() if "**PDF**" in line)
        xlsx_line = next(line for line in reply.splitlines() if "**Excel workbook**" in line)
        self.assertIn("PDF writer failed", pdf_line)
        self.assertIn("not attempted", xlsx_line)
        self.assertIn("PowerPoint", reply)
        self.assertNotIn("refusing to create a PowerPoint substitute", pdf_line)
        self.assertNotIn("refusing to create a PowerPoint substitute", xlsx_line)


    def test_writer_verifier_boundary_has_distinct_outcome_states(self):
        prompt = "Create a PDF report."
        contract = document_request_contract(prompt)
        arguments = {"filename": "boundary", "format": "pdf", "content": "body"}

        # Unauthorized requests invoke neither writer nor verifier.
        unauthorized = document_request_contract("What is a PDF?")
        writer = Mock(side_effect=AssertionError("must not write"))
        outcomes = []
        with patch("document_contract.verify_document_artifact") as verifier:
            with self.assertRaises(ValueError):
                execute_tracked_document_tool(
                    writer, "mcp_mac_create_document", arguments,
                    "What is a PDF?", None, unauthorized, outcomes,
                )
        writer.assert_not_called()
        verifier.assert_not_called()
        self.assertEqual(outcomes[0]["status"], "skipped")

        # A writer exception is not sent to verification.
        outcomes = []
        writer = Mock(side_effect=PermissionError("disk denied"))
        with patch("document_contract.verify_document_artifact") as verifier:
            with self.assertRaises(PermissionError):
                execute_tracked_document_tool(
                    writer, "mcp_mac_create_document", arguments,
                    prompt, None, contract, outcomes,
                )
        verifier.assert_not_called()
        self.assertEqual(outcomes[0]["status"], "writer_failed")

        # A success string from the writer is not proof; failed verification wins.
        outcomes = []
        with patch(
            "document_contract.verify_document_artifact",
            return_value={"success": False, "error": "artifact missing"},
        ) as verifier:
            with self.assertRaisesRegex(RuntimeError, "artifact missing"):
                execute_tracked_document_tool(
                    Mock(return_value="Document created successfully: fake.pdf"),
                    "mcp_mac_create_document", arguments,
                    prompt, None, contract, outcomes,
                )
        verifier.assert_called_once()
        self.assertEqual(outcomes[0]["status"], "verification_failed")
        self.assertFalse(outcomes[0]["success"])
        reply = build_document_completion_reply(contract, outcomes)
        self.assertIn("No output file is verified as saved", reply)
        self.assertNotIn("Created and verified:", reply)

        # A verifier exception is also a verification failure, never success.
        outcomes = []
        with patch(
            "document_contract.verify_document_artifact",
            side_effect=OSError("parser failed"),
        ):
            with self.assertRaisesRegex(RuntimeError, "Output verification failed"):
                execute_tracked_document_tool(
                    Mock(return_value="Document created successfully: fake.pdf"),
                    "mcp_mac_create_document", arguments,
                    prompt, None, contract, outcomes,
                )
        self.assertEqual(outcomes[0]["status"], "verification_failed")

    def test_pdf_result_is_verified_from_disk(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="document-contract-", dir=str(documents_root)) as directory:
            folder = Path(directory).relative_to(Path.home()).as_posix()
            output = mcp_server.mac_create_document(
                "verified-report",
                "# Verified report\n\nThis content must be extractable.",
                format="pdf",
                folder=folder,
            )
            with patch.object(app, "DOCUMENTS_ROOT", Path(directory)):
                outcome = verify_document_artifact(output, {"format": "pdf", "filename": "verified-report", "folder": folder, "content": "# Verified report\n\nThis content must be extractable."})

            self.assertTrue(outcome["success"], outcome)
            self.assertEqual(outcome["format"], "pdf")
            self.assertEqual(outcome["library_path"], "verified-report.pdf")
            self.assertGreater(outcome["size"], 0)

    def test_nonexistent_or_mismatched_output_is_not_verified(self):
        with tempfile.TemporaryDirectory(prefix="document-missing-", dir=str(Path.home())) as directory:
            missing = Path(directory) / "missing.pdf"
            outcome = verify_document_artifact(
                f"Document created successfully: {missing}",
                {"format": "pdf", "filename": "missing", "folder": Path(directory).relative_to(Path.home()).as_posix()},
            )
        self.assertFalse(outcome["success"])
        self.assertIn("Output verification failed", outcome["error"])

    def test_explicit_format_substitution_is_rejected_before_execution(self):
        outcomes = []
        executor = Mock()
        with self.assertRaisesRegex(ValueError, "requested PDF"):
            execute_tracked_document_tool(
                executor,
                "mcp_mac_create_document",
                {"filename": "report", "format": "docx"},
                "Create a PDF report.",
                None,
                document_request_contract("Create a PDF report."),
                outcomes,
            )
        executor.assert_not_called()
        reply = build_document_completion_reply(
            document_request_contract("Create a PDF report."),
            outcomes,
        )
        self.assertIn("not created or could not be verified", reply)
        self.assertIn("refusing to create a Word document substitute", reply)
        self.assertEqual(outcomes[0]["required_formats"], ["pdf"])

    def test_explicit_prohibition_blocks_document_tool_execution(self):
        outcomes = []
        executor = Mock()
        contract = document_request_contract("Do not create a PDF.")
        with self.assertRaisesRegex(ValueError, "explicitly asked not"):
            execute_tracked_document_tool(
                executor,
                "mcp_mac_create_document",
                {"filename": "report", "format": "pdf"},
                "Do not create a PDF.",
                None,
                contract,
                outcomes,
            )
        executor.assert_not_called()
        self.assertFalse(outcomes[0]["success"])

    def test_execution_wrapper_blocks_informational_and_how_to_requests(self):
        prompts = (
            "What is a PDF?",
            "How do I create a PDF?",
            "Explain how to create a PDF.",
            "Show me how to generate a Word document.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                contract = document_request_contract(prompt)
                self.assertFalse(contract["requested"], contract)
                executor = Mock()
                outcomes = []
                with self.assertRaisesRegex(ValueError, "does not request"):
                    execute_tracked_document_tool(
                        executor,
                        "mcp_mac_create_document",
                        {"filename": "report", "format": "pdf"},
                        prompt,
                        None,
                        contract,
                        outcomes,
                    )
                executor.assert_not_called()
                self.assertFalse(outcomes[0]["success"])

    def test_indirect_negation_blocks_execution(self):
        prompt = "I don't want you to create a PDF. Just explain how."
        contract = document_request_contract(prompt)
        self.assertFalse(contract["requested"], contract)
        self.assertTrue(contract["prohibited"], contract)
        executor = Mock()
        outcomes = []
        with self.assertRaisesRegex(ValueError, "explicitly asked not"):
            execute_tracked_document_tool(
                executor,
                "mcp_mac_create_document",
                {"filename": "report", "format": "pdf"},
                prompt,
                None,
                contract,
                outcomes,
            )
        executor.assert_not_called()
        self.assertFalse(outcomes[0]["success"])

    def test_conversion_aliases_select_only_the_output_format(self):
        cases = {
            "Convert this PDF to a Word document.": ("docx",),
            "Turn the uploaded PDF into an editable Word document.": ("docx",),
            "Convert this PDF into an Excel spreadsheet.": ("xlsx",),
            "Convert this PDF to a PowerPoint presentation.": ("pptx",),
            "Convert this DOCX to PDF.": ("pdf",),
            "Create a PDF report from this DOCX.": ("pdf",),
        }
        for prompt, expected in cases.items():
            with self.subTest(prompt=prompt):
                contract = document_request_contract(prompt)
                self.assertTrue(contract["requested"], contract)
                self.assertEqual(contract["formats"], expected)

    def test_shared_destination_retains_every_requested_format(self):
        cases = (
            "Create a report as PDF and DOCX.",
            "Create a report as PDF, DOCX, and HTML.",
            "Export the report to an editable Word document and Excel workbook.",
        )
        expected = (
            ("pdf", "docx"),
            ("pdf", "docx", "html"),
            ("docx", "xlsx"),
        )
        for prompt, formats in zip(cases, expected):
            with self.subTest(prompt=prompt):
                contract = document_request_contract(prompt)
                self.assertTrue(contract["requested"], contract)
                self.assertEqual(contract["formats"], formats)

    def test_mixed_positive_and_negative_formats_preserve_each_instruction(self):
        contract = document_request_contract("Create a PDF but do not create a DOCX.")
        self.assertTrue(contract["requested"], contract)
        self.assertEqual(contract["formats"], ("pdf",))
        self.assertEqual(contract["artifacts"], ("pdf",))
        self.assertEqual(contract["prohibited_formats"], ("docx",))

        executor = Mock()
        outcomes = []
        with self.assertRaisesRegex(ValueError, "prohibited creating a Word document"):
            execute_tracked_document_tool(
                executor,
                "mcp_mac_create_document",
                {"filename": "report", "format": "docx"},
                "Create a PDF but do not create a DOCX.",
                None,
                contract,
                outcomes,
            )
        executor.assert_not_called()

    def test_negative_language_and_combined_instructional_questions_are_not_authorized(self):
        prompts = (
            "There is no need to create a PDF.",
            "You must not create a PDF.",
            "You mustn't create a PDF.",
            "What is a PDF and how do I create one?",
            "Explain what a PDF is and show me how to create one.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                contract = document_request_contract(prompt)
                self.assertFalse(contract["requested"], contract)
                self.assertEqual(contract["artifacts"], ())
                executor = Mock()
                with self.assertRaises(ValueError):
                    execute_tracked_document_tool(
                        executor,
                        "mcp_mac_create_document",
                        {"filename": "report", "format": "pdf"},
                        prompt,
                        None,
                        contract,
                        [],
                    )
                executor.assert_not_called()

    def test_mixed_positive_request_does_not_block_the_permitted_pdf(self):
        prompt = "Create a PDF but do not create any other documents."
        contract = document_request_contract(prompt)
        self.assertTrue(contract["requested"], contract)
        self.assertEqual(contract["formats"], ("pdf",))
        self.assertEqual(contract["artifacts"], ("pdf",))
        self.assertNotIn("prohibited", contract)

        executor = Mock(return_value="Document created successfully: /unused")
        outcomes = []
        with patch("document_contract.verify_document_artifact", return_value={
            "success": True,
            "format": "pdf",
            "path": "/tmp/report.pdf",
            "size": 10,
            "library_path": None,
        }):
            execute_tracked_document_tool(
                executor,
                "mcp_mac_create_document",
                {"filename": "report", "format": "pdf"},
                prompt,
                None,
                contract,
                outcomes,
            )
        executor.assert_called_once()

        with self.assertRaisesRegex(ValueError, "requested PDF"):
            execute_tracked_document_tool(
                executor,
                "mcp_mac_create_document",
                {"filename": "extra", "format": "docx"},
                prompt,
                None,
                contract,
                outcomes,
            )

    def test_source_first_conversion_requests_keep_the_target_format(self):
        cases = {
            "Using the uploaded PDF as source, create an Excel spreadsheet.": ("xlsx",),
            "Based on this PDF, create a Word document.": ("docx",),
            "Using the DOCX as input, generate a PDF.": ("pdf",),
        }
        for prompt, expected in cases.items():
            with self.subTest(prompt=prompt):
                contract = document_request_contract(prompt)
                self.assertTrue(contract["requested"], contract)
                self.assertEqual(contract["formats"], expected)
                self.assertEqual(contract["artifacts"], expected)

    def test_separate_output_clauses_are_all_preserved(self):
        contract = document_request_contract(
            "Create a report as PDF. Also create a DOCX copy."
        )
        self.assertTrue(contract["requested"], contract)
        self.assertEqual(contract["formats"], ("pdf", "docx"))
        self.assertEqual(contract["artifacts"], ("pdf", "docx"))

    def test_multiple_same_format_artifacts_have_separate_expectations(self):
        contract = document_request_contract(
            "Create two separate PDF reports: one for sales and one for marketing."
        )
        self.assertTrue(contract["requested"], contract)
        self.assertEqual(contract["formats"], ("pdf",))
        self.assertEqual(contract["artifacts"], ("pdf", "pdf"))

        report_a = str(Path.home() / "Documents" / "My AI Agent" / "sales.pdf")
        report_b = str(Path.home() / "Documents" / "My AI Agent" / "marketing.pdf")
        duplicated = build_document_completion_reply(contract, [
            {"success": True, "format": "pdf", "path": report_a, "size": 100},
            {"success": True, "format": "pdf", "path": report_a, "size": 100},
        ])
        self.assertIn("1 remaining", duplicated)
        self.assertIn("Not created or not verified", duplicated)

        complete = build_document_completion_reply(contract, [
            {"success": True, "format": "pdf", "path": report_a, "size": 100},
            {"success": True, "format": "pdf", "path": report_b, "size": 120},
        ])
        self.assertIn("Created and verified:", complete)
        self.assertEqual(complete.count("**PDF**"), 2)
        self.assertNotIn("Not created or not verified", complete)

    def test_execution_wrapper_limits_attempts_to_requested_same_format_count(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="document-count-", dir=str(documents_root)) as directory:
            folder = Path(directory).relative_to(Path.home()).as_posix()
            prompt = "Create two separate TXT files."
            contract = document_request_contract(prompt)
            self.assertEqual(contract["artifacts"], ("txt", "txt"))
            outcomes = []

            def create(name, arguments, user_message, reference_time):
                return mcp_server.mac_create_document(
                    arguments["filename"],
                    arguments["content"],
                    format=arguments["format"],
                    folder=arguments["folder"],
                )

            for filename, content in (
                ("sales", "Sales report body."),
                ("marketing", "Marketing report body."),
            ):
                execute_tracked_document_tool(
                    create,
                    "mcp_mac_create_document",
                    {
                        "filename": filename,
                        "content": content,
                        "format": "txt",
                        "folder": folder,
                    },
                    prompt,
                    None,
                    contract,
                    outcomes,
                )

            with self.assertRaisesRegex(ValueError, "contains 2"):
                execute_tracked_document_tool(
                    create,
                    "mcp_mac_create_document",
                    {
                        "filename": "extra",
                        "content": "Unrequested third file.",
                        "format": "txt",
                        "folder": folder,
                    },
                    prompt,
                    None,
                    contract,
                    outcomes,
                )
            self.assertEqual(len([item for item in outcomes if item["success"]]), 2)
            self.assertFalse((Path(directory) / "extra.txt").exists())

    def test_writer_rejects_symlink_destination_before_overwrite(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="document-symlink-", dir=str(documents_root)) as directory:
            root = Path(directory)
            protected = root / "original.pdf"
            protected.write_bytes(b"original bytes must remain unchanged")
            (root / "report.pdf").symlink_to(protected)

            with self.assertRaisesRegex(ValueError, "symbolic link"):
                mcp_server.mac_create_document(
                    "report",
                    "# Replacement\n\nThis must not overwrite the target.",
                    format="pdf",
                    folder=root.relative_to(Path.home()).as_posix(),
                    overwrite=True,
                )
            self.assertEqual(
                protected.read_bytes(),
                b"original bytes must remain unchanged",
            )
            self.assertTrue((root / "report.pdf").is_symlink())

    def test_verifier_rejects_a_structurally_valid_but_incomplete_docx(self):
        from docx import Document

        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="document-incomplete-docx-", dir=str(documents_root)) as directory:
            root = Path(directory)
            path = root / "partial.docx"
            document = Document()
            document.add_paragraph("Only the first heading is present.")
            document.save(path)
            outcome = verify_document_artifact(
                f"Document created successfully: {path}",
                {
                    "format": "docx",
                    "filename": "partial",
                    "folder": root.relative_to(Path.home()).as_posix(),
                    "content": "Only the first heading is present.\nThe required conclusion is missing.",
                },
            )
        self.assertFalse(outcome["success"])
        self.assertIn("does not contain all requested content", outcome["error"])

    def test_verifier_rejects_script_only_html(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="document-script-html-", dir=str(documents_root)) as directory:
            root = Path(directory)
            path = root / "script-only.html"
            path.write_text(
                "<html><body><script>hidden payload</script></body></html>",
                encoding="utf-8",
            )
            outcome = verify_document_artifact(
                f"Document created successfully: {path}",
                {
                    "format": "html",
                    "filename": "script-only",
                    "folder": root.relative_to(Path.home()).as_posix(),
                    "content": "<html><body><script>hidden payload</script></body></html>",
                },
            )
        self.assertFalse(outcome["success"])
        self.assertIn("no visible text", outcome["error"])

    def test_verifier_rejects_malformed_csv_quotes(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="document-bad-csv-", dir=str(documents_root)) as directory:
            root = Path(directory)
            path = root / "malformed.csv"
            malformed = 'name,value\n"unterminated,value\n'
            path.write_text(malformed, encoding="utf-8")
            outcome = verify_document_artifact(
                f"Document created successfully: {path}",
                {
                    "format": "csv",
                    "filename": "malformed",
                    "folder": root.relative_to(Path.home()).as_posix(),
                    "content": malformed,
                },
            )
        self.assertFalse(outcome["success"])
        self.assertIn("unexpected end of data", outcome["error"])

    def test_formula_only_xlsx_is_verified_without_cached_values(self):
        from openpyxl import Workbook

        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="document-formula-xlsx-", dir=str(documents_root)) as directory:
            root = Path(directory)
            path = root / "formula.xlsx"
            workbook = Workbook()
            workbook.active["A1"] = "=1+1"
            workbook.save(path)
            content = json.dumps({
                "sheets": [{"name": "Sheet", "rows": [["=1+1"]]}]
            })
            outcome = verify_document_artifact(
                f"Document created successfully: {path}",
                {
                    "format": "xlsx",
                    "filename": "formula",
                    "folder": root.relative_to(Path.home()).as_posix(),
                    "content": content,
                },
            )
        self.assertTrue(outcome["success"], outcome)

    def test_partial_multi_format_success_reports_missing_format(self):
        reply = build_document_completion_reply(
            document_request_contract("Create a report as PDF and DOCX."),
            [{
                "success": True,
                "format": "pdf",
                "path": str(Path.home() / "Documents" / "My AI Agent" / "report.pdf"),
                "size": 512,
                "library_path": "report.pdf",
            }],
        )
        self.assertIn("the full request is not yet complete", reply)
        self.assertIn("PDF", reply)
        self.assertIn("Not created or not verified", reply)
        self.assertIn("Word document", reply)

    def test_verifier_rejects_an_existing_file_from_another_request(self):
        home_docs = Path.home() / "Documents" / "My AI Agent"
        home_docs.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="document-provenance-", dir=str(home_docs)) as directory:
            folder = Path(directory).relative_to(Path.home()).as_posix()
            output = mcp_server.mac_create_document(
                "another-request",
                "# Another request\n\nThis is a valid PDF but not the requested output.",
                format="pdf",
                folder=folder,
            )
            outcome = verify_document_artifact(
                output,
                {"format": "pdf", "filename": "requested-report", "folder": folder},
            )
        self.assertFalse(outcome["success"])
        self.assertIn("does not match the requested filename and folder", outcome["error"])

    def test_office_verification_traverses_document_content(self):
        home_docs = Path.home() / "Documents" / "My AI Agent"
        home_docs.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="document-office-", dir=str(home_docs)) as directory:
            folder = Path(directory).relative_to(Path.home()).as_posix()
            documents = (
                ("docx", "word-report", "# Word report\n\nReadable Word content."),
                ("xlsx", "sheet-report", json.dumps({
                    "sheets": [{"name": "Data", "rows": [["Name", "Value"], ["A", 1]]}]
                })),
                ("pptx", "slide-report", json.dumps({
                    "slides": [{"title": "Presentation title", "body": "Readable slide content."}]
                })),
            )
            for fmt, filename, body in documents:
                with self.subTest(format=fmt):
                    output = mcp_server.mac_create_document(
                        filename, body, format=fmt, folder=folder
                    )
                    outcome = verify_document_artifact(
                        output,
                        {"format": fmt, "filename": filename, "folder": folder, "content": body},
                    )
                    self.assertTrue(outcome["success"], outcome)
                    self.assertEqual(outcome["format"], fmt)

    def test_requested_document_without_tool_result_cannot_claim_success(self):
        reply = build_document_completion_reply(
            document_request_contract("Create a PDF report."),
            [],
        )
        self.assertIn("No output file is verified as saved", reply)


class DocumentTransactionRollbackTests(unittest.TestCase):
    def test_real_writer_rolls_back_existing_file_when_host_verifier_fails_after_publication(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="chat-verify-rollback-", dir=str(documents_root)
        ) as directory:
            root = Path(directory)
            target = root / "report.pdf"
            original = b"original file bytes that must be recovered exactly"
            target.write_bytes(original)
            folder = root.relative_to(Path.home()).as_posix()
            arguments = {
                "filename": "report",
                "content": "# Replacement report\n\nThe staged PDF will be valid.",
                "format": "pdf",
                "folder": folder,
                "overwrite": True,
            }
            user_message = (
                "Create a PDF report and overwrite the existing file at "
                f"'{target}'."
            )
            calls = []

            def executor(name, supplied, _message, _reference_time=None):
                calls.append(name)
                if name == "mcp_mac_create_document":
                    return mcp_server.mac_create_document(
                        supplied["filename"],
                        supplied["content"],
                        format=supplied["format"],
                        folder=supplied["folder"],
                        overwrite=supplied["overwrite"],
                        retain_transaction=supplied["retain_transaction"],
                    )
                if name == "mcp_mac_rollback_document_transaction":
                    return mcp_server.mac_rollback_document_transaction(
                        supplied["path"], supplied["transaction_id"]
                    )
                if name == "mcp_mac_finalize_document_transaction":
                    return mcp_server.mac_finalize_document_transaction(
                        supplied["path"], supplied["transaction_id"]
                    )
                raise AssertionError(f"Unexpected tool call: {name}")

            def fail_after_publication(_output, _arguments):
                self.assertTrue(target.read_bytes().startswith(b"%PDF-"))
                raise RuntimeError("injected host verification failure after publication")

            outcomes = []
            with patch("document_contract.verify_document_artifact", side_effect=fail_after_publication):
                with self.assertRaisesRegex(RuntimeError, "injected host verification failure"):
                    execute_tracked_document_tool(
                        executor,
                        "mcp_mac_create_document",
                        arguments,
                        user_message,
                        None,
                        document_request_contract(user_message),
                        outcomes,
                    )

            self.assertIn("mcp_mac_create_document", calls)
            self.assertIn("mcp_mac_rollback_document_transaction", calls)
            self.assertNotIn("mcp_mac_finalize_document_transaction", calls)
            self.assertEqual(target.read_bytes(), original)
            self.assertFalse(outcomes[-1]["success"])
            self.assertEqual(outcomes[-1]["status"], "verification_failed")

    def test_no_clobber_publication_preserves_a_competing_file_created_after_authorization(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="chat-overwrite-create-race-", dir=str(documents_root)
        ) as directory:
            root = Path(directory)
            target = root / "raced-report.pdf"
            arguments = {
                "filename": "raced-report",
                "content": "# Report",
                "format": "pdf",
                "folder": root.relative_to(Path.home()).as_posix(),
                "overwrite": True,
            }
            message = "Create a new PDF report."
            outcomes = []
            real_link = mcp_server.os.link
            race_bytes = b"concurrent file must not be clobbered"

            def create_competing_file_then_link(source, destination, **kwargs):
                descriptor = mcp_server.os.open(
                    destination,
                    mcp_server.os.O_WRONLY | mcp_server.os.O_CREAT | mcp_server.os.O_EXCL,
                    0o600,
                    dir_fd=kwargs["dst_dir_fd"],
                )
                try:
                    mcp_server.os.write(descriptor, race_bytes)
                finally:
                    mcp_server.os.close(descriptor)
                return real_link(source, destination, **kwargs)

            def executor(name, supplied, _message, _reference_time=None):
                if name == "mcp_mac_create_document":
                    return mcp_server.mac_create_document(
                        supplied["filename"], supplied["content"],
                        format=supplied["format"], folder=supplied["folder"],
                        overwrite=supplied["overwrite"],
                        retain_transaction=supplied["retain_transaction"],
                    )
                raise AssertionError(f"Unexpected tool call: {name}")

            with patch.object(
                mcp_server.os, "link", side_effect=create_competing_file_then_link
            ):
                with self.assertRaises(FileExistsError):
                    execute_tracked_document_tool(
                        executor,
                        "mcp_mac_create_document",
                        arguments,
                        message,
                        None,
                        document_request_contract(message),
                        outcomes,
                    )

            self.assertEqual(target.read_bytes(), race_bytes)
            self.assertEqual(outcomes[-1]["status"], "writer_failed")
            self.assertFalse(outcomes[-1]["success"])
            self.assertFalse(list(root.glob(".document-*")))

    def test_unapproved_overwrite_for_missing_target_uses_no_clobber_writer_mode(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="chat-overwrite-missing-", dir=str(documents_root)
        ) as directory:
            root = Path(directory)
            target = root / "new-report.pdf"
            folder = root.relative_to(Path.home()).as_posix()
            arguments = {
                "filename": "new-report",
                "content": "# New report\n\nCreated without replacement consent.",
                "format": "pdf",
                "folder": folder,
                "overwrite": True,
            }
            calls = []
            def executor(name, supplied, _message, _reference_time=None):
                calls.append((name, dict(supplied)))
                if name == "mcp_mac_create_document":
                    return mcp_server.mac_create_document(
                        supplied["filename"], supplied["content"],
                        format=supplied["format"], folder=supplied["folder"],
                        overwrite=supplied["overwrite"],
                        retain_transaction=supplied["retain_transaction"],
                    )
                if name == "mcp_mac_finalize_document_transaction":
                    return mcp_server.mac_finalize_document_transaction(
                        supplied["path"], supplied["transaction_id"]
                    )
                raise AssertionError(f"Unexpected tool call: {name}")

            message = "Create a new PDF report."
            outcomes = []
            result = execute_tracked_document_tool(
                executor,
                "mcp_mac_create_document",
                arguments,
                message,
                None,
                document_request_contract(message),
                outcomes,
            )
            self.assertIn("Document created successfully:", result)
            writer_arguments = next(
                supplied for name, supplied in calls
                if name == "mcp_mac_create_document"
            )
            self.assertFalse(writer_arguments["overwrite"])
            self.assertTrue(target.is_file())
            self.assertTrue(target.read_bytes().startswith(b"%PDF-"))
            self.assertTrue(outcomes[-1]["success"])

class ChatDocumentOutcomeIntegrationTests(unittest.TestCase):
    def _run_chat_with_document_tool(self, root, message, executor):
        folder = Path(root).relative_to(Path.home()).as_posix()
        tool_arguments = {
            "filename": "report",
            "content": "# Chat PDF test\n\nVerified content from the chat tool.",
            "format": "pdf",
            "folder": folder,
        }
        tool_definition = {
            "type": "function",
            "function": {
                "name": "mcp_mac_create_document",
                "description": "Create a document.",
                "parameters": {"type": "object", "properties": {}},
            },
        }
        responses = iter([
            FakeRawResponse(FakeMessage(
                tool_calls=[FakeToolCall("mcp_mac_create_document", tool_arguments)]
            )),
            FakeRawResponse(FakeMessage(
                content="The PDF was created successfully at /fake/not-the-real-file.pdf."
            )),
        ])
        provider = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(
                    with_raw_response=SimpleNamespace(
                        create=lambda **kwargs: next(responses)
                    )
                )
            )
        )
        conversation = {"id": "document-test", "messages": []}
        request = chat.ChatRequest(
            conversation_id="document-test",
            message=message,
            provider="groq",
            model="test-model",
        )

        with ExitStack() as stack:
            stack.enter_context(patch.object(chat, "get_conversation", return_value=conversation))
            stack.enter_context(patch.object(chat, "validate_images", return_value=[]))
            stack.enter_context(patch.object(chat, "get_provider_client", return_value=provider))
            stack.enter_context(patch.object(chat, "assess_intent", return_value={
                "needs_clarification": False,
                "intent_type": "direct",
            }))
            stack.enter_context(patch.object(chat, "assess_intent_with_model", return_value={
                "needs_clarification": False,
                "intent_type": "direct",
            }))
            stack.enter_context(patch.object(chat, "save_message"))
            stack.enter_context(patch.object(chat, "start_execution"))
            stack.enter_context(patch.object(chat, "append_execution_event", return_value=1))
            stack.enter_context(patch.object(chat, "get_all_tool_definitions", return_value=[tool_definition]))
            stack.enter_context(patch.object(chat, "select_initial_tools", return_value=([tool_definition], "full")))
            stack.enter_context(patch.object(chat, "execute_tool", return_value="Local time: 2026-12-07T12:00:00-08:00"))
            stack.enter_context(patch.object(chat, "save_provider_headers"))
            stack.enter_context(patch.object(chat, "record_provider_request"))
            stack.enter_context(patch.object(chat, "record_usage"))
            stack.enter_context(patch.object(chat, "record_turn_usage"))
            stack.enter_context(patch.object(chat, "execute_chat_tool", side_effect=executor))
            response = chat.chat(request)
            return consume_stream(response)



    def _run_security_boundary_turn(
        self,
        history,
        conversation_id,
        message,
        assessment_result,
        tool_arguments=None,
        writer=None,
        verify_with_host=False,
    ):
        folder = "Documents/My AI Agent"
        if tool_arguments is None:
            tool_arguments = [
                {
                    "filename": "comparison",
                    "content": "# Comparison report",
                    "format": "pdf",
                    "folder": folder,
                },
                {
                    "filename": "comparison",
                    "content": json.dumps({
                        "sheets": [{"name": "Comparison", "rows": [["Tool", "Price"]]}]
                    }),
                    "format": "xlsx",
                    "folder": folder,
                },
            ]
        calls = [
            FakeToolCall("mcp_mac_create_document", arguments, f"document-{index}")
            for index, arguments in enumerate(tool_arguments)
        ]
        responses = iter([
            FakeRawResponse(FakeMessage(tool_calls=calls)),
            FakeRawResponse(FakeMessage(
                content="The requested PDF and Excel workbook were created successfully."
            )),
        ])
        provider = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(
                    with_raw_response=SimpleNamespace(
                        create=lambda **kwargs: next(responses)
                    )
                )
            )
        )
        tool_definition = {
            "type": "function",
            "function": {
                "name": "mcp_mac_create_document",
                "description": "Create a document.",
                "parameters": {"type": "object", "properties": {}},
            },
        }
        saved = []
        next_id = [max((item.get("id", 0) for item in history), default=0) + 1]

        def save(conversation_id_arg, role, content, **kwargs):
            message_id = next_id[0]
            next_id[0] += 1
            record = {"id": message_id, "role": role, "content": content, **kwargs}
            provenance = kwargs.get("clarification_provenance")
            if isinstance(provenance, dict):
                record["clarification_digest"] = clarification_provenance_digest(provenance)
            history.append(record)
            saved.append((role, content, dict(kwargs)))
            return message_id

        def fetch_conversation(*args, **kwargs):
            return {
                "id": conversation_id,
                "messages": [dict(item) for item in history],
            }

        selected_messages = []
        if writer is None:
            writer = Mock()
        verifier = None if verify_with_host else Mock()

        def select_tools(effective_message, definitions, **kwargs):
            selected_messages.append(effective_message)
            return [tool_definition], "full"

        request = chat.ChatRequest(
            conversation_id=conversation_id,
            message=message,
            provider="groq",
            model="test-model",
        )
        with ExitStack() as stack:
            stack.enter_context(patch.object(chat, "get_conversation", side_effect=fetch_conversation))
            stack.enter_context(patch.object(chat, "validate_images", return_value=[]))
            stack.enter_context(patch.object(chat, "get_provider_client", return_value=provider))
            stack.enter_context(patch.object(chat, "assess_intent", return_value={
                "needs_clarification": False,
                "intent_type": "direct",
            }))
            stack.enter_context(patch.object(
                chat, "assess_intent_with_model", return_value=assessment_result
            ))
            stack.enter_context(patch.object(chat, "save_message", side_effect=save))
            stack.enter_context(patch.object(chat, "start_execution"))
            stack.enter_context(patch.object(chat, "append_execution_event", return_value=1))
            stack.enter_context(patch.object(chat, "get_all_tool_definitions", return_value=[tool_definition]))
            stack.enter_context(patch.object(chat, "select_initial_tools", side_effect=select_tools))
            stack.enter_context(patch.object(
                chat, "execute_tool",
                return_value="Local time: 2026-12-08T12:00:00-08:00",
            ))
            stack.enter_context(patch.object(chat, "save_provider_headers"))
            stack.enter_context(patch.object(chat, "record_provider_request"))
            stack.enter_context(patch.object(chat, "record_usage"))
            stack.enter_context(patch.object(chat, "record_turn_usage"))
            stack.enter_context(patch.object(chat, "execute_chat_tool", side_effect=writer))
            if not verify_with_host:
                stack.enter_context(patch("document_contract.verify_document_artifact", verifier))
            body = consume_stream(chat.chat(request))

        return body, writer, verifier, selected_messages, saved



    def test_multiturn_clarification_restores_both_document_writers(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        original = (
            "Research and compare project-management tools for a volunteer group "
            "of 8–12 people. Include current pricing and documentation, free-plan "
            "limits, adoption, privacy, export and vendor lock-in considerations, "
            "and a recommendation with citations. Create a polished PDF and an "
            "editable comparison spreadsheet."
        )
        history = _bind_pending_clarification([
            {"role": "user", "content": original},
            {"role": "assistant", "content": "What is the maximum budget for the group?"},
            {"role": "user", "content": "Prefer a completely free solution."},
            {
                "role": "assistant",
                "content": "Does the group have formal nonprofit or charitable status?",
            },
        ], conversation_id="multiturn-incident")
        with tempfile.TemporaryDirectory(
            prefix="chat-multiturn-document-", dir=str(documents_root)
        ) as directory:
            root = Path(directory)
            folder = root.relative_to(Path.home()).as_posix()
            pdf_args = {
                "filename": "comparison",
                "content": "# Comparison report\n\nVerified PDF body.",
                "format": "pdf",
                "folder": folder,
            }
            xlsx_args = {
                "filename": "comparison",
                "content": json.dumps({"sheets": [{"name": "Comparison", "rows": [["Tool", "Price"]]}]}),
                "format": "xlsx",
                "folder": folder,
            }
            tool_definition = {
                "type": "function",
                "function": {
                    "name": "mcp_mac_create_document",
                    "description": "Create a document.",
                    "parameters": {"type": "object", "properties": {}},
                },
            }
            responses = iter([
                FakeRawResponse(FakeMessage(tool_calls=[
                    FakeToolCall("mcp_mac_create_document", pdf_args, "pdf-call"),
                    FakeToolCall("mcp_mac_create_document", xlsx_args, "xlsx-call"),
                ])),
                FakeRawResponse(FakeMessage(content="Both requested files were processed.")),
            ])
            provider = SimpleNamespace(
                chat=SimpleNamespace(
                    completions=SimpleNamespace(
                        with_raw_response=SimpleNamespace(
                            create=lambda **kwargs: next(responses)
                        )
                    )
                )
            )
            conversation = {"id": "multiturn-incident", "messages": history}
            request = chat.ChatRequest(
                conversation_id="multiturn-incident",
                message="no",
                provider="groq",
                model="test-model",
            )
            executed = []
            selected_messages = []

            def execute(name, arguments, effective_message, reference_time):
                executed.append((arguments["format"], effective_message))
                suffix = arguments["format"]
                return f"Document created successfully: {root / ('comparison.' + suffix)}"

            def verify(output, arguments):
                fmt = arguments["format"]
                return {
                    "success": True,
                    "format": fmt,
                    "path": str(root / ("comparison." + fmt)),
                    "size": 2048 if fmt == "pdf" else 1024,
                    "library_path": "comparison." + fmt,
                }

            def select_tools(effective_message, definitions, **kwargs):
                selected_messages.append(effective_message)
                return [tool_definition], "full"

            with ExitStack() as stack:
                stack.enter_context(patch.object(chat, "get_conversation", return_value=conversation))
                stack.enter_context(patch.object(chat, "validate_images", return_value=[]))
                stack.enter_context(patch.object(chat, "get_provider_client", return_value=provider))
                stack.enter_context(patch.object(chat, "assess_intent_with_model", side_effect=AssertionError("polar answer should be deterministic")))
                stack.enter_context(patch.object(chat, "save_message"))
                stack.enter_context(patch.object(chat, "start_execution"))
                stack.enter_context(patch.object(chat, "append_execution_event", return_value=1))
                stack.enter_context(patch.object(chat, "get_all_tool_definitions", return_value=[tool_definition]))
                stack.enter_context(patch.object(chat, "select_initial_tools", side_effect=select_tools))
                stack.enter_context(patch.object(chat, "execute_tool", return_value="Local time: 2026-12-08T11:00:00-08:00"))
                stack.enter_context(patch.object(chat, "save_provider_headers"))
                stack.enter_context(patch.object(chat, "record_provider_request"))
                stack.enter_context(patch.object(chat, "record_usage"))
                stack.enter_context(patch.object(chat, "record_turn_usage"))
                stack.enter_context(patch.object(chat, "execute_chat_tool", side_effect=execute))
                stack.enter_context(patch("document_contract.validate_research_document_sources"))
                stack.enter_context(patch("document_contract.verify_document_artifact", side_effect=verify))
                response = chat.chat(request)
                body = consume_stream(response)

            self.assertEqual([item[0] for item in executed], ["pdf", "xlsx"])
            self.assertTrue(all(original in item[1] for item in executed))
            self.assertTrue(all("Prefer a completely free solution." in item[1] for item in executed))
            self.assertTrue(all("- no" in item[1] for item in executed))
            self.assertEqual(len(selected_messages), 1)
            self.assertIn(original, selected_messages[0])
            self.assertIn("Prefer a completely free solution.", selected_messages[0])
            self.assertIn("- no", selected_messages[0])
            contract = document_request_contract(selected_messages[0])
            self.assertEqual(contract["formats"], ("pdf", "xlsx"))
            self.assertIn("PDF", body)
            self.assertIn("Excel workbook", body)
            self.assertIn("Created and verified:", body)

    def test_chat_success_uses_verified_path_and_document_routes(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="chat-document-", dir=str(documents_root)) as directory:
            root = Path(directory)

            def create_document(name, arguments, user_message, reference_time):
                return mcp_server.mac_create_document(
                    filename=arguments["filename"],
                    content=arguments["content"],
                    format=arguments["format"],
                    folder=arguments["folder"],
                )

            with patch.object(app, "DOCUMENTS_ROOT", root):
                body = self._run_chat_with_document_tool(
                    root,
                    "Create a PDF report for testing.",
                    create_document,
                )
                self.assertIn("Created and verified", body)
                self.assertIn(str(root / "report.pdf"), body)
                self.assertIn("/api/documents/pdf?path=report.pdf", body)
                self.assertIn("/api/documents/download?path=report.pdf", body)
                self.assertNotIn("/fake/not-the-real-file.pdf", body)

                with TestClient(app.app) as client:
                    preview = client.get("/api/documents/pdf", params={"path": "report.pdf"})
                    download = client.get("/api/documents/download", params={"path": "report.pdf"})

                self.assertEqual(preview.status_code, 200)
                self.assertEqual(preview.headers["content-type"], "application/pdf")
                self.assertTrue(preview.content.startswith(b"%PDF-"))
                self.assertEqual(download.status_code, 200)
                self.assertIn("attachment", download.headers["content-disposition"])
                self.assertEqual(download.content, preview.content)

    def test_chat_tool_failure_overrides_model_success_claim(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="chat-document-failure-", dir=str(documents_root)) as directory:
            root = Path(directory)

            def fail_document(name, arguments, user_message, reference_time):
                raise PermissionError("write denied by test")

            with patch.object(app, "DOCUMENTS_ROOT", root):
                body = self._run_chat_with_document_tool(
                    root,
                    "Create a PDF report for testing.",
                    fail_document,
                )

            self.assertIn("not created or could not be verified", body)
            self.assertIn("write denied by test", body)
            self.assertNotIn("/fake/not-the-real-file.pdf", body)
            self.assertFalse((root / "report.pdf").exists())




    def test_ordinary_assistant_question_does_not_create_task_provenance(self):
        conversation_id = "ordinary-question-is-not-clarification"
        history = _bind_pending_clarification([
            {
                "role": "user",
                "content": "Summarize volunteer management tools for a small group.",
            },
            {
                "role": "assistant",
                "content": "Does the group want a shortlist limited to free options?",
            },
        ], conversation_id=conversation_id)
        conversation = {"id": conversation_id, "messages": history}
        request = chat.ChatRequest(
            conversation_id=conversation_id,
            message="no",
            provider="groq",
            model="test-model",
        )
        unrelated_question = "Would you like a quick explanation of photosynthesis?"
        responses = iter([FakeRawResponse(FakeMessage(content=unrelated_question))])
        provider = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(
                    with_raw_response=SimpleNamespace(
                        create=lambda **kwargs: next(responses)
                    )
                )
            )
        )
        save = Mock(return_value=99)

        with ExitStack() as stack:
            stack.enter_context(patch.object(chat, "get_conversation", return_value=conversation))
            stack.enter_context(patch.object(chat, "validate_images", return_value=[]))
            stack.enter_context(patch.object(chat, "get_provider_client", return_value=provider))
            stack.enter_context(patch.object(
                chat,
                "assess_intent_with_model",
                side_effect=AssertionError("polar answer should be deterministic"),
            ))
            stack.enter_context(patch.object(chat, "save_message", save))
            stack.enter_context(patch.object(chat, "start_execution"))
            stack.enter_context(patch.object(chat, "append_execution_event", return_value=1))
            stack.enter_context(patch.object(chat, "get_all_tool_definitions", return_value=[]))
            stack.enter_context(patch.object(chat, "select_initial_tools", return_value=([], "none")))
            stack.enter_context(patch.object(chat, "execute_tool", return_value="Local time: 2026-12-08T11:00:00-08:00"))
            stack.enter_context(patch.object(chat, "save_provider_headers"))
            stack.enter_context(patch.object(chat, "record_provider_request"))
            stack.enter_context(patch.object(chat, "record_usage"))
            stack.enter_context(patch.object(chat, "record_turn_usage"))
            stack.enter_context(patch.object(chat, "execute_chat_tool"))
            body = consume_stream(chat.chat(request))

        self.assertIn(unrelated_question, body)
        self.assertEqual(save.call_count, 2)
        assistant_save = save.call_args_list[-1]
        self.assertEqual(assistant_save.args[1:3], ("assistant", unrelated_question))
        self.assertNotIn("clarification_provenance", assistant_save.kwargs)

        # The newly persisted ordinary assistant question must not create a
        # pending clarification link to the previous document task.
        next_history = history + [
            {"id": 99, "role": "user", "content": "no"},
            {"id": 100, "role": "assistant", "content": unrelated_question},
        ]
        next_result = chat.assess_intent("no", next_history, conversation_id=conversation_id)
        self.assertEqual(next_result["intent_type"], "direct")
        self.assertIsNone(next_result["clarification_context"])

    def test_unrelated_assistant_question_cannot_restore_document_authorization_at_execution_boundary(self):
        original = "Create a PDF report comparing volunteer tools."
        history = [
            {"role": "user", "content": original},
            {
                "role": "assistant",
                "content": "Would you like a quick explanation of photosynthesis?",
            },
        ]
        folder = "Documents/My AI Agent"
        pdf_args = {
            "filename": "comparison",
            "content": "# Comparison report",
            "format": "pdf",
            "folder": folder,
        }
        xlsx_args = {
            "filename": "comparison",
            "content": json.dumps({"sheets": [{"name": "Comparison", "rows": [["Tool", "Price"]]}]}),
            "format": "xlsx",
            "folder": folder,
        }
        tool_definition = {
            "type": "function",
            "function": {
                "name": "mcp_mac_create_document",
                "description": "Create a document.",
                "parameters": {"type": "object", "properties": {}},
            },
        }
        responses = iter([
            FakeRawResponse(FakeMessage(tool_calls=[
                FakeToolCall("mcp_mac_create_document", pdf_args, "pdf-call"),
                FakeToolCall("mcp_mac_create_document", xlsx_args, "xlsx-call"),
            ])),
            FakeRawResponse(FakeMessage(content="No requested file was created.")),
        ])
        provider = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(
                    with_raw_response=SimpleNamespace(create=lambda **kwargs: next(responses))
                )
            )
        )
        conversation = {"id": "unrelated-question", "messages": history}
        request = chat.ChatRequest(
            conversation_id="unrelated-question",
            message="no",
            provider="groq",
            model="test-model",
        )
        selected_messages = []
        writer = Mock()
        verifier = Mock()

        def select_tools(effective_message, definitions, **kwargs):
            selected_messages.append(effective_message)
            return [tool_definition], "full"

        with ExitStack() as stack:
            stack.enter_context(patch.object(chat, "get_conversation", return_value=conversation))
            stack.enter_context(patch.object(chat, "validate_images", return_value=[]))
            stack.enter_context(patch.object(chat, "get_provider_client", return_value=provider))
            stack.enter_context(patch.object(chat, "assess_intent_with_model", return_value={
                "needs_clarification": False,
                "intent_type": "direct",
            }))
            stack.enter_context(patch.object(chat, "save_message", return_value=99))
            stack.enter_context(patch.object(chat, "start_execution"))
            stack.enter_context(patch.object(chat, "append_execution_event", return_value=1))
            stack.enter_context(patch.object(chat, "get_all_tool_definitions", return_value=[tool_definition]))
            stack.enter_context(patch.object(chat, "select_initial_tools", side_effect=select_tools))
            stack.enter_context(patch.object(chat, "execute_tool", return_value="Local time: 2026-12-08T11:00:00-08:00"))
            stack.enter_context(patch.object(chat, "save_provider_headers"))
            stack.enter_context(patch.object(chat, "record_provider_request"))
            stack.enter_context(patch.object(chat, "record_usage"))
            stack.enter_context(patch.object(chat, "record_turn_usage"))
            stack.enter_context(patch.object(chat, "execute_chat_tool", writer))
            stack.enter_context(patch("document_contract.verify_document_artifact", verifier))
            body = consume_stream(chat.chat(request))

        writer.assert_not_called()
        verifier.assert_not_called()
        self.assertEqual(selected_messages[0], "no")
        self.assertNotIn(original, selected_messages[0])
        self.assertIn("not created or could not be verified", body)
        self.assertNotIn("Created and verified", body)
        self.assertNotIn("created successfully", body.casefold())



    def test_initial_photosynthesis_clarification_cannot_create_or_restore_document_provenance(self):
        original = "Create a PDF report comparing volunteer tools."
        conversation_id = "initial-photosynthesis-question"
        history = []
        clarification = {
            "needs_clarification": True,
            "intent_type": "semantic_clarification",
            "question": "Would you like a quick explanation of photosynthesis?",
        }
        first_body, _, _, _, first_saves = self._run_security_boundary_turn(
            history, conversation_id, original, clarification, tool_arguments=[]
        )
        self.assertIn("photosynthesis", first_body.casefold())
        assistant_saves = [item for item in first_saves if item[0] == "assistant"]
        self.assertEqual(len(assistant_saves), 1)
        self.assertIsNone(assistant_saves[0][2].get("clarification_provenance"))

        body, writer, verifier, selected, _ = self._run_security_boundary_turn(
            history, conversation_id, "no",
            {"needs_clarification": False, "intent_type": "direct"},
        )
        writer.assert_not_called()
        verifier.assert_not_called()
        self.assertEqual(selected[0], "no")
        self.assertNotIn(original, selected[0])
        self.assertIn("not created or could not be verified", body)
        self.assertNotIn("created successfully", body.casefold())

    def test_keyword_overlapping_advisory_clarification_cannot_restore_document_provenance(self):
        original = "Create a PDF report comparing volunteer tools."
        conversation_id = "keyword-overlap-question"
        history = []
        question = "Would you like more information about volunteer group management tools?"
        first_body, _, _, _, first_saves = self._run_security_boundary_turn(
            history,
            conversation_id,
            original,
            {
                "needs_clarification": True,
                "intent_type": "semantic_clarification",
                "question": question,
            },
            tool_arguments=[],
        )
        self.assertIn(question, first_body)
        assistant_saves = [item for item in first_saves if item[0] == "assistant"]
        self.assertEqual(len(assistant_saves), 1)
        self.assertIsNone(assistant_saves[0][2].get("clarification_provenance"))

        body, writer, verifier, selected, _ = self._run_security_boundary_turn(
            history, conversation_id, "no",
            {"needs_clarification": False, "intent_type": "direct"},
        )
        writer.assert_not_called()
        verifier.assert_not_called()
        self.assertEqual(selected[0], "no")
        self.assertNotIn(original, selected[0])
        self.assertIn("not created or could not be verified", body)
        self.assertNotIn("created successfully", body.casefold())

    def test_unrelated_model_followup_after_a_valid_answer_cannot_extend_provenance(self):
        conversation_id = "unrelated-followup-question"
        original = "Create a PDF report comparing volunteer tools."
        history = _bind_pending_clarification([
            {"role": "user", "content": original},
            {"role": "assistant", "content": "What is the maximum budget?"},
        ], conversation_id)
        answer_assessment = assess_intent_with_model(
            "free only",
            history,
            FakeIntentAssessmentClient('{"decision":"answer","confidence":"high"}'),
            "selected-model",
            conversation_id=conversation_id,
        )
        answer_context = validated_clarification_context(
            "free only", history, answer_assessment, conversation_id
        )
        self.assertIsNotNone(answer_context)

        unrelated_question = "Would you like a quick explanation of volunteer management tools?"
        followup_result = {
            "needs_clarification": True,
            "intent_type": "clarification_followup",
            "question": unrelated_question,
            "clarification_context": answer_context,
        }
        first_body, _, _, _, first_saves = self._run_security_boundary_turn(
            history, conversation_id, "free only", followup_result, tool_arguments=[]
        )
        self.assertIn(unrelated_question, first_body)
        assistant_saves = [item for item in first_saves if item[0] == "assistant"]
        self.assertEqual(len(assistant_saves), 1)
        self.assertIsNone(assistant_saves[0][2].get("clarification_provenance"))

        body, writer, verifier, selected, _ = self._run_security_boundary_turn(
            history, conversation_id, "no",
            {"needs_clarification": False, "intent_type": "direct"},
        )
        writer.assert_not_called()
        verifier.assert_not_called()
        self.assertEqual(selected[0], "no")
        self.assertNotIn(original, selected[0])
        self.assertIn("not created or could not be verified", body)
        self.assertNotIn("created successfully", body.casefold())

    def test_model_answer_for_an_unrelated_response_cannot_restore_pending_document_authorization(self):
        conversation_id = "unrelated-model-answer"
        original = "Create a PDF report comparing volunteer tools."
        history = _bind_pending_clarification([
            {"role": "user", "content": original},
            {"role": "assistant", "content": "What is the maximum budget?"},
        ], conversation_id)
        unrelated = "Photosynthesis converts sunlight into chemical energy."
        model_assessment = assess_intent_with_model(
            unrelated,
            history,
            FakeIntentAssessmentClient('{"decision":"answer","confidence":"high"}'),
            "selected-model",
            conversation_id=conversation_id,
        )
        self.assertEqual(model_assessment["intent_type"], "direct")
        body, writer, verifier, selected, _ = self._run_security_boundary_turn(
            history, conversation_id, unrelated, model_assessment
        )
        writer.assert_not_called()
        verifier.assert_not_called()
        self.assertEqual(selected[0], unrelated)
        self.assertNotIn(original, selected[0])
        self.assertIn("not created or could not be verified", body)
        self.assertNotIn("created successfully", body.casefold())

    def test_compound_clarification_answers_cannot_restore_pdf_or_xlsx_tools(self):
        conversation_id = "compound-clarification-negative"
        original = "Create a PDF report comparing volunteer tools and an XLSX workbook."
        negative_messages = (
            "Free only. Cancel the PDF report; I no longer want it.",
            "Free only. Please create an unrelated XLSX spreadsheet.",
            "Free only; create a new PDF report about another subject.",
            "Free only, please create an unrelated XLSX spreadsheet.",
            "Free only\nPlease create an unrelated PDF report.",
        )
        tool_arguments = [
            {
                "filename": "comparison",
                "content": "# Comparison report",
                "format": "pdf",
                "folder": "Documents/My AI Agent",
            },
            {
                "filename": "comparison",
                "content": json.dumps({
                    "sheets": [{"name": "Comparison", "rows": [["Tool", "Price"]]}]
                }),
                "format": "xlsx",
                "folder": "Documents/My AI Agent",
            },
        ]
        for index, message in enumerate(negative_messages):
            with self.subTest(message=message):
                history = _bind_pending_clarification([
                    {"role": "user", "content": original},
                    {"role": "assistant", "content": "What is the maximum budget?"},
                ], conversation_id)
                assessment = assess_intent_with_model(
                    message,
                    history,
                    FakeIntentAssessmentClient(
                        '{"decision":"answer","confidence":"high"}'
                    ),
                    "selected-model",
                    conversation_id=conversation_id,
                )
                self.assertEqual(assessment["intent_type"], "direct")
                writer = Mock()
                body, writer, verifier, selected, _ = self._run_security_boundary_turn(
                    history,
                    conversation_id,
                    message,
                    assessment,
                    tool_arguments=tool_arguments,
                    writer=writer,
                )
                writer.assert_not_called()
                verifier.assert_not_called()
                self.assertEqual(selected[0], message)
                self.assertNotIn(original, selected[0])
                self.assertNotIn("created successfully", body.casefold())
                self.assertNotIn("created and verified", body.casefold())

    def test_overwrite_questions_advice_and_hypotheticals_never_authorize_replacement(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="chat-overwrite-advisory-", dir=str(documents_root)
        ) as directory:
            root = Path(directory)
            target = root / "report.pdf"
            original_bytes = b"preserve exact existing file bytes"
            target.write_bytes(original_bytes)
            arguments = {
                "filename": "report",
                "content": "# Replacement report",
                "format": "pdf",
                "folder": root.relative_to(Path.home()).as_posix(),
                "overwrite": True,
            }
            messages = (
                f"Create a PDF report. Should I overwrite '{target}'?",
                f"Create a PDF report. Would it be sensible to replace '{target}'?",
                f"Create a PDF report. If needed, overwrite '{target}'.",
                f"Create a PDF report. Hypothetically, overwrite '{target}'.",
                f"Create a PDF report. For example, say 'overwrite {target}'.",
            )
            for index, message in enumerate(messages):
                with self.subTest(message=message):
                    writer = Mock()
                    body, writer, verifier, _, _ = self._run_security_boundary_turn(
                        [],
                        f"overwrite-advisory-{index}",
                        message,
                        {"needs_clarification": False, "intent_type": "direct"},
                        tool_arguments=[arguments],
                        writer=writer,
                    )
                    writer.assert_not_called()
                    verifier.assert_not_called()
                    self.assertEqual(target.read_bytes(), original_bytes)
                    self.assertNotIn("created successfully", body.casefold())
                    self.assertNotIn("created and verified", body.casefold())

    def test_affirmative_overwrite_consent_normalizes_supported_destination_forms(self):
        home = Path.home().resolve()
        target = home / "Documents" / "My AI Agent" / "report.pdf"
        forms = (
            str(target),
            "~/" + target.relative_to(home).as_posix(),
            target.relative_to(home).as_posix(),
            target.name,
        )
        for supplied in forms:
            with self.subTest(supplied=supplied):
                message = (
                    "Create a PDF report and overwrite the existing file at "
                    f"'{supplied}'."
                )
                self.assertEqual(_explicit_overwrite_target(message), target)

    def test_overwrite_traversal_does_not_resolve_to_an_authorized_target(self):
        self.assertIsNone(
            _explicit_overwrite_target(
                "Please overwrite '../outside/report.pdf'."
            )
        )

    def test_model_overwrite_true_cannot_replace_existing_file_without_exact_user_consent(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="chat-overwrite-denied-", dir=str(documents_root)
        ) as directory:
            root = Path(directory)
            target = root / "report.pdf"
            original_bytes = b"existing report must remain byte-for-byte unchanged"
            target.write_bytes(original_bytes)
            folder = root.relative_to(Path.home()).as_posix()
            arguments = {
                "filename": "report",
                "content": "# Replacement report",
                "format": "pdf",
                "folder": folder,
                "overwrite": True,
            }
            writer = Mock()
            body, writer, verifier, _, _ = self._run_security_boundary_turn(
                [],
                "overwrite-without-consent",
                "Create a new PDF report.",
                {"needs_clarification": False, "intent_type": "direct"},
                tool_arguments=[arguments],
                writer=writer,
            )
            writer.assert_not_called()
            verifier.assert_not_called()
            self.assertEqual(target.read_bytes(), original_bytes)
            self.assertIn("not created or could not be verified", body)
            self.assertNotIn("Created and verified", body)

    def test_explicit_exact_destination_authorizes_existing_file_overwrite_in_chat(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="chat-overwrite-approved-", dir=str(documents_root)
        ) as directory:
            root = Path(directory)
            target = root / "report.pdf"
            original_bytes = b"previous report bytes"
            target.write_bytes(original_bytes)
            folder = root.relative_to(Path.home()).as_posix()
            relative_target = (root / "report.pdf").relative_to(Path.home()).as_posix()
            arguments = {
                "filename": "report",
                "content": "# Replacement report\n\nThis is the explicitly approved replacement.",
                "format": "pdf",
                "folder": folder,
                "overwrite": True,
            }
            user_message = (
                "Create a PDF report and overwrite the existing file at "
                f"'{relative_target}'."
            )

            def create_document(name, supplied, effective_message, reference_time=None):
                return mcp_server.mac_create_document(
                    supplied["filename"],
                    supplied["content"],
                    format=supplied["format"],
                    folder=supplied["folder"],
                    overwrite=supplied["overwrite"],
                )

            writer = Mock(side_effect=create_document)
            body, writer, _, _, _ = self._run_security_boundary_turn(
                [],
                "overwrite-with-exact-consent",
                user_message,
                {"needs_clarification": False, "intent_type": "direct"},
                tool_arguments=[arguments],
                writer=writer,
                verify_with_host=True,
            )
            writer.assert_called_once()
            self.assertNotEqual(target.read_bytes(), original_bytes)
            self.assertTrue(target.read_bytes().startswith(b"%PDF-"))
            self.assertIn("Created and verified:", body)
            self.assertIn(str(target), body)



class ManualDocumentToolVerificationTests(unittest.TestCase):
    def test_manual_document_tool_run_returns_host_verified_artifact(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="manual-tool-document-", dir=str(documents_root)) as directory:
            root = Path(directory)
            folder = root.relative_to(Path.home()).as_posix()
            arguments = {
                "filename": "manual-report",
                "content": "# Manual tool verification\n\nA real saved PDF.",
                "format": "pdf",
                "folder": folder,
            }
            definitions = [{
                "function": {"name": "mcp_mac_create_document"},
            }]

            def execute(name, supplied):
                return mcp_server.mac_create_document(
                    supplied["filename"], supplied["content"],
                    format=supplied["format"], folder=supplied["folder"],
                )

            with patch.object(app, "DOCUMENTS_ROOT", root), \
                 patch.object(app, "get_all_tool_definitions", return_value=definitions), \
                 patch.object(app, "execute_tool", side_effect=execute), \
                 TestClient(app.app) as client:
                response = client.post(
                    "/api/tools/mcp_mac_create_document/run", json=arguments
                )

            self.assertEqual(response.status_code, 200, response.text)
            payload = response.json()
            self.assertTrue(payload["success"])
            self.assertTrue(payload["artifact"]["success"])
            self.assertEqual(payload["artifact"]["path"], str(root / "manual-report.pdf"))
            self.assertEqual(payload["artifact"]["library_path"], "manual-report.pdf")
            self.assertTrue((root / "manual-report.pdf").is_file())

    def test_manual_document_tool_run_rejects_mismatched_writer_path(self):
        documents_root = Path.home() / "Documents" / "My AI Agent"
        documents_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="manual-tool-mismatch-", dir=str(documents_root)) as directory:
            root = Path(directory)
            arguments = {
                "filename": "requested",
                "content": "Requested content.",
                "format": "txt",
                "folder": root.relative_to(Path.home()).as_posix(),
            }
            definitions = [{
                "function": {"name": "mcp_mac_create_document"},
            }]
            with patch.object(app, "DOCUMENTS_ROOT", root), \
                 patch.object(app, "get_all_tool_definitions", return_value=definitions), \
                 patch.object(
                     app, "execute_tool",
                     return_value="Document created successfully: /tmp/different-output.txt",
                 ), \
                 TestClient(app.app) as client:
                response = client.post(
                    "/api/tools/mcp_mac_create_document/run", json=arguments
                )

            self.assertEqual(response.status_code, 400)
            self.assertIn("does not match the requested filename and folder", response.json()["detail"])
            self.assertFalse((root / "requested.txt").exists())




if __name__ == "__main__":
    unittest.main()
