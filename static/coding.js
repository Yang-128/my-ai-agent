"use strict";
const byId = id => document.getElementById(id);
let runId = null, patch = "", pollTimer = null, sourceCommit = "";
let activeToken = "";
let currentCheckpointId = "", applyState = "not_applied";
let githubCanWrite = false, githubChecksPassed = false;
let catalogModels = [];
let checkpoints = [];
async function api(path, method = "GET", body) {
  const headers = {"X-Coding-Token": activeToken};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(path, {method, headers, cache: "no-store",
    ...(body !== undefined ? {body: JSON.stringify(body)} : {})});
  if (!response.ok) {
    let error = {};
    try { error = await response.json(); } catch (_) {}
    throw new Error(typeof error.detail === "string" ? error.detail : "Request failed: " + response.status);
  }
  return response.json();
}
function busy(value) {
  byId("start").disabled = value;
  byId("request").disabled = value;
  byId("pilot-request").disabled = value;
  for (const id of ["external-sessions", "external-export", "external-import", "external-files", "external-focus", "external-profile", "external-scope", "external-manual", "external-provider", "external-response", "external-export-approved", "external-import-approved"]) byId(id).disabled = value;
  byId("stop").disabled = !value;
  byId("token").disabled = value;
  byId("issue").disabled = value;
  byId("approved").disabled = value;
  for (const id of ["discover", "checkpoint", "model-1", "model-2", "model-3"]) byId(id).disabled = value;
  byId("delete-checkpoint").disabled = value || !byId("checkpoint").value;
  byId("saved-patch").disabled = value || !byId("checkpoint").value;
  byId("apply-approved").disabled = value || applyState !== "not_applied";
  byId("apply-patch").disabled = value || applyState !== "not_applied" || !byId("apply-approved").checked;
  byId("revert-patch").disabled = value || !["applied", "applying"].includes(applyState);
  for (const id of ["github-status-check", "github-title", "github-body", "github-approved"]) byId(id).disabled = value;
  byId("github-publish").disabled = value || !githubCanWrite || applyState !== "not_applied" ||
    !githubChecksPassed || !byId("github-approved").checked || !patch || !byId("github-title").value.trim();
}
function updateApplyControls() {
  const visible = Boolean(patch && currentCheckpointId);
  byId("apply-approval-line").hidden = !visible || applyState !== "not_applied";
  byId("apply-patch").hidden = !visible || applyState !== "not_applied";
  byId("revert-patch").hidden = !visible || !["applied", "applying"].includes(applyState);
  byId("github-publish").hidden = !visible || applyState !== "not_applied";
  byId("github-status-check").disabled = !visible;
  byId("github-title").disabled = !visible;
  byId("github-body").disabled = !visible;
  byId("github-approved").disabled = !visible;
  byId("github-publish").disabled = !visible || !githubCanWrite || applyState !== "not_applied" ||
    !githubChecksPassed || !byId("github-approved").checked || !byId("github-title").value.trim();
  if (visible && !githubChecksPassed) {
    byId("github-status").textContent = "GitHub publishing is available only after standard repository checks pass.";
  }
  byId("apply-status").textContent = applyState === "applied" ?
    "Patch applied to the current checkout. Revert is available while it remains unchanged." :
    applyState === "applying" ? "Patch application needs recovery; verify the checkout before continuing." :
    applyState === "reverting" ? "Patch reversion needs recovery; verify the checkout before continuing." : "";
  busy(runId && byId("stop").disabled === false);
}
function setGithubDraft(summary, changedPaths, checks) {
  const prompt = byId("request").value.trim();
  const firstLine = prompt.split(/\r?\n/).map(line => line.trim()).find(Boolean);
  const title = (firstLine || summary || "Reviewed coding change").replace(/\s+/g, " ").slice(0, 120);
  byId("github-title").value = title;
  const validation = checks?.exit_code === 0 ? "Standard repository checks passed." :
    checks?.exit_code !== undefined ? "Standard repository checks failed; GitHub publishing will be blocked." :
      "Standard repository check result is unavailable.";
  byId("github-body").value =
    "## Issue\n\n- " + (byId("issue").value.trim() ?
      "Related issue: #" + byId("issue").value.trim() :
      "Prompt-only request; no issue was linked.") +
    "\n- Parent roadmap: add the applicable parent issue when known.\n\n## Changes\n\n" +
    (summary || "Reviewed coding checkpoint.") +
    "\n\nChanged paths:\n" + ((changedPaths || []).map(path => "- `" + path + "`").join("\n") || "- No paths reported") +
    "\n\nData or permissions impact: not assessed automatically; review changed paths before merging.\n\n## Verification\n\n" +
    "- `python scripts/check.py` — " + validation +
    "\n- Manual/live checks (including provider and deployment behavior): not run in the isolated worker.";
  byId("github-approved").checked = false;
  byId("github-result").textContent = "";
  byId("github-url").hidden = true;
  byId("github-url").removeAttribute("href");
  githubCanWrite = false;
  githubChecksPassed = checks?.exit_code === 0;
  if (!githubChecksPassed) {
    byId("github-status").textContent = checks?.exit_code !== undefined ?
      "GitHub publishing requires passing standard repository checks." :
      "GitHub publishing is unavailable until standard repository checks pass.";
  }
  updateApplyControls();
}
function downloadPatchFile(content, commit) {
  const url = URL.createObjectURL(new Blob([content], {type: "text/plain;charset=utf-8"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = "issue-fix-" + commit.slice(0, 12) + ".patch";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function selectedModels() {
  return ["model-1", "model-2", "model-3"].map(id => byId(id).value)
    .filter(Boolean).map(value => catalogModels[Number(value)]);
}
function fillCheckpoints(items, selected = "") {
  checkpoints = items;
  const select = byId("checkpoint");
  select.replaceChildren(new Option("New coding session", ""));
  for (const item of items) select.add(new Option(
    (item.issue ? "Issue #" + item.issue : "Prompt request") + (item.has_request ? " · re-enter request to resume" : "") +
      (item.apply_state === "applied" ? " · applied" : "") +
      " — " + (item.last_model || "saved") + " — base " + item.revision.slice(0, 8) + " — " + item.id.slice(0, 8), item.id));
  select.value = selected;
  byId("delete-checkpoint").disabled = !select.value;
  byId("saved-patch").disabled = !select.value;
}
async function refreshCheckpoints(selected = "") {
  const result = await api("/api/coding/checkpoints");
  fillCheckpoints(result.checkpoints || [], selected);
}
byId("checkpoint").addEventListener("change", () => {
  const record = checkpoints.find(c => c.id === byId("checkpoint").value);
  if (record && record.issue) byId("issue").value = record.issue;
  byId("delete-checkpoint").disabled = !record;
  byId("saved-patch").disabled = !record;
  patch = ""; sourceCommit = ""; byId("review").hidden = true;
  currentCheckpointId = ""; applyState = "not_applied"; byId("apply-approved").checked = false;
  updateApplyControls();
  byId("approved").checked = false;
  if (record?.has_request) byId("status").textContent = "Re-enter the exact same change request to resume this checkpoint.";
});
byId("discover").addEventListener("click", async () => {
  activeToken = byId("token").value.trim();
  byId("discover").disabled = true;
  try {
    await refreshCheckpoints();
    const result = await api("/api/coding/catalog");
    catalogModels = result.models || [];
    for (const id of ["model-1", "model-2", "model-3"]) {
      const select = byId(id);
      select.replaceChildren(new Option(id === "model-1" ? "Choose a verified first model" : "None", ""));
      catalogModels.forEach((m, i) => {
        const context = m.context_length ?
          " · " + Math.round(m.context_length / 1000) + "K context" : " · context unknown";
        select.add(new Option(m.provider + " / " + m.name + " (" + m.model + ")" + context, String(i)));
      });
    }
    const preferred = catalogModels.findIndex(m => m.provider === "gemini" &&
      /gemini[- ]?4[- ]?hydrogen/i.test(m.model + " " + m.name));
    const largestGemini = catalogModels.map((m, i) => ({m, i}))
      .filter(({m}) => m.provider === "gemini")
      .sort((a, b) => (b.m.context_length || 0) - (a.m.context_length || 0))[0];
    if (preferred >= 0) byId("model-1").value = String(preferred);
    else if (largestGemini) byId("model-1").value = String(largestGemini.i);
    else if (catalogModels.length) byId("model-1").value = "0";
    byId("models").hidden = false;
    byId("approved").checked = false;
    byId("status").textContent = "Loaded " + catalogModels.length + " free-listed coding models. " +
      (preferred >= 0 ? "Gemini 4 Hydrogen is selected when listed." :
        largestGemini ? "The largest-context eligible Gemini model is selected; Hydrogen was not listed." :
        "No eligible Gemini model was listed.") +
      ((result.unavailable || []).length ? " Discovery unavailable: " + result.unavailable.join(", ") + "." : "");
  } catch (error) { byId("status").textContent = error.message; }
  finally { byId("discover").disabled = false; }
});
byId("delete-checkpoint").addEventListener("click", async () => {
  const id = byId("checkpoint").value;
  if (!id || !confirm("Delete this saved coding checkpoint?")) return;
  try {
    await api("/api/coding/checkpoints/" + encodeURIComponent(id), "DELETE");
    await refreshCheckpoints();
  } catch (error) { byId("status").textContent = error.message; }
});
for (const id of ["model-1", "model-2", "model-3"]) byId(id).addEventListener("change", () => {
  byId("approved").checked = false;
});
async function poll() {
  try {
    const run = await api("/api/coding/" + encodeURIComponent(runId));
    byId("activity").textContent = run.events.map(e =>
      e.kind.toUpperCase() + " " + JSON.stringify(e.data)).join("\n\n");
    byId("activity").scrollTop = byId("activity").scrollHeight;
    if (run.status === "running") {
      byId("status").textContent = run.prompted ? "Working on your change request…" :
        "Working on issue #" + run.issue + "…";
      pollTimer = setTimeout(poll, 1500);
      return;
    }
    busy(false);
    const result = run.result || {};
    byId("approved").checked = false;
    byId("status").textContent = result.message || ("Run ended: " + run.status + (result.reason ? " — " + result.reason : ""));
    if (result.checkpoint_id) {
      try { await refreshCheckpoints(result.checkpoint_id); } catch (_) { /* Saved checkpoint remains on disk. */ }
    }
    patch = result.patch || "";
    sourceCommit = result.source_commit || "";
    currentCheckpointId = result.checkpoint_id || "";
    applyState = "not_applied";
    byId("apply-approved").checked = false;
    byId("review").hidden = !patch;
    updateApplyControls();
    if (patch) {
      setGithubDraft(result.summary, result.changed_paths, result.checks);
      byId("result").textContent = (run.status === "review" ? "Standard checks returned exit code 0. Review before applying." :
        run.status === "partial_review" ? "Partial patch: standard checks passed, but the issue is not confirmed complete." :
        "Standard checks did not pass; this is an unverified proposed patch.") + "\n" + (result.summary || "");
      byId("commit").textContent = "Source commit: " + sourceCommit;
      byId("patch").textContent = patch;
    }
  } catch (error) {
    byId("status").textContent = "Polling interrupted: " + error.message + ". Retrying; the run may still be active.";
    pollTimer = setTimeout(poll, 4000);
  }
}
byId("start").addEventListener("click", async () => {
  const rawIssue = byId("issue").value.trim();
  const issue = rawIssue ? Number(rawIssue) : null;
  const request = byId("request").value.trim();
  if ((!request && issue === null) ||
      (issue !== null && (!Number.isInteger(issue) || issue < 1 || issue > 1000000)) ||
      (request && (!byId("model-1").value || !selectedModels().length)) ||
      !byId("approved").checked) {
    byId("status").textContent = request && !byId("model-1").value ?
      "Load the free-model catalog and select a verified first model for a prompt task." :
      "Enter a change request or issue number, then approve the workspace and data sharing.";
    return;
  }
  activeToken = byId("token").value.trim();
  clearTimeout(pollTimer);
  byId("review").hidden = true;
  byId("activity").textContent = "";
  busy(true);
  try {
    let models = selectedModels();
    if (!request && !byId("model-1").value && models.length) {
      const primary = catalogModels.find(m => m.provider === "gemini" && m.model === "gemini-3.5-flash-lite");
      if (!primary) throw new Error("Select an explicit first model before adding fallbacks.");
      models = [primary, ...models];
    }
    const keys = models.map(m => m.provider + "/" + m.model);
    if (new Set(keys).size !== keys.length) throw new Error("Choose distinct models.");
    const run = await api("/api/coding/start", "POST", {
      issue, request, approved: true, models: models.map(({provider, model}) => ({provider, model})),
      checkpoint_id: byId("checkpoint").value || null
    });
    byId("apply-approved").addEventListener("change", () => {
      byId("apply-patch").disabled = !byId("apply-approved").checked || applyState !== "not_applied";
    });
    byId("apply-patch").addEventListener("click", async () => {
      if (!currentCheckpointId || !byId("apply-approved").checked ||
          !confirm("Apply this reviewed patch to the clean current checkout?")) return;
      byId("apply-patch").disabled = true;
      try {
        const result = await api("/api/coding/checkpoints/" + encodeURIComponent(currentCheckpointId) + "/apply",
          "POST", {approved: true});
        applyState = result.apply_state;
        byId("apply-approved").checked = false;
        updateApplyControls();
        byId("apply-status").textContent = "Patch applied to the current checkout. Restart the app if it does not reload automatically.";
        await refreshCheckpoints(currentCheckpointId);
      } catch (error) {
        byId("apply-status").textContent = error.message;
        if (error.message.includes("development log was added")) {
          try {
            const prepared = await api("/api/coding/checkpoints/" +
              encodeURIComponent(currentCheckpointId) + "/patch");
            patch = prepared.patch || "";
            setGithubDraft(prepared.summary, prepared.changed_paths, prepared.checks);
            byId("patch").textContent = patch;
            byId("commit").textContent = "Source commit: " + prepared.source_commit;
            byId("result").textContent = "Development log added. Review the refreshed patch before applying.";
          } catch (reloadError) {
            byId("apply-status").textContent += " " + reloadError.message;
          }
        }
        byId("apply-patch").disabled = !byId("apply-approved").checked;
      }
    });
    byId("revert-patch").addEventListener("click", async () => {
      if (!currentCheckpointId || !confirm("Revert this patch? This succeeds only if the checkout still exactly matches it.")) return;
      byId("revert-patch").disabled = true;
      try {
        const result = await api("/api/coding/checkpoints/" + encodeURIComponent(currentCheckpointId) + "/revert",
          "POST", {approved: true});
        applyState = result.apply_state;
        updateApplyControls();
        byId("apply-status").textContent = "Patch reverted; the checkout is back at its original state.";
        await refreshCheckpoints(currentCheckpointId);
      } catch (error) {
        byId("apply-status").textContent = error.message;
        byId("revert-patch").disabled = false;
      }
    });
    runId = run.run_id;
    poll();
  } catch (error) {
    byId("status").textContent = error.message;
    busy(false);
  }
});
byId("github-status-check").addEventListener("click", async () => {
  activeToken = byId("token").value.trim();
  byId("github-status-check").disabled = true;
  byId("github-status").textContent = "Checking local GitHub CLI access…";
  try {
    const result = await api("/api/coding/github/status");
    githubCanWrite = result.can_write === true;
    byId("github-status").textContent = result.message;
    updateApplyControls();
  } catch (error) {
    githubCanWrite = false;
    byId("github-status").textContent = error.message;
    updateApplyControls();
  } finally { byId("github-status-check").disabled = false; }
});
byId("github-approved").addEventListener("change", updateApplyControls);
byId("github-title").addEventListener("input", updateApplyControls);
byId("github-publish").addEventListener("click", async () => {
  const title = byId("github-title").value.trim();
  const body = byId("github-body").value;
  if (!currentCheckpointId || !patch || !githubCanWrite || !githubChecksPassed || !byId("github-approved").checked ||
      !confirm("Create a GitHub branch and pull request with this reviewed patch?\n\n" + title)) return;
  activeToken = byId("token").value.trim();
  byId("github-publish").disabled = true;
  byId("github-result").textContent = "Preparing the reviewed GitHub branch and pull request…";
  try {
    const result = await api("/api/coding/checkpoints/" + encodeURIComponent(currentCheckpointId) + "/github",
      "POST", {approved: true, title, body});
    if (result.status === "needs_review") {
      patch = result.patch || "";
      sourceCommit = result.source_commit || sourceCommit;
      setGithubDraft(result.summary, result.changed_paths, result.checks);
      byId("patch").textContent = patch;
      byId("commit").textContent = "Source commit: " + sourceCommit;
      byId("result").textContent = result.message;
      byId("github-approved").checked = false;
      byId("github-result").textContent = "The change log was added. Review the refreshed patch before authorizing publication.";
      updateApplyControls();
      return;
    }
    byId("github-approved").checked = false;
    byId("github-result").textContent = result.message;
    const link = byId("github-url");
    link.href = result.url;
    link.textContent = result.url;
    link.hidden = false;
    await refreshCheckpoints(currentCheckpointId);
  } catch (error) {
    byId("github-result").textContent = error.message;
  } finally { updateApplyControls(); }
});
byId("pilot-request").addEventListener("click", () => {
  byId("request").value = [
    "Make one coherent, reviewable product change that:",
    "1. Gives the interface a fresh, polished visual design.",
    "2. Adds a home dashboard extension with current weather and my existing Google Calendar plans.",
    "3. Adds meal-entry text boxes that keep my meals across logins and show editable per-meal and daily calorie estimates.",
    "4. Adds a full-screen focus timer: let me enter tasks and durations, use authorized calendar events/tasks to suggest a schedule, and provide task links and start controls.",
    "Use one plan and one implementation run for all four goals. Reuse existing architecture, request only the permissions/integrations needed, explain unavailable services without inventing data, add focused tests, and return a previewable patch. Do not apply changes automatically."
  ].join("\n");
  byId("request").focus();
});
byId("stop").addEventListener("click", async () => {
  if (!runId) return;
  try {
    await api("/api/coding/" + encodeURIComponent(runId) + "/stop", "POST", {});
    byId("status").textContent = "Cancellation requested; waiting for current operation to stop.";
  } catch (error) { byId("status").textContent = error.message; }
});
byId("saved-patch").addEventListener("click", async () => {
  if (externalBusy) return;
  const identifier = byId("checkpoint").value;
  if (!identifier) return;
  activeToken = byId("token").value.trim();
  lockExternal(true);
  try {
    const result = await api("/api/coding/checkpoints/" + encodeURIComponent(identifier) + "/patch");
    patch = result.patch || "";
    sourceCommit = result.source_commit || "";
    currentCheckpointId = result.checkpoint_id || identifier;
    applyState = result.apply_state || "not_applied";
    byId("apply-approved").checked = false;
    byId("review").hidden = !patch;
    if (patch) setGithubDraft(result.summary, result.changed_paths, result.checks);
    updateApplyControls();
    byId("result").textContent = result.checks?.exit_code === 0 ?
      "Standard checks passed. Review before applying." : "Saved proposed changes are not verified.";
    byId("commit").textContent = "Source commit: " + sourceCommit;
    byId("patch").textContent = patch;
    showExternalReport(result.summary, result.checks);
    showIssueRoadmap(result.issue_progress, result.checks?.exit_code === 0);
    if (patch) {
      downloadPatchFile(patch, sourceCommit);
      byId("external-status").textContent = "Latest cumulative patch retrieved.";
    } else {
      byId("external-status").textContent = "This checkpoint contains no proposed changes. Select the session with development progress.";
    }
  } catch (error) {
    byId("external-status").textContent = error.message;
  } finally { lockExternal(false); }
});
byId("download").addEventListener("click", async () => {
  if (!patch || !currentCheckpointId) return;
  activeToken = byId("token").value.trim();
  try {
    const prepared = await api("/api/coding/checkpoints/" +
      encodeURIComponent(currentCheckpointId) + "/patch");
    patch = prepared.patch || "";
    sourceCommit = prepared.source_commit || sourceCommit;
    byId("patch").textContent = patch;
    byId("commit").textContent = "Source commit: " + sourceCommit;
    downloadPatchFile(patch, sourceCommit);
  } catch (error) {
    byId("apply-status").textContent = error.message;
  }
});

let externalBusy = false;
function lockExternal(value) {
  externalBusy = value;
  busy(value);
  byId("stop").disabled = true;
}
function externalIssue() {
  const issue = Number(byId("issue").value);
  if (!Number.isInteger(issue) || issue < 1 || issue > 1000000) throw new Error("Enter a valid issue number.");
  activeToken = byId("token").value.trim();
  return issue;
}
function showIssueRoadmap(roadmap, checksPassed) {
  const section = byId("external-roadmap");
  section.hidden = !roadmap;
  if (!roadmap) return;
  const current = (roadmap.items || []).find(item => item.id === roadmap.current_id);
  byId("external-current-task").textContent = "Current / next task: " + roadmap.current_task;
  const count = roadmap.reported_done || 0;
  const total = roadmap.total || 0;
  byId("external-coverage").textContent = count + " / " + total + " requirements reported complete (not independently verified)" +
    (checksPassed ? " · Standard checks passed" : "");
  const bar = byId("external-coverage-bar");
  bar.max = Math.max(1, total);
  bar.value = count;
  bar.hidden = !total;
  const list = byId("external-roadmap-items");
  list.replaceChildren();
  for (const item of roadmap.items || []) {
    const li = document.createElement("li");
    const label = item.status === "reported_done" ? "Reported complete" :
      item.status === "blocked" ? "Blocked" : item.status === "pending" ? "Pending" : "Not yet reported";
    li.textContent = (item === current ? "CURRENT — " : "") + label + " · " + item.text;
    if (item.evidence) {
      const evidence = document.createElement("p");
      evidence.textContent = item.evidence;
      li.appendChild(evidence);
    }
    list.appendChild(li);
  }
}
function showSavedRoadmap() {
  const saved = checkpoints.find(c => c.id === byId("checkpoint").value);
  showIssueRoadmap(saved?.issue_progress, saved?.checks_passed);
}
function showExternalReport(summary, checks) {
  const details = byId("external-details");
  details.open = false;
  details.hidden = !summary && !checks;
  byId("external-summary").textContent = summary || "";
  byId("external-summary").hidden = !summary;
  byId("external-checks").hidden = !checks;
  byId("external-checks").textContent = checks ? JSON.stringify(checks, null, 2) : "";
}
function externalNextStatus(result) {
  if (result.status === "checks_failed" || (result.checks && result.checks.exit_code !== 0))
    return "Checks failed. Generate latest prompt to repair this session.";
  if (result.status === "untested")
    return "Checks could not finish. Review test details before continuing.";
  if (result.checks?.exit_code === 0 && result.issue_progress?.total > 0 &&
      result.issue_progress.reported_done === result.issue_progress.total)
    return "All requirements reported complete. Review the patch and verify the feature before publication.";
  if (result.status === "no_changes")
    return "No edits this round. Generate latest prompt to continue with updated context.";
  if (result.status === "partial_review" && result.checks?.exit_code === 0)
    return "Checks passed. Generate latest prompt to continue.";
  return "Review the development report before continuing.";
}
function clearExternalPrompt() {
  byId("external-prompt").value = "";
  byId("external-copy").disabled = true;
  byId("external-version").textContent = "";
  byId("external-import-approved").checked = false;
}
byId("external-manual").addEventListener("change", () => {
  byId("external-files").readOnly = !byId("external-manual").checked;
});
byId("checkpoint").addEventListener("change", () => { clearExternalPrompt(); showSavedRoadmap(); });
byId("issue").addEventListener("change", () => { clearExternalPrompt(); showIssueRoadmap(null); });
byId("external-sessions").addEventListener("click", async () => {
  if (externalBusy) return;
  activeToken = byId("token").value.trim();
  lockExternal(true);
  try {
    const selected = byId("checkpoint").value;
    await refreshCheckpoints(selected);
    if (!selected) {
      const latest = checkpoints.find(c => c.issue === Number(byId("issue").value));
      if (latest) byId("checkpoint").value = latest.id;
    }
    clearExternalPrompt();
    showExternalReport("", null);
    showSavedRoadmap();
    byId("external-status").textContent = "Saved sessions loaded. Select your existing checkpoint.";
  } catch (error) {
    byId("external-status").textContent = error.message;
  } finally { lockExternal(false); }
});
byId("external-export").addEventListener("click", async () => {
  if (externalBusy) return;
  try {
    const issue = externalIssue();
    if (!byId("external-export-approved").checked) throw new Error("Approve preparing the selected source first.");
    lockExternal(true);
    const paths = byId("external-files").value.split(/\n/).map(x => x.trim()).filter(Boolean);
    const result = await api("/api/coding/external/export", "POST", {
      issue, checkpoint_id: byId("checkpoint").value || null,
      paths: byId("external-manual").checked ? paths : null,
      focus: byId("external-focus").value.trim(), profile: byId("external-profile").value, work_scope: byId("external-scope").value, approved: true
    });
    await refreshCheckpoints(result.session_id);
    byId("external-files").value = result.paths.join("\n");
    byId("external-budget").textContent = "Prompt: " + Math.ceil(result.prompt_bytes / 1000) + " / " + Math.ceil(result.prompt_budget / 1000) + " KB\n" +
      "Files shown as exact excerpts: " + ((result.partial_paths || []).join(", ") || "none");
    const omitted = result.omitted_paths || [];
    byId("external-omitted").hidden = !omitted.length;
    byId("external-omitted").textContent = omitted.length ?
      "Related files not included in this package (scope or size limit):\n" + omitted.join("\n") +
      "\nThe next automatic package can prioritize omitted files if the developer requests them." : "";
    byId("external-available").textContent = result.available_paths.join("\n");
    byId("external-prompt").value = result.prompt;
    byId("external-version").textContent = "Base: " + result.base_commit + "\nWorkspace: " + result.workspace_version +
      "\nPrompt: " + result.package_id + "\nChanged files: " + (result.changed_paths.join(", ") || "none");
    byId("external-copy").disabled = false;
    byId("external-response").value = "";
    byId("external-import-approved").checked = false;
    byId("external-export-approved").checked = false;
    showExternalReport("", result.checks);
    showIssueRoadmap(result.issue_progress, result.checks?.exit_code === 0);
    byId("external-status").textContent = "Latest prompt generated for issue #" + issue + ". Review, copy, and paste into any web developer.";
  } catch (error) {
    byId("external-status").textContent = error.message;
  } finally { lockExternal(false); }
});
byId("external-copy").addEventListener("click", async () => {
  const field = byId("external-prompt");
  try {
    await navigator.clipboard.writeText(field.value);
    byId("external-status").textContent = "Prompt copied. Paste into your chosen provider.";
  } catch (_) {
    field.focus();
    field.select();
    byId("external-status").textContent = "Copy the selected prompt manually.";
  }
});
byId("external-import").addEventListener("click", async () => {
  if (externalBusy) return;
  try {
    const issue = externalIssue();
    const checkpoint = byId("checkpoint").value;
    if (!checkpoint || !byId("external-import-approved").checked) throw new Error("Select the saved session and approve isolated testing.");
    const response = byId("external-response").value.trim();
    const provider = byId("external-provider").value.trim();
    if (!response || !provider) throw new Error("Enter the provider label and paste its complete JSON response.");
    lockExternal(true);
    byId("external-status").textContent = "Validating response and running isolated checks…";
    const result = await api("/api/coding/external/import", "POST", {
      issue, checkpoint_id: checkpoint, response, provider, approved: true
    });
    await refreshCheckpoints(result.checkpoint_id);
    const priorPaths = byId("external-files").value.split(/\n/).map(x => x.trim()).filter(Boolean);
    if (byId("external-manual").checked) {
      byId("external-files").value = [...new Set([...priorPaths, ...result.changed_paths])].join("\n");
    } else {
      byId("external-files").value = "";
    }
    byId("external-focus").value = "";
    byId("external-omitted").hidden = true;
    byId("external-budget").textContent = "";
    clearExternalPrompt();
    byId("external-response").value = "";
    byId("external-version").textContent = "Base: " + result.source_commit + "\nLatest workspace: " + result.workspace_version +
      "\nChanged files: " + (result.changed_paths.join(", ") || "none");
    byId("external-status").textContent = externalNextStatus(result);
    showIssueRoadmap(result.issue_progress, result.checks?.exit_code === 0);
    showExternalReport([result.message, result.summary].filter(Boolean).join("\n\n"), result.checks);
    patch = result.patch || "";
    sourceCommit = result.source_commit || "";
    currentCheckpointId = result.checkpoint_id || checkpoint;
    applyState = "not_applied";
    setGithubDraft(result.summary, result.changed_paths, result.checks);
    byId("review").hidden = !patch;
    updateApplyControls();
    byId("result").textContent = result.checks?.exit_code === 0 ?
      "Standard checks passed. Issue coverage still requires review." : "Saved proposed changes are not verified.";
    byId("commit").textContent = "Source commit: " + sourceCommit;
    byId("patch").textContent = patch;
  } catch (error) {
    byId("external-status").textContent = error.message + " Reload saved sessions if the request was interrupted.";
  } finally {
    byId("external-import-approved").checked = false;
    lockExternal(false);
  }
});
