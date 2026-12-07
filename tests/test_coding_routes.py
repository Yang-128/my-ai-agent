"""Cancellation and recovery behavior for the local coding route."""
import threading
import unittest
from unittest.mock import patch

from coding_routes import RUNS, run_worker
from terminal_runner import CodingCancelled


class CodingRouteTests(unittest.TestCase):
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
