# Development Log

## Development priorities (reviewed 2026-12-07)

1. Finish provider/model compatibility evidence and core regression coverage (#5, #101, #103). Account-specific catalog discovery is now substantially implemented, but the optional live model census and broader end-to-end regression work remain.
2. Complete model selection, capability and quota contracts (#1, #64–#70, #73). Provider setup/configuration (#71, #72, #75) and free-model catalog expansion (#67) are completed; quota provenance and live catalogs have advanced, while tier enforcement, normalized shared-quota accounting and fallback remain.
3. Finish document and artifact acceptance (#33–#39, #117). Office parser dependencies, creation paths, PDF staging/verification and structured previews have landed in part; bounded cross-format reading, existing-document editing and chat-level artifact failure/reopen verification remain.
4. Verify phone usability and document phone-based development (#113, #118).

Prioritize reliable everyday workflows before native distribution, the extension marketplace, and in-product multi-agent features.


## 2026-12-07 — Agent A issue and PR maintenance audit (#130–#158)

- Reviewed every numbered record #130–#158, fetched actual pull-request state and changed-file lists, checked the current `main` head, compared open documentation/coding branches with that head, and cross-checked the relevant parent roadmaps (#20, #22 and #25), related issue records and current feature documentation.
- Provider work: #130 is merged and explicitly supersedes closed #128; #132 separately completes provider-manager/configuration persistence and closes #75. #71, #72 and #75 are closed as completed. This is not duplicate work with #19: the normalized adapter registry, provider-independent routing and fixture-adapter proof remain outstanding, so #19 and Phase 3 stay open.
- Other provider/model work: #137 adds mocked-transport provider streaming coverage and advances #101/#103; #140 adds quota provenance and advances #66; #157 merges account-specific model catalogs and capability filtering. The related model-tier, normalized capability and quota-accounting issues remain correctly open. #133 remains open and depends on the controlled execution foundation in #135.
- Coding workflow: #135 remains open, but its first implementation PR #136 merged on December 7. The real Docker isolation/cleanup run, real Flash-Lite issue run and broader multi-project/provider, persistence and review/apply acceptance are still outstanding. Corrected the stale #135 statement that PR #136 had not merged.
- Document/artifact work: #138–#146 deliver PDF verification, Google Tasks approval regressions, document downloads/previews, calculations and document attachment/Office generation increments. Their parent scopes remain partial where the issues specify remaining shared-reader, live/chat invocation, editing, sorting or end-to-end file acceptance. #147 delivers durable execution progress and recovery; #30 is closed as completed and #20 checks it. #148 remains an unmerged documentation PR for the architecture/data-flow description and issue-completion gate; it is not the same deliverable as the broader two-agent pilot in #151, though their documentation-gate guidance should be reconciled.
- Clarification work: #149 is closed as completed through merged PR #156; exact-head GitHub Actions validation passed 171 tests. This does not itself prove the separate two-session maintainer handoff pilot required by #151.
- Documentation PR overlap: #150 was closed without merging and is superseded by the consolidated documentation proposal #153. #134 (portable project context) and #152 (two-agent workflow) remain open source proposals; #153 combines their distinct deliverables with a concise Copilot entry point. These source PRs should not be merged independently while #153 is the intended integration candidate. #153 is still draft/unmerged and its branch is 149 commits behind current `main` (3 commits ahead); #148 is also unmerged and 151 commits behind (4 ahead). #151 remains open because the consolidated docs have not merged and the real two-session recovery pilot and maintainer acceptance are incomplete. Updated #151's integration status and sequence accordingly.
- GitHub/workplace-memory coding: #154 remains open, with implementation proposed in draft PR #155. The PR records a passing 274-test CI run on commit `32133c4`; the exact current head `5883033` is a documentation-only follow-up. Independent Agent B review, local macOS Keychain/GitHub-token checks, Docker smoke testing and live Hydrogen verification remain outstanding. The PR branch is 78 commits behind current `main` (209 ahead) and must be synchronized before final integration. Updated #154 with this evidence and remaining work; no PR #155 source changes or review state were altered.
- Stale status corrected: merged PR #157's description still said it was a draft and unmerged. Appended a dated merge-status correction without changing its historical implementation/validation record.
- Roadmap check: #20 correctly leaves #135 open and marks #30 complete; #22 correctly leaves #19 and #133 plus the remaining provider tier/capability/quota tasks open while #71/#72/#75/#67 are complete; #25 correctly leaves #151 open. The partial issues updated in #158 (#33–#39, #51, #64–#70, #87 and #117) were spot-checked; their status notes correctly retain unfinished acceptance criteria. No parent checkbox was changed on the strength of partial work.
- No additional duplicate issue was found in this range. Confirmed distinct scopes include #133 model recommendations versus #135 execution runtime, #109 in-product delegation versus #151 maintainer-operated collaboration, and #151 pilot/workflow versus #148 execution architecture documentation. Historical per-PR test counts remain snapshots; no new runtime tests were run in this GitHub-only audit.

## 2026-12-07 — Agent A follow-up: documentation PR freshness and #151 pilot

- Rechecked PRs #148 and #153 and issue #151 against current `main` at `1c0aeb930c796a217706c98869a11a6488f2a238`.
- PR #153 received Agent B's independent re-review at `e7faff16845203fc005f26069ea1aa3fed56239d`; the five findings were reported resolved, all inline threads are resolved, and Actions run 47724839753 passed. The review is a COMMENT, not an APPROVE. Current comparison is 3 commits ahead / 150 behind and GitHub reports `mergeable=false`; the old review does not cover current `main`.
- PR #148 compares as 4 commits ahead / 152 behind and is not mergeable against current `main`. Its distinct remaining content is absent from main: #30 execution lifecycle/recovery updates in architecture and data-flow docs, the #30 dated log entry, and the general issue-completion gate in the docs index. Reconcile this scope on current main rather than merging the stale branch.
- Agent B has posted a kickoff for the #149 two-session recovery pilot under #151, but no later completion checkpoint is recorded. The kickoff's local-worktree path/branch/commit are historical evidence only and must be revalidated by the maintainer. Keep #151 open until the actual handoff/recovery pilot and local acceptance are demonstrated.
- #19 remains a distinct open provider-adapter architecture objective; provider credentials/onboarding from #130 are only groundwork.
- No branch was rebased or rewritten, no PR was merged, and no application source code or runtime tests were changed/run in this GitHub-only status refresh.

## 2026-12-07 — Issue #130 provider setup and credential audit

- Audited merged PR #130, its changed files, the related issues #19, #71, #72, #75 and #128, Phase 3 parent #22, and the current provider implementation and documentation on `main`.
- Duplicate triage: #130 explicitly supersedes #128, which is closed. No separate open duplicate for provider discovery or API-key management was found. #19 is a broader adapter-architecture objective, not a duplicate of #130.
- Completion check: #130 is already merged (November 26, 2026). Its setup/validation, onboarding and configuration-management scopes correspond to completed #71, #72 and #75. Parent #22 already checks all three as complete; #19 correctly remains unchecked/open.
- Current implementation: provider credentials are validated against fixed provider endpoints with local same-origin restrictions; provider configuration supports validated import/export without secrets; session credentials remain the default; opt-in native macOS Keychain persistence is now implemented with session → Keychain → environment credential precedence. The relevant configuration, credential and keychain test modules are present.
- Remaining roadmap scope: #19 still requires a normalized provider-adapter registry. `providers.py` continues to keep provider-specific descriptors and route client/catalog behavior through provider IDs; the accepted adapter contract for identity, credential validation, catalog discovery, capabilities, quota scope and client creation is not yet complete. #19 was updated to record completed groundwork and this remaining scope.
- Documentation drift corrected: `docs/PROVIDER_CREDENTIALS.md` no longer claims that persistent OS-backed storage is wholly unimplemented; it now distinguishes temporary session credentials from opt-in macOS Keychain storage and its platform limitation. README setup guidance now documents both the in-app flow and the optional `.env` route.
- No Phase 3 checklist change was needed. The historical PR #130 description was left intact as a record of the limitations and validation state at its November 26 merge; the later Keychain implementation is recorded in current documentation instead. This was a documentation/roadmap audit; no runtime test suite was run.

## 2026-12-07 — Agent B issue and roadmap maintenance audit (#1–#130)

- Reviewed the live issue records in #1–#118 and cross-checked the numbered pull requests #119–#130, the six parent roadmap issues (#20–#25), README, feature guide, data-flow guide and current development log against the repository's `main` branch.
- Duplicate triage: #62 duplicates the Phase 2 parent #21 and is already closed with reason `duplicate`; #83 duplicates #82 and is likewise already closed. Similar-looking scopes were retained where they are intentionally distinct, including in-product delegation (#109) versus maintainer-operated agent handoff (#151), using the app on phones (#113) versus developing from phones (#118), and reminder behavior (#50) versus scheduler infrastructure (#110).
- Completion/status drift: #30 remains open although PR #147 merged its durable run/event, progress UI, approval correlation and recovery implementation; the #20 checklist also still marks #30 incomplete. The #20 checklist leaves closed issues #3, #4 and #115 unchecked; #114 was already checked. The #25 checklist leaves closed issue #105 unchecked. Conversely, #23 marks #86 complete even though #86 remains open and its full application-level settings/layout/workflow export and import scope is not complete.
- Partial work requiring issue-description reconciliation: #33–#36 have existing readers/parsers and Office preview work (including PRs #141, #145 and #146), but the shared bounded reader and the remaining format-specific behavior are unfinished. #37–#39 already have document/spreadsheet/presentation creation paths; their existing-file editing requirements remain. #117 has PDF staging/verification and native preview work (#138, #141, #145, #146), while chat-level write-failure handling and end-to-end artifact confirmation remain. #51 has Decimal calculations, grouped totals and bounded unit conversions from PR #143; live chat invocation and tabular sorting remain. #66 has quota-source/provenance display work from PR #140, but the normalized quota contract remains. #64–#70 have provider catalog/capability improvements, including PR #157, but explicit tier enforcement and the shared capability-registry requirements remain. #87 can build on the persisted execution-event foundation from PR #147; searchable/paginated activity history remains.
- Testing/documentation drift: current CI and the development log record 231 passing tests, but the Tests section of `docs/FEATURE_GUIDE.md` still describes the repository as lacking a comprehensive automated suite. `docs/DATA_FLOW.md` still describes Google Tasks as read-only although the approved create/update/delete workflow is implemented and issue #115 is closed. Issue #99's portable-context checklist references PR #134, which remains unmerged; consolidated PR #153 is also still open, so those proposed files are not yet part of `main`.
- Issues #5, #101 and #103 remain open appropriately: the growing offline suite and catalog fixtures do not establish a successful live inference probe for every listed model or complete all cross-layer regressions. #86 also remains open appropriately; the parent roadmap's completion mark is the inconsistency.
- #119–#130 are pull requests rather than issue records (GitHub shares the issue/PR number space); all were inspected as implementation evidence. No issue was closed/reopened, and no issue body or parent-roadmap checkbox was edited during this audit. This entry and the priority refresh are the only intended repository changes.

## 2026-12-07 — Apply Agent B issue-audit corrections

- Closed #30 as completed after confirming merged PR #147 delivered durable run/event persistence, progress reporting, approval correlation and recovery. Added the implementation evidence to the issue and checked its item in parent #20.
- Corrected parent roadmap checklists: checked completed #3, #4 and #115 in #20 (the #114 item was already checked); checked completed #105 in #25; removed the incorrect completed mark from still-open #86 in #23.
- Updated the open, partially implemented issues #33–#39, #51, #64–#70, #87 and #117 with dated implementation evidence and explicit remaining acceptance scope. None of these broader issues was closed on the strength of partial work.
- Reconciled `docs/FEATURE_GUIDE.md` with the automated `scripts/check.py` / GitHub Actions regression workflow and the latest recorded 231-test run. Reconciled `docs/DATA_FLOW.md` with the approved Google Tasks create/update/delete path.
- Re-fetched the updated issue and documentation records after writing. The only repository files in PR #158 remain documentation files; issue and roadmap metadata updates were applied directly through GitHub.


## 2026-12-07 — Restore dynamically available agent-capable models

- Replaced the six-ID Gemini allowlist with account-specific Gemini API discovery: include general-purpose Gemini models and hosted Gemma 4 models when ListModels advertises generateContent, using baseModelId for the generation request. Retained the explicit account exclusions for Gemini 3.8 Flash and 3.7 Flash; filter specialist image-generation, live/audio, TTS, transcription, embedding, and other non-chat endpoints.
- Replaced Groq's short model allowlist with the active IDs returned by the authenticated Models API. Groq chat models are treated as tool-capable; specialized audio, transcription, guard, and Orpheus endpoints and explicitly inactive entries stay hidden. Expanded recognized vision support to Qwen 3.8 27B and Muse Spark Open alongside the already supported Meta vision models.
- Query OpenRouter's own catalog for text-output models advertising the tools parameter. Retain zero-cost text chat models even when image input is separately priced, and mark that image capability unavailable instead of dropping the whole model.
- Applied the same provider eligibility rules to free-model discovery and provider recommendations. Added regression cases for Gemini 4, Gemma 4, Groq MiniMax/Qwen/Muse Spark, OpenRouter vision pricing, and the explicit unavailable/specialist exclusions.
- GitHub Actions Project checks #648 passed on implementation commit `1d389757a3dfe5145044b6f8aaebf1ef44ecf468` (230 tests). Documentation/index regeneration is part of this follow-up.

## 2026-12-07 — Complete provider catalog compatibility audit

- Replaced static provider model allowlists with authenticated account catalogs: active Groq Models API IDs, the OpenRouter text-output/tool-capable catalog, and Gemini's paginated native ListModels response intersected with the paginated OpenAI-compatible model list actually used by this app.
- Preserve all OpenRouter paid and free compatible chat models in the main provider picker. Keep zero-priced text models in the separate free-model discovery view; image/file-specific pricing changes the capability flag rather than hiding otherwise usable text chat.
- Respect OpenRouter's actual retirement date: expired or explicitly deprecated models are hidden, while models with future announced retirement dates remain selectable until retirement.
- Gemini excludes only the exact account-reported failing IDs `gemini-3.8-flash` and `gemini-3.7-flash`; distinct models such as a live-listed Flash-Lite variant are not dropped by a broad prefix rule. Canonical `baseModelId` is matched against the app-compatible endpoint's paginated list.
- Retain Groq models according to the authenticated active-model list and documented tool support; add image capability for Qwen 3.6/3.8 and Muse Spark Open when those IDs remain active for the account.
- Added regression coverage for paid OpenRouter models, image-priced text chat, expired versus future retirement, Gemini compatibility-list pagination, and active Groq model capability variations. GitHub Actions Project checks #725 passed on implementation commit `1fbd28484c713fcdf128f15c3d6fee5f2be2946a` (231 tests).

## 2026-11-18 — Day 6 documentation system

- Created a standard-library repository index generator.
- Generated repository inventory, function/symbol index and Python import dependency map.
- Included tracked and visible untracked files while excluding local secrets, databases, Finder metadata, generated output, caches and dependency directories.
- Documented architecture, data flows, feature ownership and cleanup observations.
- Identified `auth.py` as untracked and not integrated into the active FastAPI route path.
- Confirmed `static/service-worker.js` is served by the application.
- Recorded `dist/backend` as a tracked packaged runtime artifact.
- Documentation review and validation remain required before closing issue #116.

## 2026-12-06 — Coding runner cancellation and recovery hardening

- Host subprocess timeout/cancellation now terminates the complete process group, preventing child processes from surviving or holding inherited output pipes open.
- Cancelled/failed coding runs now return the latest checkpoint ID when the checkpoint was successfully saved, allowing the UI to reload resumable work.
- Added offline regression tests for bounded subprocess output, descendant cancellation and checkpoint-ID recovery.
- Expanded the opt-in Docker smoke test to check host sentinel isolation, symlink rejection, network isolation, nonzero command exits, cancellation and container removal.
- Validation of these follow-up changes is pending GitHub Actions; the real Docker smoke test and live Gemini issue run still require the maintainer's Mac and configured provider account.



## 2026-12-06 — Issue #149 purposeful clarification integration

- Added provider-agnostic intent assessment using the chat request's already-selected provider client and model; the bounded assessment request has no tools or actions.
- Added deterministic recovery of answers to pending single-question clarification turns, preserving the original request and accumulated answers.
- Clarification-only turns are persisted as ordinary assistant messages and bypass execution-run creation; assessment failures fail open to the existing chat path.
- Successful assessment token usage is included in provider request, daily token, and turn usage records when the selected provider returns usage metadata.
- Added focused module and route integration tests, including a regression for generic assistant closing questions.
- The initial remote CI run passed 143 tests; follow-up review identified options-bearing recovery, new-task isolation, document continuation, and malformed optional-usage edge cases.
- No local Mac tests or filesystem operations were performed.
## 2026-12-06 — GitHub and workplace-memory coding bridge

- Added a repository-scoped GitHub REST broker with macOS Keychain credential storage, bounded responses, fixed-host requests, redirect rejection and commit-pinned source snapshots.
- Added local coding-mode connection/status/disconnect and authenticated issue retrieval endpoints; GitHub reads fall back to the local committed snapshot when no connection is configured.
- Added per-run opt-in retrieval of project-specific workplace conversation excerpts with credential redaction; retrieved content is explicitly treated as untrusted historical evidence.
- Added coding-mode UI controls for GitHub connection, selecting remote source snapshots and opting into workplace memory.
- The isolated worker still receives only an allowlisted source snapshot and selected context, never the GitHub token. No automatic merge or direct live-checkout mutation is enabled.
- GitHub Actions `Project checks` passed on commit `db34018a13bf1950cf3a513c5f41854430606a88`.
- Opened draft PR #155 against `feature/flash-lite-coding-mvp` (stacked on PR #136); deliberately not targeted at `main` because the coding MVP is still under review.

## Updating this log

Add dated entries for meaningful architecture, documentation, validation and maintenance changes. Keep implementation details in the relevant feature documents.

## 2026-12-06 — Issue #149 clarification recovery follow-up

- Started isolated branch `agent-b/issue-149-recovery-v2` from the independently reviewed follow-up commit.
- Replaced phrase-only task detection with context-sensitive handling for common new-task openings and imperative format/style answers that directly answer the pending question.
- Tightened persisted options parsing to require two to four distinct, non-empty slash-separated choices within the emitted length bounds.
- Added regressions for reminder creation, alternate booking phrasing, imperative memo-format answers, malformed options suffixes, and unsaved document retry restoration.
- GitHub Actions Project checks run #387 passed all 156 tests on commit `7ffde9238544d8a36e537ea24d790305ef2b622d`; no local Mac tests or filesystem operations were performed.

## 2026-12-07 — Issue #149 clarification recovery revision 3

- Started isolated branch `agent-b/issue-149-recovery-v3` from the reviewed recovery revision 2 head.
- Tightened deterministic recovery: only short answer-like fragments and explicit format answers are attached immediately. Longer or uncertain declarative turns fall through to the already-selected model assessment instead of being silently appended to stale context.
- Extended the bounded model assessment contract with an `answer` decision. The selected model may confirm a direct answer only when the transcript contains a recoverable pending clarification; otherwise the turn proceeds normally.
- Restricted format-answer matching to explicit format/style/tone/length/structure questions, avoiding incidental matches such as “Which report are you referring to?”
- Aligned model option validation with the persisted 180-character `Options:` suffix limit.
- Expanded cancellation recognition for “Stop working on that” and “I don't need this anymore”.
- Added regression tests for the reported new-task variants, unrelated memo/report case, cancellation, model-confirmed clarification answers, and aggregate options length.
- Remote CI pending; no local Mac tests or filesystem operations performed.


## 2026-12-06 — Chat history and provider picker usability

- New chats are client-side drafts until the first message is sent; history refresh no longer creates a persisted empty conversation. History listing removes legacy empty placeholders only when they have neither messages nor execution records.
- Conversation summaries are generated as metadata in the existing intent-assessment request, persisted with user turns, and refreshed as the discussion evolves. A one-time storage migration shortens legacy titles that copied the opening prompt.
- Simplified chat and developer workspace copy, removed long tool descriptions and raw parameter schemas from the tool explorer, and retained explicit external-sharing and isolated-execution approvals.
- Set Google Gemini as the primary provider and Gemini 3.5 Flash-Lite as its fixed default. Applied a reviewed allowlist and live API availability check to Gemini/Groq chat pickers and free-model discovery; excluded the reported-unavailable Gemini 3.8/3.7 IDs and non-chat endpoints.
- Added regression tests for summary persistence, legacy title migration, empty-history cleanup, and Gemini model-catalog eligibility. GitHub Actions Project checks #634 passed on code commit `b65392a9247cd726f80fd62d034f53afb00f68eb` (228 tests).

## 2026-12-07 — Issue #149 clarification recovery revision 4

- Tightened deterministic continuation to accept only single-token answer fragments, exact emitted option choices, simple yes/no responses, and explicit format answers that match the pending question.
- Multiword free-form replies now fall through to the already-selected model for question-aware classification; this prevents short elliptical requests such as “A flight to Paris, please” from being silently attached to stale clarification context.
- Added regressions for short independent flight/hotel requests, model-confirmed answers with accumulated prior answers, and exact 180/181-character options serialization boundaries.
- Remote CI verification pending; no local Mac tests or filesystem operations performed.

## 2026-12-07 — Issue #149 clarification recovery revision 5

- Started isolated branch `agent-b/issue-149-recovery-v5` from the independently reviewed revision 4 head.
- Made deterministic single-token recovery question-aware: only recognized values for explicit role, seniority, and programming-language slots remain on the fast path; uncertain values fall through to the selected model.
- Restricted deterministic yes/no recovery to grammatically binary pending questions. Exact persisted options and contextual format answers remain supported.
- Added regressions for unrelated `Weather`, `No`, and `Yes` replies after an open-ended role question, plus valid `Internship`, `Python`, and binary-question answers.
- Remote CI verification pending; no local Mac tests or filesystem operations performed.

## 2026-12-07 — Issue #149 clarification recovery revision 6

- Started isolated branch `agent-b/issue-149-recovery-v6` from independently reviewed Revision 5.
- Tightened the deterministic yes/no fast path: auxiliary-led polar questions remain eligible, while questions containing explicit alternative markers (`or`, `either`, `versus`, `vs.`, or `/`) are routed to selected-model assessment.
- Added regressions for yes/no replies to revision-versus-targeted-suggestions, email-versus-memo, and summarize-versus-rewrite questions, plus positive yes/no coverage for a genuine polar question.
- Revision 5 remains unchanged. Remote CI verification pending; no local Mac tests or filesystem operations performed.

## 2026-12-07 — Issue #149 clarification recovery revision 7

- Started isolated branch `agent-b/issue-149-recovery-v7` from independently reviewed Revision 6.
- Refined the alternative-choice detector so a substantive `or` still blocks deterministic yes/no recovery, while the conventional polar construction `or not` remains eligible.
- Preserved exclusions for `either`, `versus`, `vs.`, and slash-separated alternatives.
- Added positive Yes/No regressions for “Would you like me to proceed or not?”, its comma variation, and “Should I continue or not?” Existing negative alternative-choice regressions remain unchanged.
- Revision 6 remains unchanged. Remote CI and independent review pending; no local Mac tests or filesystem operations performed.

## 2026-12-07 — Issue #149 clarification recovery revision 8

- Replaced the permissive or-not exception with a terminal-clause check: deterministic yes/no recovery accepts one or-not only when it consumes the rest of the pending question, apart from terminal punctuation.
- Any non-terminal or-not phrase, a second disjunction, or existing either / versus / slash alternative marker remains ineligible for deterministic yes/no attachment and falls through to selected-model assessment.
- Added negative regressions for the reviewed full-revision-or-not-a-summary counterexample and a question that continues with a second alternative; preserved the six terminal or-not positive combinations and existing alternative-choice negatives.
- Revision 7 remains unchanged. Exact-head remote CI and independent review pending; no local Mac tests or filesystem operations performed.

## 2026-12-06 — Gemini 4 Hydrogen coding-model integration

- Registered `gemini-4-hydrogen` in the dedicated coding model catalog only; ordinary chat model discovery hides it. Preserved Gemini 3.5 Flash-Lite as the default.
- Exposed Hydrogen separately as a paid, tool-capable coding candidate only when the configured Gemini API key can currently discover it.
- Added a host-side CountTokens preflight and per-run USD budget reservation using Google's published Hydrogen rates; paid inference is blocked when preflight fails or the reservation exceeds the user-approved budget.
- Added conservative settlement for missing usage telemetry and uncertain request outcomes; no silent paid fallback.
- Added model-selection, paid-approval and budget controls to the coding UI, plus offline tests for request token conversion, budget enforcement and paid-model authorization.
- GitHub Actions `Project checks` passed on integration commit `65e9b790eab948aef93881291a730d0cf729a936` (161 unit tests, including the Hydrogen provider-visibility, paid-selection, token-budget and GitHub/memory tests).
- Live Gemini API-key/model-discovery and inference testing still requires running the updated local checkout with the user's configured Gemini credential.

## 2026-12-06 — Coding route worker compatibility

- Added backward-compatible defaults for the GitHub source, workplace-memory, and paid-model options in `run_worker`.
- Preserved the original six-argument worker call interface while keeping workplace memory and paid inference disabled by default.
- The existing cancellation/checkpoint-recovery route regression passes after the change.
- Full integration validation remains pending.


## 2026-12-06 — Canonical document-root validation

- Normalized the configured document root before resolving and checking document paths, including browser listings and preview-relative paths.
- Normalized the configured Mac home root before validating generated-document destinations.
- Preserved containment checks for traversal and symlink escapes; no additional filesystem locations were allowed.
- All 8 document-generation regression tests passed, including temporary-root previews, downloads, PDF creation and failure preservation.


## 2026-12-07 — PR #155 security remediation

- Restricted Gemini 4 Hydrogen at the ordinary chat and extension-assessment API boundaries; the dedicated coding route retains its explicit approval and per-run budget checks.
- Expanded workplace-memory redaction for authorization headers, structured credential assignments, common provider keys, JWT-like values and PEM private-key blocks.
- Changed project-memory eligibility from conversation-title heuristics to explicit per-message project markers, preventing unrelated messages in mixed-topic conversations from inheriting project eligibility from their title.
- Changed GitHub token input to a secret type and moved length validation into the endpoint so invalid-length credentials receive a fixed error without echoing the submitted value.
- Added targeted regression tests for the paid-model boundary, memory redaction and per-message project scope, and GitHub credential validation. Remote CI and full-suite validation are pending; no local Mac tests were run.

## 2026-12-06 — PR #155 independent security re-review fixes

- Replaced provider-specific Hydrogen blocking with canonical model-identity detection, covering provider-qualified OpenRouter aliases before ordinary chat intent assessment, extension planning, or inference.
- Replaced message-text project markers with an explicit messages.project_key association. The chat composer exposes a one-turn, opt-in checkbox; only that tagged turn's user and assistant messages are eligible for workplace-memory retrieval. Existing history is not backfilled.
- Redaction now processes the complete message before excerpt clipping, handles escaped quoted credential values, YAML block scalars, AWS secret-access-key fields and unterminated PEM blocks, and sanitizes returned titles and query text.
- Added regressions for OpenRouter model aliases, final memory-result redaction, quoted-marker isolation, and persistence of message-level project metadata.
- GitHub Actions Project checks run #628 passed the complete 255-test unittest suite on commit `6af350a111fe63a699b1cc3a20027ead72fce010`. The run exercised the changed source and regression tests; no local Mac tests or live paid inference were performed.

## 2026-12-07 — PR #155 second security re-review fixes

- Extended workplace-memory YAML scalar handling to consume numeric indentation indicators and either ordering of indentation/chomping indicators; added final-result tests for `|2-`, `>4+`, `|-2`, `>+4` and ordinary block indicators.
- Changed the GitHub connect endpoint to parse and validate request JSON internally, discard Pydantic validation details, and return fixed non-echoing errors for malformed JSON, arrays, objects, missing/null values and out-of-range strings. Added HTTP-level tests, including valid-token pass-through.
- Consumed the one-turn project-memory checkbox before provider and image validation, preventing early returns from leaving an association armed for a later turn. Added frontend source-order regression tests for the reported early-return paths.
- Applied canonical Hydrogen identity checks to coding-route selection, free-model discovery, coding-chain authorization and pre-dispatch validation. Only the exact Gemini Hydrogen paid route is permitted; provider-qualified aliases are excluded from free candidates.
- Added a populated legacy SQLite migration test verifying existing message content, images and documents survive the additive project-key migration.
- GitHub Actions Project checks run #676 passed the complete 272-test unittest suite on source/test commit `e11cfeee6f68d2acaf9b4f7e048cf566957bf773`. No local Mac, live paid inference, real GitHub-token connection, or browser automation test was performed.


## 2026-12-07 — PR #155 YAML block-scalar redaction follow-up

- Expanded credential-key block-scalar redaction to quoted YAML mapping keys and value-node anchor/tag properties, including either anchor/tag ordering.
- Added direct-redaction and final workplace-memory-result regressions for quoted keys, anchors, tags, and combined anchor/tag headers.
- GitHub Actions Project checks run #737 (run ID `47897173752`) passed the complete 274-test suite on PR head `32133c4ccd9af0ce40d118ce44fdd4b3ea7e76cd`; the updated source and regression tests were committed in `738b68ddf1ac1664f5e902e9ecfddd328c6e29cc`. No local Mac or browser automation was run.


## 2026-12-07 — PR #155 YAML credential redaction and GitHub documentation correction

- Replaced the restricted YAML block-scalar regular expression with a bounded,
  indentation-aware line scanner for credential mapping keys.
- Added support for quoted keys, key-node tags and anchors in either order,
  explicit mapping keys, sequence mappings, value-node properties, literal and
  folded block styles, indentation/chomping indicator orderings, and header comments.
- Scalar termination now uses explicit or inferred content indentation and stops
  before the first outdented nonblank sibling mapping entry.
- Credential scalar values are replaced with a quoted redaction marker before
  generic credential patterns, excerpt offset calculation, and excerpt clipping.
- Added direct-redaction and complete workplace-memory retrieval regressions for
  the four confirmed bypasses, the original quoted/anchor/tag cases, sequence
  mappings, CRLF, blank lines, tabs in scalar content, multiple nested scalars,
  and preservation of unrelated sibling fields.
- Corrected coding-mode and data-flow documentation for optional Keychain-backed
  GitHub authentication, pinned remote snapshots, local committed-source fallback,
  worker credential isolation, separate publish/PR approvals, and no automatic merge.
- Validation: workplace-memory security suite — 23 passed; workplace-memory integration — 2 passed; storage regressions — 5 passed; complete project check (`.venv/bin/python scripts/check.py`) — 283 passed. `git diff --check` passed. Repository indexes regenerated successfully; all 135 tracked files have purpose descriptions.

## 2026-12-07 — PR #155 continuation-line YAML block-scalar redaction

- Confirmed a credential-redaction bypass where an empty credential mapping
  value was followed by an indented literal or folded block-scalar header.
  The previous scanner redacted the mapping line but left both the first
  scalar line and continuation lines visible.
- Extended the bounded line scanner to recognize continuation-line block
  scalar nodes after empty credential values, including valid anchor and tag
  properties and literal (`|`) and folded (`>`) styles.
- Explicit scalar indentation is now calculated relative to the actual
  continuation header. Scalar bodies, including blank lines, are consumed
  without crossing the first outdented nonblank sibling. The replacement is
  a quoted YAML redaction marker, and the scanner still runs before generic
  credential patterns.
- Added four security regression methods covering the exact reported example,
  folded style, explicit mapping keys, nested credentials, tag/anchor
  properties, `|2-` and `>+2` header-relative indentation, CRLF and blank
  lines, sibling preservation, and complete workplace-memory retrieval.
- Ruby Psych validated the original continuation-header fixtures and the
  redacted output fixtures, including LF and CRLF cases. PyYAML was not
  installed in the project virtual environment.
- Validation results: workplace-memory security suite — 27 tests passed;
  complete project check (`.venv/bin/python scripts/check.py`) — 287 tests
  passed; `git diff --check` passed. Repository indexes regenerated
  successfully, and the generated function index includes both new helpers.
- No commit, push, rebase, or merge was performed.

## 2026-12-07 — PR #155 B2-01 minimum-indentation continuation correction

- Corrected continuation block-scalar boundary calculation to use the
  credential mapping's indentation as the scalar parent. The continuation
  header's indentation is used only to locate the header; explicit indentation
  indicators are relative to the mapping parent.
- Added fail-closed handling for malformed indented continuation headers
  beginning with a block-scalar indicator, redacting the ambiguous indented
  subtree without consuming outdented sibling mappings.
- Added direct and complete-retrieval regressions for minimum-indentation
  literal/folded scalars, nested mappings, explicit indicators, properties,
  sequence mappings, explicit mapping keys, CRLF, blank lines, malformed
  indicators, and preservation of sibling fields.
- Extended explicit mapping-key handling to support an empty `:` value followed by a continuation block scalar, with direct-redaction, complete retrieval, and Ruby Psych regressions.
- Validation: workplace-memory security suite — 33 passed; complete project check — 293 passed; Ruby Psych — 9 original/redacted fixture pairs parsed successfully, including the explicit-key continuation form; `git diff --check` passed; repository indexes regenerated successfully.

## 2026-12-07 — PR #155 B2-01 property-only continuation and explicit-key follow-up

- Extended continuation block-scalar recognition to handle YAML anchor/tag properties occupying separate continuation lines before the literal or folded block indicator. The shared redactor removes these properties and the scalar body for ordinary mappings, sequence mappings, and explicit mapping keys.
- Added fail-closed handling for malformed continuation headers containing unterminated YAML verbatim-tag prefixes followed by a block indicator.
- Corrected explicit mapping-key handling when the `:` value consists only of anchor/tag properties. The scanner now routes this form through the shared continuation redactor instead of leaving the block-scalar body exposed.
- Added three security regression tests covering property-only continuation lines, malformed verbatim-tag continuation headers, and complete workplace-memory retrieval for ordinary and explicit-key cases.
- Ruby Psych 3.1.0 successfully parsed all four original/redacted fixture pairs. The redacted outputs contained no fixture secret markers.
- Validation: complete project check (`.venv/bin/python scripts/check.py`) — 296 tests passed; `git diff --check` passed; repository indexes regenerated successfully (135 inventory entries).
- No commit, push, rebase, or merge was performed.

## 2026-12-07 — PR #155 B2-01 multiline YAML values, flow collections, and aliases

- Extended credential-value boundary detection to cover multiline plain and
  quoted scalars, flow sequences and mappings, including closing delimiters
  outdented relative to the credential key.
- Extended alias analysis to find credential aliases nested in flow collections,
  mappings, sequences, and multiline values. Anchor definitions referenced by
  credential values are redacted so the secret cannot remain exposed elsewhere
  in the retrieved memory.
- Added fail-closed handling for property-only continuation values, multiline
  explicit mapping keys, malformed anchor/tag combinations, and tab-indented
  continuation headers. Quoted and commented alias-like text remains unchanged.
- Added direct-redaction and complete-retrieval regressions for the reported
  cases, including outdented flow delimiters and aliases nested inside flow
  collections. The workplace-memory security suite now contains 50 tests.
- Ruby Psych validation: all eight continuation/flow/tab fixtures produced
  parseable redacted YAML with no surviving fixture secrets. The six valid
  original fixtures also parsed; the two deliberately malformed tab-indented
  originals were rejected while their redacted outputs parsed successfully.
  The additional eight flow/alias fixtures also passed original and redacted
  YAML parsing.
- Validation: workplace-memory security suite — 50 passed; complete project
  check (`.venv/bin/python scripts/check.py`) — 310 passed; Python compilation
  and `git diff --check` passed. Repository indexes are regenerated below.
- No commit, push, rebase, or merge was performed.

## 2026-12-07 — PR #155 B2-01 F6–F8 adversarial redaction fixes

- Corrected flow-collection boundary scanning to preserve single- and
  double-quoted scalar state across physical lines, including escaped double
  quotes and doubled single quotes. Delimiters inside multiline quoted
  scalars no longer terminate credential redaction.
- Replaced untyped flow-depth counting with a typed closing-delimiter stack.
  Mismatched or unterminated flow collections now fail closed through the
  end of the input instead of exposing ambiguous continuation content.
- Unified YAML and generic credential-key recognition for compound provider
  and header-prefixed names, including openai_api_key, google_api_key,
  provider_api_key, x-api-key, and x-auth-token. YAML block values are
  replaced as complete nodes rather than partially matching a header suffix.
- Updated anchor/alias indicator scanning to preserve quote and comment
  state across physical lines, preventing multiline quoted alias-like text
  from being treated as a real alias.
- Added seven security regressions covering direct redaction and complete
  retrieval for multiline quoted flow values, mismatched delimiters,
  prefixed credential fields, and preservation of unrelated anchor definitions.
- Validation: workplace-memory security suite — 57 passed; complete project
  check (scripts/check.py) — 317 passed. Ruby Psych parsed all three F6–F8
  redacted outputs; the malformed F7 original was rejected and its redacted
  output parsed. Six additional adversarial multiline quote, nested delimiter,
  alias, and comment fixtures passed redacted parsing. Five generic prefixed
  assignment probes passed. Python compilation passed.
- No commit, push, rebase, or merge was performed.
<<<<<<< Updated upstream

## 2026-12-07 — PR #155 B2-01 explicit-key and anchor-scope hardening

- Made unexpected closing delimiters in credential values fail closed through end of input, including closers encountered before any flow collection opener.
- Extended explicit-key recognition across folded and backslash-continued quoted key lines, and resolve scalar aliases used as explicit credential keys.
- Changed credential alias analysis to target the exact preceding anchor definition in the same YAML document. Repeated anchor names now resolve to the latest preceding definition without redacting an unrelated definition in another document or an earlier shadowed definition.
- Restrict document-boundary recognition to column-zero YAML indicators so indented `---` and `...` text inside block scalars cannot split anchor scope.
- Added direct-redaction and complete retrieval regressions for unexpected closers, multiline quoted explicit credential keys, alias-based explicit credential keys, document-scoped/redefined anchors, and multiline quoted alias lookalikes.
- Validation pending on the updated PR branch; no source snapshot changes outside the ten reviewed PR #155 files.

- Excluded indented block-scalar and plain-scalar continuation text from anchor token discovery, and restricted document separator recognition to column zero. Added retrieval regressions for anchor/alias-looking scalar text that previously could shadow the real credential anchor.

- Applied the same scalar-continuation mask while scanning aliases inside credential values, preventing multiline plain-scalar text that resembles `*alias` from redacting unrelated anchor definitions.

- Masked scalar content in inline explicit mapping values as well, preventing anchor-looking text in an explicit-key block scalar from shadowing an actual credential anchor elsewhere in the document.

- GitHub Actions Project checks run #789 executed the full 330-test suite on the first hardening head. The two failures were overly strict assertions that expected quoted alias-looking text inside a credential value to remain visible; the redactor correctly removed the entire credential node. Removed those incorrect assertions. Further scalar-scope and explicit-key regressions were added after that run; a successful check on the latest head is still pending.

- Validation: GitHub Actions Project checks run #796 executed `python scripts/check.py` on the final source and regression-test changes. Python source compilation and static JavaScript `node --check` passed; the complete project suite ran 332 tests and passed. The run completed successfully before this documentation-only validation entry.

## 2026-12-07 — PR #155 B2-01 Agent B follow-up YAML redaction hardening

- Resolved ordinary implicit YAML alias mapping keys by resolving `*alias` keys against the preceding scalar anchor value before credential-key classification. Credential values under alias-resolved keys now follow the same redaction path as ordinary and explicit credential mapping keys.
- Extended scalar-content masking to plain-scalar continuations belonging to separate-line explicit mapping keys. Anchor- and alias-looking text inside those continuations is no longer treated as YAML structure and cannot shadow a genuine credential anchor.
- Added fail-closed recognition for unterminated quoted explicit credential keys and conservative handling of malformed block-scalar headers whose following content is not an unambiguous sibling YAML node.
- Expanded credential-key separator recognition to cover quoted whitespace- and dot-separated names such as `api key` and `api.key`, while retaining underscore, hyphen, vendor-prefix, and header forms.
- Added direct-redaction and complete workplace-memory retrieval regressions for all five Agent B findings. The security suite now contains 74 test methods.
- Validation: GitHub Actions Project checks run [#802](https://github.com/Yang-128/my-ai-agent/actions/runs/47954486048) passed on remediation commit `c086e8dda8388b56a03428e69927bec2aabad06b`. The workflow executed `python scripts/check.py`; the complete project suite reported 334 tests and passed. The workflow also completed Python compilation and JavaScript syntax checks successfully.
- The implementation remains a bounded scanner, not a complete YAML parser or comprehensive secret detector. PR #155 remains open and draft; no merge or approval was performed.

## 2026-12-07 — PR #155 B2-01 YAML flow-mapping alias-key hardening

- Extended alias-key recognition beyond block mappings to YAML flow mappings, including inline values (`config: {*k: value}`) and continuation flow nodes under empty mapping values. The scanner resolves the alias against the preceding scalar anchor value and redacts the containing flow-mapping node before retrieval clipping.
- Added inline and continuation flow-map alias-key cases to both direct-redaction and complete workplace-memory retrieval regression matrices. The security test module still contains 74 test methods; the expanded matrix now covers seven Agent B follow-up categories plus the flow-map variants.
- The first flow-map test run exposed that the existing indicator tokenizer included an adjacent mapping colon in the alias token. The scanner now treats that adjacent colon as the flow-map key/value separator while retaining the alias name for anchor lookup. The retrieval regression was also corrected to evaluate each fixture independently of the API's five-result cap.
- Validation: GitHub Actions Project checks run [#819](https://github.com/Yang-128/my-ai-agent/actions/runs/47955625315) passed on commit `c175354f1fd3e8170bda3a5c6af4c7f10f40ddf7`. The complete `python scripts/check.py` workflow reported 334 tests and `OK`; Python compilation and JavaScript syntax checks passed.
- PR #155 remains open and draft. No review approval or merge was performed.

## 2026-12-07 — PR #155 B2-01 Agent B follow-up anchor and flow-map hardening

- Masked same-line plain-scalar contents before anchor/alias indicator discovery while retaining genuine leading YAML anchor/tag properties. This prevents embedded text such as `harmless &credential decoy` from shadowing a real credential anchor, and preserves the literal description content.
- Reworked flow-map alias-key handling to resolve each alias against the nearest preceding scalar anchor definition by absolute source position and document scope. Same-line redefinitions later in a flow map no longer retroactively alter an earlier alias's target.
- Changed flow-map credential handling from whole-parent redaction to exact value-span replacement. Credential-bearing alias entries are replaced with a redaction marker while unrelated flow-map siblings remain in the sanitized excerpt.
- Removed dash-prefixed sequence-looking lines from the malformed block-scalar sibling whitelist. Ambiguous outdented dash-prefixed content now fails closed through the remaining input instead of being emitted as untrusted scalar text.
- Added generic `token` and `secret` credential keys, including vendor-prefixed variants, while preserving typed markers for recognized provider token formats by applying specific token detectors before the generic assignment fallback.
- Added direct-redaction and complete workplace-memory retrieval regressions for same-line anchor lookalikes, same-line flow-map anchor redefinitions, dash-prefixed malformed block-scalar tails, bare/vendor token and secret names, and preservation of safe entries inside inline/continuation flow maps. The security test module contains 74 test methods.
- Validation: GitHub Actions Project checks run [#856](https://github.com/Yang-128/my-ai-agent/actions/runs/47958286891) passed on implementation/test commit `1b0d200da4b8c91d0e372b0b674991295825f8a7`. `python scripts/check.py` reported 334 tests and `OK`; Python compilation and JavaScript syntax checks passed.
- The scanner remains a bounded YAML-aware redactor, not a complete YAML parser or comprehensive detector for credentials hidden under unrelated field names or arbitrary prose. PR #155 remains open and draft; no merge, rebase, or synchronization was performed.


## 2026-12-07 — PR #155 B2-01 Agent B final YAML redaction hardening

- Extended anchor-value extraction to continuation plain and quoted scalars and literal/folded block scalars. Alias mapping keys now resolve those values within the current YAML document, allowing their credential values to be redacted.
- Replaced alias-only flow-map inspection with recursive flow-node traversal. Ordinary credential keys, nested collection values, alias mapping keys, and aliases inside credential values are handled structurally; alias target definitions are also redacted while unrelated flow siblings remain intact.
- Masked plain scalar keys and values inside flow collections before anchor discovery, preventing embedded anchor-like text from shadowing genuine definitions. Mismatched flow delimiters now cause the ambiguous flow tail to fail closed.
- Made invalid escapes in quoted explicit credential keys fail closed when the recognizable credential-key prefix is present. Tightened malformed block-scalar boundary handling for colon-prefixed tails while distinguishing genuine sequence siblings from outdented dash-prefixed malformed content.
- Added negative-prefix exclusions to generic credential-key matching so identifiers such as `not_a_secret` remain available. Added direct-redaction and complete retrieval regressions for each disclosure path and the two content-preservation cases.
- The security module now contains 76 test methods. The generated function index was refreshed for 62 `workplace_memory.py` symbols and 77 security-test entries (the test class plus 76 methods), with no symbol or line-number mismatches. The feature code map, repository inventory and dependency map do not reference the changed sanitizer symbols or changed paths.
- Validation: GitHub Actions Project checks run [#893](https://github.com/Yang-128/my-ai-agent/actions/runs/47962823430) passed the complete 336-test suite on final documentation/index head `634f5353534400900ec64f22fa4c8c012b154140`. The workflow ran `python scripts/check.py`; Python source compilation and JavaScript syntax checks passed, and unittest discovery reported `Ran 336 tests` followed by `OK`. The earlier run #890 also passed the added quoted-continuation and flow alias-target regression assertions before the documentation/index commits.
- The implementation remains a bounded YAML-aware sanitizer, not a complete YAML parser or comprehensive free-form secret detector. PR #155 remains open and draft; no rebase, synchronization, approval or merge was performed.

## 2026-12-07 — PR #155 B2-01 independent Agent B security PASS

- Recorded Agent B's independent final security re-review of exact PR head `9a513fe04a778abb9b7041a772941238ebf793ae`. Agent B returned **PASS** for B1–B8 and found no remaining disclosure path in the reviewed reproductions or inspected workplace-memory retrieval path.
- Agent B classified F3, F7, F9 and F10 as fixed for the reviewed cases, and confirmed the earlier same-line anchor-shadowing, positional redefinition, dash-prefixed malformed-scalar and flow-map sibling-preservation cases are addressed.
- The reviewer inspected direct-redaction and complete-retrieval regression coverage and confirmed that the exact-head CI run [#894](https://github.com/Yang-128/my-ai-agent/actions/runs/47962988343) completed successfully with 336 tests. The review correctly distinguishes CI execution of production tests from an independent local invocation of `_redact()` or `search_project_memory()`, which was not performed during that review.
- Residual scope remains explicit: the sanitizer is a bounded YAML-aware scanner, not a complete YAML parser or comprehensive free-form secret detector. Retrieval regression fixtures do not individually duplicate every direct-redaction fixture, although both use the shared sanitizer.
- Security disposition: **B2-01 security-remediated on the reviewed head**. This does not clear branch integration. The live comparison still reports 271 commits ahead and 80 behind current `main`; PR #155 remains open and draft with `mergeable: false`.
- No branch synchronization, rebase, approval or merge was performed as part of recording this independent review.

## 2026-12-06 — Premium interface and layout refresh

- Reworked the primary browser workspace into a cohesive premium dark visual system spanning navigation, chat welcome state, composer, conversation messages, usage cards, tools inventory, document browser, dialogs, provider controls, and approval surfaces.
- Replaced emoji-led primary and mobile navigation with consistent inline vector icons; aligned welcome suggestions with the intent-first product direction for everyday tasks.
- Rebuilt the experimental coding page as a responsive developer workspace with a session rail, structured workflow sections, refined forms, clear approval boundaries, and a dedicated proposed-patch review panel.
- Preserved the vanilla JavaScript frontend, all existing coding-page DOM IDs, backend routes, provider configuration, chat orchestration, persistence, and approval behavior. No new runtime dependencies or static assets were introduced.
- Kept the main page at 340 lines and appended the visual layer to the existing stylesheet so existing generated feature-map line references remain stable; no generated repository indexes were changed.
- Validation performed: verified all 49 existing coding-page DOM IDs remain present, and verified the main HTML line count is unchanged. A browser-based visual check and the repository test suite were not available in this remote editing environment; CI verification is pending.
=======
>>>>>>> Stashed changes
