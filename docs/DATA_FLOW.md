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
9. Once the request is ready for normal execution, `chat.py` creates a durable execution record in `storage.py` before provider generation. Clarification-only turns return before this step.
10. The executing response includes an `X-Run-ID` header and `X-Progress-Protocol: 1`; the original streamed response body remains compatible with legacy clients.
11. Conversation history is loaded from `storage.py` and converted into provider messages.
12. Requested tools are filtered against available definitions and the current selection/permission rules.
13. Provider output is streamed and tool calls are processed when returned.
14. Tool execution passes through `tools.py`; MCP calls go through `mcp_client.py` to `mcp_server.py`.
15. Execution lifecycle and progress events are persisted with ordered per-run sequence numbers. The browser polls `GET /api/executions/{run_id}` and advances from its last seen sequence.
16. The backend streams text to the frontend, records assessment and generation usage, and persists the assistant response.

## Execution progress and recovery

    Browser
      | POST /api/chat
      v
    chat.py
      | assess intent; clarification may return without a run
      | create run only when the request is ready for execution
      v
    storage.py (execution run + ordered events)
      ^ 
      | append lifecycle/tool/approval events
      |
    chat.py ---- tools.py ---- MCP client/server
      |
      | X-Run-ID + X-Progress-Protocol
      v
    Browser polls GET /api/executions/{run_id}

    Reopen conversation
      |
      v
    GET /api/conversations/{conversation_id}/execution
      |
      v
    Restore latest run status and progress

The event stream stores safe status details and tool names, not tool arguments, prompts, tool outputs, credentials, or raw provider errors. On backend restart, runs that were still running are marked interrupted. Runs waiting for approval remain visible. The original chat text stream is retained for clients that do not consume progress events. Clarification-only turns do not create an execution run.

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

- Conversations, messages, usage, execution runs and execution events: `storage.py`.
- Pending Calendar actions: `calendar_approval.py`.
- Pending Gmail messages: `gmail_approval.py`.
- Runtime paths and environment file location: `runtime.py`.

Never inspect or publish local database, OAuth token, environment file or pending-action contents for documentation purposes.
