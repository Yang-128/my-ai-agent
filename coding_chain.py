"""Bounded, explicitly authorized free-model continuation for the coding runner."""
import hashlib
import uuid

from coding_agent import MAX_REQUESTS, PROVIDER, MODEL, run_issue
from coding_checkpoints import CheckpointStore
from terminal_runner import CodingError, CodingCancelled, committed_source

SUPPORTED = ("gemini", "groq", "openrouter")
MAX_STAGES = 3


def free_candidates(provider):
    """Only enabled, credentialed providers with published free tool-capable models."""
    from providers import discover_free_models, provider_enabled, provider_key
    if provider not in SUPPORTED or not provider_enabled(provider) or not provider_key(provider):
        return []
    models = discover_free_models(provider)
    return [
        {"provider": provider, "model": m["id"], "name": m.get("name", m["id"]),
         "context_length": m.get("context_length", 0)}
        for m in models if m.get("capabilities", {}).get("tools")
        and (m.get("free_tier") is True or m.get("free") is True)
        and (provider != "openrouter" or m["id"].endswith(":free"))
        # Require sufficient advertised context for the bounded stage.
        and (m.get("context_length") or 0) >= 65536
    ]


def catalog():
    models, unavailable = [], []
    for provider in SUPPORTED:
        try:
            models.extend(free_candidates(provider))
        except Exception:
            unavailable.append(provider)
    return {"models": models, "unavailable": unavailable}


def authorize(selection):
    """Revalidate exact provider/model immediately before each dispatch."""
    provider, model = selection["provider"], selection["model"]
    if not any(m["model"] == model for m in free_candidates(provider)):
        raise CodingError("Selected model is not currently verified as free, available and tool-capable.")


def model_interval(provider, model):
    # The free plan can vary by model; conservative fallback where limits are unknown.
    from storage import get_daily_usage
    from storage import get_gemini_limits
    for row in get_daily_usage():
        if row["provider"] == provider and row["model"] == model:
            if row.get("rpd_limit") and row.get("requests_remaining") == 0:
                raise CodingError("Local accounting indicates exhausted request quota.")
            if row.get("rpm_limit"):
                return max(5.5, 65 / row["rpm_limit"])
    if provider == "gemini":
        limits = get_gemini_limits(model)
        if limits and limits.get("rpm"):
            return max(5.5, 65 / limits["rpm"])
    return 13.0


def request_budget_for(provider, model):
    """Bound a stage by the remaining known daily request allowance."""
    from storage import get_daily_usage, get_gemini_limits

    reference = get_gemini_limits(model) if provider == "gemini" else None
    limit = reference.get("rpd") if reference else None
    remaining = None
    for row in get_daily_usage():
        if row["provider"] != provider or row["model"] != model:
            continue
        if row.get("rpd_limit") is not None:
            limit = row["rpd_limit"]
        if row.get("requests_remaining") is not None:
            remaining = row["requests_remaining"]
        elif row.get("rpd_used") is not None and limit is not None:
            remaining = max(0, limit - row["rpd_used"])
        break
    if remaining is None:
        remaining = limit
    return min(MAX_REQUESTS, max(0, int(remaining))) if remaining is not None else MAX_REQUESTS


def client_for(provider):
    from providers import get_provider_client
    # Prevent implicit SDK retries (all attempts belong to our bounded stage).
    return get_provider_client(provider).with_options(max_retries=0, timeout=45)


def run_chain(number, stop, emit, selections=None, checkpoint_id=None, *,
              task_request="", store=None, source=committed_source, stage=run_issue,
              validate=authorize, interval_for=model_interval, budget_for=request_budget_for,
              client=client_for):
    """Each stage starts fresh model context, but restores the same verified source."""
    if type(number) is not int or number < 0:
        raise CodingError("Invalid issue or prompt-task reference.")
    if not isinstance(task_request, str) or len(task_request) > 8_000:
        raise CodingError("Change request must be 8,000 characters or fewer.")
    task_request = task_request.strip()
    if number == 0 and not task_request:
        raise CodingError("Enter a change request.")
    task_digest = hashlib.sha256(task_request.encode("utf-8")).hexdigest() if task_request else ""
    store = store if store is not None else CheckpointStore()
    selections = selections or [{"provider": PROVIDER, "model": MODEL}]
    if len(selections) > MAX_STAGES or len({(s["provider"], s["model"]) for s in selections}) != len(selections):
        raise CodingError("Select up to three distinct coding models.")
    if any(s["provider"] not in SUPPORTED for s in selections):
        raise CodingError("Unsupported coding provider.")
    revision, original = source()
    identifier = checkpoint_id or uuid.uuid4().hex
    current = original
    history = []
    if checkpoint_id:
        record = store.read(checkpoint_id)
        if (record["issue"] != number or record["revision"] != revision
                or record.get("task_digest", "") != task_digest):
            raise CodingError("Checkpoint request, issue or base commit does not match this task and checkout.")
        if record.get("apply_state", "not_applied") != "not_applied":
            raise CodingError("This checkpoint's patch is applied or needs recovery; revert it before resuming.")
        current = record["files"]
        history = record["history"]
    emit("checkpoint", {"id": identifier, "issue": number, "source_commit": revision})
    last = None
    for index, selection in enumerate(selections):
        if stop.is_set():
            raise CodingCancelled("Coding run cancelled.")
        provider, model = selection["provider"], selection["model"]
        try:
            # Recheck the current published free listing, even for the default.
            validate(selection)
            interval = interval_for(provider, model)
            request_budget = budget_for(provider, model)
            if type(request_budget) is not int or request_budget < 0:
                raise CodingError("Provider daily request allowance is invalid.")
            if request_budget == 0:
                raise CodingError("No verified requests remain for this model today.")
        except Exception as error:
            detail = str(error) if isinstance(error, CodingError) else "free eligibility or quota could not be confirmed"
            emit("status", {"message": f"Skipping {provider}/{model}: {detail}.",
                            "type": type(error).__name__})
            continue
        emit("status", {"message": f"Stage {index + 1}/{len(selections)}: {provider}/{model}; "
                                   f"up to {request_budget} inference attempts by local daily quota accounting."})
        stage_history = list(history)

        def save_stage(rev, files, progress):
            nonlocal current, history
            if rev != revision:
                raise CodingError("Stage source commit changed.")
            store.save(identifier, number, revision, files, stage_history + [progress],
                       task_digest=task_digest)
            current = files
            history = (stage_history + [progress])[-12:]
            emit("checkpoint", {"id": identifier, "changed_paths": progress.get("changed_paths", []),
                                "model": model, "reason": progress.get("reason")})

        result = stage(number, stop, emit, source=lambda: (revision, original),
                       initial=current if history else None, handoff=history[-3:] if history else None,
                       provider=provider, model=model, interval=interval,
                       task_request=task_request, max_requests=request_budget,
                       client_factory=lambda: client(provider), checkpoint=save_stage)
        last = result
        if result["status"] == "review":
            break
        emit("status", {"message": "Stage incomplete; retaining checkpoint for the next authorized model."})
    if last is None:
        raise CodingError("No selected model passed free-eligibility and quota checks. Load the free-model catalog and select an available model.")
    return {**last, "checkpoint_id": identifier, "stages": history[-12:],
            "message": f"{last['status']} — {last.get('reason', '')}"}
