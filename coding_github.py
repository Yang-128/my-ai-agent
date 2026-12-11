"""Publish reviewed coding checkpoints as GitHub pull requests without model credentials."""
import base64
import json
import os
import re
import subprocess
from urllib.parse import quote, urlsplit

from coding_agent import REPO
from coding_checkpoints import DEVELOPMENT_LOG, CheckpointStore, record_development_log
from coding_sandbox.policy import allowed_source
from terminal_runner import CodingError, ROOT, committed_source, verified_snapshot

MAX_TITLE = 120
MAX_BODY = 12_000
BRANCH_PREFIX = "copilot-coding-"
PR_HEADINGS = ("## Issue", "## Changes", "## Verification")


def _environment():
    env = {
        "PATH": os.environ.get("PATH", "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(os.path.expanduser("~")),
        "LANG": "C.UTF-8",
        "GH_HOST": "github.com",
        "GH_PROMPT_DISABLED": "1",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_TERMINAL_PROMPT": "0",
    }
    for key in ("GH_TOKEN", "GITHUB_TOKEN"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    return env


def _run(argv, *, input_data=None, timeout=45, allow_404=False):
    try:
        result = subprocess.run(
            argv, input=input_data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=timeout, env=_environment(), check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CodingError("GitHub operation could not be completed; check GitHub CLI setup and retry only after inspecting GitHub.") from exc
    if result.returncode:
        if allow_404 and b"HTTP 404" in result.stderr:
            return None
        raise CodingError("GitHub operation failed; inspect GitHub before retrying.")
    if len(result.stdout) > 2_000_000:
        raise CodingError("GitHub response exceeds the supported size.")
    return result.stdout


def _git(root, *args):
    output = _run(["git", "-C", str(root), *args], timeout=30)
    return output.decode("utf-8", errors="strict").strip()


def _api(endpoint, *, method="GET", body=None, allow_404=False):
    argv = ["gh", "api", "--hostname", "github.com"]
    if method != "GET":
        argv.extend(["--method", method, "--input", "-"])
    argv.append(endpoint)
    encoded = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    raw = _run(argv, input_data=encoded, allow_404=allow_404)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise CodingError("GitHub returned an invalid response; no further write was attempted.") from exc


def _check_remote(root):
    remote = _git(root, "remote", "get-url", "origin")
    ssh = re.fullmatch(r"git@github\.com:([^/]+)/([^/]+?)(?:\.git)?", remote)
    parsed = urlsplit(remote)
    if ssh:
        owner, repo = ssh.groups()
    elif (parsed.scheme == "https" and parsed.hostname == "github.com"
          and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment):
        owner, separator, repo = parsed.path.strip("/").partition("/")
        if not separator:
            raise CodingError("The origin remote does not identify the expected GitHub repository.")
        repo = repo.removesuffix(".git")
    else:
        raise CodingError("Only a credential-free GitHub.com origin remote is supported.")
    if f"{owner}/{repo}".casefold() != REPO.casefold():
        raise CodingError("The checkout origin does not match the configured My AI Agent repository.")


def github_status(*, root=ROOT):
    """Return whether local GitHub CLI auth can read and write this repository."""
    try:
        _check_remote(root)
        repository = _api(f"repos/{REPO}")
    except CodingError as exc:
        message = str(exc)
        if "GitHub operation" in message:
            return {"connected": False, "can_write": False,
                    "message": "Sign in with GitHub CLI (`gh auth login`) and grant repository contents and pull-request write access."}
        return {"connected": False, "can_write": False, "message": message}
    permissions = repository.get("permissions") if isinstance(repository, dict) else None
    can_write = isinstance(permissions, dict) and permissions.get("push") is True
    return {
        "connected": True,
        "can_write": can_write,
        "repository": REPO,
        "message": ("GitHub read/write access detected." if can_write else
                    "GitHub is connected, but repository write access was not confirmed."),
    }


def _latest_checks(record):
    return next((entry.get("checks") for entry in reversed(record["history"])
                 if isinstance(entry.get("checks"), dict)), None)


def _changed_paths(original, candidate):
    return sorted(path for path in original.keys() | candidate.keys()
                  if original.get(path) != candidate.get(path))


def _create_blob(path, content):
    return _api(f"repos/{REPO}/git/blobs", method="POST", body={
        "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        "encoding": "base64",
    })["sha"]


def _tree_modes(root, revision):
    tree = _api(f"repos/{REPO}/git/commits/{revision}")["tree"]["sha"]
    response = _api(f"repos/{REPO}/git/trees/{tree}?recursive=1")
    if response.get("truncated"):
        raise CodingError("GitHub source tree is too large to verify file modes.")
    return tree, {entry["path"]: entry["mode"] for entry in response.get("tree", [])
                  if entry.get("type") == "blob"}


def _create_tree(tree_sha, modes, original, candidate):
    entries = []
    for path in _changed_paths(original, candidate):
        if not allowed_source(path) or path == "scripts/check.py":
            raise CodingError("Checkpoint includes a protected or unsupported path.")
        content = candidate.get(path)
        if content is None:
            entries.append({"path": path, "mode": modes.get(path, "100644"),
                            "type": "blob", "sha": None})
        else:
            entries.append({"path": path, "mode": modes.get(path, "100644"),
                            "type": "blob", "sha": _create_blob(path, content)})
    if not entries:
        raise CodingError("Checkpoint has no changes to publish.")
    return _api(f"repos/{REPO}/git/trees", method="POST", body={
        "base_tree": tree_sha, "tree": entries,
    })


def publish_checkpoint(identifier, approved, title, body, *, store=None, root=ROOT):
    """Create one reviewable PR branch; the model never receives GitHub credentials."""
    if approved is not True:
        raise CodingError("Explicit GitHub publication approval is required.")
    if (not isinstance(title, str) or not title.strip() or len(title.strip()) > MAX_TITLE
            or "\0" in title):
        raise CodingError("Enter a pull-request title of 1–120 characters.")
    if not isinstance(body, str) or len(body) > MAX_BODY or "\0" in body:
        raise CodingError("Pull-request description exceeds the supported limit.")
    headings = tuple(re.findall(r"(?m)^## .+$", body))
    if headings != PR_HEADINGS:
        raise CodingError("Keep the repository pull-request template headings in order: Issue, Changes, Verification.")

    store = store if store is not None else CheckpointStore()
    record = store.read(identifier)
    if record.get("apply_state", "not_applied") != "not_applied":
        raise CodingError("Revert or resolve the locally applied patch before publishing.")
    revision, original = committed_source(root, revision=record["revision"])
    if _git(root, "rev-parse", "HEAD") != revision:
        raise CodingError("The checkout has moved from this checkpoint's base commit.")
    if _git(root, "status", "--porcelain=v1", "--untracked-files=all"):
        raise CodingError("The checkout must be clean before publishing a checkpoint.")
    _check_remote(root)

    candidate = verified_snapshot(record["files"])
    checks = _latest_checks(record)
    if not isinstance(checks, dict) or checks.get("exit_code") != 0:
        raise CodingError("GitHub publication requires passing standard repository checks.")
    logged = record_development_log(original, candidate, revision, identifier, checks)
    if logged != candidate:
        raise CodingError("The development log was prepared. Reload and review the updated patch before publishing.")
    changed = _changed_paths(original, candidate)
    if DEVELOPMENT_LOG not in changed or "scripts/check.py" in changed:
        raise CodingError("A reviewed development-log entry is required and the standard check runner is protected.")

    status = github_status(root=root)
    if not status["connected"] or not status["can_write"]:
        raise CodingError(status["message"])
    repository = _api(f"repos/{REPO}")
    base = repository.get("default_branch") if isinstance(repository, dict) else None
    if not isinstance(base, str) or not re.fullmatch(r"[A-Za-z0-9._/-]{1,100}", base) or ".." in base:
        raise CodingError("GitHub did not report a safe default branch.")
    branch_info = _api(f"repos/{REPO}/branches/{quote(base, safe='')}")
    if branch_info["commit"]["sha"] != revision:
        raise CodingError("The checkpoint is not based on the current GitHub default branch. Update the checkout and generate a fresh patch.")

    branch = BRANCH_PREFIX + identifier
    existing = _api(f"repos/{REPO}/git/ref/heads/{branch}", allow_404=True)
    if existing is not None:
        raise CodingError("A GitHub branch already exists for this checkpoint. Inspect it before retrying.")

    tree_sha, modes = _tree_modes(root, revision)
    tree = _create_tree(tree_sha, modes, original, candidate)
    commit = _api(f"repos/{REPO}/git/commits", method="POST", body={
        "message": title.strip(), "tree": tree["sha"], "parents": [revision],
    })
    _api(f"repos/{REPO}/git/refs", method="POST", body={
        "ref": f"refs/heads/{branch}", "sha": commit["sha"],
    })
    pr = _api(f"repos/{REPO}/pulls", method="POST", body={
        "title": title.strip(), "head": branch, "base": base, "body": body,
    })
    url = pr.get("html_url") if isinstance(pr, dict) else None
    if not isinstance(url, str) or not url.startswith(f"https://github.com/{REPO}/pull/"):
        raise CodingError("GitHub created the branch, but its pull-request URL could not be verified; inspect the branch before retrying.")

    updated = record_development_log(original, candidate, revision, identifier, checks,
                                     review_url=url)
    if updated != candidate:
        try:
            log_blob = _create_blob(DEVELOPMENT_LOG, updated[DEVELOPMENT_LOG])
            update_tree = _api(f"repos/{REPO}/git/trees", method="POST", body={
                "base_tree": tree["sha"],
                "tree": [{"path": DEVELOPMENT_LOG, "mode": "100644",
                          "type": "blob", "sha": log_blob}],
            })
            update_commit = _api(f"repos/{REPO}/git/commits", method="POST", body={
                "message": "Record GitHub review for coding checkpoint",
                "tree": update_tree["sha"], "parents": [commit["sha"]],
            })
            _api(f"repos/{REPO}/git/refs/heads/{branch}", method="PATCH", body={
                "sha": update_commit["sha"], "force": False,
            })
            store.save(identifier, record["issue"], revision, updated, record["history"],
                       task_digest=record.get("task_digest", ""))
        except CodingError:
            return {"status": "created", "url": url, "branch": branch,
                    "development_log_updated": False,
                    "message": "Pull request created. The PR link could not be added to the development log; inspect the PR before retrying."}
    return {"status": "created", "url": url, "branch": branch,
            "development_log_updated": True,
            "message": "Pull request created with the reviewed change and development-log record."}
