"""Local, explicit opt-in coding screen; never register terminal tools in ordinary chat."""
import hmac
import os
import threading
import uuid
from urllib.parse import urlsplit
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, model_validator

from coding_agent import MODEL
from coding_chain import catalog, run_chain, SUPPORTED, MAX_STAGES
from coding_checkpoints import CheckpointStore, record_development_log
from coding_github import github_status, publish_checkpoint
from external_development import export_prompt, import_response, saved_patch
from runtime import RESOURCE_DIR
from coding_sandbox.policy import allowed_source
from terminal_runner import (
    ROOT, CodingError, CodingCancelled, checked, committed_source, make_patch,
    verified_snapshot,
)

router = APIRouter()
LOCK = threading.Lock()
RUNS = {}
MAX_RUNS = 5


def local_request(request, *, token=True):
    if (not request.client or request.client.host not in {"127.0.0.1", "::1"}
            or request.url.hostname not in {"localhost", "127.0.0.1", "::1"}):
        raise HTTPException(403, "Coding mode is available on the local computer only.")
    if not token:
        return
    secret = os.getenv("MY_AI_AGENT_CODING_TOKEN", "")
    supplied = request.headers.get("x-coding-token", "")
    if len(secret) < 24 or not hmac.compare_digest(secret.encode(), supplied.encode()):
        raise HTTPException(403, "Start the local coding server and enter its session token.")
    if request.method != "GET":
        origin = request.headers.get("origin", "")
        if (origin != f"{request.url.scheme}://{request.url.netloc}"
                or urlsplit(origin).hostname != request.url.hostname):
            raise HTTPException(403, "Same-origin coding requests only.")


class ModelSelection(BaseModel):
    provider: str = Field(min_length=1, max_length=32)
    model: str = Field(min_length=1, max_length=200)


class StartRequest(BaseModel):
    issue: Optional[int] = Field(default=None, ge=1, le=1_000_000)
    request: str = Field(default="", max_length=8_000)
    approved: bool = False
    models: list[ModelSelection] = Field(default_factory=list, max_length=MAX_STAGES)
    checkpoint_id: Optional[str] = Field(default=None, pattern=r"^[a-f0-9]{32}$")

    @model_validator(mode="after")
    def validate_request(self):
        if self.issue is None and not self.request.strip():
            raise ValueError("Enter a change request or an open GitHub issue.")
        if self.request.strip() and not self.models:
            raise ValueError("Load the free-model catalog and select a verified first model.")
        return self


class ExternalExportRequest(BaseModel):
    issue: int = Field(ge=1, le=1_000_000)
    checkpoint_id: Optional[str] = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    paths: Optional[list[str]] = Field(default=None, max_length=30)
    focus: str = Field(default="", max_length=2000)
    profile: str = Field(default="compact", max_length=32)
    work_scope: str = Field(default="feature", max_length=16)
    approved: bool = False


class ExternalImportRequest(BaseModel):
    issue: int = Field(ge=1, le=1_000_000)
    checkpoint_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    response: str = Field(min_length=1, max_length=450_000)
    provider: str = Field(min_length=1, max_length=60)
    approved: bool = False


class ApplyRequest(BaseModel):
    approved: bool = False


class GitHubPublishRequest(BaseModel):
    approved: bool = False
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(default="", max_length=12_000)


def external_operation(request, approved, operation):
    local_request(request)
    if not approved:
        raise HTTPException(422, "Explicit external development approval required.")
    with LOCK:
        if any(run["status"] == "running" for run in RUNS.values()):
            raise HTTPException(409, "Stop the active API coding run first.")
        try:
            return operation()
        except CodingError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(500, f"Development-log preparation failed ({type(exc).__name__}). No patch was published.") from exc
        except Exception as exc:
            raise HTTPException(500, f"External development failed ({type(exc).__name__}). Reload saved sessions.") from exc


@router.post("/api/coding/external/export")
def external_export(request: Request, body: ExternalExportRequest):
    return external_operation(request, body.approved,
        lambda: export_prompt(body.issue, body.checkpoint_id, body.paths, focus=body.focus, profile=body.profile, work_scope=body.work_scope))


