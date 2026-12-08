# Feature Implementation Guide

## Frontend

| Feature | Main implementation |
|---|---|
| Chat and streaming display | `static/index.html`, `static/app.js`, `static/style.css` |
| Conversation history | `static/app.js`, `app.py`, `storage.py` |
| Image attachments | `static/app.js`, `chat.py` |
| Provider/model selection | `static/app.js`, `providers.py`, `app.py` |
| Tool selection and execution | `static/app.js`, `tools.py`, `mcp_client.py`, `mcp_server.py` |
| Usage view | `static/app.js`, `app.py`, `storage.py` |
| File/document browser | `static/app.js`, `app.py` |
| Document generation and delivery | `chat.py`, `document_contract.py`, `mcp_server.py`, `app.py` |
| Google connection and approval UI | `static/app.js`, `app.py` |
| Web app metadata/assets | `static/manifest.webmanifest`, icons, `static/service-worker.js` |

`static/index.html` also loads third-party browser libraries for Markdown, sanitization, syntax highlighting and mathematical typesetting. Check the HTML for exact CDN references.

## Backend APIs

### `app.py`

Owns health/root serving, conversations, provider and tool status, manual tool execution, usage, file/document browsing, and Google connection/status/approval endpoints.

### `chat.py`

- `POST /api/ai-decide-extensions`
- `POST /api/chat`

The chat router validates input and uses `intent_assessment.py` to recover clear clarification answers or make one bounded assessment with the already-selected model. The model assessment can distinguish a direct answer to a pending clarification from a new request, or ask one material question. The router then streams provider output, coordinates tools and persists messages and usage. Clarification-only turns are saved as ordinary assistant messages and do not create execution runs. Assessment failures fail open to the existing chat path. Successful assessment requests are included in provider and turn usage records when usage metadata is available. Document attachments are persisted privately with their originating user message and restored into provider history when the user answers a clarification; public conversation reads omit the stored document content. Document-creation tool outcomes are also tracked by `document_contract.py`: explicit formats are enforced, saved files are independently verified on disk, and final artifact responses are derived from those verified results rather than model claims.

## Document generation and artifact delivery

The chat route captures affirmative creation intent and requested output formats before tool execution. The contract distinguishes source formats from conversion targets, handles source-first conversions, and removes instructional, advisory and negative action cues from affirmative authorization. First-person intentions and advice questions such as `I'm going to create`, `I am about to create`, `I would like to create`, `Would it be a good idea for me to create`, and `We are planning to create` do not authorize the assistant. Only the matched advisory action cue is masked, so a later independent assistant-directed request in the same sentence remains available for classification. The execution-boundary regressions verify that advisory-only prompts never call the writer, while `Can you create a PDF report?` and `Please create a PDF report.` remain authorized. It records an artifact expectation for each requested file. `execute_tracked_document_tool` refuses informational/how-to/advisory turns, prohibited formats, format substitutions, and extra same-format calls beyond the requested count.

The MCP writer rejects existing symlink components in the supplied destination folder before canonicalization and rejects a symlink at the final output name before overwrite. Every supported format is now generated into a temporary sibling directory. The staged output is parsed and compared with the supplied content before it is published: overwrite uses an atomic replacement only after verification, while a new path uses a no-clobber hard link. Failed validation, generation, or writes leave an existing destination untouched and temporary output is removed. The host independently derives the lexical requested destination and verifies the exact returned path. Verification traverses parent directories from a trusted home-directory descriptor without following symlinks, opens the final file with `O_NOFOLLOW`, and checks file identity and metadata before and after parsing. The writer still uses path-based generation; this is not an end-to-end race-free filesystem transaction.

The PDF renderer flows long paragraphs through the available page width and renders Markdown pipe tables as split-capable tables with wrapped cells, repeated headers and within-row splitting for exceptionally tall cells. HTTP(S) references are visible in the document and emitted as clickable links; Markdown citations retain their source label and URL. The verifier checks exact source URL presence as well as requested text/value content, so punctuation-level URL substitutions are not accepted as preserved citations. HTML link destinations are included in verification too. For chat research documents, `chat.py` captures actual search-result URLs/titles and fetched-page URLs/titles from same-turn `mcp_web_search` and `mcp_web_fetch` calls; outgoing links advertised by a fetched page are discovery hints, not retrieved sources. Before the writer runs, each URL in a research/source section must match user input or one of those retrieved sources, and each citation must be a titled Markdown link whose displayed label matches the retrieved title or the explicit title supplied by the user. Labels use Unicode-aware NFKC/case-folding that preserves letters, numbers and combining marks; labels or titles that normalize to empty are rejected. This supports Chinese, Japanese and other non-Latin source titles, while still establishing URL/title correspondence to user input or tool output rather than publisher credibility.

Format-specific checks validate PDF structure, pages and extractable text; DOCX paragraphs and table cells; XLSX values and formulas; PPTX slide text; strict CSV quoting and requested rows; visible HTML text while excluding script/style/head/template and hidden elements; and UTF-8 text output. PPTX content must include at least one non-empty slide title or body. These checks establish content and basic pagination/layout flow, not pixel-level visual fidelity or semantic correctness. A human-rendered macOS inspection remains separate.

`build_document_completion_reply` reports each distinct verified path and compares the number of unique outputs with the requested artifact count. Two same-format outputs require two distinct files; repeating one path cannot satisfy both. Explicitly prohibited formats are not reported as missing deliverables. For files in the Documents library, the reply links to existing PDF preview/download routes. Host-side outcomes remain authoritative over model-generated success claims; the Files API retains its independent Documents-root checks. The manual `POST /api/tools/{tool_name}/run` path applies the same host verifier to `mcp_mac_create_document`; it returns the artifact metadata only after successful verification and otherwise responds with an HTTP error. Manual execution itself is the user's explicit action, so the chat intent classifier is not reused there.

