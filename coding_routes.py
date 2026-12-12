"""Local, explicit opt-in coding screen; never register terminal tools in ordinary chat."""
import hmac
import os
import re
import threading
import uuid
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, SecretStr, ValidationError

from coding_agent import MODEL
from coding_chain import catalog, run_chain, SUPPORTED, MAX_STAGES
from coding_checkpoints import CheckpointStore, latest_verification
from external_development import export_prompt, import_response, saved_patch, snapshot_version
from runtime import RESOURCE_DIR
from terminal_runner import CodingError, CodingCancelled
from github_coding import connect_github, disconnect_github, github_status, fetch_issue as github_fetch_issue
from workplace_memory import search_project_memory
from github_coding import publish_snapshot, open_pull_request, list_branches as github_list_branches, read_pull_request as github_read_pull_request

router = APIRouter()
LOCK = threading.Lock()
RUNS = {}
PUBLISHED = {}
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
    issue: int = Field(ge=1, le=1_000_000)
    approved: bool = False
    models: list[ModelSelection] = Field(default_factory=list, max_length=MAX_STAGES)
    checkpoint_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    use_github_source: bool = True
    include_workplace_memory: bool = False
    paid_approved: bool = False
    paid_budget_usd: float = Field(default=0, ge=0, le=25)


class GitHubConnectRequest(BaseModel):
    token: SecretStr


class PublishRequest(BaseModel):
    issue: int = Field(ge=1, le=1_000_000)
    checkpoint_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    approved: bool = False


class PullRequestRequest(PublishRequest):
    summary: str = Field(default="", max_length=5000)


class MemorySearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=240)
    issue: int | None = Field(default=None, ge=1, le=1_000_000)


class ExternalExportRequest(BaseModel):
    issue: int = Field(ge=1, le=1_000_000)
    checkpoint_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    paths: list[str] | None = Field(default=None, max_length=30)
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
            raise HTTPException(500, f"External development failed ({type(exc).__name__}). Reload saved sessions.") from exc


@router.post("/api/coding/external/export")
def external_export(request: Request, body: ExternalExportRequest):
    return external_operation(request, body.approved,
        lambda: export_prompt(body.issue, body.checkpoint_id, body.paths, focus=body.focus, profile=body.profile, work_scope=body.work_scope))


@router.post("/api/coding/external/import")
def external_import(request: Request, body: ExternalImportRequest):
    return external_operation(request, body.approved,
        lambda: import_response(body.issue, body.checkpoint_id, body.response, body.provider))


@router.get("/coding")
def coding_page(request: Request):
    local_request(request, token=False)
    return FileResponse(RESOURCE_DIR / "static" / "coding.html", headers={
        "Cache-Control": "no-store",
        "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'",
        "Referrer-Policy": "no-referrer",
    })


def run_worker(
    run_id, number, stop, models, checkpoint_id,
    use_github_source=True, include_workplace_memory=False,
    paid_approved=False, paid_budget_usd=0,
):
    def emit(kind, payload):
        with LOCK:
            run = RUNS[run_id]
            run["events"].append({"kind": kind, "data": payload})
            if len(run["events"]) > 180:
                run["events"] = run["events"][-180:]

    try:
        result = run_chain(number, stop, emit, selections=models, checkpoint_id=checkpoint_id,
                           use_github_source=use_github_source,
                           include_workplace_memory=include_workplace_memory,
                           paid_approved=paid_approved, paid_budget_usd=paid_budget_usd)
    except CodingCancelled:
        result = {"status": "cancelled", "message": "Coding run cancelled; no patch applied."}
    except CodingError as exc:
        result = {"status": "error", "message": str(exc)}
    except Exception as exc:
        # Never return raw SDK exceptions (may contain request data or credentials).
        result = {"status": "error", "message": f"Coding run failed ({type(exc).__name__}). "
                  "Check Docker setup, configured provider account, API availability and quota."}
    # Preserve the latest saved checkpoint after cancellation or failure.
    with LOCK:
        checkpoint_id = next((
            event["data"].get("id")
            for event in reversed(RUNS[run_id]["events"])
            if event.get("kind") == "checkpoint"
            and isinstance(event.get("data"), dict)
            and isinstance(event["data"].get("id"), str)
        ), None)
    if checkpoint_id:
        try:
            CheckpointStore().read(checkpoint_id)
        except CodingError:
            pass
        else:
            result["checkpoint_id"] = checkpoint_id

    with LOCK:
        RUNS[run_id]["result"] = result
        RUNS[run_id]["status"] = result["status"]


@router.get("/api/coding/github/status")
def github_connection_status(request: Request):
    local_request(request)
    try:
        return github_status()
    except CodingError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/api/coding/github/connect")
async def github_connection_create(request: Request):
    local_request(request)
    try:
        payload = await request.json()
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(422, "Invalid GitHub connection request.") from None
    try:
        body = GitHubConnectRequest.model_validate(payload)
    except ValidationError:
        # Pydantic validation details include raw invalid input; never serialize them.
        raise HTTPException(422, "Invalid GitHub connection request.") from None
    token = body.token.get_secret_value()
    if not 20 <= len(token) <= 512:
        raise HTTPException(422, "GitHub token must be between 20 and 512 characters.")
    try:
        return connect_github(token)
    except CodingError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.delete("/api/coding/github/connect")
def github_connection_delete(request: Request):
    local_request(request)
    try:
        return disconnect_github()
    except CodingError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/api/coding/github/issues/{number}")
def github_issue(request: Request, number: int):
    local_request(request)
    try:
        return github_fetch_issue(number)
    except CodingError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/api/coding/workplace-memory/search")
