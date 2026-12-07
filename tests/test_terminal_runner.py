"""Regression tests for bounded host subprocess supervision."""
import os
import signal
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from terminal_runner import CodingCancelled, process


class ProcessTests(unittest.TestCase):
    def test_output_is_bounded_and_truncation_is_reported(self):
        code, stdout, stderr, truncated = process(
            [sys.executable, "-c",
             "import sys; print('0123456789'); print('diagnostic', file=sys.stderr)"],
            timeout=5, cap=4,
        )
        self.assertEqual(code, 0)
        self.assertEqual(stdout, b"0123")
        self.assertEqual(stderr, b"diag")
        self.assertTrue(truncated)

    def test_cancellation_kills_descendants_that_inherit_output_pipes(self):
        with tempfile.TemporaryDirectory() as directory:
            pid_file = Path(directory) / "child.pid"
            stop = threading.Event()
            script = (
                "import pathlib, subprocess, sys, time; "
                "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
                "pathlib.Path(sys.argv[1]).write_text(str(child.pid)); "
                "print('child started', flush=True); time.sleep(60)"
            )

            def request_stop():
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline and not pid_file.exists():
                    time.sleep(0.01)
                stop.set()

            stopper = threading.Thread(target=request_stop, daemon=True)
            stopper.start()
            try:
                with self.assertRaises(CodingCancelled):
                    process(
                        [sys.executable, "-c", script, str(pid_file)],
                        timeout=10, cap=1024, stop=stop,
                    )
            finally:
                stopper.join(timeout=1)
                # Clean up the child explicitly if the assertion exposes a regression.
                if pid_file.exists():
                    try:
                        os.kill(int(pid_file.read_text()), signal.SIGKILL)
                    except (ProcessLookupError, ValueError):
                        pass

            self.assertFalse(stopper.is_alive())


if __name__ == "__main__":
    unittest.main()
