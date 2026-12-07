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

## Updating this log

Add dated entries for meaningful architecture, documentation, validation and maintenance changes. Keep implementation details in the relevant feature documents.

## 2026-12-04 — Purposeful clarification prototype (#149)

- Added deterministic pre-execution assessment for ambiguous essay/writing correction and broad weekend planning.
- Clear requests and explicit editing constraints (including grammar-only and style/voice preservation) proceed without unnecessary clarification.
- Clarification questions are persisted as ordinary assistant messages and do not create execution records or require provider initialization.
- Follow-up messages are associated with a pending clarification only when they plausibly answer its question; unrelated questions, new tasks, and explicit cancellations continue through normal chat.
- Assessment errors fail open to normal chat. No new database schema, provider, paid model, or agent framework was introduced.
- Added focused intent behavior tests and chat-route/provider integration tests.
- Added regression tests for unrelated questions, new tasks, cancellations, short option answers, weekend preferences, and question-style follow-ups.
- Added regression coverage for grammar-resource and active-job requests to ensure keyword overlap alone does not attach a new task to a pending clarification.
- Added regression coverage for false-positive clarification matching, including unrelated dinner suggestions and active-volcano questions.
- Verified attached-document continuity across clarification: the document is retained in the frontend while clarification is pending and resent with the user's answer so its content reaches the provider alongside the original request and selected scope.
- Strengthened fail-open integration coverage to consume the normal response stream and verify provider execution completes after an assessment exception.
- Final validation in the issue worktree: all 38 focused intent-assessment and chat integration tests pass; the full repository check passes all 164 tests; `git diff --check` is clean.

## 2026-12-06 — Issue #149 fail-open hardening

- Validated the complete intent-assessment result before using it for clarification or follow-up handling.
- Malformed results, invalid field types, missing or empty clarification questions, invalid options, and invalid clarification context now fail open to ordinary chat.
- Added route-level regression coverage for 14 malformed assessment shapes, verifying normal provider execution, completed execution tracking, and absence of persisted clarification messages.
- Focused intent-assessment and chat integration tests: 43 passed.
- Full repository validation: 169 tests passed; JavaScript syntax checks passed; `git diff --check` clean.

### Issue #149 — Final implementation and verification

- Implemented model-backed intent assessment using the conversation's selected provider and model, with one lightweight non-streaming request and no tools.
- Added marked clarification recovery, one-question clarification persistence, and continuation using the original request and conversation history.
- Assessment failures, timeouts, malformed responses, and invalid results fail open to the existing chat and tool execution path.
- Preserved document context across clarification turns; clarification-only turns do not create execution runs.
- Added mock-based assessment and chat integration regression coverage. No live-provider behavior is claimed as verified.
- Updated feature and data-flow documentation and regenerated repository, function, feature-code, and dependency maps.
- Verification: 15 focused intent-assessment tests passed; full `scripts/check.py` passed with 141 tests. Python compilation and JavaScript syntax checks passed. `git diff --check` was clean.

## 2026-12-06 — Issue #149 regression hardening

- Initialized assessment token counters for retry-without-saving requests so the normal response stream can complete without an unbound local.
- Applied the shared cancellation phrase patterns to pending-clarification detection and normalized historical user text before new-task classification.
- Added regression coverage for retry handling, supported cancellation wording, and uppercase historical requests.
- Full repository validation: 144 tests passed; Python compilation and JavaScript syntax checks passed; `git diff --check` clean.
