# Development Log

## Development priorities

1. Provider setup and configuration (#71, #75).
2. Provider compatibility and core regressions (#103, #101), alongside provider setup.
3. Verify Google Tasks and generated documents (#115, #117).
4. Improve quota accuracy before adding model fallback (#66, #68).
5. Verify phone usability and document phone development (#113, #118).

Prioritize reliable everyday workflows before native distribution, the extension marketplace, and multi-agent features.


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
