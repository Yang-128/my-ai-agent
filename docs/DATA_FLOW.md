# Data Flow

## Chat request

1. `static/app.js` collects the message, provider, model, selected tools and optional image attachments.
2. The frontend validates image/model compatibility and converts images to data URLs.
3. It may call `POST /api/ai-decide-extensions` for tool recommendations. The user can confirm recommendations or choose tools manually.
4. The frontend sends `POST /api/chat` with the conversation ID, message, provider, model, tools, images and an optional structured project key. The composer checkbox is off by default; the client captures and clears it before validation so failed attempts cannot tag a later turn.
5. `chat.py` validates the request, conversation, images and vision capability.
6. Before persisting the new turn, `intent_assessment.py` first checks for a reply to a pending single-question clarification in the existing transcript. Otherwise it makes one bounded, tool-free assessment request using the already-selected provider client and model. Assessment errors fail open.
7. If a material detail is missing, `chat.py` persists the user message, any validated document content, and one assistant question, then returns plain text without creating an execution run. The document is stored with its original message but omitted from public conversation reads.
8. If the user answers a pending clarification, the original request, accumulated answers, and any document attached to the original message are restored into the normal execution path.
9. Conversation history is loaded from `storage.py` and converted into provider messages.
10. Requested tools are filtered against enabled tools, available definitions, and the current selection/permission rules.
11. Provider output is streamed and tool calls are processed when returned.
12. Tool execution passes through `tools.py`; MCP calls go through `mcp_client.py` to `mcp_server.py`.
13. The backend streams text to the frontend, records assessment and generation usage, and persists the assistant response. If the turn was explicitly associated with the project, both messages receive the `my-ai-agent` project key; otherwise the field remains null.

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


## GitHub coding integration

1. The local coding UI can connect an optional fine-grained token scoped to
   `Yang-128/my-ai-agent`.
2. `coding_routes.py` validates the local request and delegates connection to
   the trusted host-side GitHub broker.
3. The broker verifies repository access and stores the token in macOS Keychain.
   Authenticated requests use the fixed GitHub API host; issue reads retain a
   public-read fallback when no token is connected.
4. When authenticated remote source retrieval is selected, `github_coding.py`
   reads allowlisted files from one exact commit SHA and verifies the resulting
   source snapshot. Otherwise coding mode can use its local committed Git-object
   source fallback.
5. Only the selected source snapshot and explicitly opted-in, redacted workplace
   memory are supplied as context to the coding workflow.
6. The isolated worker receives no GitHub token, no host credential store, and no
   external network access.
7. Publishing a reviewed checkpoint to a new issue branch requires explicit
   approval. Opening a draft pull request from that branch requires a separate
   explicit approval. Neither operation merges a pull request; automatic merging
   is not enabled.


## GitHub coding integration

1. The local coding UI can connect an optional fine-grained token scoped to
   `Yang-128/my-ai-agent`.
2. `coding_routes.py` validates the local request and delegates connection to
   the trusted host-side GitHub broker.
3. The broker verifies repository access and stores the token in macOS Keychain.
   Authenticated requests use the fixed GitHub API host; issue reads retain a
   public-read fallback when no token is connected.
4. When authenticated remote source retrieval is selected, `github_coding.py`
   reads allowlisted files from one exact commit SHA and verifies the resulting
   source snapshot. Otherwise coding mode can use its local committed Git-object
   source fallback.
5. Only the selected source snapshot and explicitly opted-in, redacted workplace
   memory are supplied as context to the coding workflow.
6. The isolated worker receives no GitHub token, no host credential store, and no
   external network access.
7. Publishing a reviewed checkpoint to a new issue branch requires explicit
   approval. Opening a draft pull request from that branch requires a separate
   explicit approval. Neither operation merges a pull request; automatic merging
   is not enabled.

## Persistence

- Conversations, messages and usage: `storage.py`; per-message project association is stored in messages.project_key and never inferred from titles or message text.
- Workplace-memory retrieval and full-field credential redaction: workplace_memory.py; YAML block scalars for quoted credential keys and anchor/tag properties (in either property order), including numeric indentation and chomping indicators, are consumed before generic assignment patterns.
- GitHub connection requests: coding_routes.py parses and validates token JSON inside the endpoint and returns generic errors without serializing malformed credential input.
- Pending Calendar actions: `calendar_approval.py`.
- Pending Gmail messages: `gmail_approval.py`.
- Runtime paths and environment file location: `runtime.py`.

Never inspect or publish local database, OAuth token, environment file or pending-action contents for documentation purposes.
