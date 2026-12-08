# Development Log

## 2026-12-08 — PR #160 clarification-safe multi-output continuation

- Corrected polar-question recognition for coordinated nonprofit/charitable status descriptors while retaining conservative rejection of genuine either-or selection questions.
- Rebuilt pending clarification recovery around the contiguous user/assistant question chain so a new task or cancellation cannot reach back to an older request. Added a host-side consistency check that independently matches the assessor's context to the exact pending original request, question chain, accumulated answers and latest response before restoring authorization.
- Preserved original task constraints and all accepted answers in the effective task message used for tool selection, document-contract construction and writer authorization.
- Added standalone `spreadsheet` as an XLSX format alias without changing the explicit-format substitution guard. Added structured `skipped`, `writer_failed`, `verification_failed` and `verified` outcome states while retaining existing `success` compatibility.
- Added deterministic regressions for the reported multi-turn PDF/XLSX scenario, polar versus alternative questions, model-confirmed substantive answers, stale-task and cancellation isolation, all required spreadsheet aliases, independent two-output success/failure/unattempted cases, and the writer/verifier boundary. Updated generator-owned feature-map navigation and its tests.
- Tightened completion attribution after independent review found that a failed PDF could otherwise be used as the reason for an unattempted spreadsheet. Missing outputs now use only same-format failures, explicitly report never-attempted outputs, and carry `required_formats` only for blocked format-substitution attempts so the existing PDF-versus-Word refusal remains correctly attributed. A first run on `13dc0f447063950df8ce74effdc078dcb535aa10` exposed that existing substitution regression; the attribution metadata and explicit assertion corrected it.
- Final Project checks passed on code commit `4f3bb51b8c1ec3847e3c8773c4d659c551336fee`: [push run #1126](https://github.com/Yang-128/my-ai-agent/actions/runs/48132068827) and [pull-request run #1127](https://github.com/Yang-128/my-ai-agent/actions/runs/48132083488) each completed `python scripts/check.py`; 298 offline tests ran with `OK`. Generated-index workflow [run #19](https://github.com/Yang-128/my-ai-agent/actions/runs/48132068554) passed and regenerated the repository/function/feature/dependency indexes; the bot snapshot is `c6d95ae4660e1ee25f62a97ce11691b21781f0cd`.
- Earlier successful checks on code commit `54f3d4878d21290c9643458c111c8f0c9999e943` ran 298 tests on push #1116 and PR #1117. The subsequent bot-snapshot PR rerun on `8d99d0cdce61d92e5ea19208db1da99b30860798` was `action_required` with no jobs scheduled. The new code commit `4f3bb51b8c1ec3847e3c8773c4d659c551336fee` has green push and PR checks. No local checkout run, live provider, live research, or macOS visual document inspection is claimed.

## 2026-12-08 — PR #160 advisory-regex CI correction

- The first Project checks run for commit `8391442af174b6e68c406c3b60c51c921ea941e5` exposed two missed cases: `I am about to create` and `We are planning to create`. The new alternatives omitted the whitespace between `to` and the action verb.
- Added the missing separators. The full regression suite is being rerun on this correction; the failed first run is retained as a failure, not counted as validation.

## 2026-12-08 — PR #160 final-review follow-up

- Expanded advisory-intent rejection to cover first-person contractions, prospective intentions, preference constructions and advice questions, including all five additional examples from Agent B. The execution-boundary regression asserts that the writer is never called for these prompts while both direct assistant-request positive controls remain authorized.
- Narrowed advisory masking to the matched action cue instead of the rest of the sentence. Added the mixed-clause regression `Should I create a PDF report, or can you create a PDF report for me?` to ensure the subsequent assistant-directed instruction still authorizes creation.
- Added direct validator coverage for the user-supplied `[!!!](https://example.org/source)` title case, which must fail closed, plus exact-match Chinese and Japanese user-supplied title cases.
- Added both new regressions to the generator-owned feature map and asserted their generated entries. Updated the feature guide and data-flow description. Exact-head Project checks and generated-index workflow are pending for this change; PR #160 remains open/draft and Issue #117 remains open.

## 2026-12-08 — PR #160 exact-head validation after final-review fixes

- Project checks passed on exact code head `aadb782687d096e927d66b4bdfae5f3b863955b7`: [push run #1071](https://github.com/Yang-128/my-ai-agent/actions/runs/48103746764) and [pull-request run #1072](https://github.com/Yang-128/my-ai-agent/actions/runs/48103765685) each ran 285 tests and reported `OK`.
- Generated-index workflow [run #14](https://github.com/Yang-128/my-ai-agent/actions/runs/48103747545) passed. The generator executed and confirmed all four checked-in indexes were current. The generated feature map contains no `Lnull`, one document-contract section, and navigation entries for advisory rejection, preserved mixed-clause instructions, and user-supplied empty/CJK title regressions.
- PR #160 remains open and draft; Issue #117 remains open pending Agent B's independent re-review and separate environment-specific acceptance. macOS rendered-PDF inspection, live search/fetch-to-document, live provider generation and a realistic full multi-format provider/tool sequence have not been performed.

## Development priorities (reviewed 2026-12-08)

1. Finish provider/model compatibility evidence and core regression coverage (#5, #101, #103). Account-specific catalog discovery is now substantially implemented, but the optional live model census and broader end-to-end regression work remain.
2. Complete model selection, capability and quota contracts (#1, #64–#70, #73). Provider setup/configuration (#71, #72, #75) and free-model catalog expansion (#67) are completed; quota provenance and live catalogs have advanced, while tier enforcement, normalized shared-quota accounting and fallback remain.
3. Finish document and artifact acceptance (#33–#39, #117). Agent B's latest re-review of PR #160 found first-person intention/advice authorization gaps, clause-wide advisory masking that suppressed a later direct instruction, and missing user-supplied empty-title regression coverage. The current follow-up addresses all three; exact-head CI now passes 285 tests at `aadb782687d096e927d66b4bdfae5f3b863955b7` (push #1071, PR #1072), and generated-index workflow #14 confirmed current outputs. Independent confirmation, macOS visual inspection and live integration acceptance remain outstanding. Bounded cross-format reading and existing-document editing remain outstanding.
4. Verify phone usability and document phone-based development (#113, #118).

Prioritize reliable everyday workflows before native distribution, the extension marketplace, and in-product multi-agent features.

## 2026-12-08 — PR #160 second-review accuracy remediation

- Reworked document authorization to recognize `no need to`, `must not`, and related negative constructions; instructional clauses are removed before affirmative intent assessment, including mixed informational/how-to questions. Mixed requests retain the permitted artifact while rejecting formats outside the positive target set.
- Replaced first-clause/unique-format accounting with per-artifact expectations. Source-first conversion prompts retain the output format; separate output clauses are accumulated; explicit quantities such as two separate PDF reports produce two expectations; repeated same-format calls beyond the requested count are refused.
- Removed final-component dereferencing from document destination derivation. The MCP writer inspects supplied directory components before normalization and rejects a symlink at the requested output name before overwriting. The verifier keeps the requested lexical path, opens each home-directory component from a trusted directory descriptor with no-follow semantics, and reads the file through a pinned descriptor. Device, inode, size, modification time, and change time are compared before and after verification. This is not a claim that the path-based writer is fully race-safe.
- Verification now compares saved text/value content with the content passed to the writer. XLSX validation preserves formula expressions (`data_only=False`), CSV parsing is strict and compares expected rows, and HTML visible-text parsing excludes script/style/head/template and hidden content. These checks do not establish visual fidelity or semantic quality.
- Added regressions for negative authorization, combined how-to questions, source-first conversions, separate output clauses, multiple same-format artifacts, over-count calls, symlink overwrite, incomplete DOCX, script-only HTML, malformed CSV, and formula-only XLSX. The focused document test module now contains 27 test methods.
- Updated feature and data-flow documentation to distinguish content-preservation checks from visual/semantic validation and to describe the writer's remaining race limitation. Updated the repository-map purpose, symbol/function index, feature implementation map, and generator metadata; checked the new line references against the current source. The generator itself was not executed in this GitHub-only editing session.
- At the time of this initial remediation entry, exact-head CI was pending. The subsequent review-fix head `06ed3428916a0ce0f37a11e33a96ac97f4bc2325` passed push run #1019 and pull-request run #1020 with 277 tests. No local macOS visual inspection or live-provider/research run has been performed; PR #160 remains draft and Issue #117 remains open pending independent confirmation and environment-specific acceptance.

## 2026-12-08 — PR #160 final independent review follow-up verified

- Closed the advisory authorization edge cases by excluding user-directed action statements and questions, including `Should I create`, `Can I create`, `I should/can/need to create`, `whether I should create`, and `whether to create`. Execution-boundary tests assert the writer is not called. Direct assistant-directed requests such as `Can you create a PDF report?` remain authorized.
- Fixed Unicode citation comparison using NFKC normalization, case-folding and preservation of Unicode letters, numbers and combining marks. Added matching Chinese/Japanese cases, mismatched Chinese/Japanese rejection, and rejection of empty normalized labels/titles.
- Project checks passed on code commit `f85af74a8ca7702e83d94376ce3afdceb1cb39d6`: [push #1043](https://github.com/Yang-128/my-ai-agent/actions/runs/48028029738) and [pull-request #1044](https://github.com/Yang-128/my-ai-agent/actions/runs/48028039815) both ran 283 tests and reported `OK`.
- [Generated-index workflow #9](https://github.com/Yang-128/my-ai-agent/actions/runs/48028029714) passed and regenerated the repository, function, feature and dependency indexes. Bot snapshot commit: `095823fb2e82d47361d0aa7860e5d05f9a8cc62e`.
- No macOS visual inspection, live search/fetch-to-document run, live provider generation or realistic full multi-format chat sequence was performed. Final independent review of the new exact head remains required. PR #160 remains draft and Issue #117 remains open.
## 2026-12-08 — PR #160 positive authorization control and final exact-head checks

- Added the direct-assistant positive control to the generator-owned feature-map inventory and a generator regression asserting that it appears alongside the advisory-question rejection coverage.
- The updated Project check suite passed **283 tests** on code commit `574d130fd9f63f13327f0f3ef2bc16fa8227d3f2`: [push run #1052](https://github.com/Yang-128/my-ai-agent/actions/runs/48028520260) and [pull-request run #1053](https://github.com/Yang-128/my-ai-agent/actions/runs/48028529830).
- Generated-index workflow [run #11](https://github.com/Yang-128/my-ai-agent/actions/runs/48028520284) passed and regenerated the maps at bot snapshot `0fed9510d8e8849feed0b2cef30ab54e1134f11b`. The generated map now lists both advisory rejection and direct assistant-directed authorization tests.
- No macOS PDF render inspection, live citation retrieval, live provider generation or full live multi-format chat sequence has been run. PR #160 remains draft; Issue #117 remains open pending Agent B's final independent confirmation and those separate acceptance gates.
## 2026-12-08 — PR #160 generated navigation refinement

- Added the positive control test `test_assistant_directed_creation_request_remains_authorized` to the generated feature-map inventory, alongside the advisory writer-blocking regression. The generator test now asserts this navigation entry is emitted, so both rejected advisory questions and permitted assistant-directed requests are discoverable.
- The exact-head validation on code commit `f85af74a8ca7702e83d94376ce3afdceb1cb39d6` passed 283 tests on push #1043 and PR #1044; this navigation-only generator/test change will receive fresh checks on its new commit.
## 2026-12-08 — PR #160 final-review advisory authorization and Unicode citation remediation

- Added an advisory-intent mask before affirmative creation classification. Questions about the user's own possible action (`Should I create a PDF report?`, `Can I create a PDF report?`, `Tell me whether I should create a PDF report`, and `I am researching whether to create a PDF report`) no longer authorize a file. Execution-boundary regressions assert that the writer is never invoked.
- Replaced ASCII-only citation-label normalization with Unicode NFKC normalization and case-folding that retains Unicode letters, numbers and combining marks. Empty normalized citation labels and retrieved/user-supplied titles are rejected rather than compared as empty strings.
- Added exact-match Chinese and Japanese citation regressions, mismatched Chinese and Japanese title rejection, and empty-normalization rejection for both citation labels and retrieved titles.
- Updated the feature guide and data-flow documentation to describe advisory-request exclusion and Unicode title matching. Extended the feature-map generator's test inventory for the new authorization and Unicode regressions; the automatic branch workflow will regenerate all four indexes.
- Exact-head Project checks passed on code commit `f85af74a8ca7702e83d94376ce3afdceb1cb39d6`: push run #1043 and pull-request run #1044 each ran 283 tests and reported `OK`. Generated-index workflow #9 also passed and committed generated documentation at `095823fb2e82d47361d0aa7860e5d05f9a8cc62e`. PR #160 remains draft and Issue #117 remains open; macOS visual and live-integration acceptance limitations remain unchanged.
## 2026-12-08 — PR #160 citation-title boundary and generated-map reproducibility checkpoint

- Added a final guard requiring every URL in a research/source section to be rendered as a titled Markdown citation link. A URL present in retrieved results is not sufficient on its own: the visible label must also match its retrieved/user-supplied title. Added a regression for an unlabelled bare URL in a Sources section.
- Removed the redundant duplicate document-contract section from `generate_feature_code_map()` and added an assertion that generated output contains exactly one such section.
- Widened the index-snapshot workflow path filter to source changes while excluding the four generated index outputs and its own workflow, so subsequent code edits regenerate the maps without creating a bot loop.
- The generator workflow [run #7](https://github.com/Yang-128/my-ai-agent/actions/runs/48025164775) passed and regenerated the index snapshot at `d94e5893fad1121422811bc1b2fefa993cb320ab`. The generated feature map has one document-contract section, one chat source-capture section and no `Lnull`; the dependency map lists `document_contract` under `chat.py`.
- Project checks [push run #1030](https://github.com/Yang-128/my-ai-agent/actions/runs/48025164783) and [pull-request run #1031](https://github.com/Yang-128/my-ai-agent/actions/runs/48025174136) passed with 278 tests on code commit `aadb317a17b4722c4f1a247b3ee37a017d56aa2d`. The bot-generated index snapshot contains no source-code changes. The separate PR workflow associated with the bot commit was `action_required`; the normal-authored code commit's push and PR workflows passed.
- PR #160 remains open and draft; Issue #117 remains open. Agent B's final confirmation, rendered macOS visual inspection, and a live web-search/fetch-to-document run are still outstanding.
## 2026-12-08 — PR #160 Agent B second-pass findings addressed

- Tightened affirmative document authorization: `write` is a file-creation verb only when it explicitly targets a file/document or directs content into a supported output format. Content/topic constructions such as `write about why PDF documents are hard to read` no longer authorize file creation. Negation covers modal and preference forms including `can you not create` and `prefer not to create`; regressions assert that the writer is never invoked.
- Strengthened research citation provenance: search results and fetched-page root URLs/titles are accepted; outgoing links on fetched pages remain discovery hints only. Every source URL must be a titled Markdown citation link. Its displayed label must match the actual retrieved title or an explicitly titled user-supplied reference; bare/unlabelled URLs, unsupported destinations and mismatched labels are rejected before writing.
- Enabled ReportLab `LongTable` within-row splitting for oversized cells and added an actual PDF regression whose single table row spans multiple pages, checking the opening/closing markers, complete page parsing and repeated headers.
- Expanded `scripts/generate_code_map.py` to generate all document authorization, research provenance, manual execution, writer and test navigation sections. Added generator regression tests for no `Lnull` entries and for `chat.py`'s `document_contract` import. Cleaned duplicate/invalid file-purpose entries. The generator ran in the PR branch workflow and the generated repository, function, feature and dependency indexes were regenerated from source.
- Broadened the generated-index workflow trigger to source changes while excluding its own workflow and the four generated index outputs, preventing stale generated references and bot-commit loops. The generated maps contain the chat dependency and the new citation/oversized-row test locations.
- Exact-head Project checks for review-fix head `06ed3428916a0ce0f37a11e33a96ac97f4bc2325` passed on push run #1019 and pull-request run #1020 (277 tests each). The generator workflow regenerated the four indexes in bot commit `6544d7562918ae5f28507d8fa74e3e72aae0262c`.
- No local macOS PDF rendering or live search/fetch/provider integration run has been performed. CI establishes parser/page-flow/content behavior, not pixel-level clipping or publisher credibility. PR #160 remains draft and Issue #117 remains open pending Agent B's final confirmation and environment-specific acceptance.
## 2026-12-08 — PR #160 staged writers, PDF layout and manual-tool verification

- Extended the existing mac_create_document writer rather than adding another writer path. All supported formats are generated into a temporary sibling directory, validated using the existing document_contract format parser against the supplied content, and published only after validation. Overwrite uses atomic replacement; new files use no-clobber hard-link publication. Failed generation, parse, write or permission operations leave an existing destination unchanged.
- Improved PDF pagination for long paragraphs and Markdown pipe tables with wrapped cells, split-capable rows and repeated table headers. HTTP(S) source URLs remain visible and clickable; Markdown citation labels are retained alongside their URLs. Exact URL comparisons prevent a punctuation-level URL substitution from passing text-token verification. HTML href destinations are now included in the same content-preservation contract.
- Applied verify_document_artifact to manual POST /api/tools/{tool_name}/run calls for mcp_mac_create_document. The manual route returns artifact metadata only after host-side verification; mismatch or verification failure produces an HTTP error rather than a false success. Other tools are unchanged.
- Added regressions for large/multi-page PDF content and tables, source-link annotations, uncited output, exact URL substitutions, non-PDF staged verification and permission failures, existing-file preservation, strict CSV failure, partial PDF/DOCX completion, and successful/mismatched manual document-tool execution.
- Updated the feature guide, data flow and dependency map, and refreshed affected navigation references in the function and feature code indexes. The documented scripts/generate_code_map.py generator could not be executed in this GitHub-only editing session; those generated references are manually synchronized and still require an actual generator run in a local checkout.
- Exact-head GitHub Actions validation passed on push run [#973](https://github.com/Yang-128/my-ai-agent/actions/runs/48018670570) and pull-request run [#974](https://github.com/Yang-128/my-ai-agent/actions/runs/48018678835), both on `b969b1d39e2a81c8ac92828d2e6c387456017a23` with 269 tests. This includes the same-turn web-search/fetch citation URL grounding guard. No local `.venv` run, macOS UI/render inspection, or live-provider run has been performed. PR #160 remains draft; Agent B's second-pass review remains outstanding; Issue #117 remains open pending independent review and macOS visual validation.

## 2026-12-07 — Issue #117 chat-level artifact verification

- Added `document_contract.py` to capture explicit document-creation requests and output formats, reject format substitutions and prohibited creation, verify the actual saved file, and build the final response from host-side outcomes rather than model claims.
- Integrated verification into both ordinary chat tool execution and the mixed email/document preparation path. Verified files under the Documents library receive the existing PDF preview and original-download links; failed, missing, malformed, empty, or mismatched outputs are reported as not created or not verified.
- Added eight focused regressions covering format/source parsing, how-to questions, explicit prohibition, format substitution, absent tool results, on-disk PDF verification, actual chat success/failure, and preview/download route behavior.
- Updated the document feature guide and end-to-end data-flow documentation. Updated `scripts/generate_code_map.py` with the new module's purpose and a document-verification feature section so the documented index regeneration step continues to work. Generated inventory, dependency and symbol indexes have not been regenerated in this GitHub-only editing session; run the generator before merge rather than editing generated files by hand.
- GitHub Actions Project checks run #846 passed on the final PR head `93a0ec3ebcfb12e827f7db4ccb05b0a1e61e1de5` (239 tests; Python compilation, JavaScript validation and the full offline unit suite). No local macOS runtime or live-provider test was performed.
- Draft PR [#160](https://github.com/Yang-128/my-ai-agent/pull/160) remains open for independent review. Issue #117 remains open: broader document acceptance, citations and layout/multi-page validation are not claimed complete.


## 2026-12-07 — Agent A issue and PR maintenance audit (#130–#158)

- Reviewed every numbered record #130–#158, fetched actual pull-request state and changed-file lists, checked the current `main` head, compared open documentation/coding branches with that head, and cross-checked the relevant parent roadmaps (#20, #22 and #25), related issue records and current feature documentation.
- Provider work: #130 is merged and explicitly supersedes closed #128; #132 separately completes provider-manager/configuration persistence and closes #75. #71, #72 and #75 are closed as completed. This is not duplicate work with #19: the normalized adapter registry, provider-independent routing and fixture-adapter proof remain outstanding, so #19 and Phase 3 stay open.
- Other provider/model work: #137 adds mocked-transport provider streaming coverage and advances #101/#103; #140 adds quota provenance and advances #66; #157 merges account-specific model catalogs and capability filtering. The related model-tier, normalized capability and quota-accounting issues remain correctly open. #133 remains open and depends on the controlled execution foundation in #135.
- Coding workflow: #135 remains open, but its first implementation PR #136 merged on December 7. The real Docker isolation/cleanup run, real Flash-Lite issue run and broader multi-project/provider, persistence and review/apply acceptance are still outstanding. Corrected the stale #135 statement that PR #136 had not merged.
- Document/artifact work: #138–#146 deliver PDF verification, Google Tasks approval regressions, document downloads/previews, calculations and document attachment/Office generation increments. Their parent scopes remain partial where the issues specify remaining shared-reader, live/chat invocation, editing, sorting or end-to-end file acceptance. #147 delivers durable execution progress and recovery; #30 is closed as completed and #20 checks it. #148 remains an unmerged documentation PR for the architecture/data-flow description and issue-completion gate; it is not the same deliverable as the broader two-agent pilot in #151, though their documentation-gate guidance should be reconciled.
- Clarification work: #149 is closed as completed through merged PR #156; exact-head GitHub Actions validation passed 171 tests. This does not itself prove the separate two-session maintainer handoff pilot required by #151.
- Documentation PR overlap: #150 was closed without merging and is superseded by the consolidated documentation proposal #153. #134 (portable project context) and #152 (two-agent workflow) remain open source proposals; #153 combines their distinct deliverables with a concise Copilot entry point. These source PRs should not be merged independently while #153 is the intended integration candidate. #153 is still draft/unmerged and its branch is 149 commits behind current `main` (3 commits ahead); #148 is also unmerged and 151 commits behind (4 ahead). #151 remains open because the consolidated docs have not merged and the real two-session recovery pilot and maintainer acceptance are incomplete. Updated #151's integration status and sequence accordingly.
- GitHub/workplace-memory coding: #154 remains open, with implementation proposed in draft PR #155. The PR records a passing 274-test CI run on commit `32133c4`; the exact current head `5883033` is a documentation-only follow-up. Independent Agent B review, local macOS Keychain/GitHub-token checks, Docker smoke testing and live Hydrogen verification remain outstanding. The PR branch is 78 commits behind current `main` (209 ahead) and must be synchronized before final integration. Updated #154 with this evidence and remaining work; no PR #155 source changes or review state were altered.
- Stale status corrected: merged PR #157's description still said it was a draft and unmerged. Appended a dated merge-status correction without changing its historical implementation/validation record.
- Roadmap check: #20 correctly leaves #135 open and marks #30 complete; #22 correctly leaves #19 and #133 plus the remaining provider tier/capability/quota tasks open while #71/#72/#75/#67 are complete; #25 correctly leaves #151 open. The partial issues updated in #158 (#33–#39, #51, #64–#70, #87 and #117) were spot-checked; their status notes correctly retain unfinished acceptance criteria. No parent checkbox was changed on the strength of partial work.
- No additional duplicate issue was found in this range. Confirmed distinct scopes include #133 model recommendations versus #135 execution runtime, #109 in-product delegation versus #151 maintainer-operated collaboration, and #151 pilot/workflow versus #148 execution architecture documentation. Historical per-PR test counts remain snapshots; no new runtime tests were run in this GitHub-only audit.

## 2026-12-07 — Agent A follow-up: documentation PR freshness and #151 pilot

- Rechecked PRs #148 and #153 and issue #151 against current `main` at `1c0aeb930c796a217706c98869a11a6488f2a238`.
- PR #153 received Agent B's independent re-review at `e7faff16845203fc005f26069ea1aa3fed56239d`; the five findings were reported resolved, all inline threads are resolved, and Actions run 47724839753 passed. The review is a COMMENT, not an APPROVE. Current comparison is 3 commits ahead / 150 behind and GitHub reports `mergeable=false`; the old review does not cover current `main`.
- PR #148 compares as 4 commits ahead / 152 behind and is not mergeable against current `main`. Its distinct remaining content is absent from main: #30 execution lifecycle/recovery updates in architecture and data-flow docs, the #30 dated log entry, and the general issue-completion gate in the docs index. Reconcile this scope on current main rather than merging the stale branch.
- Agent B has posted a kickoff for the #149 two-session recovery pilot under #151, but no later completion checkpoint is recorded. The kickoff's local-worktree path/branch/commit are historical evidence only and must be revalidated by the maintainer. Keep #151 open until the actual handoff/recovery pilot and local acceptance are demonstrated.
- #19 remains a distinct open provider-adapter architecture objective; provider credentials/onboarding from #130 are only groundwork.
- No branch was rebased or rewritten, no PR was merged, and no application source code or runtime tests were changed/run in this GitHub-only status refresh.

## 2026-12-07 — Issue #130 provider setup and credential audit

- Audited merged PR #130, its changed files, the related issues #19, #71, #72, #75 and #128, Phase 3 parent #22, and the current provider implementation and documentation on `main`.
- Duplicate triage: #130 explicitly supersedes #128, which is closed. No separate open duplicate for provider discovery or API-key management was found. #19 is a broader adapter-architecture objective, not a duplicate of #130.
- Completion check: #130 is already merged (November 26, 2026). Its setup/validation, onboarding and configuration-management scopes correspond to completed #71, #72 and #75. Parent #22 already checks all three as complete; #19 correctly remains unchecked/open.
- Current implementation: provider credentials are validated against fixed provider endpoints with local same-origin restrictions; provider configuration supports validated import/export without secrets; session credentials remain the default; opt-in native macOS Keychain persistence is now implemented with session → Keychain → environment credential precedence. The relevant configuration, credential and keychain test modules are present.
- Remaining roadmap scope: #19 still requires a normalized provider-adapter registry. `providers.py` continues to keep provider-specific descriptors and route client/catalog behavior through provider IDs; the accepted adapter contract for identity, credential validation, catalog discovery, capabilities, quota scope and client creation is not yet complete. #19 was updated to record completed groundwork and this remaining scope.
- Documentation drift corrected: `docs/PROVIDER_CREDENTIALS.md` no longer claims that persistent OS-backed storage is wholly unimplemented; it now distinguishes temporary session credentials from opt-in macOS Keychain storage and its platform limitation. README setup guidance now documents both the in-app flow and the optional `.env` route.
- No Phase 3 checklist change was needed. The historical PR #130 description was left intact as a record of the limitations and validation state at its November 26 merge; the later Keychain implementation is recorded in current documentation instead. This was a documentation/roadmap audit; no runtime test suite was run.

## 2026-12-07 — Agent B issue and roadmap maintenance audit (#1–#130)

- Reviewed the live issue records in #1–#118 and cross-checked the numbered pull requests #119–#130, the six parent roadmap issues (#20–#25), README, feature guide, data-flow guide and current development log against the repository's `main` branch.
- Duplicate triage: #62 duplicates the Phase 2 parent #21 and is already closed with reason `duplicate`; #83 duplicates #82 and is likewise already closed. Similar-looking scopes were retained where they are intentionally distinct, including in-product delegation (#109) versus maintainer-operated agent handoff (#151), using the app on phones (#113) versus developing from phones (#118), and reminder behavior (#50) versus scheduler infrastructure (#110).
- Completion/status drift: #30 remains open although PR #147 merged its durable run/event, progress UI, approval correlation and recovery implementation; the #20 checklist also still marks #30 incomplete. The #20 checklist leaves closed issues #3, #4 and #115 unchecked; #114 was already checked. The #25 checklist leaves closed issue #105 unchecked. Conversely, #23 marks #86 complete even though #86 remains open and its full application-level settings/layout/workflow export and import scope is not complete.
- Partial work requiring issue-description reconciliation: #33–#36 have existing readers/parsers and Office preview work (including PRs #141, #145 and #146), but the shared bounded reader and the remaining format-specific behavior are unfinished. #37–#39 already have document/spreadsheet/presentation creation paths; their existing-file editing requirements remain. #117 has PDF staging/verification and native preview work (#138, #141, #145, #146), while chat-level write-failure handling and end-to-end artifact confirmation remain. #51 has Decimal calculations, grouped totals and bounded unit conversions from PR #143; live chat invocation and tabular sorting remain. #66 has quota-source/provenance display work from PR #140, but the normalized quota contract remains. #64–#70 have provider catalog/capability improvements, including PR #157, but explicit tier enforcement and the shared capability-registry requirements remain. #87 can build on the persisted execution-event foundation from PR #147; searchable/paginated activity history remains.
- Testing/documentation drift: current CI and the development log record 231 passing tests, but the Tests section of `docs/FEATURE_GUIDE.md` still describes the repository as lacking a comprehensive automated suite. `docs/DATA_FLOW.md` still describes Google Tasks as read-only although the approved create/update/delete workflow is implemented and issue #115 is closed. Issue #99's portable-context checklist references PR #134, which remains unmerged; consolidated PR #153 is also still open, so those proposed files are not yet part of `main`.
- Issues #5, #101 and #103 remain open appropriately: the growing offline suite and catalog fixtures do not establish a successful live inference probe for every listed model or complete all cross-layer regressions. #86 also remains open appropriately; the parent roadmap's completion mark is the inconsistency.
- #119–#130 are pull requests rather than issue records (GitHub shares the issue/PR number space); all were inspected as implementation evidence. No issue was closed/reopened, and no issue body or parent-roadmap checkbox was edited during this audit. This entry and the priority refresh are the only intended repository changes.

## 2026-12-07 — Apply Agent B issue-audit corrections

- Closed #30 as completed after confirming merged PR #147 delivered durable run/event persistence, progress reporting, approval correlation and recovery. Added the implementation evidence to the issue and checked its item in parent #20.
- Corrected parent roadmap checklists: checked completed #3, #4 and #115 in #20 (the #114 item was already checked); checked completed #105 in #25; removed the incorrect completed mark from still-open #86 in #23.
- Updated the open, partially implemented issues #33–#39, #51, #64–#70, #87 and #117 with dated implementation evidence and explicit remaining acceptance scope. None of these broader issues was closed on the strength of partial work.
- Reconciled `docs/FEATURE_GUIDE.md` with the automated `scripts/check.py` / GitHub Actions regression workflow and the latest recorded 231-test run. Reconciled `docs/DATA_FLOW.md` with the approved Google Tasks create/update/delete path.
- Re-fetched the updated issue and documentation records after writing. The only repository files in PR #158 remain documentation files; issue and roadmap metadata updates were applied directly through GitHub.


## 2026-12-07 — Restore dynamically available agent-capable models

- Replaced the six-ID Gemini allowlist with account-specific Gemini API discovery: include general-purpose Gemini models and hosted Gemma 4 models when ListModels advertises generateContent, using baseModelId for the generation request. Retained the explicit account exclusions for Gemini 3.8 Flash and 3.7 Flash; filter specialist image-generation, live/audio, TTS, transcription, embedding, and other non-chat endpoints.
- Replaced Groq's short model allowlist with the active IDs returned by the authenticated Models API. Groq chat models are treated as tool-capable; specialized audio, transcription, guard, and Orpheus endpoints and explicitly inactive entries stay hidden. Expanded recognized vision support to Qwen 3.8 27B and Muse Spark Open alongside the already supported Meta vision models.
- Query OpenRouter's own catalog for text-output models advertising the tools parameter. Retain zero-cost text chat models even when image input is separately priced, and mark that image capability unavailable instead of dropping the whole model.
- Applied the same provider eligibility rules to free-model discovery and provider recommendations. Added regression cases for Gemini 4, Gemma 4, Groq MiniMax/Qwen/Muse Spark, OpenRouter vision pricing, and the explicit unavailable/specialist exclusions.
- GitHub Actions Project checks #648 passed on implementation commit `1d389757a3dfe5145044b6f8aaebf1ef44ecf468` (230 tests). Documentation/index regeneration is part of this follow-up.

## 2026-12-07 — Complete provider catalog compatibility audit

- Replaced static provider model allowlists with authenticated account catalogs: active Groq Models API IDs, the OpenRouter text-output/tool-capable catalog, and Gemini's paginated native ListModels response intersected with the paginated OpenAI-compatible model list actually used by this app.
- Preserve all OpenRouter paid and free compatible chat models in the main provider picker. Keep zero-priced text models in the separate free-model discovery view; image/file-specific pricing changes the capability flag rather than hiding otherwise usable text chat.
- Respect OpenRouter's actual retirement date: expired or explicitly deprecated models are hidden, while models with future announced retirement dates remain selectable until retirement.
- Gemini excludes only the exact account-reported failing IDs `gemini-3.8-flash` and `gemini-3.7-flash`; distinct models such as a live-listed Flash-Lite variant are not dropped by a broad prefix rule. Canonical `baseModelId` is matched against the app-compatible endpoint's paginated list.
- Retain Groq models according to the authenticated active-model list and documented tool support; add image capability for Qwen 3.6/3.8 and Muse Spark Open when those IDs remain active for the account.
- Added regression coverage for paid OpenRouter models, image-priced text chat, expired versus future retirement, Gemini compatibility-list pagination, and active Groq model capability variations. GitHub Actions Project checks #725 passed on implementation commit `1fbd28484c713fcdf128f15c3d6fee5f2be2946a` (231 tests).

## 2026-11-18 — Day 6 documentation system

- Created a standard-library repository index generator.
- Generated repository inventory, function/symbol index and Python import dependency map.
- Included tracked and visible untracked files while excluding local secrets, databases, Finder metadata, generated output, caches and dependency directories.
- Documented architecture, data flows, feature ownership and cleanup observations.
- Identified `auth.py` as untracked and not integrated into the active FastAPI route path.
- Confirmed `static/service-worker.js` is served by the application.
- Recorded `dist/backend` as a tracked packaged runtime artifact.
- Documentation review and validation remain required before closing issue #116.

## 2026-12-06 — Coding runner cancellation and recovery hardening

- Host subprocess timeout/cancellation now terminates the complete process group, preventing child processes from surviving or holding inherited output pipes open.
- Cancelled/failed coding runs now return the latest checkpoint ID when the checkpoint was successfully saved, allowing the UI to reload resumable work.
- Added offline regression tests for bounded subprocess output, descendant cancellation and checkpoint-ID recovery.
- Expanded the opt-in Docker smoke test to check host sentinel isolation, symlink rejection, network isolation, nonzero command exits, cancellation and container removal.
- Validation of these follow-up changes is pending GitHub Actions; the real Docker smoke test and live Gemini issue run still require the maintainer's Mac and configured provider account.



## 2026-12-06 — Issue #149 purposeful clarification integration

- Added provider-agnostic intent assessment using the chat request's already-selected provider client and model; the bounded assessment request has no tools or actions.
- Added deterministic recovery of answers to pending single-question clarification turns, preserving the original request and accumulated answers.
- Clarification-only turns are persisted as ordinary assistant messages and bypass execution-run creation; assessment failures fail open to the existing chat path.
- Successful assessment token usage is included in provider request, daily token, and turn usage records when the selected provider returns usage metadata.
- Added focused module and route integration tests, including a regression for generic assistant closing questions.
- The initial remote CI run passed 143 tests; follow-up review identified options-bearing recovery, new-task isolation, document continuation, and malformed optional-usage edge cases.
- No local Mac tests or filesystem operations were performed.

## 2026-12-08 — PR #160 Agent B security/correctness remediation

- Addressed B1 at the execution boundary: `execute_tracked_document_tool` now refuses every document call unless the original user message expresses a document-creation request. Informational/how-to turns cannot create files even if the model emits an erroneous tool call. Expanded negation handling for indirect forms such as “I don't want you to create a PDF”; in mixed positive/negative requests, prohibited formats are enforced individually.
- Addressed B2/B3: output-format extraction now understands Word documents, Excel workbooks and PowerPoint presentations as destination aliases; conversion parsing separates input/source formats from requested outputs; shared destination clauses retain all joined output formats. The final response lists partial successes and every missing requested format.
- Strengthened N1: the verifier independently derives the normalized destination from the tool's filename/folder arguments, requires the MCP-reported path to match it exactly, opens with `O_NOFOLLOW`, checks device/inode/size/mtime identity before and after parsing, and parses through the opened descriptor.
- Strengthened N2: DOCX paragraph/table text, XLSX worksheet cell values and PPTX slide-shape text are traversed; CSV rows and HTML visible text are parsed. PDF signature, strict parsing, page and extractable-text checks remain.
- Added eight adversarial regression methods on top of the original suite: non-creation/how-to execution rejection, indirect negation, source/target alias conversions, shared-target multi-format lists, mixed allow/deny formats, partial multi-format reporting, output-path provenance, and Office-content traversal. The focused module now has 16 test methods.
- Updated all four generated navigation artifacts (`REPOSITORY_MAP.md`, `FUNCTION_INDEX.md`, `DEPENDENCY_MAP.md`, `FEATURE_CODE_MAP.md`) and kept `scripts/generate_code_map.py` aware of the new module. Their entries and current line references were checked against the branch source; the generator itself was not executed in this GitHub-only session.
- GitHub Actions Project checks run #880 passed on final PR head `06c9f423a6cd4362c5a3b553d9fdf0a1b902ee1b` (247 tests; Python compilation, JavaScript validation and the full offline suite). No local macOS runtime or live-provider test was performed.
- B1, B2 and B3 are considered addressed pending Agent B re-review. The manual `/api/tools/{tool_name}/run` endpoint remains outside this chat-level PR scope (N3). PR #160 remains draft; issue #117 remains open for broader document acceptance, independent review and remaining writer/layout/citation validation.


## 2026-12-08 — PR #160 independent security re-review remediation (P1–P3)

- **P1 — clarification provenance:** Added server-persisted, task-bound provenance to assistant clarification messages. The server records a task UUID, conversation ID, exact originating user-message ID and content, ordered assistant-question and user-answer message IDs/content, and the latest pending question. Storage adds a canonical JSON SHA-256 integrity digest. The chat route restores the original request only when the latest assistant message carries valid persisted provenance and every referenced row matches the actual conversation history in exact chronological order. Missing, malformed, stale, altered, non-contiguous, cross-conversation, or model-invented context fails closed. The model may request another clarification in the same task, but cannot create or alter the provenance used by the host validator.
- **P1 — execution boundary and continuation:** Kept the full original request and all accepted answers when a valid clarification continues, including the two-turn PDF/XLSX incident. Added database persistence/privacy coverage, unrelated and keyword-overlap cases, factual unrelated questions, altered provenance/model context, cancellation and new-task isolation, and a model-issued follow-up clarification regression. The chat integration regression injects model-issued PDF and XLSX tool calls after an old PDF request, an unrelated photosynthesis question, and the answer `no`; it asserts neither writer nor verifier runs, the historical request is not restored, and the response does not claim successful creation.
- **P2 — multi-format attribution:** A rejected third-format substitution is now kept as an independent skipped event for multi-output requests. PDF and XLSX completion states are derived from their own attempts and verification outcomes; an output with no attempt is reported as not attempted. The prior single-output substitution attribution (including PDF-versus-Word protection) is retained. Added user-facing completion assertions for PPTX rejection alone, PDF success plus PPTX rejection, XLSX success plus PPTX rejection, and PDF writer failure plus PPTX rejection; the existing single-format regression remains in the suite.
- **P3 — generated documentation and log:** Updated `scripts/generate_code_map.py` and `tests/test_code_map_generation.py`. The generated `FUNCTION_INDEX.md`, `FEATURE_CODE_MAP.md`, and `DEPENDENCY_MAP.md` were refreshed by the generated-index workflow; `REPOSITORY_MAP.md` required no content change because no repository paths were added, moved, or removed. Feature-map line references were checked against the final source.
- **Validation correction:** The first candidate (implementation commit `cf9b0df1f817aa39fdee7eb6d380afa26a612c5d`) failed Project checks run #1173 with 11 failures. The failures exposed positive regression fixtures that still used transcript-only questions and a display-text normalization issue for option-bearing questions. Valid positive fixtures were updated to include persisted provenance; unrelated/negative fixtures remain unbound; question display normalization was restored without weakening exact stored-message validation.
- **Successful code validation:** On implementation commit `4597a3531d2682c4ac13b089f00b2e4a0e691bfe`, Project push run [#1178](https://github.com/Yang-128/my-ai-agent/actions/runs/48141370920) passed `python scripts/check.py`, including Python compilation, JavaScript syntax checks, and the complete test suite: **306 tests passed**. Project PR run [#1179](https://github.com/Yang-128/my-ai-agent/actions/runs/48141388009) also passed against base `9c955224f9aaeb681f1125a41c779bef9fc6528b`.
- **Generated-index validation:** Generated documentation workflow [#22](https://github.com/Yang-128/my-ai-agent/actions/runs/48141370803) passed on the same implementation commit, including `python scripts/generate_code_map.py` and its generated-index commit. The resulting bot commit is `39d6eeea9fc5eb33f0f8a3f1246742fac0f81af6`.
- **Additional P1 self-review:** Removed automatic provenance extension from ordinary assistant response text. A question-shaped final answer is not treated as a task clarification; only the structured intent-assessment branch, after validation of the existing chain, may append another question. Added `test_ordinary_assistant_question_does_not_create_task_provenance`: a valid task clarification is answered, the ordinary assistant replies with an unrelated photosynthesis question, and the subsequent `no` cannot recover the previous task. The separate document execution-boundary regression still proves that neither PDF nor XLSX writer/verifier executes after the original unrelated-question reproduction.
- **Final exact-head validation:** The final source/test commit is `9e13ae7f1c3e682c23af89ad4ca3e4077fd5dd05`. Project push run [#1188](https://github.com/Yang-128/my-ai-agent/actions/runs/48142965658) passed `python scripts/check.py` and all **307 tests**; Project PR run [#1189](https://github.com/Yang-128/my-ai-agent/actions/runs/48142981514) passed. Generated-index workflow [#26](https://github.com/Yang-128/my-ai-agent/actions/runs/48142965519) regenerated the indexes successfully.
- **Final generator/test-map and log commit:** Commit `ee4324b12d9e4ba9eab598dd7aa8e086c7ca9490` added the ordinary-assistant-question regression to the feature map and strengthened its generator assertion. Project push run [#1191](https://github.com/Yang-128/my-ai-agent/actions/runs/48143350288) and PR run [#1192](https://github.com/Yang-128/my-ai-agent/actions/runs/48143362444) both passed the complete **307-test** suite. Generated-index workflow [#27](https://github.com/Yang-128/my-ai-agent/actions/runs/48143350298) passed and produced documentation commit `715dcff31ecc1d1a64064daa5c0d79f410dafa42`, which is the current PR head before this log-only update. Project push run [#1188](https://github.com/Yang-128/my-ai-agent/actions/runs/48142965658) passed `python scripts/check.py` and all **307 tests**; Project PR run [#1189](https://github.com/Yang-128/my-ai-agent/actions/runs/48142981514) passed. Generated-index workflow [#26](https://github.com/Yang-128/my-ai-agent/actions/runs/48142965519) regenerated the indexes successfully and committed generated documentation at `aa76bad108f50765425b8f2aba62410dc4250003`.
- **Intermediate regression correction:** PR run #1187 failed because the new ordinary-assistant test used an active document-creation task, for which the route correctly returned document-completion status rather than ordinary model text. The test fixture was corrected to use an informational task; the final 307-test push/PR runs above passed.
- **Scope and limitations:** No local macOS runtime or live-provider test was performed. Legacy clarification turns without stored provenance intentionally cannot recover historical task authorization and must be re-established by the user. The digest detects inconsistent metadata under the trusted application-storage model; it is not a defense against an attacker with direct write access to the database. The manual `/api/tools/{tool_name}/run` endpoint remains outside this chat-level PR scope. PR #160 remains open and unmerged pending Agent B's independent review.

## Updating this log

Add dated entries for meaningful architecture, documentation, validation and maintenance changes. Keep implementation details in the relevant feature documents.

## 2026-12-06 — Issue #149 clarification recovery follow-up

- Started isolated branch `agent-b/issue-149-recovery-v2` from the independently reviewed follow-up commit.
- Replaced phrase-only task detection with context-sensitive handling for common new-task openings and imperative format/style answers that directly answer the pending question.
- Tightened persisted options parsing to require two to four distinct, non-empty slash-separated choices within the emitted length bounds.
- Added regressions for reminder creation, alternate booking phrasing, imperative memo-format answers, malformed options suffixes, and unsaved document retry restoration.
- GitHub Actions Project checks run #387 passed all 156 tests on commit `7ffde9238544d8a36e537ea24d790305ef2b622d`; no local Mac tests or filesystem operations were performed.

## 2026-12-07 — Issue #149 clarification recovery revision 3

- Started isolated branch `agent-b/issue-149-recovery-v3` from the reviewed recovery revision 2 head.
- Tightened deterministic recovery: only short answer-like fragments and explicit format answers are attached immediately. Longer or uncertain declarative turns fall through to the already-selected model assessment instead of being silently appended to stale context.
- Extended the bounded model assessment contract with an `answer` decision. The selected model may confirm a direct answer only when the transcript contains a recoverable pending clarification; otherwise the turn proceeds normally.
- Restricted format-answer matching to explicit format/style/tone/length/structure questions, avoiding incidental matches such as “Which report are you referring to?”
- Aligned model option validation with the persisted 180-character `Options:` suffix limit.
- Expanded cancellation recognition for “Stop working on that” and “I don't need this anymore”.
- Added regression tests for the reported new-task variants, unrelated memo/report case, cancellation, model-confirmed clarification answers, and aggregate options length.
- Remote CI pending; no local Mac tests or filesystem operations performed.


## 2026-12-06 — Chat history and provider picker usability

- New chats are client-side drafts until the first message is sent; history refresh no longer creates a persisted empty conversation. History listing removes legacy empty placeholders only when they have neither messages nor execution records.
- Conversation summaries are generated as metadata in the existing intent-assessment request, persisted with user turns, and refreshed as the discussion evolves. A one-time storage migration shortens legacy titles that copied the opening prompt.
- Simplified chat and developer workspace copy, removed long tool descriptions and raw parameter schemas from the tool explorer, and retained explicit external-sharing and isolated-execution approvals.
- Set Google Gemini as the primary provider and Gemini 3.5 Flash-Lite as its fixed default. Applied a reviewed allowlist and live API availability check to Gemini/Groq chat pickers and free-model discovery; excluded the reported-unavailable Gemini 3.8/3.7 IDs and non-chat endpoints.
- Added regression tests for summary persistence, legacy title migration, empty-history cleanup, and Gemini model-catalog eligibility. GitHub Actions Project checks #634 passed on code commit `b65392a9247cd726f80fd62d034f53afb00f68eb` (228 tests).

## 2026-12-07 — Issue #149 clarification recovery revision 4

- Tightened deterministic continuation to accept only single-token answer fragments, exact emitted option choices, simple yes/no responses, and explicit format answers that match the pending question.
- Multiword free-form replies now fall through to the already-selected model for question-aware classification; this prevents short elliptical requests such as “A flight to Paris, please” from being silently attached to stale clarification context.
- Added regressions for short independent flight/hotel requests, model-confirmed answers with accumulated prior answers, and exact 180/181-character options serialization boundaries.
- Remote CI verification pending; no local Mac tests or filesystem operations performed.

## 2026-12-07 — Issue #149 clarification recovery revision 5

- Started isolated branch `agent-b/issue-149-recovery-v5` from the independently reviewed revision 4 head.
- Made deterministic single-token recovery question-aware: only recognized values for explicit role, seniority, and programming-language slots remain on the fast path; uncertain values fall through to the selected model.
- Restricted deterministic yes/no recovery to grammatically binary pending questions. Exact persisted options and contextual format answers remain supported.
- Added regressions for unrelated `Weather`, `No`, and `Yes` replies after an open-ended role question, plus valid `Internship`, `Python`, and binary-question answers.
- Remote CI verification pending; no local Mac tests or filesystem operations performed.

## 2026-12-07 — Issue #149 clarification recovery revision 6

- Started isolated branch `agent-b/issue-149-recovery-v6` from independently reviewed Revision 5.
- Tightened the deterministic yes/no fast path: auxiliary-led polar questions remain eligible, while questions containing explicit alternative markers (`or`, `either`, `versus`, `vs.`, or `/`) are routed to selected-model assessment.
- Added regressions for yes/no replies to revision-versus-targeted-suggestions, email-versus-memo, and summarize-versus-rewrite questions, plus positive yes/no coverage for a genuine polar question.
- Revision 5 remains unchanged. Remote CI verification pending; no local Mac tests or filesystem operations performed.

## 2026-12-07 — Issue #149 clarification recovery revision 7

- Started isolated branch `agent-b/issue-149-recovery-v7` from independently reviewed Revision 6.
- Refined the alternative-choice detector so a substantive `or` still blocks deterministic yes/no recovery, while the conventional polar construction `or not` remains eligible.
- Preserved exclusions for `either`, `versus`, `vs.`, and slash-separated alternatives.
- Added positive Yes/No regressions for “Would you like me to proceed or not?”, its comma variation, and “Should I continue or not?” Existing negative alternative-choice regressions remain unchanged.
- Revision 6 remains unchanged. Remote CI and independent review pending; no local Mac tests or filesystem operations performed.

## 2026-12-07 — Issue #149 clarification recovery revision 8

- Replaced the permissive or-not exception with a terminal-clause check: deterministic yes/no recovery accepts one or-not only when it consumes the rest of the pending question, apart from terminal punctuation.
- Any non-terminal or-not phrase, a second disjunction, or existing either / versus / slash alternative marker remains ineligible for deterministic yes/no attachment and falls through to selected-model assessment.
- Added negative regressions for the reviewed full-revision-or-not-a-summary counterexample and a question that continues with a second alternative; preserved the six terminal or-not positive combinations and existing alternative-choice negatives.
- Revision 7 remains unchanged. Exact-head remote CI and independent review pending; no local Mac tests or filesystem operations performed.


## 2026-12-06 — Premium interface and layout refresh

- Reworked the primary browser workspace into a cohesive premium dark visual system spanning navigation, chat welcome state, composer, conversation messages, usage cards, tools inventory, document browser, dialogs, provider controls, and approval surfaces.
- Replaced emoji-led primary and mobile navigation with consistent inline vector icons; aligned welcome suggestions with the intent-first product direction for everyday tasks.
- Rebuilt the experimental coding page as a responsive developer workspace with a session rail, structured workflow sections, refined forms, clear approval boundaries, and a dedicated proposed-patch review panel.
- Preserved the vanilla JavaScript frontend, all existing coding-page DOM IDs, backend routes, provider configuration, chat orchestration, persistence, and approval behavior. No new runtime dependencies or static assets were introduced.
- Kept the main page at 340 lines and appended the visual layer to the existing stylesheet so existing generated feature-map line references remain stable; no generated repository indexes were changed.
- Validation performed: verified all 49 existing coding-page DOM IDs remain present, and verified the main HTML line count is unchanged. A browser-based visual check and the repository test suite were not available in this remote editing environment; CI verification is pending.
