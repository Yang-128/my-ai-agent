"""Cancellation and recovery behavior for the local coding route."""
import os
import threading
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
from threading import Thread
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from coding_routes import (
    PUBLISHED, RUNS, PublishRequest, PullRequestRequest, StartRequest,
    github_create_pr, github_publish, router, run_worker, start,
)
from external_development import snapshot_version
from terminal_runner import CodingCancelled

class ObservableRouteLock:
    """Lock wrapper that signals when the start route attempts acquisition."""
    def __init__(self, blocked_thread_name, attempted):
        self._lock = threading.Lock()
        self._blocked_thread_name = blocked_thread_name
        self._attempted = attempted

    def __enter__(self):
        if threading.current_thread().name == self._blocked_thread_name:
            self._attempted.set()
        self._lock.acquire()
        return self

    def __exit__(self, *_):
        self._lock.release()


class CodingRouteTests(unittest.TestCase):
    def setUp(self):
        self.checkpoint_id = "a" * 32
        self.issue = 123
        self.revision = "b" * 40
        self.files = {"chat.py": "answer = True\n", "scripts/check.py": "pass\n"}
        self.record = {
            "id": self.checkpoint_id, "issue": self.issue,
            "revision": self.revision, "files": dict(self.files),
            "history": [{"reason": "tests finished", "checks": {"exit_code": 0}}],
        }
        self.publication = {
            "branch": f"agent/issue-{self.issue}-deadbeef",
            "commit_sha": "c" * 40, "base_sha": self.revision,
            "changed_paths": ["chat.py"], "url": "https://github.com/Yang-128/my-ai-agent/tree/branch",
        }
        PUBLISHED.clear()
        RUNS.clear()

    def tearDown(self):
        PUBLISHED.clear()
        RUNS.clear()

    def publish_fixture(self, history=None, *, payload=None, record=None):
        checkpoint = dict(self.record if record is None else record)
        if history is not None:
            checkpoint["history"] = history
        body = PublishRequest.model_validate(payload or {
            "issue": self.issue, "checkpoint_id": self.checkpoint_id, "approved": True,
        })
        with patch("coding_routes.local_request"), \
             patch("coding_routes.CheckpointStore.read", return_value=checkpoint), \
             patch("coding_routes.publish_snapshot", return_value=dict(self.publication)) as publish:
            result = github_publish(SimpleNamespace(), body)
        return result, publish

    def test_publication_records_passed_latest_checkpoint_verification(self):
        result, publish = self.publish_fixture()
        self.assertEqual(result["verification"], {"status": "passed", "exit_code": 0})
        self.assertEqual(PUBLISHED[self.checkpoint_id]["verification"], result["verification"])
        self.assertEqual(PUBLISHED[self.checkpoint_id]["checkpoint_id"], self.checkpoint_id)
        self.assertEqual(PUBLISHED[self.checkpoint_id]["source_revision"], self.revision)
        self.assertEqual(PUBLISHED[self.checkpoint_id]["workspace_version"], snapshot_version(self.files))
        publish.assert_called_once_with(self.issue, self.revision, self.files)

    def test_publication_records_failed_checks_without_blocking_publish(self):
        result, publish = self.publish_fixture([{"checks": {"exit_code": 2}}])
        self.assertEqual(result["verification"], {"status": "failed", "exit_code": 2})
        publish.assert_called_once()

    def test_missing_malformed_and_boolean_check_metadata_are_unavailable(self):
        histories = [
            [], [{"reason": "new snapshot"}], [{"checks": None}],
            [{"checks": {}}], [{"checks": {"exit_code": True}}],
            [{"checks": {"exit_code": False}}], [{"checks": {"exit_code": "0"}}],
            [{"checks": [0]}],
        ]
        for history in histories:
            with self.subTest(history=history):
                result, publish = self.publish_fixture(history)
                self.assertEqual(result["verification"], {"status": "unavailable", "exit_code": None})
                publish.assert_called_once()
                PUBLISHED.clear()

    def test_negative_subprocess_signal_return_code_is_a_failed_check(self):
        result, publish = self.publish_fixture([{"checks": {"exit_code": -9}}])
        self.assertEqual(result["verification"], {"status": "failed", "exit_code": -9})
        publish.assert_called_once()

    def test_newer_snapshot_without_checks_does_not_reuse_older_pass(self):
        history = [
            {"reason": "old snapshot", "checks": {"exit_code": 0}},
            {"reason": "new snapshot saved", "checks": None},
        ]
        result, _ = self.publish_fixture(history)
        self.assertEqual(result["verification"]["status"], "unavailable")

    def test_browser_supplied_verification_status_is_ignored(self):
        result, _ = self.publish_fixture([{"checks": {"exit_code": 3}}], payload={
            "issue": self.issue, "checkpoint_id": self.checkpoint_id,
            "approved": True, "verification_status": "passed",
            "verification": {"status": "passed", "exit_code": 0},
        })
        self.assertEqual(result["verification"], {"status": "failed", "exit_code": 3})

    def test_publish_requires_explicit_human_approval(self):
        body = PublishRequest(issue=self.issue, checkpoint_id=self.checkpoint_id, approved=False)
        with patch("coding_routes.local_request"), \
             patch("coding_routes.publish_snapshot") as publish:
            with self.assertRaises(HTTPException) as raised:
                github_publish(SimpleNamespace(), body)
        self.assertEqual(raised.exception.status_code, 422)
        publish.assert_not_called()

    def server_publication(self, verification=None):
        verification = verification or {"status": "passed", "exit_code": 0}
        return {
            **self.publication, "checkpoint_id": self.checkpoint_id,
            "issue": self.issue, "source_revision": self.revision,
            "workspace_version": snapshot_version(self.files),
            "verification": dict(verification),
        }

    def test_draft_pr_uses_server_publication_after_checkpoint_binding(self):
        publication = self.server_publication({"status": "failed", "exit_code": 1})
        PUBLISHED[self.checkpoint_id] = publication
        RUNS["completed-run"] = {"status": "review"}
        failed_record = {**self.record, "history": [{"reason": "tests failed", "checks": {"exit_code": 1}}]}
        body = PullRequestRequest.model_validate({
            "issue": self.issue, "checkpoint_id": self.checkpoint_id,
            "approved": True, "summary": "Reviewed patch",
            "verification_status": "passed",
        })
        with patch("coding_routes.local_request"), \
             patch("coding_routes.CheckpointStore.read", return_value=failed_record), \
             patch("coding_routes.open_pull_request", return_value={"number": 5, "draft": True}) as open_pr:
            result = github_create_pr(SimpleNamespace(), body)
        self.assertEqual(result["number"], 5)
        open_pr.assert_called_once_with(self.issue, publication, "Reviewed patch")

    def test_draft_pr_api_returns_409_for_active_run(self):
        PUBLISHED[self.checkpoint_id] = self.server_publication()
        RUNS["active-run"] = {"status": "running"}
        app = FastAPI()
        app.include_router(router)
        token = "test-coding-token-" + ("x" * 24)
        body = {
            "issue": self.issue, "checkpoint_id": self.checkpoint_id,
            "approved": True,
        }
        with patch.dict(os.environ, {"MY_AI_AGENT_CODING_TOKEN": token}), \
             patch("coding_routes.CheckpointStore.read") as read_checkpoint, \
             patch("coding_routes.open_pull_request") as open_pr:
            response = TestClient(
                app, base_url="http://localhost", client=("127.0.0.1", 54321)
            ).post(
                "/api/coding/github/pull-request", json=body,
                headers={"x-coding-token": token, "origin": "http://localhost"},
            )
        self.assertEqual(response.status_code, 409)
        read_checkpoint.assert_not_called()
        open_pr.assert_not_called()

    def test_draft_pr_rejects_active_run_before_checkpoint_or_github_access(self):
        PUBLISHED[self.checkpoint_id] = self.server_publication()
        RUNS["active-run"] = {"status": "running"}
        body = PullRequestRequest(issue=self.issue, checkpoint_id=self.checkpoint_id, approved=True)
        with patch("coding_routes.local_request"), \
             patch("coding_routes.CheckpointStore.read") as read_checkpoint, \
             patch("coding_routes.open_pull_request") as open_pr:
            with self.assertRaises(HTTPException) as raised:
                github_create_pr(SimpleNamespace(), body)
        self.assertEqual(raised.exception.status_code, 409)
        self.assertIn("active API coding run", raised.exception.detail)
        read_checkpoint.assert_not_called()
        open_pr.assert_not_called()

    def test_new_run_cannot_start_until_draft_pr_operation_finishes(self):
        publication = self.server_publication()
        PUBLISHED[self.checkpoint_id] = publication
        body = PullRequestRequest(issue=self.issue, checkpoint_id=self.checkpoint_id, approved=True)
        open_started = threading.Event()
        finish_open = threading.Event()
        start_lock_attempted = threading.Event()
        start_finished = threading.Event()
        route_result = []
        start_result = []
        start_errors = []

        def blocking_open(*args):
            open_started.set()
            if not finish_open.wait(5):
                raise AssertionError("Timed out waiting to finish the mocked GitHub PR operation")
            return {"number": 9, "draft": True}

        def create_pr():
            route_result.append(github_create_pr(SimpleNamespace(), body))

        def start_run():
            try:
                start_result.append(start(SimpleNamespace(), StartRequest(issue=self.issue, approved=True)))
            except BaseException as exc:  # surfaced in the main test thread
                start_errors.append(exc)
            finally:
                start_finished.set()

        provider_stub = ModuleType("providers")
        provider_stub.is_paid_coding_only_model = lambda _model: False
        route_thread = Thread(target=create_pr, name="draft-pr-route-test")
        observable_lock = ObservableRouteLock("start-route-test", start_lock_attempted)
        try:
            with patch("coding_routes.local_request"), \
                 patch("coding_routes.LOCK", observable_lock), \
                 patch("coding_routes.CheckpointStore.read", return_value=self.record), \
                 patch("coding_routes.open_pull_request", side_effect=blocking_open), \
                 patch("coding_routes.threading.Thread") as worker_thread, \
                 patch.dict("sys.modules", {"providers": provider_stub}):
                route_thread.start()
                self.assertTrue(open_started.wait(2), "PR operation did not begin")
                starter_thread = Thread(target=start_run, name="start-route-test")
                starter_thread.start()
                self.assertTrue(start_lock_attempted.wait(2), "start route did not attempt the shared lock")
                self.assertFalse(
                    start_finished.wait(0.15),
                    "A new coding run started while the draft-PR operation still held the lock",
                )
                finish_open.set()
                route_thread.join(2)
                starter_thread.join(2)
                self.assertFalse(route_thread.is_alive(), "Draft-PR route did not finish")
                self.assertFalse(starter_thread.is_alive(), "Start route remained blocked after PR completion")

        finally:
            finish_open.set()
            route_thread.join(2)

        self.assertEqual(route_result, [{"number": 9, "draft": True}])
        self.assertEqual(start_errors, [])
        self.assertEqual(len(start_result), 1)
        self.assertIn("run_id", start_result[0])
        worker_thread.assert_called_once()
        worker_thread.return_value.start.assert_called_once()

    def test_draft_pr_rejects_checkpoint_snapshot_changed_after_publication(self):
        PUBLISHED[self.checkpoint_id] = self.server_publication()
        changed = {**self.record, "files": {**self.files, "chat.py": "answer = False\n"}}
        body = PullRequestRequest(issue=self.issue, checkpoint_id=self.checkpoint_id, approved=True)
        with patch("coding_routes.local_request"), \
             patch("coding_routes.CheckpointStore.read", return_value=changed), \
             patch("coding_routes.open_pull_request") as open_pr:
            with self.assertRaises(HTTPException) as raised:
                github_create_pr(SimpleNamespace(), body)
        self.assertEqual(raised.exception.status_code, 409)
        open_pr.assert_not_called()

    def test_draft_pr_rejects_server_verification_substitution(self):
        PUBLISHED[self.checkpoint_id] = self.server_publication({"status": "passed", "exit_code": 0})
        failed_record = {**self.record, "history": [{"reason": "latest", "checks": {"exit_code": 1}}]}
        body = PullRequestRequest(issue=self.issue, checkpoint_id=self.checkpoint_id, approved=True)
        with patch("coding_routes.local_request"), \
             patch("coding_routes.CheckpointStore.read", return_value=failed_record), \
             patch("coding_routes.open_pull_request") as open_pr:
            with self.assertRaises(HTTPException) as raised:
                github_create_pr(SimpleNamespace(), body)
        self.assertEqual(raised.exception.status_code, 409)
        open_pr.assert_not_called()

    def test_draft_pr_rejects_publication_branch_for_another_issue(self):
        publication = self.server_publication()
        publication["branch"] = "agent/issue-124-deadbeef"
        PUBLISHED[self.checkpoint_id] = publication
        body = PullRequestRequest(issue=self.issue, checkpoint_id=self.checkpoint_id, approved=True)
        with patch("coding_routes.local_request"), \
             patch("coding_routes.CheckpointStore.read", return_value=self.record), \
             patch("coding_routes.open_pull_request") as open_pr:
            with self.assertRaises(HTTPException) as raised:
                github_create_pr(SimpleNamespace(), body)
        self.assertEqual(raised.exception.status_code, 409)
        open_pr.assert_not_called()

    def test_draft_pr_rejects_issue_and_checkpoint_substitution(self):
        PUBLISHED[self.checkpoint_id] = self.server_publication()
        wrong_issue = PullRequestRequest(issue=self.issue + 1, checkpoint_id=self.checkpoint_id, approved=True)
        with patch("coding_routes.local_request"), patch("coding_routes.open_pull_request") as open_pr:
            with self.assertRaises(HTTPException) as raised:
                github_create_pr(SimpleNamespace(), wrong_issue)
        self.assertEqual(raised.exception.status_code, 409)
        open_pr.assert_not_called()

        wrong_checkpoint = PullRequestRequest(issue=self.issue, checkpoint_id="d" * 32, approved=True)
        with patch("coding_routes.local_request"), patch("coding_routes.open_pull_request") as open_pr:
            with self.assertRaises(HTTPException) as raised:
                github_create_pr(SimpleNamespace(), wrong_checkpoint)
        self.assertEqual(raised.exception.status_code, 409)
        open_pr.assert_not_called()

    def test_draft_pr_requires_separate_explicit_approval(self):
        body = PullRequestRequest(issue=self.issue, checkpoint_id=self.checkpoint_id, approved=False)
        with patch("coding_routes.local_request"), patch("coding_routes.open_pull_request") as open_pr:
            with self.assertRaises(HTTPException) as raised:
                github_create_pr(SimpleNamespace(), body)
        self.assertEqual(raised.exception.status_code, 422)
        open_pr.assert_not_called()

    def test_cancelled_run_returns_its_saved_checkpoint_id(self):
        run_id = "test-run-checkpoint"
        checkpoint_id = "a" * 32
        stop = threading.Event()
        RUNS[run_id] = {"status": "running", "events": [], "stop": stop, "result": None}

        def cancel_after_checkpoint(number, event, emit, **kwargs):
            emit("checkpoint", {"id": checkpoint_id, "issue": number})
            raise CodingCancelled("Coding run cancelled.")

        try:
            with patch("coding_routes.run_chain", side_effect=cancel_after_checkpoint), \
                 patch("coding_routes.CheckpointStore.read", return_value={"id": checkpoint_id}):
                run_worker(run_id, 123, stop, [], None)
            self.assertEqual(RUNS[run_id]["status"], "cancelled")
            self.assertEqual(RUNS[run_id]["result"]["checkpoint_id"], checkpoint_id)
        finally:
            RUNS.pop(run_id, None)


if __name__ == "__main__":
    unittest.main()
