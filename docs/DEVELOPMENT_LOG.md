# Development Log

## 2026-11-18 — Day 6 documentation system

- Created a standard-library repository index generator.
- Generated repository inventory, function/symbol index and Python import dependency map.
- Included tracked and visible untracked files while excluding local secrets, databases, Finder metadata, generated output, caches and dependency directories.
- Documented architecture, data flows, feature ownership and cleanup observations.
- Identified `auth.py` as untracked and not integrated into the active FastAPI route path.
- Confirmed `static/service-worker.js` is served by the application.
- Recorded `dist/backend` as a tracked packaged runtime artifact.
- Documentation review and validation remain required before closing issue #116.

## 2026-12-06 — GitHub and workplace-memory coding bridge

- Added a repository-scoped GitHub REST broker with macOS Keychain credential storage, bounded responses, fixed-host requests, redirect rejection and commit-pinned source snapshots.
- Added local coding-mode connection/status/disconnect and authenticated issue retrieval endpoints; GitHub reads fall back to the local committed snapshot when no connection is configured.
- Added per-run opt-in retrieval of project-specific workplace conversation excerpts with credential redaction; retrieved content is explicitly treated as untrusted historical evidence.
- Added coding-mode UI controls for GitHub connection, selecting remote source snapshots and opting into workplace memory.
- The isolated worker still receives only an allowlisted source snapshot and selected context, never the GitHub token. No automatic merge or direct live-checkout mutation is enabled.
- Validation and publication workflow remain in progress; see the integration branch for the current implementation.

## Updating this log

Add dated entries for meaningful architecture, documentation, validation and maintenance changes. Keep implementation details in the relevant feature documents.
