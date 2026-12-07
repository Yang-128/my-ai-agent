"""Opt-in real Docker smoke test; no Gemini calls or repository data."""
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from terminal_runner import CodingCancelled, DockerWorkspace, process  # noqa: E402


def main():
    stop = threading.Event()
    fixture = {"fixture.py": "value = False\n"}
    with tempfile.TemporaryDirectory(prefix="agent-host-sentinel-") as host_dir:
        sentinel = Path(host_dir) / "host-only.txt"
        sentinel.write_text("must not be visible in the worker")
        worker = DockerWorkspace(fixture, stop)
        name = worker.name
        with worker:
            docker_endpoint = worker.base[-1]
            assert worker.snapshot() == fixture
            assert "error" in worker.action("read_file", path="../.env")
            check = worker.command(["python", "-c", (
                "import os, pathlib, socket, sys; "
                "assert os.geteuid() != 0; "
                "assert not any(k in os.environ for k in "
                "('GEMINI_API_KEY','MY_AI_AGENT_CODING_TOKEN','GOOGLE_API_KEY','DOCKER_HOST')); "
                "assert not pathlib.Path('/var/run/docker.sock').exists(); "
                "assert not pathlib.Path('/workspace/.git').exists(); "
                "assert not pathlib.Path('/workspace/.env').exists(); "
                "assert not pathlib.Path(sys.argv[1]).exists(); "
                "s=socket.socket(); s.settimeout(2); "
                "assert s.connect_ex(('1.1.1.1',443)) != 0; "
                "print('isolated fixture OK')"
            ), str(sentinel)])
            assert check["exit_code"] == 0, check
            assert worker.action("replace", path="fixture.py", old="False", new="True")["changed"] == "fixture.py"
            assert worker.snapshot() == {"fixture.py": "value = True\n"}

            # A project-controlled symlink must never be followed by the helper.
            linked = worker.command(["python", "-c", (
                "import os; os.makedirs('/workspace/tests', exist_ok=True); "
                "os.symlink('/etc/passwd', '/workspace/tests/escape.py')"
            )])
            assert linked["exit_code"] == 0, linked
            assert "error" in worker.action("read_file", path="tests/escape.py")
            removed = worker.command(["python", "-c", "import os; os.unlink('/workspace/tests/escape.py')"])
            assert removed["exit_code"] == 0, removed

            failed = worker.command(["python", "-c", "raise SystemExit(7)"])
            assert failed["exit_code"] == 7

            # Cancellation must stop the command and still allow workspace cleanup.
            def request_stop():
                time.sleep(0.25)
                stop.set()

            stopper = threading.Thread(target=request_stop, daemon=True)
            stopper.start()
            cancelled = False
            try:
                worker.command(["python", "-c", "import time; time.sleep(60)"])
            except CodingCancelled:
                cancelled = True
            finally:
                stopper.join(timeout=2)
            assert cancelled, "worker command did not respond to cancellation"

        # __exit__ must have removed the container, not merely stopped its main process.
        code, stdout, stderr, truncated = process(["docker", "--host", docker_endpoint, "inspect", name], timeout=10, cap=2000)
        assert code != 0, (stdout, stderr, truncated)
    print("PASS: Docker fixture inspection, path/symlink policy, no host secrets or mounts, network isolation, process exit, cancellation and container cleanup.")


if __name__ == "__main__":
    main()
