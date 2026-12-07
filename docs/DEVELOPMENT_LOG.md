# Development Log

## Development priorities

1. Provider setup and configuration (#71, #75).
2. Provider compatibility and core regressions (#103, #101), alongside provider setup.
3. Verify Google Tasks and generated documents (#115, #117).
4. Improve quota accuracy before adding model fallback (#66, #68).
5. Verify phone usability and document phone development (#113, #118).

Prioritize reliable everyday workflows before native distribution, the extension marketplace, and multi-agent features.


## 2026-11-18 — Day 6 documentation system

- Created a standard-library repository index generator.
- Generated repository inventory, function/symbol index and Python import dependency map.
- Included tracked and visible untracked files while excluding local secrets, databases, Finder metadata, generated output, caches and dependency directories.
- Documented architecture, data flows, feature ownership and cleanup observations.
- Identified `auth.py` as untracked and not integrated into the active FastAPI route path.
- Confirmed `static/service-worker.js` is served by the application.
- Recorded `dist/backend` as a tracked packaged runtime artifact.
- Documentation review and validation remain required before closing issue #116.

## 2026-11-27 — Portable AI development context (#99)

- Added a model-neutral project overview, roadmap navigation, architecture ownership, development conventions and handoff format in `PROJECT_CONTEXT.md`.
- Added `AGENTS.md` as a short entry point for compatible coding assistants.
- Added `scripts/export_ai_context.py` to export committed documentation and optionally live GitHub issue metadata/body, plus offline unit tests.
- Linked the workflow from the README and documentation index. GitHub issue state remains the source of truth for the roadmap.
- The exporter is limited to committed, explicitly allowlisted documentation; live issue retrieval is opt-in. No runtime/provider behavior is changed.

## 2026-11-30 — Copilot entry instructions

- Added concise Copilot-specific entry guidance that points to `AGENTS.md` and `PROJECT_CONTEXT.md`.
- Consolidated durable product and development context in the canonical project files rather than maintaining a separate full-length coding-agent handoff.
- No application behavior changed.

## 2026-12-06 — Two-agent development workflow (#151)

- Added `docs/TWO_AGENT_DEVELOPMENT_WORKFLOW.md` defining independent assistant roles, access boundaries, isolated branches/worktrees, file ownership, durable checkpoints, recovery/takeover and the #149 pilot procedure.
- Clarified that GitHub connector operations can change remote repository state when authorized but do not grant local Mac filesystem or terminal access.
- Kept task-specific progress and acceptance evidence in GitHub issues and PRs. The #149 pilot and maintainer acceptance remain outstanding.

## Updating this log

Add dated entries for meaningful architecture, documentation, validation and maintenance changes. Keep implementation details in the relevant feature documents.
