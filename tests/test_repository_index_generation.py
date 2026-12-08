"""Regression tests for complete and repeatable generated repository indexes."""
import re
import unittest
from pathlib import Path

from scripts import generate_code_map


ROOT = Path(__file__).resolve().parents[1]
GENERATED_DOCS = (
    "REPOSITORY_MAP.md",
    "DEPENDENCY_MAP.md",
    "FUNCTION_INDEX.md",
    "FEATURE_CODE_MAP.md",
)


class RepositoryIndexGenerationTests(unittest.TestCase):
    def test_python_test_method_is_attributed_to_its_actual_class(self):
        symbols = generate_code_map.python_symbols(
            ROOT / "tests" / "test_project_memory_ui.py"
        )
        names = {name for _, kind, name in symbols if kind in {"function", "async function"}}
        expected = (
            "CodingMemoryOptInTests."
            "test_coding_mode_memory_is_default_off_forwarded_and_consumed_once"
        )
        self.assertIn(expected, names)
        self.assertNotIn(
            "ProjectMemoryComposerTests."
            "test_coding_mode_memory_is_default_off_forwarded_and_consumed_once",
            names,
        )

    def test_generation_indexes_every_eligible_tracked_file_and_is_repeatable(self):
        generate_code_map.main()

        expected_tracked = {
            name for name in generate_code_map.git_output("ls-files")
            if generate_code_map.safe_path(name) and (ROOT / name).is_file()
        }
        repository_map = (ROOT / "docs" / "REPOSITORY_MAP.md").read_text(encoding="utf-8")
        indexed_paths = {
            line.split("|")[1].strip().strip(chr(96))
            for line in repository_map.splitlines()
            if line.startswith("|") and len(line.split("|")) > 2
        }
        self.assertTrue(expected_tracked.issubset(indexed_paths))
        for name in expected_tracked:
            with self.subTest(path=name):
                self.assertTrue(generate_code_map.file_purpose(name).strip())

        dependency_map = (ROOT / "docs" / "DEPENDENCY_MAP.md").read_text(encoding="utf-8")
        for name in (
            "coding_agent.py",
            "coding_routes.py",
            "coding_chain.py",
            "tests/test_workplace_memory_security.py",
        ):
            with self.subTest(dependency=name):
                self.assertIn(f"### {chr(96)}{name}{chr(96)}", dependency_map)

        function_index = (ROOT / "docs" / "FUNCTION_INDEX.md").read_text(encoding="utf-8")
        self.assertIn(f"### {chr(96)}coding_chain.py{chr(96)}", function_index)
        self.assertIn(
            "CodingMemoryOptInTests.test_coding_mode_memory_is_default_off_forwarded_and_consumed_once",
            function_index,
        )
        self.assertNotIn(
            "ProjectMemoryComposerTests.test_coding_mode_memory_is_default_off_forwarded_and_consumed_once",
            function_index,
        )

        feature_map = (ROOT / "docs" / "FEATURE_CODE_MAP.md").read_text(encoding="utf-8")
        self.assertIn("## Project-scoped workplace memory", feature_map)
        self.assertIn(f"{chr(96)}tests/test_workplace_memory_security.py{chr(96)}", feature_map)

        first_pass = {
            name: (ROOT / "docs" / name).read_text(encoding="utf-8")
            for name in GENERATED_DOCS
        }
        generate_code_map.main()
        second_pass = {
            name: (ROOT / "docs" / name).read_text(encoding="utf-8")
            for name in GENERATED_DOCS
        }
        self.assertEqual(first_pass, second_pass)


if __name__ == "__main__":
    unittest.main()
