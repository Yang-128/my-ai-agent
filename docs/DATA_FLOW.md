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

1. The chat route captures the user's document-creation intent and any explicitly requested output formats before provider tool execution.
2. A requested creation is dispatched through the existing `mcp_mac_create_document` tool and the MCP stdio client to `mcp_server.py`.
3. `document_contract.py` wraps the chat tool call. It refuses a format that conflicts with an explicitly requested format and records the actual tool outcome, including the specific exception on failure.
4. After a successful MCP response, the host independently verifies the returned absolute path, home-directory boundary, regular-file status, non-zero size, extension, and file format. PDFs are checked for a valid signature, strict parsing, at least one page, and extractable text. DOCX/XLSX/PPTX files are reopened with their format readers; text formats must contain non-whitespace UTF-8 content.
5. The final chat reply is built from these host-verified outcomes rather than accepting a model-generated success claim. Missing, failed, empty, malformed, or mismatched outputs are reported as not created or not verified.
6. When a verified file resolves under `~/Documents/My AI Agent`, the reply includes the existing `/api/documents/pdf` preview link for PDFs and `/api/documents/download` link for the original. Both routes continue to enforce the Documents-root path checks in `app.py`.

The chat integration regressions exercise successful PDF creation, a tool write failure despite a model success claim, and opening/downloading the verified PDF through the existing document routes.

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
