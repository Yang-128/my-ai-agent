# Provider Configuration Management

## Provider management

Open Provider Manager from the chat provider dropdown.

- My providers: manage existing connections, credentials,
  models, availability, and configuration files.
- Discover providers: rank and compare providers, then add
  supported connections.

Both tabs share the same provider configuration backend.

Supported settings:
- Automatic: use normal provider availability behavior.
- Enabled: include the provider in the picker.
- Disabled: prevent model discovery and new provider execution.
- Removed: hide and disable the provider until restored.
- Display name: optional local label.

Removing a provider does not delete its stored credentials.

## Import and export

Use **Export settings** in Provider Manager to download a versioned
app configuration bundle as JSON. Version 3 uses named sections for
`providers`, `preferences`, and `workflows`. Provider-only bundle
versions 1 and 2 remain accepted by the import API.

The import preview lists provider and preference changes and saved
workflows that will be added, updated, or removed. Import replaces
each included section; omitted providers return to their defaults.
Version 3 carries the response-detail preference and validated saved
workflow definitions, but not workflow runs or conversation history.
Provider-only v1/v2 imports leave preferences and workflows unchanged.
The bundle rejects unknown sections and fields so unsupported or
secret-bearing data cannot be silently imported. An import is rejected
if any included configuration changes after preview.

API endpoints and credentials cannot be imported through
the configuration schema. Stored API keys are not exported.
Do not enter sensitive information in display labels.

Response detail is a versioned preference with concise, balanced, and
detailed options. It changes answer length, not accuracy or approval
requirements. Saved workflows reference currently discovered,
workflow-supported app capabilities; missing or unsupported capability
references are rejected rather than imported as inert actions. Workflow
runs use the normal chat approval flow and are not portable.

Imports validate every included section before writing. Preferences
and workflow definitions are committed together in SQLite; provider
configuration is written atomically. Failed writes preserve the
previous configuration, preferences, and workflow definitions.

The configuration file is saved atomically with owner-only
permissions and is excluded from Git.

## Legacy tool settings

The SQLite `tool_settings` table and its storage helpers are not
included in portable configuration. These records are currently
inert: there is no active settings UI or API that writes them, tool
discovery reports tools as enabled, and chat execution uses discovered
tool definitions without reading the saved flags. The capability
tests explicitly preserve this behavior for legacy disabled rows.

The storage helpers also accept arbitrary tool names, while discovered
MCP tools depend on the destination's connected servers. Exporting
these rows would transfer unvalidated names and settings that do not
currently change behavior. They can become portable once tool
enablement is an active, validated preference with stable supported
tool identifiers.

## Persistent credentials

On macOS, users may explicitly remember an API key in Keychain.

Credential priority:
1. Temporary session credential.
2. Saved macOS Keychain credential.
3. Existing environment credential.

Session credentials remain the default unless persistence
is explicitly selected.

Removing the active credential exposes the next available
credential source. Environment credentials remain unchanged.

## Security and compatibility

- Configuration mutations require local, same-origin access.
- Disabled providers are blocked at the backend client layer.
- Credential storage is separate from provider configuration.
- Native Keychain storage has been verified across processes.
- No existing API credentials were modified during testing.
- Arbitrary provider endpoints are not accepted.
- Keychain persistence is currently macOS-only.

## Recovery

If provider configuration becomes unreadable, stop the server,
back up provider_configuration.json, remove it from the runtime
data directory, and restart the server to restore default settings.

This does not remove saved credentials.