Focused regressions live in `tests/test_chat_document_contract.py`; broader writer/layout and document API coverage remains in `tests/test_document_generation.py`. New cases cover advisory first-person intentions and advice questions with writer-never-called assertions, preservation of a subsequent assistant-directed instruction in a mixed sentence, positive controls for direct assistant-directed creation requests, Unicode retrieved/user-supplied source-title equality and Chinese/Japanese title mismatch rejection, empty normalized retrieved/user-supplied title and citation-label rejection, multi-page PDF paragraphs and large tables, repeated PDF table headers, within-row splitting for a single oversized table cell, clickable/visible cited URLs, exact-URL substitution, retrieved and user-supplied source validation, unfetched outgoing-link rejection, staged non-PDF write/verification/permission failures, existing-file preservation, partial multi-format completion, and successful/mismatched manual tool execution.

## Providers

`providers.py` owns provider client and model selection helpers. `chat.py` uses these helpers to construct provider requests. Keep provider capability checks and error handling consistent when adding providers.

## MCP and integrations

- `tools.py`: built-in definitions, MCP definition cache and dispatch.
- `mcp_client.py`: MCP stdio client.
- `mcp_server.py`: MCP tool definitions and implementations.
- `google_integrations.py`: OAuth and Google API operations.
- `web_search.py`: web search and webpage retrieval.

When adding a tool, verify its definition, implementation, dispatch path, user-facing description and approval requirements.

## Debugging Google Calendar proposals

| Symptom | Where to start | What to check |
|---|---|---|
| A calendar request produces a text reply without an approval card | `chat.py`, starting at `ai_decide_extensions` | Follow the selected tools into the chat route. Check that “put these events into my calendar” makes `mcp_create_calendar_events` available. |
| A timetable fails with “Event end time must be later than its start time” | `school_timetable.py`, starting at `weekly_school_actions` | Inspect the local start and end times before `calendar_approval.py` validates them. A school slot of `1157-109` should become 11:57 AM–1:09 PM on the same day. |
| The approval card is missing meetings | `calendar_approval.py` → `create_pending_calendar_actions` → `static/app.js` | Compare the pending proposals with the displayed titles, weekday groups, times, and recurrence rules. The timetable regression expects 11 series covering 18 meetings per week. |
| Deleting a series removes only one occurrence | `mcp_server.py` and `google_integrations.py` for lookup, then `app.py` for approval | Trace the event ID from search to deletion. A whole-series deletion should target the recurring parent. Check a later occurrence after approval. |

Run `./.venv/bin/python -m unittest discover -s tests -p 'test_school_timetable.py' -v` from the repository root. The tests check parsing and pending proposals using temporary storage. Verify browser rendering and live deletion separately.

## Approval modules

- `calendar_approval.py`: pending Calendar action creation, retrieval, updates and discard.
- `gmail_approval.py`: pending Gmail message creation, attachment validation, consume and discard.

Do not bypass approval steps for tools that create, update or send external actions.

## Storage

`storage.py` initializes and accesses SQLite tables for conversations, messages and usage. Preserve compatibility with existing local databases when changing schema or initialization.

## Desktop packaging

- `src-tauri/tauri.conf.json`: product configuration, frontend distribution, development server, backend resource, window, bundle and deep-link configuration.
- `src-tauri/src/lib.rs`: desktop setup and backend process lifecycle.
- `src-tauri/src/main.rs`: Tauri entry point.
- `backend_launcher.py`: frozen backend entry point.
- `backend.spec`: PyInstaller build configuration.
- `dist/backend`: currently tracked packaged backend executable.

Do not rebuild or replace the packaged desktop binary during ordinary web development.

## Tests

The repository has an automated offline regression suite under `tests/`. Run the project check from the repository root:

    .venv/bin/python scripts/check.py

The check compiles Python sources, validates browser JavaScript syntax, and runs the discovered `unittest` suite with an isolated temporary application data directory. The suite must not be empty. GitHub Actions runs the same check on pushes and pull requests. The latest exact-head Project checks on December 8, 2026 passed 285 tests on `aadb782687d096e927d66b4bdfae5f3b863955b7`: [push run #1071](https://github.com/Yang-128/my-ai-agent/actions/runs/48103746764) and [pull-request run #1072](https://github.com/Yang-128/my-ai-agent/actions/runs/48103765685) both reported `OK`. Generated-index workflow [run #14](https://github.com/Yang-128/my-ai-agent/actions/runs/48103747545) regenerated the repository, function, feature and dependency indexes and confirmed that the checked-in outputs were already current.

Add focused regressions alongside the owning feature. Keep routine CI offline and deterministic. Live provider inference, OAuth authorization, Google mutations, and physical-device/browser acceptance checks are separate integration checks; report clearly which checks used mocks and which were exercised against live services.


## Execution progress and recovery

Chat requests create a durable execution record in SQLite before generation starts.
The record is keyed by `run_id` and belongs to a `conversation_id`. Tool starts,
completions, failures, and approval pauses are appended as ordered events with a
per-run sequence number. Event details contain tool names and safe status text only;
tool arguments, prompts, tool outputs, credentials, and raw provider errors are not
stored in the activity stream.

The browser reads the `X-Run-ID` response header and polls
`GET /api/executions/{run_id}` for events after its last sequence. On reopening a
conversation it requests `GET /api/conversations/{conversation_id}/execution` to
restore the latest running or approval-waiting status. A server restart marks
previously running requests as interrupted; approval-waiting runs remain visible.
Legacy clients can continue consuming the original plain-text response body.
