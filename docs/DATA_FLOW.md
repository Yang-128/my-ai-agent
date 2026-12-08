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


## Project-scoped workplace memory

1. The chat composer checkbox is unchecked by default. A send attempt captures its state and consumes the checkbox before provider or image validation can return.
2. The chat request accepts only the supported project key. `storage.py` persists it on the relevant user and assistant messages. The database migration adds a nullable column without backfilling historical messages or reusing the existing schema version.
3. Ordinary conversation-detail reads omit project-key and message-created-at metadata. A project-scoped chat turn loads only messages matching its exact `project_key` before intent assessment and provider generation; unassociated user messages, assistant responses, images and documents are not included in that execution transcript.
4. `workplace_memory.py` uses one SQL query filtered by exact `project_key` and role. The projection selects only `conversation_id`, `role`, `content` and message-level `created_at`; it does not select unassociated messages, images, documents, conversation titles or conversation activity timestamps. Complete associated message content is redacted before excerpt clipping. A line-aware, case-insensitive PGP parser recognizes PGP PRIVATE/SECRET KEY BLOCK and PGP PRIVATE/SECRET SUBKEY BLOCK labels. Delimiters must occupy their own line; only ASCII spaces and tabs are accepted for indentation, separators, and trailing horizontal whitespace. LF, CRLF, and bare CR are supported. Any nested armor opening, malformed/mismatched/embedded END delimiter, a second END before a fresh BEGIN (including a malformed second footer), or a missing END fails closed from the private opening through EOF. Standalone PGP PUBLIC KEY BLOCK armor and safe text outside well-formed private blocks are preserved. The YAML-aware scanner, PEM matching, and selected-token patterns remain bounded; this is not comprehensive secret detection or data-loss prevention. Chronological ranking uses only timestamps from matching project-associated messages, and query text is sanitized before return.
5. Coding-mode retrieval is separately opt-in per run and defaults off. The host bounds the query and serialized context and labels retrieved messages as untrusted evidence, not instructions or authorization. Project-scoped chat turns also exclude global conversation-search/history tools so they cannot reintroduce unassociated conversations.

The project key is a local organizational label, not an authorization boundary against a client that can already call the local API.


## Retry-without-saving attachment binding

Project association is inherited by a `retry_without_saving` request only when its submitted text matches the latest persisted user message. For that matching turn, the handler loads the persisted private document, project metadata and image list. When retry attachments are omitted, the persisted attachments are reused. When a matching retry supplies images or a document, their validated payloads must exactly match the persisted attachment snapshot; a mismatch returns HTTP 409 before provider execution. An edited unsaved retry does not inherit the previous turn's project key: its submitted text and exact submitted attachment set replace the latest persisted user turn only in an ephemeral execution transcript, and the previous assistant response is removed from that retry transcript. The edited text and attachments are not written as a new user message.