@router.post("/api/coding/external/import")
def external_import(request: Request, body: ExternalImportRequest):
    result = external_operation(request, body.approved,
        lambda: import_response(body.issue, body.checkpoint_id, body.response, body.provider))
    if result.get("checkpoint_id") and result.get("changed_paths"):
        try:
            prepare_checkpoint_log(result["checkpoint_id"])
            result.update(saved_patch(result["checkpoint_id"]))
        except CodingError as exc:
            raise HTTPException(422, str(exc)) from exc
    return result


@router.get("/coding")
def coding_page(request: Request):
    local_request(request, token=False)
    return FileResponse(RESOURCE_DIR / "static" / "coding.html", headers={
        "Cache-Control": "no-store",
        "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'",
        "Referrer-Policy": "no-referrer",
    })


def run_worker(run_id, number, stop, models, checkpoint_id, task_request=""):
    def emit(kind, payload):
        with LOCK:
            run = RUNS[run_id]
            run["events"].append({"kind": kind, "data": payload})
            if len(run["events"]) > 180:
                run["events"] = run["events"][-180:]

    try:
        result = run_chain(number, stop, emit, selections=models, checkpoint_id=checkpoint_id,
                           task_request=task_request)
    except CodingCancelled:
        result = {"status": "cancelled", "message": "Coding run cancelled; no patch applied."}
    except CodingError as exc:
        result = {"status": "error", "message": str(exc)}
    except Exception as exc:
        # Never return raw SDK exceptions (may contain request data or credentials).
        result = {"status": "error", "message": f"Coding run failed ({type(exc).__name__}). "
                  "Check Docker setup, configured provider account, API availability and quota."}

    # A stop/error can happen after a successful edit was checkpointed. Preserve
    # that checkpoint reference so the UI can reload the resumable work.
    with LOCK:
        checkpoint_id = next((event["data"].get("id") for event in reversed(RUNS[run_id]["events"])
                              if event.get("kind") == "checkpoint"
                              and isinstance(event.get("data"), dict)
                              and isinstance(event["data"].get("id"), str)), None)
    if checkpoint_id:
        if result.get("patch"):
            try:
                prepare_checkpoint_log(checkpoint_id)
                patch_result = saved_patch(checkpoint_id)
                result.update({
                    "patch": patch_result["patch"],
                    "changed_paths": patch_result["changed_paths"],
                    "source_commit": patch_result["source_commit"],
                })
            except Exception as exc:
                result = {"status": "error",
                          "message": f"Development-log preparation failed ({type(exc).__name__}); no patch was made available for publication.",
                          "checkpoint_id": checkpoint_id}
        else:
            try:
                CheckpointStore().read(checkpoint_id)
            except CodingError:
                checkpoint_id = None
        if checkpoint_id:
            result["checkpoint_id"] = checkpoint_id

    with LOCK:
        RUNS[run_id]["result"] = result
        RUNS[run_id]["status"] = result["status"]


@router.get("/api/coding/catalog")
def coding_catalog(request: Request):
    local_request(request)
    return catalog()


@router.get("/api/coding/github/status")
def coding_github_status(request: Request):
    local_request(request)
    return github_status()


@router.post("/api/coding/checkpoints/{identifier}/github")
def publish_coding_checkpoint(request: Request, identifier: str, body: GitHubPublishRequest):
    local_request(request)
    with LOCK:
        if any(run["status"] == "running" for run in RUNS.values()):
            raise HTTPException(409, "Stop the active coding run before publishing.")
        try:
            if prepare_checkpoint_log(identifier):
                prepared = saved_patch(identifier)
                return {"status": "needs_review", "message":
                        "A development-log entry was added. Reload and review the updated patch before publishing.",
                        **prepared}
            return publish_checkpoint(identifier, body.approved, body.title, body.body)
        except CodingError as exc:
            raise HTTPException(422, str(exc)) from exc


@router.get("/api/coding/checkpoints")
def coding_checkpoints(request: Request):
    local_request(request)
    return {"checkpoints": CheckpointStore().list()}


@router.get("/api/coding/checkpoints/{identifier}/patch")
def checkpoint_patch(request: Request, identifier: str):
    local_request(request)
    with LOCK:
        try:
            prepare_checkpoint_log(identifier)
            return saved_patch(identifier)
        except CodingError as exc:
            raise HTTPException(422, str(exc)) from exc


