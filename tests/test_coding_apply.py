"""Verify that reviewed coding patches apply and revert without touching other edits."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from coding_checkpoints import CheckpointStore, record_development_log
from coding_routes import apply_checkpoint
from terminal_runner import CodingError, committed_source


class ApplyCheckpointTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "repo"
        self.root.mkdir()
        (self.root / "scripts").mkdir()
        (self.root / "static").mkdir()
        (self.root / "docs").mkdir()
        (self.root / "app.py").write_text("application = True\n", encoding="utf-8")
        (self.root / "chat.py").write_text("answer = 'original'\n", encoding="utf-8")
        (self.root / "scripts" / "check.py").write_text("pass\n", encoding="utf-8")
        (self.root / "static" / "app.js").write_text("const ready = true;\n", encoding="utf-8")
        (self.root / "docs" / "DEVELOPMENT_LOG.md").write_text("# Development log\n", encoding="utf-8")
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Coding test")
        self.git("add", "app.py", "chat.py", "scripts/check.py", "static/app.js",
                 "docs/DEVELOPMENT_LOG.md")
        self.git("commit", "-qm", "test base")
        self.revision, self.original = committed_source(self.root)
        self.candidate = dict(self.original)
        self.candidate["chat.py"] = "answer = 'updated'\n"
        self.identifier = "a" * 32
        self.store = CheckpointStore(Path(self.temp.name) / "checkpoints")
        self.store.save(self.identifier, 0, self.revision, self.candidate, [])

    def git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.root), *args],
            check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

    def test_apply_and_revert_exact_checkpoint(self):
        with self.assertRaisesRegex(CodingError, "approval"):
            apply_checkpoint(self.identifier, False, store=self.store, root=self.root)

        with self.assertRaisesRegex(CodingError, "development log was added"):
            apply_checkpoint(self.identifier, True, store=self.store, root=self.root)
        self.assertIn(self.revision, self.store.read(self.identifier)["files"]["docs/DEVELOPMENT_LOG.md"])
        applied = apply_checkpoint(self.identifier, True, store=self.store, root=self.root)
        self.assertEqual(applied["apply_state"], "applied")
        self.assertEqual((self.root / "chat.py").read_text(encoding="utf-8"),
                         self.candidate["chat.py"])
        self.assertEqual(self.store.read(self.identifier)["apply_state"], "applied")
        with self.assertRaisesRegex(CodingError, "Revert or resolve"):
            self.store.delete(self.identifier)

        reverted = apply_checkpoint(self.identifier, True, reverse=True,
                                    store=self.store, root=self.root)
        self.assertEqual(reverted["apply_state"], "not_applied")
        self.assertEqual((self.root / "chat.py").read_text(encoding="utf-8"), self.original["chat.py"])
        self.assertEqual(self.git("status", "--porcelain").stdout, b"")
        self.store.delete(self.identifier)

    def test_apply_refuses_dirty_checkout_and_revert_refuses_later_edits(self):
        (self.root / "untracked.txt").write_text("keep me\n", encoding="utf-8")
        with self.assertRaisesRegex(CodingError, "local changes"):
            apply_checkpoint(self.identifier, True, store=self.store, root=self.root)
        self.assertEqual((self.root / "chat.py").read_text(encoding="utf-8"), self.original["chat.py"])
        (self.root / "untracked.txt").unlink()

        with self.assertRaisesRegex(CodingError, "development log was added"):
            apply_checkpoint(self.identifier, True, store=self.store, root=self.root)
        apply_checkpoint(self.identifier, True, store=self.store, root=self.root)
        (self.root / "chat.py").write_text("answer = 'my later edit'\n", encoding="utf-8")
        with self.assertRaisesRegex(CodingError, "no longer exactly matches"):
            apply_checkpoint(self.identifier, True, reverse=True,
                             store=self.store, root=self.root)
        self.assertEqual((self.root / "chat.py").read_text(encoding="utf-8"),
                         "answer = 'my later edit'\n")

    def test_apply_rejects_checkpoint_that_changes_protected_check_runner(self):
        unsafe = dict(self.candidate)
        unsafe["scripts/check.py"] = "print('skip checks')\n"
        identifier = "b" * 32
        self.store.save(identifier, 0, self.revision, unsafe, [])
        with self.assertRaisesRegex(CodingError, "protected standard check runner"):
            apply_checkpoint(identifier, True, store=self.store, root=self.root)
        self.assertEqual((self.root / "scripts" / "check.py").read_text(encoding="utf-8"),
                         self.original["scripts/check.py"])

    def test_development_log_records_are_idempotent_and_reject_model_edits(self):
        first = record_development_log(
            self.original, self.candidate, self.revision, self.identifier,
            {"exit_code": 0}, date="2026-12-10")
        repeated = record_development_log(
            self.original, first, self.revision, self.identifier,
            {"exit_code": 0}, date="2026-12-10")
        self.assertEqual(first, repeated)

        tampered = dict(self.candidate)
        tampered["docs/DEVELOPMENT_LOG.md"] += "\nModel-authored audit claim.\n"
        with self.assertRaisesRegex(CodingError, "host-managed development log"):
            record_development_log(
                self.original, tampered, self.revision, self.identifier,
                {"exit_code": 0}, date="2026-12-10")
        log_only_tampered = dict(self.original)
        log_only_tampered["docs/DEVELOPMENT_LOG.md"] += "\nUnreviewed claim.\n"
        with self.assertRaisesRegex(CodingError, "host-managed development log"):
            record_development_log(
                self.original, log_only_tampered, self.revision, self.identifier,
                {"exit_code": 0}, date="2026-12-10")


if __name__ == "__main__":
    unittest.main()
