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
from document_contract import (
    build_document_completion_reply,
    document_request_contract,
    execute_tracked_document_tool,
    verify_document_artifact,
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


class DocumentRequestContractTests(unittest.TestCase):
    def test_request_detection_and_explicit_formats(self):
        self.assertEqual(
            document_request_contract("Please create a PDF report."),
            {"requested": True, "formats": ("pdf",)},
        )
        self.assertEqual(
            document_request_contract("Create a PDF and DOCX copy."),
            {"requested": True, "formats": ("pdf", "docx")},
        )
        self.assertEqual(
            document_request_contract("Create a PDF report from this DOCX."),
            {"requested": True, "formats": ("pdf",)},
        )
        self.assertEqual(
            document_request_contract("Convert this DOCX to PDF."),
            {"requested": True, "formats": ("pdf",)},
        )
        self.assertEqual(
            document_request_contract("Create a report from this DOCX."),
            {"requested": True, "formats": ()},
        )
        self.assertEqual(
            document_request_contract("Do not create a PDF."),
            {"requested": False, "formats": (), "prohibited": True},
        )
        self.assertEqual(
            document_request_contract("What is a PDF?"),
            {"requested": False, "formats": ("pdf",)},
        )
        self.assertEqual(
            document_request_contract("How do I create a PDF?"),
            {"requested": False, "formats": ("pdf",)},
        )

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
                outcome = verify_document_artifact(output, {"format": "pdf", "filename": "verified-report", "folder": folder})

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
        self.assertEqual(contract["formats"], ("pdf", "docx"))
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
                        {"format": fmt, "filename": filename, "folder": folder},
                    )
                    self.assertTrue(outcome["success"], outcome)
                    self.assertEqual(outcome["format"], fmt)

    def test_requested_document_without_tool_result_cannot_claim_success(self):
        reply = build_document_completion_reply(
            document_request_contract("Create a PDF report."),
            [],
        )
        self.assertIn("No output file is verified as saved", reply)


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


if __name__ == "__main__":
    unittest.main()