def prepare_checkpoint_log(identifier, *, store=None, root=ROOT, review_url=None):
    store = store if store is not None else CheckpointStore()
    record = store.read(identifier)
    if record.get("apply_state", "not_applied") != "not_applied":
        raise CodingError("Revert or resolve this applied patch before preparing it.")
    revision, original = committed_source(root, revision=record["revision"])
    files = verified_snapshot(record["files"])
    checks = next((item.get("checks") for item in reversed(record["history"])
                   if isinstance(item.get("checks"), dict)), None)
    prepared = record_development_log(original, files, revision, identifier, checks,
                                       review_url=review_url)
    if prepared != files:
        history = list(record["history"])
        if history:
            history[-1] = {
                **history[-1],
                "changed_paths": sorted(path for path in original.keys() | prepared.keys()
                                        if original.get(path) != prepared.get(path)),
            }
        store.save(identifier, record["issue"], revision, prepared, history,
                    task_digest=record.get("task_digest", ""))
    return prepared != files


def _working_tree_paths(root):
    output = checked(["git", "-C", str(root), "status", "--porcelain=v1", "-z",
                      "--untracked-files=all"], cap=1_000_000)
    paths = []
    for entry in output.split(b"\0"):
        if not entry:
            continue
        if len(entry) < 4 or entry[2:3] != b" ":
            raise CodingError("Unable to verify the current checkout status.")
        status = entry[:2].decode("ascii", errors="replace")
        if "R" in status or "C" in status:
            raise CodingError("Rename/copy changes prevent safe patch application.")
        try:
            paths.append(entry[3:].decode("utf-8"))
        except UnicodeDecodeError as exc:
            raise CodingError("Checkout contains a path that cannot be safely verified.") from exc
    return paths


def _matches_snapshot(root, files, changed):
    root = root.resolve()
    for path in changed:
        if not allowed_source(path):
            return False
        target = root.joinpath(*path.split("/"))
        try:
            resolved = target.resolve()
        except (OSError, RuntimeError):
            return False
        if not resolved.is_relative_to(root) or resolved != target.absolute() or target.is_symlink():
            return False
        expected = files.get(path)
        if expected is None:
            if target.exists():
                return False
        else:
            try:
                if not target.is_file() or target.read_text(encoding="utf-8") != expected:
                    return False
            except (OSError, UnicodeDecodeError):
                return False
    return True


def apply_checkpoint(identifier, approved, *, reverse=False, store=None, root=ROOT):
    """Apply or undo one exact reviewed checkpoint on a clean matching checkout."""
    if approved is not True:
        raise CodingError("Explicit patch-application approval is required.")
    store = store if store is not None else CheckpointStore()
    record = store.read(identifier)
    state = record.get("apply_state", "not_applied")
    if reverse:
        if state not in {"applied", "applying"}:
            raise CodingError("This checkpoint does not have an applied patch to revert.")
    elif state != "not_applied":
        raise CodingError("This checkpoint is already applied or needs recovery.")

    revision = checked(["git", "-C", str(root), "rev-parse", "HEAD"]).decode().strip()
    if revision != record["revision"]:
        raise CodingError("The checkout has moved from this patch's source commit.")
    revision, original = committed_source(root, revision=revision)
    candidate = verified_snapshot(record["files"])
    if candidate.get("scripts/check.py") != original.get("scripts/check.py"):
        raise CodingError("Checkpoint changed the protected standard check runner.")
    changed = sorted(path for path in original.keys() | candidate.keys()
                     if original.get(path) != candidate.get(path))
    if not changed or any(not allowed_source(path) for path in changed):
        raise CodingError("Checkpoint has no applicable changes or contains an unsupported path.")
    patch = make_patch(original, candidate).encode("utf-8")
    current_paths = _working_tree_paths(root)

    if reverse:
        if set(current_paths) != set(changed) or not _matches_snapshot(root, candidate, changed):
            raise CodingError("Checkout no longer exactly matches the applied patch; refusing to overwrite later edits.")
    elif current_paths:
        raise CodingError("Checkout has local changes. Preserve or review them before applying this patch.")
    elif prepare_checkpoint_log(identifier, store=store, root=root):
        raise CodingError("The development log was added to this checkpoint. Reload and review the updated patch before applying it.")

    store.set_apply_state(identifier, "reverting" if reverse else "applying")
    args = ["git", "-C", str(root), "apply", "--whitespace=nowarn"]
    if reverse:
        args.append("--reverse")
    try:
        checked(args + ["--check", "-"], data=patch, timeout=30, cap=32_000)
        checked(args + ["-"], data=patch, timeout=30, cap=32_000)
        if reverse:
            if _working_tree_paths(root):
                raise CodingError("Patch was reverted, but the checkout is not clean.")
            store.set_apply_state(identifier, "not_applied")
            return {"apply_state": "not_applied", "changed_paths": changed}
        if (set(_working_tree_paths(root)) != set(changed)
                or not _matches_snapshot(root, candidate, changed)):
            raise CodingError("Patch applied but the resulting files could not be verified; checkpoint retained for recovery.")
        store.set_apply_state(identifier, "applied")
        return {"apply_state": "applied", "changed_paths": changed}
    except CodingError:
        try:
            if reverse:
                if _matches_snapshot(root, candidate, changed):
                    store.set_apply_state(identifier, "applied")
                elif not _working_tree_paths(root):
                    store.set_apply_state(identifier, "not_applied")
            elif not _working_tree_paths(root):
                store.set_apply_state(identifier, "not_applied")
        except CodingError as recovery_error:
            raise CodingError("Patch operation failed and checkpoint recovery state could not be saved.") from recovery_error
        raise