def workplace_memory_search(request: Request, body: MemorySearchRequest):
    local_request(request)
    try:
        return search_project_memory(body.query, issue_number=body.issue)
    except (CodingError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/api/coding/github/branches")
def github_branches(request: Request):
    local_request(request)
    try:
        return {"branches": github_list_branches()}
    except CodingError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/api/coding/github/pull-requests/{number}")
def github_pull_request(request: Request, number: int):
    local_request(request)
    try:
        return github_read_pull_request(number)
    except CodingError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/api/coding/github/publish")
def github_publish(request: Request, body: PublishRequest):
    local_request(request)
    if not body.approved:
        raise HTTPException(422, "Explicit approval to publish a new GitHub branch and commit is required.")
    with LOCK:
        if any(run["status"] == "running" for run in RUNS.values()):
            raise HTTPException(409, "Wait for the active coding run to finish before publishing.")
        try:
            record = CheckpointStore().read(body.checkpoint_id)
            if record["id"] != body.checkpoint_id or record["issue"] != body.issue:
                raise CodingError("Checkpoint issue does not match the requested GitHub issue.")
            # Derive publication evidence from the newest checkpoint event only.
            # A successful result from an older workspace must never be reused.
            verification = latest_verification(record["history"])
            publication = publish_snapshot(body.issue, record["revision"], record["files"])
            server_record = {
                **publication,
                "checkpoint_id": body.checkpoint_id,
                "issue": body.issue,
                "source_revision": record["revision"],
                "workspace_version": snapshot_version(record["files"]),
                "verification": dict(verification),
            }
            PUBLISHED[body.checkpoint_id] = server_record
            return {**publication, "checkpoint_id": body.checkpoint_id,
                    "issue": body.issue, "verification": dict(verification)}
        except CodingError as exc:
            raise HTTPException(422, str(exc)) from exc


@router.post("/api/coding/github/pull-request")
def github_create_pr(request: Request, body: PullRequestRequest):
    local_request(request)
    if not body.approved:
        raise HTTPException(422, "Explicit separate approval to open a draft pull request is required.")
    with LOCK:
        # Do not create a PR from a checkpoint while an API coding run can
        # still write a newer snapshot. Keep this lock through checkpoint
        # validation and the GitHub operation; start() uses the same lock.
        if any(run.get("status") == "running" for run in RUNS.values()):
            raise HTTPException(409, "Stop the active API coding run before opening a draft pull request.")
        publication = PUBLISHED.get(body.checkpoint_id)
        if (not publication or publication.get("checkpoint_id") != body.checkpoint_id
                or publication.get("issue") != body.issue):
            raise HTTPException(409, "Publish and review a GitHub branch before opening its pull request.")
        try:
            record = CheckpointStore().read(body.checkpoint_id)
            if (record.get("id") != body.checkpoint_id or record.get("issue") != body.issue
                    or record.get("revision") != publication.get("source_revision")
                    or record.get("revision") != publication.get("base_sha")
                    or snapshot_version(record["files"]) != publication.get("workspace_version")
                    or latest_verification(record["history"]) != publication.get("verification")):
                raise HTTPException(409, "The checkpoint changed after publication. Publish and review its current snapshot again.")
            branch_pattern = rf"agent/issue-{body.issue}-[a-f0-9]{{8}}"
            if (not isinstance(publication.get("branch"), str)
                    or not re.fullmatch(branch_pattern, publication["branch"])):
                raise HTTPException(409, "The published branch is not associated with this issue.")
            result = open_pull_request(body.issue, publication, body.summary)
            return result
        except HTTPException:
            raise
        except CodingError as exc:
            raise HTTPException(422, str(exc)) from exc


@router.get("/api/coding/catalog")
def coding_catalog(request: Request):
    local_request(request)
    return catalog()


@router.get("/api/coding/checkpoints")
def coding_checkpoints(request: Request):
    local_request(request)
    return {"checkpoints": CheckpointStore().list()}


@router.get("/api/coding/checkpoints/{identifier}/patch")
def checkpoint_patch(request: Request, identifier: str):
    local_request(request)
    with LOCK:
        try:
            return saved_patch(identifier)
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
    from providers import is_paid_coding_only_model
    hydrogen_selections = [m for m in models if is_paid_coding_only_model(m["model"])]
    if any(m["provider"] != "gemini" or m["model"] != "gemini-4-hydrogen"
           for m in hydrogen_selections):
        raise HTTPException(422, "Gemini 4 Hydrogen is available only through the dedicated Gemini paid coding route.")
    hydrogen_selected = bool(hydrogen_selections)
    if hydrogen_selected and (not body.paid_approved or not 0.01 <= body.paid_budget_usd <= 25):
        raise HTTPException(422, "Gemini 4 Hydrogen requires explicit paid-use approval and a per-run budget between $0.01 and $25.")
    if len({(m["provider"], m["model"]) for m in models}) != len(models):
        raise HTTPException(422, "Choose distinct models.")
    with LOCK:
        if any(run["status"] == "running" for run in RUNS.values()):
            raise HTTPException(409, "A coding run is already active.")
        while len(RUNS) >= MAX_RUNS:
            RUNS.pop(next(iter(RUNS)))
        run_id = uuid.uuid4().hex
        stop = threading.Event()
        RUNS[run_id] = {"status": "running", "issue": body.issue, "events": [],
                        "stop": stop, "result": None}
        threading.Thread(target=run_worker, args=(run_id, body.issue, stop, models, body.checkpoint_id,
            body.use_github_source, body.include_workplace_memory, body.paid_approved, body.paid_budget_usd), daemon=True).start()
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
