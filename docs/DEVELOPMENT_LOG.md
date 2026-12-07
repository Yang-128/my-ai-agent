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

## Updating this log

Add dated entries for meaningful architecture, documentation, validation and maintenance changes. Keep implementation details in the relevant feature documents.

## 2026-12-06 — Coding runner cancellation and recovery hardening

- Host subprocess timeout/cancellation now terminates the complete process group, preventing child processes from surviving or holding inherited output pipes open.
- Cancelled/failed coding runs now return the latest checkpoint ID when the checkpoint was successfully saved, allowing the UI to reload resumable work.
- Added offline regression tests for bounded subprocess output, descendant cancellation and checkpoint-ID recovery.
- Expanded the opt-in Docker smoke test to check host sentinel isolation, symlink rejection, network isolation, nonzero command exits, cancellation and container removal.
- Validation of these follow-up changes is pending GitHub Actions; the real Docker smoke test and live Gemini issue run still require the maintainer's Mac and configured provider account.

