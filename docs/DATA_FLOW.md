# Data Flow

## Chat request

1. `static/app.js` collects the message, provider, model, selected tools and optional image attachments.
2. The frontend validates image/model compatibility and converts images to data URLs.
3. It may call `POST /api/ai-decide-extensions` for tool recommendations. The user can confirm recommendations or choose tools manually.
4. The frontend sends `POST /api/chat` with the conversation ID, message, provider, model, tools and images.
5. `chat.py` validates the request, conversation, images and vision capability.
6. Before persisting the new turn, `intent_assessment.py` first checks for a reply to a pending single-question clarification in the existing transcript. Otherwise it makes one bounded, tool-free assessment request using the already-selected provider client and model. Assessment errors fail open.
7. If a material detail is missing, `chat.py` persists the user message, any validated document content, and one assistant question, then returns plain text without creating an execution run. The document is stored with its original message but omitted from public conversation reads.
8. If the user answers a pending clarification, the original request, accumulated answers, and any document attached to the original message are restored into the normal execution path.
9. Conversation history is loaded from `storage.py` and converted into provider messages.
10. Requested tools are filtered against available definitions and the current selection/permission rules.
11. Provider output is streamed and tool calls are processed when returned.
12. Tool execution passes through `tools.py`; MCP calls go through `mcp_client.py` to `mcp_server.py`.
13. The backend streams text to the frontend, records assessment and generation usage, and persists the assistant response.

## Tool execution

    Frontend selection
          |
          v
    POST /api/chat
          |
          v
    chat.py orchestration
          |
          v
       tools.py
          |
          +--- Built-in tools
          |
          +--- mcp_client.py
                    |
                    | stdio
                    v
                mcp_server.py
                    +--- Google APIs
                    +--- Filesystem/system
                    +--- Conversation storage
                    +--- Web search/fetch

Tool definitions and execution are separate responsibilities. `tools.py` combines definitions and dispatches calls; the MCP server implements MCP-side capabilities.

## Document creation and verification

