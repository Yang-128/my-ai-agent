import tempfile
import unittest
from pathlib import Path

from scripts import generate_code_map


class GeneratedCodeMapTests(unittest.TestCase):
    def test_feature_code_map_is_generated_from_current_document_sources(self):
        with tempfile.TemporaryDirectory(prefix="code-map-test-") as directory:
            previous_docs = generate_code_map.DOCS
            generate_code_map.DOCS = Path(directory)
            try:
                generate_code_map.generate_feature_code_map()
                generated = (Path(directory) / "FEATURE_CODE_MAP.md").read_text(
                    encoding="utf-8"
                )
            finally:
                generate_code_map.DOCS = previous_docs

        self.assertNotIn("Lnull", generated)
        self.assertEqual(generated.count("### Chat document result contract"), 1)
        self.assertIn("Direct assistant-directed creation requests remain permitted", generated)
        self.assertIn("A later assistant-directed instruction survives an advisory clause", generated)
        self.assertIn("User-supplied empty titles fail closed and exact CJK titles match", generated)
        self.assertIn("Chat research source capture", generated)
        self.assertIn("Chat document result contract", generated)
        self.assertIn("validate_research_document_sources", generated)
        self.assertIn("MCP document writer", generated)
        self.assertIn("PDF layout and writer regression coverage", generated)
        self.assertIn("oversized row split across pages", generated)
        self.assertIn("Authorization, citation and manual-tool regression coverage", generated)
        self.assertIn("Manual document tool rejects a mismatched destination", generated)
        self.assertIn("Server-owned provenance anchored to the originating user message", generated)
        self.assertIn("Canonical metadata integrity digest", generated)
        self.assertIn("Third-format rejection stays separate from each requested output's own state", generated)
        self.assertIn("Unrelated assistant question cannot reach the writer or verifier", generated)
        self.assertIn("Ordinary assistant questions do not acquire task clarification provenance", generated)
        self.assertIn("Initial unrelated clarification cannot establish document authorization provenance", generated)
        self.assertIn("Keyword-overlapping advisory clarification cannot revive a document task", generated)
        self.assertIn("Model continuation flag cannot extend provenance for an unrelated follow-up question", generated)
        self.assertIn("Model-classified unrelated response cannot restore prior document authorization", generated)
        self.assertIn("Model overwrite flag cannot replace an existing file without exact-path consent", generated)
        self.assertIn("Complete-message clause splitting for compound clarification replies", generated)
        self.assertIn("Cancellation detection across every clause of a compound response", generated)
        self.assertIn("Suppresses document execution when a valid answer is compounded with cancellation or a new task", generated)
        self.assertIn("Compound answer plus task-switch blocks the document execution boundary", generated)

        self.assertIn("Questions, advice, hypotheticals and quoted examples cannot authorize overwrite", generated)
        self.assertIn("Exact overwrite consent normalizes relative, home-relative and absolute destination forms", generated)
        self.assertIn("Real writer preserves original bytes when host verification fails after publication", generated)
        self.assertIn("No-clobber publication preserves a competing file created after authorization", generated)

        self.assertIn("Directory-component swap is detected before a write can escape through a symlink", generated)

        self.assertIn("Explicit exact-destination consent permits verified overwrite", generated)
        self.assertIn("Persisted question syntax and keyword overlap cannot establish task relevance", generated)
        self.assertIn("Model answer decision cannot bind an unrelated substantive response", generated)
        self.assertIn("Mutated task IDs, origins, question/answer chains and latest answers fail closed", generated)
        self.assertIn("Clarification recovery and task-scope regression coverage", generated)
        self.assertIn("Exact multi-turn PDF/spreadsheet incident preserves original task and both answers", generated)
        self.assertIn("Standalone spreadsheet, Excel and XLSX aliases resolve to XLSX", generated)
        self.assertIn("PDF and XLSX writers and missing outputs are accounted for independently", generated)
        self.assertIn("Skipped, writer-failed, verification-failed and verified outcomes remain distinct", generated)
        self.assertFalse(generate_code_map.safe_path(".github/workflows/issue-117-regenerate-docs.yml"))

    def test_chat_dependency_map_tracks_document_contract_import(self):
        source_imports = generate_code_map.imports(
            generate_code_map.ROOT / "chat.py"
        )
        self.assertIn("document_contract", source_imports)

        dependency_map = (
            generate_code_map.DOCS / "DEPENDENCY_MAP.md"
        ).read_text(encoding="utf-8")
        section_start = dependency_map.index("### `chat.py`")
        section_end = dependency_map.find("\n### `", section_start + 1)
        if section_end < 0:
            section_end = len(dependency_map)
        section = dependency_map[section_start:section_end]
        self.assertIn("- `document_contract`", section)


if __name__ == "__main__":
    unittest.main()