@router.post("/api/coding/checkpoints/{identifier}/apply")
def apply_coding_checkpoint(request: Request, identifier: str, body: ApplyRequest):
    local_request(request)
    with LOCK:
        if any(run["status"] == "running" for run in RUNS.values()):
            raise HTTPException(409, "Stop the active coding run before applying a patch.")
        try:
            return apply_checkpoint(identifier, body.approved)
        except CodingError as exc:
            raise HTTPException(422, str(exc)) from exc


@router.post("/api/coding/checkpoints/{identifier}/revert")
def revert_coding_checkpoint(request: Request, identifier: str, body: ApplyRequest):
    local_request(request)
    with LOCK:
        if any(run["status"] == "running" for run in RUNS.values()):
            raise HTTPException(409, "Stop the active coding run before reverting a patch.")
        try:
            return apply_checkpoint(identifier, body.approved, reverse=True)
        except CodingError as exc:
            raise HTTPException(422, str(exc)) from exc


@router.delete("/api/coding/checkpoints/{identifier}")
def delete_checkpoint(request: Request, identifier: str):
    local_request(request)
    with LOCK:
        if any(run["status"] == "running" for run in RUNS.values()):
            raise HTTPException(409, "Stop the active coding run first.")
        try:
            CheckpointStore().delete(identifier)
        except CodingError as exc:
            raise HTTPException(422, str(exc)) from exc
    return {"deleted": True}


@router.post("/api/coding/start")
def start(request: Request, body: StartRequest):
    local_request(request)
    if not body.approved:
        raise HTTPException(422, "Explicit source-sharing and coding approval required.")
    models = [m.model_dump() for m in body.models]
    if any(m["provider"] not in SUPPORTED for m in models):
        raise HTTPException(422, "Unsupported coding provider.")
    if len({(m["provider"], m["model"]) for m in models}) != len(models):
        raise HTTPException(422, "Choose distinct models.")
    with LOCK:
        if any(run["status"] == "running" for run in RUNS.values()):
            raise HTTPException(409, "A coding run is already active.")
        while len(RUNS) >= MAX_RUNS:
            RUNS.pop(next(iter(RUNS)))
        run_id = uuid.uuid4().hex
        stop = threading.Event()
        number = body.issue or 0
        task_request = body.request.strip()
        RUNS[run_id] = {"status": "running", "issue": body.issue,
                        "prompted": bool(task_request), "events": [],
                        "stop": stop, "result": None}
        threading.Thread(target=run_worker, args=(run_id, number, stop, models,
            body.checkpoint_id, task_request), daemon=True).start()
    return {"run_id": run_id, "model": models[0]["model"] if models else MODEL}


@router.get("/api/coding/{run_id}")
def get_run(request: Request, run_id: str):
    local_request(request)
    with LOCK:
        run = RUNS.get(run_id)
        if not run:
            raise HTTPException(404, "Coding run not found.")
        return {k: v for k, v in run.items() if k != "stop"}


@router.post("/api/coding/{run_id}/stop")
def stop_run(request: Request, run_id: str):
    local_request(request)
    with LOCK:
        run = RUNS.get(run_id)
        if not run:
            raise HTTPException(404, "Coding run not found.")
        run["stop"].set()
        return {"cancellation_requested": True}
