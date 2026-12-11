"""Verify GitHub publication stays behind approval and creates a review-only branch."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import coding_github
from coding_checkpoints import CheckpointStore, record_development_log
from terminal_runner import CodingError, committed_source


class GitHubPublishTests(unittest.TestCase):
    template = (
        "## Issue\n\n- N/A\n\n## Changes\n\nReviewed change.\n\n"
        "## Verification\n\n- `python scripts/check.py` — passed."
    )

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "repo"
        (self.root / "scripts").mkdir(parents=True)
        (self.root / "docs").mkdir()
        (self.root / "app.py").write_text("application = True\n", encoding="utf-8")
        (self.root / "chat.py").write_text("answer = 'original'\n", encoding="utf-8")
        (self.root / "scripts" / "check.py").write_text("pass\n", encoding="utf-8")
        (self.root / "docs" / "DEVELOPMENT_LOG.md").write_text(
            "# Development Log\n", encoding="utf-8")
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Coding test")
        self.git("add", ".")
        self.git("commit", "-qm", "test base")
        self.revision, self.original = committed_source(self.root)
        self.identifier = "c" * 32
        self.candidate = dict(self.original)
        self.candidate["chat.py"] = "answer = 'updated'\n"
        self.checks = {"exit_code": 0}
        self.candidate = record_development_log(
            self.original, self.candidate, self.revision, self.identifier,
            self.checks, date="2026-12-10")
        self.store = CheckpointStore(Path(self.temp.name) / "checkpoints")
        self.store.save(self.identifier, 0, self.revision, self.candidate,
                        [{"checks": self.checks}])

    def git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.root), *args],
            check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

    def test_requires_explicit_approval_and_passed_checks(self):
        with patch.object(coding_github, "_api") as api:
            with self.assertRaisesRegex(CodingError, "approval"):
                coding_github.publish_checkpoint(
                    self.identifier, False, "Change", self.template,
                    store=self.store, root=self.root)
            api.assert_not_called()

            self.store.save(self.identifier, 0, self.revision, self.candidate,
                            [{"checks": {"exit_code": 1}}])
            with patch.object(coding_github, "_check_remote"), \
                    patch.object(coding_github, "github_status") as status, \
                    patch.object(coding_github, "_api") as api:
                status.return_value = {"connected": True, "can_write": True}
                with self.assertRaisesRegex(CodingError, "passing standard repository checks"):
                    coding_github.publish_checkpoint(
                        self.identifier, True, "Change", self.template,
                        store=self.store, root=self.root)
                api.assert_not_called()

    def test_requires_log_to_be_prepared_and_reviewed_before_publication(self):
        candidate = dict(self.original)
        candidate["chat.py"] = "answer = 'updated'\n"
        self.store.save(self.identifier, 0, self.revision, candidate,
                        [{"checks": self.checks}])
        with patch.object(coding_github, "_check_remote"), \
                patch.object(coding_github, "github_status") as status, \
                patch.object(coding_github, "_api") as api:
            status.return_value = {"connected": True, "can_write": True}
            with self.assertRaisesRegex(CodingError, "development log was prepared"):
                coding_github.publish_checkpoint(
                    self.identifier, True, "Change", self.template,
                    store=self.store, root=self.root)
            api.assert_not_called()

    def test_refuses_stale_default_branch_before_any_write(self):
        repository = {"default_branch": "main", "permissions": {"push": True}}

        def fake_api(endpoint, *, method="GET", body=None, allow_404=False):
            if endpoint == f"repos/{coding_github.REPO}":
                return repository
            if endpoint == f"repos/{coding_github.REPO}/branches/main":
                return {"commit": {"sha": "b" * 40}}
            self.fail(f"Write attempted before stale-base check: {endpoint}")

        with patch.object(coding_github, "_check_remote"), \
                patch.object(coding_github, "github_status") as status, \
                patch.object(coding_github, "_api", side_effect=fake_api):
            status.return_value = {"connected": True, "can_write": True}
            with self.assertRaisesRegex(CodingError, "current GitHub default branch"):
                coding_github.publish_checkpoint(
                    self.identifier, True, "Change", self.template,
                    store=self.store, root=self.root)

    def test_creates_branch_pr_and_records_pr_url_in_log(self):
        commit_number = 0

        def fake_api(endpoint, *, method="GET", body=None, allow_404=False):
            nonlocal commit_number
            if endpoint == f"repos/{coding_github.REPO}":
                return {"default_branch": "main", "permissions": {"push": True}}
            if endpoint == f"repos/{coding_github.REPO}/branches/main":
                return {"commit": {"sha": self.revision}}
            if endpoint.endswith("/git/ref/heads/" + coding_github.BRANCH_PREFIX + self.identifier):
                return None
            if endpoint == f"repos/{coding_github.REPO}/git/commits/{self.revision}":
                return {"tree": {"sha": "base-tree"}}
            if endpoint == f"repos/{coding_github.REPO}/git/trees/base-tree?recursive=1":
                return {"tree": [
                    {"path": "app.py", "mode": "100644", "type": "blob"},
                    {"path": "chat.py", "mode": "100644", "type": "blob"},
                    {"path": "scripts/check.py", "mode": "100644", "type": "blob"},
                    {"path": "docs/DEVELOPMENT_LOG.md", "mode": "100644", "type": "blob"},
                ]}
            if endpoint == f"repos/{coding_github.REPO}/git/blobs":
                return {"sha": "blob"}
            if endpoint == f"repos/{coding_github.REPO}/git/trees":
                return {"sha": "tree"}
            if endpoint == f"repos/{coding_github.REPO}/git/commits":
                commit_number += 1
                return {"sha": f"commit-{commit_number}"}
            if endpoint == f"repos/{coding_github.REPO}/git/refs":
                self.assertEqual(body["ref"], "refs/heads/" + coding_github.BRANCH_PREFIX + self.identifier)
                self.assertEqual(body["sha"], "commit-1")
                return {}
            if endpoint == f"repos/{coding_github.REPO}/pulls":
                self.assertEqual(body["head"], coding_github.BRANCH_PREFIX + self.identifier)
                self.assertEqual(body["base"], "main")
                return {"html_url": f"https://github.com/{coding_github.REPO}/pull/999"}
            if endpoint.endswith("/git/refs/heads/" + coding_github.BRANCH_PREFIX + self.identifier):
                self.assertEqual(method, "PATCH")
                self.assertFalse(body["force"])
                self.assertEqual(body["sha"], "commit-2")
                return {}
            self.fail(f"Unexpected GitHub API call: {endpoint} ({method})")

        with patch.object(coding_github, "_check_remote"), \
                patch.object(coding_github, "github_status") as status, \
                patch.object(coding_github, "_api", side_effect=fake_api):
            status.return_value = {"connected": True, "can_write": True}
            result = coding_github.publish_checkpoint(
                self.identifier, True, "Reviewed change", self.template,
                store=self.store, root=self.root)

        self.assertEqual(result["status"], "created")
        self.assertTrue(result["development_log_updated"])
        self.assertEqual(result["url"], f"https://github.com/{coding_github.REPO}/pull/999")
        self.assertIn(result["url"], self.store.read(self.identifier)["files"]["docs/DEVELOPMENT_LOG.md"])

    def test_requires_repository_pull_request_template(self):
        with patch.object(coding_github, "_check_remote"), \
                patch.object(coding_github, "github_status") as status, \
                patch.object(coding_github, "_api") as api:
            status.return_value = {"connected": True, "can_write": True}
            with self.assertRaisesRegex(CodingError, "repository pull-request template"):
                coding_github.publish_checkpoint(
                    self.identifier, True, "Reviewed change", "## Summary\nWrong template.",
                    store=self.store, root=self.root)
            api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