1. Before provider tool execution, the chat route classifies affirmative creation intent, explicit output formats, per-format prohibitions, and the requested artifact count. Informational/how-to clauses, advisory questions and first-person intentions about the user's own action (`Should I create`, `Can I create`, `I'm going to create`, `I am about to create`, `I would like to create`, `Would it be a good idea for me to create`, `We are planning to create`, and `whether to create`), and negative clauses such as `no need to`/`must not` are excluded from assistant-directed authorization. Advisory masking removes only the matched action cue, preserving a subsequent independent assistant-directed instruction in the same sentence. Source formats are distinguished from conversion targets, including source-first phrasing. The route also retains same-turn URLs/titles returned by the web-search and fetch tools for later citation provenance checks.
2. A requested creation is dispatched through `mcp_mac_create_document` and the MCP stdio client to `mcp_server.py`.
3. `execute_tracked_document_tool` is the chat execution boundary. It rejects non-creation turns, prohibited formats, format substitutions, calls beyond the requested number of same-format artifacts, and citation URLs in research documents that are not in the user's references or same-turn web-search/fetch results. It records every attempted writer result, including execution and verification failures.
4. The MCP writer rejects symlink components in the supplied destination folder before canonicalization and rejects a symlink at the final output name before an overwrite. It creates each supported format in a temporary sibling directory rather than writing directly to the destination.
5. The host derives that same lexical destination from the writer arguments. Verification opens each parent directory component from a trusted home-directory descriptor with no-follow semantics, opens the final file with `O_NOFOLLOW`, checks regular-file status and non-zero size, and compares device, inode, size, modification time, and change time before and after parsing. The parser reads from the pinned file descriptor rather than reopening the path.
6. For research documents, `chat.py` retains only actual search-result and fetched-page URL/title pairs from this turn; outgoing page links are not treated as fetched sources. Before invoking the writer, `execute_tracked_document_tool` rejects unsupported URLs, missing source titles, and displayed Markdown labels that do not match the retrieved title or a title explicitly supplied by the user. Label/title comparison uses Unicode-aware NFKC normalization while preserving letters, numbers and combining marks; empty normalized labels or titles are rejected, including for Chinese and Japanese citations. Bare/unlabelled source URLs are rejected. The staged writer then runs the shared format parser against supplied content. PDFs are strict-parsed, checked for pages and extractable requested content; Markdown tables support repeated headers, wrapped cells and within-row splitting for oversized rows, while long paragraphs flow across pages. HTTP(S) links remain visible/clickable and exact source URLs survive rendering. DOCX paragraphs/table cells, XLSX values/formulas, PPTX slide text, strict CSV rows/cells, visible HTML text and href destinations, and UTF-8 text are also checked. These checks establish source URL/title correspondence to input or tool output, content preservation and basic page flow, not publisher credibility, pixel-level layout or semantic quality.
7. The final chat reply counts distinct verified paths against each expected artifact, rather than collapsing outcomes by format. A duplicated path cannot satisfy two requested files; missing artifacts are reported individually. The reply is derived from host-side outcomes, not model success claims.
8. Verified files under `~/Documents/My AI Agent` receive the existing PDF preview and original-download links. The Files routes retain their independent Documents-root path checks in `app.py`.

Focused regressions cover authorization (including first-person advisory intentions, writer-never-called execution-boundary checks, mixed advisory-plus-assistant instructions, and direct-request positive controls), retrieved and user-supplied source-title integrity (including empty-title rejection and exact Chinese/Japanese matches), source/target conversion, separate clauses, same-format artifact counts, a symlink-directed overwrite, incomplete DOCX content, script-only HTML, malformed CSV, formula-only XLSX, multi-page PDF/table pagination, source URL fidelity, writer staging and preservation, partial multi-format completion, manual tool verification, and the existing PDF preview/download integration. The writer performs path-based generation after its symlink checks; do not describe the overall writer operation as fully race-safe. The verifier's descriptor-based read narrows path races during verification, but does not establish an end-to-end race-free writer guarantee.

## Manual document tool execution

1. The Tools interface submits a selected MCP operation to `POST /api/tools/{tool_name}/run`; this action is the user's explicit request to execute the selected tool.
2. `app.py::run_tool` resolves the tool from the current definitions and executes it through `tools.py`.
3. For `mcp_mac_create_document`, `app.py` passes the writer result and original arguments to `verify_document_artifact` before returning success. The verifier checks the actual path, format, content and file identity using the same contract as chat.
4. A verified document returns `success: true` with the artifact metadata. Missing, mismatched, malformed or unverified output returns an HTTP error and never a successful artifact payload. Other manually executed tools retain their existing result contract.

## Calendar approval

1. A workflow proposes a Calendar action.
2. `calendar_approval.py` stores the pending action.
3. The frontend presents the proposal.
4. The user decision is submitted to `POST /api/google/calendar/approve`.
5. A declined action is discarded.
6. An approved action is applied through `google_integrations.py`.
7. For all-day/timed event type conversion, the implementation creates a replacement before deleting the original. If deletion fails, it attempts to remove the replacement.

## Google Tasks approval

1. The agent proposes a Google Task create, update or delete action with the target task list and task identifiers where applicable.
2. `task_approval.py` validates and stores the proposed mutation as a pending action.
3. The frontend renders the task proposal and submits the user's decision to the Google Tasks approval endpoint in `app.py`.
4. A declined proposal is discarded. An approved proposal is consumed and executed through `google_integrations.py`.
5. The server uses the stored action and identifiers; the browser decision is bound to the pending ID and cannot substitute a different task or operation.

Read-only task search remains separate from this mutation approval path. A declined, expired or replayed decision must not cause another Google write.

## Gmail approval

1. A workflow creates a pending message through `gmail_approval.py`.
2. The frontend displays the proposal and available attachment information.
3. The user decision is submitted to `POST /api/google/gmail/approve`.
4. A declined message is discarded.
5. An approved message is consumed, validated and sent through `google_integrations.py`.
6. Edited recipients, body and attachments are validated before sending.

## Google OAuth

The frontend initiates connection through the Google connect endpoint. `google_integrations.py` creates the OAuth flow, handles the callback, obtains credentials and provides service clients.

Configured scopes include Calendar events, Google Tasks access (including approved create/update/delete operations), and Gmail send. Availability depends on valid OAuth configuration and credentials.

## Persistence

- Conversations, messages and usage: `storage.py`.
- Pending Calendar actions: `calendar_approval.py`.
- Pending Gmail messages: `gmail_approval.py`.
- Runtime paths and environment file location: `runtime.py`.

Never inspect or publish local database, OAuth token, environment file or pending-action contents for documentation purposes.
