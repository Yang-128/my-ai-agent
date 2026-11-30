# Development Log

## Development priorities

1. Provider setup and configuration (#71, #75).
2. Provider compatibility and core regressions (#103, #101), alongside provider setup.
3. Verify Google Tasks and generated documents (#115, #117).
4. Improve quota accuracy before adding model fallback (#66, #68).
5. Verify phone usability and document phone development (#113, #118).

Prioritize reliable everyday workflows before native distribution, the extension marketplace, and multi-agent features.


## 2026-11-30 — Portable AI coding-agent handoff

- Added `docs/AI_CODING_AGENT_HANDOFF.md` to preserve the product vision, architecture overview, durable development decisions, maintainer workflow, environment preferences, validation commands and first-session checklist for coding assistants outside ChatGPT.
- Added `.github/copilot-instructions.md` so GitHub Copilot receives concise repository-specific guidance automatically.
- Added the handoff to the developer documentation index.
- Recorded that the current repository does not contain `docs/ROADMAP.md`; agents should use the relevant GitHub issue and parent roadmap issue alongside the generated documentation maps.
- This is a documentation-only handoff. No application code or credentials were changed. The branch has not yet been locally checked out or tested in Copilot.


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
