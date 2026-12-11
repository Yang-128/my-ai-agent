"""Private, bounded local source checkpoints. Never apply a model-generated patch on the host."""
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from terminal_runner import CodingError, verified_snapshot

MAX_BYTES = 40_000_000
MAX_SAVED = 12
APPLY_STATES = {"not_applied", "applying", "applied", "reverting"}
DEVELOPMENT_LOG = "docs/DEVELOPMENT_LOG.md"


def record_development_log(original, candidate, revision, identifier, checks, *,
                           review_url=None, date=None):
    """Add a host-generated, evidence-based log entry before a patch leaves the checkpoint."""
    candidate = verified_snapshot(candidate)
    if DEVELOPMENT_LOG not in original or DEVELOPMENT_LOG not in candidate:
        raise CodingError("The development log is missing; refusing to prepare this patch.")
    changed = sorted(path for path in original.keys() | candidate.keys()
                     if path != DEVELOPMENT_LOG and original.get(path) != candidate.get(path))
    if not changed:
        if candidate[DEVELOPMENT_LOG] != original[DEVELOPMENT_LOG]:
            raise CodingError("Checkpoint changed the host-managed development log.")
        return candidate
    digest = hashlib.sha256()
    for path in changed:
        digest.update(path.encode("utf-8") + b"\0")
        digest.update(candidate[path].encode("utf-8") + b"\0")
    marker = f"<!-- coding-checkpoint:{identifier}:{digest.hexdigest()[:16]} -->"
    log = candidate[DEVELOPMENT_LOG]
    original_log = original[DEVELOPMENT_LOG]
    pattern = re.compile(
        rf"(?ms)^## [^\n]+\n{re.escape(marker)}\n.*?(?=^## |\Z)"
    )
    match = pattern.search(log)
    if not re.fullmatch(r"[a-f0-9]{40,64}", revision):
        raise CodingError("Invalid development-log base commit.")
    if date is None and match:
        heading = re.match(r"^## (\d{4}-\d{2}-\d{2})", match.group())
        date = heading.group(1) if heading else None
    if date is None:
        date = datetime.now(timezone.utc).date().isoformat()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise CodingError("Invalid development-log date.")
    if checks is None:
        validation = "not completed; do not publish as verified"
    elif type(checks.get("exit_code")) is int and checks["exit_code"] == 0:
        validation = "standard repository checks passed (exit code 0)"
    else:
        exit_code = checks.get("exit_code")
        validation = ("standard repository checks failed (exit code "
                      + str(exit_code) + "); do not publish as verified")
    prior_review = None
    if match:
        review_line = re.search(r"(?m)^- GitHub review: (.+)\.$", match.group())
        if review_line and re.fullmatch(
                r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/\d+",
                review_line.group(1)):
            prior_review = review_line.group(1)
    existing_review = prior_review or "not published"
    review = (review_url if isinstance(review_url, str) and re.fullmatch(
        r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/\d+", review_url)
        else existing_review)

    def render_block(review_url):
        return (
            f"## {date} — Prompt-driven checkpoint {identifier[:12]}\n"
            f"{marker}\n"
            f"- Base commit: `{revision}`.\n"
            f"- Changed paths: {', '.join(f'`{path}`' for path in changed)}.\n"
            f"- Validation: {validation}.\n"
            f"- GitHub review: {review_url}.\n"
            f"- Rollback: restore base commit `{revision}` or revert the published PR/commit. "
            "For ZIP deployment, first retain the current deployment as a backup and restore "
            "that backup if extraction or verification fails; this source commit cannot recover "
            "a manually modified hosted site.\n"
        )

    def with_block(block_text):
        original_match = pattern.search(original_log)
        if original_match:
            return (original_log[:original_match.start()] + block_text + "\n"
                    + original_log[original_match.end():])
        first_entry = re.search(r"(?m)^## \d{4}-\d{2}-\d{2}", original_log)
        if first_entry:
            return (original_log[:first_entry.start()] + block_text + "\n"
                    + original_log[first_entry.start():])
        return original_log.rstrip() + "\n\n" + block_text

    block = render_block(review)
    expected_log = with_block(block)
    previous_log = with_block(render_block(existing_review))
    if log not in (original_log, expected_log, previous_log):
        raise CodingError("Checkpoint changed the host-managed development log.")
    if log == expected_log:
        return candidate
    return verified_snapshot({**candidate, DEVELOPMENT_LOG: expected_log})


class CheckpointStore:
    def __init__(self, directory=None):
        if directory is None:
            directory = Path.home() / ".my-ai-agent" / "coding-checkpoints"
        self.directory = Path(directory)

    def prepare(self):
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.directory.is_symlink() or not self.directory.is_dir():
            raise CodingError("Invalid coding checkpoint directory.")
        if self.directory.stat().st_uid != os.getuid():
            raise CodingError("Coding checkpoint directory owner mismatch.")
        os.chmod(self.directory, 0o700)

    def path(self, identifier):
        if not isinstance(identifier, str) or not re.fullmatch(r"[a-f0-9]{32}", identifier):
            raise CodingError("Invalid checkpoint identifier.")
        return self.directory / (identifier + ".json")

    def read(self, identifier):
        self.prepare()
        path = self.path(identifier)
        try:
            with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
                if os.fstat(stream.fileno()).st_uid != os.getuid():
                    raise CodingError("Checkpoint owner mismatch.")
                raw = stream.read(MAX_BYTES + 1)
        except OSError as exc:
            raise CodingError("Checkpoint unavailable.") from exc
        if len(raw) > MAX_BYTES:
            raise CodingError("Checkpoint exceeds the size limit.")
        try:
            record = json.loads(raw)
            task_digest = record.get("task_digest", "")
            apply_state = record.get("apply_state", "not_applied")
            if (record["id"] != identifier or type(record["issue"]) is not int
                    or not re.fullmatch(r"[a-f0-9]{40,64}", record["revision"])
                    or not isinstance(task_digest, str)
                    or (task_digest and not re.fullmatch(r"[a-f0-9]{64}", task_digest))
                    or apply_state not in APPLY_STATES
                    or not isinstance(record["history"], list) or len(record["history"]) > 12
                    or any(not isinstance(item, dict) for item in record["history"])):
                raise ValueError("Invalid checkpoint metadata")
            verified_snapshot(record["files"])
        except (ValueError, TypeError, KeyError) as exc:
            raise CodingError("Invalid checkpoint data.") from exc
        return record

    def save(self, identifier, issue, revision, files, history, *, task_digest=""):
        self.prepare()
        path = self.path(identifier)
        if not path.exists() and len(list(self.directory.glob("*.json"))) >= MAX_SAVED:
            raise CodingError("Checkpoint capacity reached; review and delete an old checkpoint first.")
        if not isinstance(task_digest, str) or (
                task_digest and not re.fullmatch(r"[a-f0-9]{64}", task_digest)):
            raise CodingError("Invalid prompt-task digest.")
        record = {"id": identifier, "issue": issue, "revision": revision,
                  "files": verified_snapshot(files), "history": history[-12:],
                  "task_digest": task_digest, "apply_state": "not_applied"}
        self._write_record(path, record)

    def _write_record(self, path, record):
        raw = json.dumps(record, ensure_ascii=False).encode("utf-8")
        if len(raw) > MAX_BYTES:
            raise CodingError("Checkpoint exceeds the size limit.")
        fd, name = tempfile.mkstemp(prefix=".checkpoint-", dir=self.directory)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, path)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def set_apply_state(self, identifier, state):
        if state not in APPLY_STATES:
            raise CodingError("Invalid patch-application state.")
        record = self.read(identifier)
        allowed = {
            "not_applied": {"applying"},
            "applying": {"applied", "not_applied"},
            "applied": {"reverting"},
            "reverting": {"not_applied", "applied"},
        }
        if state not in allowed[record.get("apply_state", "not_applied")]:
            raise CodingError("Invalid patch-application state transition.")
        record["apply_state"] = state
        self._write_record(self.path(identifier), record)

    def list(self):
        self.prepare()
        result = []
        for path in sorted(self.directory.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:MAX_SAVED]:
            try:
                record = self.read(path.stem)
            except CodingError:
                continue
            last = record["history"][-1] if record["history"] else {}
            roadmap = next((item["issue_progress"] for item in reversed(record["history"])
                            if isinstance(item.get("issue_progress"), dict)), None)
            result.append({"id": record["id"], "issue": record["issue"],
                           "has_request": bool(record.get("task_digest")), "revision": record["revision"],
                           "apply_state": record.get("apply_state", "not_applied"),
                           "last_model": last.get("model"), "last_reason": last.get("reason"),
                           "issue_progress": roadmap, "checks_passed": (last.get("checks") or {}).get("exit_code") == 0})
        return result

    def delete(self, identifier):
        self.prepare()
        path = self.path(identifier)
        if path.is_symlink():
            raise CodingError("Invalid checkpoint path.")
        if path.exists() and self.read(identifier).get("apply_state", "not_applied") != "not_applied":
            raise CodingError("Revert or resolve this applied patch before deleting its checkpoint.")
        path.unlink(missing_ok=True)
