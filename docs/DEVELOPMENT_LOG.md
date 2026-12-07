# Development Log

## Development priorities

1. Provider setup and configuration (#71, #75).
2. Provider compatibility and core regressions (#103, #101), alongside provider setup.
3. Verify Google Tasks and generated documents (#115, #117).
4. Improve quota accuracy before adding model fallback (#66, #68).
5. Verify phone usability and document phone development (#113, #118).

Prioritize reliable everyday workflows before native distribution, the extension marketplace, and multi-agent features.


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


## 2026-12-06 — Premium interface and layout refresh

- Reworked the primary browser workspace into a cohesive premium dark visual system spanning navigation, chat welcome state, composer, conversation messages, usage cards, tools inventory, document browser, dialogs, provider controls, and approval surfaces.
- Replaced emoji-led primary and mobile navigation with consistent inline vector icons; aligned welcome suggestions with the intent-first product direction for everyday tasks.
- Rebuilt the experimental coding page as a responsive developer workspace with a session rail, structured workflow sections, refined forms, clear approval boundaries, and a dedicated proposed-patch review panel.
- Preserved the vanilla JavaScript frontend, all existing coding-page DOM IDs, backend routes, provider configuration, chat orchestration, persistence, and approval behavior. No new runtime dependencies or static assets were introduced.
- Kept the main page at 340 lines and appended the visual layer to the existing stylesheet so existing generated feature-map line references remain stable; no generated repository indexes were changed.
- Validation performed: verified all 49 existing coding-page DOM IDs remain present, and verified the main HTML line count is unchanged. A browser-based visual check and the repository test suite were not available in this remote editing environment; CI verification is pending.
