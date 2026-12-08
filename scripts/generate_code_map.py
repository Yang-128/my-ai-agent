#!/usr/bin/env python3
"""Generate repository inventory, symbol index, and dependency map."""
from __future__ import annotations

import ast
import re
import subprocess
import json
import tomllib
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"

EXCLUDED_PARTS = {
    ".git", ".venv", "node_modules", "__pycache__", "target",
    "gen", ".pytest_cache", ".mypy_cache",
}
EXCLUDED_NAMES = {
    ".env", "conversations.db", "google_calendar_token.json",
    "google_oauth_state.json", "pending_calendar_events.json",
    "pending_gmail_messages.json", ".DS_Store",
    "issue-117-regenerate-docs.yml",
}

def git_output(*args):
    result = subprocess.run(
        ["git", *args], cwd=ROOT, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    return result.stdout.splitlines() if result.returncode == 0 else []

def safe_path(value):
    path = Path(value)
    return (
        not any(part in EXCLUDED_PARTS for part in path.parts)
        and path.name not in EXCLUDED_NAMES
        and not path.name.endswith((".pyc", ".sqlite", ".sqlite3"))
    )

def file_purpose(name):
    purposes = {
        "docs/EXTENSION_MANIFEST.md": "Extension package format and manifest contract.",
        "CONTRIBUTING.md": "Contribution workflow and bug reporting.",
        ".github/pull_request_template.md": "Pull request checklist.",
        "calculations.py": "Decimal calculations and unit conversions.",
        "tool_loading.py": "Tool loading and capability expansion.",
        "provider_keychain.py": "Secure provider credential storage in the operating-system keychain.",
        "provider_credentials.py": "Provider API-key validation.",
        "provider_configuration.py": "Provider preference and configuration persistence.",
        "gmail_digest.py": "Gmail digest collection and coverage validation.",
        "docs/PROVIDER_CREDENTIALS.md": "Provider credential validation and storage guidance.",
        "docs/PROVIDER_CONFIGURATION.md": "Provider configuration and model-selection guidance.",
        "docs/GMAIL_AND_TOOL_LOADING.md": "Gmail capability loading and tool-scope documentation.",
        ".github/workflows/checks.yml": "Runs offline checks on pushes and pull requests.",
        ".github/workflows/issue-117-regenerate-docs.yml": "Temporary PR artifact export for regenerated documentation indexes.",
        "scripts/check.py": "Checks source syntax and runs the offline unit suite.",
        "tests/test_storage.py": "Tests conversation persistence with a temporary database.",
        ".env.example": "Template for local environment variables.",
        ".gitignore": "Excludes local secrets, data, caches, and generated files.",
        "README.md": "Project overview, setup, usage, and development instructions.",
        "agent.py": "Agent orchestration and execution logic.",
        "app.py": "FastAPI application, HTTP routes, and static hosting.",
        "backend.spec": "PyInstaller backend packaging configuration.",
        "backend_launcher.py": "Entry point for backend and MCP server processes.",
        "calendar_approval.py": "Pending Google Calendar actions and approval handling.",
        "chat.py": "Chat API, streaming, provider calls, and tool orchestration.",
        "document_contract.py": "Chat request authorization, per-artifact accounting, content verification, and result rendering.",
        "dist/backend": "Packaged backend executable for desktop distribution.",
        "gmail_approval.py": "Pending Gmail messages and attachment approval handling.",
        "google_integrations.py": "Google OAuth, Calendar, Tasks, and Gmail API operations.",
        "mcp_client.py": "MCP client connection and tool invocation.",
        "mcp_server.py": "MCP server and local integration tool definitions.",
        "package-lock.json": "Locked Node dependency tree.",
        "package.json": "Node package metadata and Tauri CLI dependency.",
        "provider_ranking.py": "Ranks free providers by model capabilities and daily usage limits.",
        "providers.py": "Provider configuration, model selection, and API clients.",
        "requirements.txt": "Python runtime dependencies.",
        "runtime.py": "Runtime resource and application data path resolution.",
        "scripts/generate_code_map.py": "Generates repository, symbol, and dependency indexes.",
        "scripts/start-web.sh": "Starts the local web development workflow.",
        "src-tauri/.gitignore": "Excludes generated Rust and Tauri build artifacts.",
        "src-tauri/Cargo.lock": "Locked Rust dependency versions.",
        "src-tauri/Cargo.toml": "Rust package metadata and Tauri dependencies.",
        "src-tauri/build.rs": "Tauri build-time configuration.",
        "src-tauri/capabilities/default.json": "Default desktop application capabilities.",
        "src-tauri/src/lib.rs": "Tauri setup, backend process lifecycle, and deep links.",
        "src-tauri/src/main.rs": "Native desktop executable entry point.",
        "src-tauri/tauri.conf.json": "Desktop app, frontend, bundle, and resource configuration.",
        "static/app.js": "Frontend chat, tools, files, usage, and approval interactions.",
        "static/index.html": "Frontend document structure and external UI libraries.",
        "static/manifest.webmanifest": "Web app installation metadata and icons.",
        "static/service-worker.js": "Service worker route and cache lifecycle handling.",
        "static/style.css": "Frontend layout and visual styling.",
        "school_timetable.py": "School timetable parsing and scheduling logic.",
        "task_approval.py": "Google Tasks proposal and approval handling.",
        "storage.py": "SQLite persistence for conversations, messages, and usage.",
        "test_mcp.py": "MCP client/server smoke-test script.",
        "tools.py": "Built-in tool definitions, MCP discovery, and dispatch.",
        "web_search.py": "Web search and webpage retrieval with URL validation.",
        "docs/ARCHITECTURE.md": "Implemented system components and architectural boundaries.",
        "docs/CLEANUP_AUDIT.md": "Cleanup findings, risks, and investigation candidates.",
        "docs/DATA_FLOW.md": "Main chat, approval, authentication, and tool execution flows.",
        "docs/DEPENDENCY_MAP.md": "Generated source imports and declared dependencies.",
        "docs/DEVELOPMENT_LOG.md": "Development progress and validation record.",
        "docs/FEATURE_GUIDE.md": "Feature behavior, implementation locations, and tests.",
        "docs/FEATURE_CODE_MAP.md": "Generated cross-layer feature implementation map.",
        "docs/FUNCTION_INDEX.md": "Generated function, class, method, and constant index.",
        "docs/README.md": "Documentation index and maintenance instructions.",
        "docs/REPOSITORY_MAP.md": "Generated file inventory with purpose and Git state.",
    }
    if name in purposes:
        return purposes[name]
    if name.startswith("src-tauri/icons/"):
        return "Tauri desktop application icon asset."
    if name.startswith("static/icon-"):
        return "Web app icon asset."
    if name.startswith("tests/") and name.endswith(".py"):
        return "Automated regression or integration test."
    if name.startswith(".github/workflows/") and name.endswith((".yml", ".yaml")):
        return "GitHub Actions workflow."
    if name.endswith(".py"):
        return f"Python module for {Path(name).stem.replace('_', ' ')}."
    if Path(name).name == "Dockerfile":
        return "Docker image build definition."
    return f"Repository file: {Path(name).name}."


def inventory():
    tracked = set(git_output("ls-files"))
    status = git_output("status", "--short", "--untracked-files=all")
    untracked = {line[3:] for line in status if line.startswith("?? ")}

    entries = []
    for name in sorted(tracked | untracked):
        if not safe_path(name):
            continue
        path = ROOT / name
        if not path.is_file():
            continue

        category = (
            "Python" if path.suffix == ".py" else
            "JavaScript" if path.suffix == ".js" else
            "CSS" if path.suffix == ".css" else
            "HTML" if path.suffix == ".html" else
            "Rust" if path.suffix == ".rs" else
            "Configuration" if path.name in {
                "package.json", "Cargo.toml", "tauri.conf.json",
                "requirements.txt", "backend.spec",
            } or path.suffix in {".toml", ".json", ".yaml", ".yml"} else
            "Documentation" if path.suffix == ".md" else
            "Other"
        )
        entries.append((
            name, category, file_purpose(name),
            "untracked" if name in untracked else "tracked"
        ))
    return entries


def python_symbols(path):
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return []

    result = []

    def walk(nodes, prefix="", include_constants=True):
        for node in nodes:
            if include_constants and isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if isinstance(target, ast.Name) and target.id.isupper():
                        result.append((node.lineno, "constant", prefix + target.id))

            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                kind = "class" if isinstance(node, ast.ClassDef) else (
                    "async function" if isinstance(node, ast.AsyncFunctionDef) else "function"
                )
                result.append((node.lineno, kind, prefix + node.name))
                if isinstance(node, ast.ClassDef):
                    walk(node.body, prefix + node.name + ".", True)
                else:
                    walk(node.body, prefix + node.name + ".", False)

    walk(tree.body)
    return sorted(result, key=lambda item: (item[0], item[1], item[2]))



def js_symbols(path):
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []

    result = []
    function_patterns = [
        re.compile(r"^\s*(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\("),
        re.compile(
            r"^\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*"
            r"(?:async\s*)?(?:function\b|\([^)]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>)"
        ),
    ]
    constant_pattern = re.compile(
        r"^\s*(?:const|let|var)\s+([A-Z][A-Z0-9_]+)\s*="
    )

    for number, line in enumerate(lines, 1):
        function_match = next(
            (pattern.search(line) for pattern in function_patterns
             if pattern.search(line)),
            None
        )
        if function_match:
            result.append((number, "function", function_match.group(1)))
            continue

        constant_match = constant_pattern.search(line)
        if constant_match:
            result.append((number, "constant", constant_match.group(1)))

    return result


def rust_symbols(path):
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []

    result = []
    constant_pattern = re.compile(
        r"^\s*(?:pub\s+)?(?:const|static)\s+(\w+)"
    )
    pattern = re.compile(
        r"^\s*(?:pub\s+)?(?:async\s+)?fn\s+(\w+)|"
        r"^\s*(?:pub\s+)?(struct|enum)\s+(\w+)|"
        r"^\s*impl(?:<[^>]+>)?\s+([\w:<>]+)"
    )

    for number, line in enumerate(lines, 1):
        constant_match = constant_pattern.search(line)
        if constant_match:
            result.append((number, "constant", constant_match.group(1)))

        match = pattern.search(line)
        if match:
            if match.group(1):
                result.append((number, "function", match.group(1)))
            elif match.group(2):
                result.append((number, match.group(2), match.group(3)))
            else:
                result.append((number, "impl", match.group(4)))

    return result


def imports(path):
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return set()

    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.split(".")[0])
    return found

def javascript_imports(path):
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return set()

    patterns = [
        r"\bfrom\s*[\"']([^\"']+)[\"']",
        r"\bimport\s*[\"']([^\"']+)[\"']",
        r"\brequire\(\s*[\"']([^\"']+)[\"']\s*\)",
    ]
    found = set()
    for pattern in patterns:
        found.update(re.findall(pattern, text))
    return found

def rust_imports(path):
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return set()

    return set(re.findall(r"(?m)^\s*(?:pub\s+)?use\s+([A-Za-z_]\w*)", text))


def frontend_external_assets():
    path = ROOT / "static" / "index.html"
    if not path.exists():
        return set()
    text = path.read_text(encoding="utf-8")
    return set(re.findall(r"https?://[^\s\"'<>]+", text))

def declared_dependencies():
    result = {"Python": [], "JavaScript": [], "Rust": []}

    requirements = ROOT / "requirements.txt"
    if requirements.exists():
        for line in requirements.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                result["Python"].append(line)

    package = ROOT / "package.json"
    if package.exists():
        data = json.loads(package.read_text(encoding="utf-8"))
        for section in ("dependencies", "devDependencies"):
            for name, version in data.get(section, {}).items():
                result["JavaScript"].append(f"{name} {version} ({section})")

    cargo = ROOT / "src-tauri" / "Cargo.toml"
    if cargo.exists():
        data = tomllib.loads(cargo.read_text(encoding="utf-8"))
        for section in ("dependencies", "build-dependencies"):
            for name, value in data.get(section, {}).items():
                version = value.get("version", "unspecified") if isinstance(value, dict) else value
                result["Rust"].append(f"{name} {version} ({section})")

    return result



def generate_feature_code_map():
    """Generate a cross-layer implementation trace for major application features."""
    output = [
        "# Feature Code Map",
        "",
        "> Generated by `scripts/generate_code_map.py`. Line numbers are resolved from the current working tree.",
        "> This is a static navigation aid, not a complete runtime call graph.",
        "",
        "## Usage board",
        "",
        "### End-to-end request and rendering path",
        "",
        "1. `static/index.html` defines the Usage page and its DOM containers.",
        "2. `static/app.js` wires navigation and refresh events.",
        "3. `showUsage()` opens the page and calls `refreshUsage()`.",
        "4. `refreshUsage()` calls `POST /api/usage/refresh`, then `GET /api/usage`.",
        "5. `app.py` refreshes provider quota information and returns daily and turn data.",
        "6. `storage.py` supplies aggregated usage and turn records from SQLite.",
        "7. `refreshUsage()` renders summary cards, provider status, model rows, and reset countdowns.",
        "8. `static/style.css` controls the page layout, cards, table, and responsive behavior.",
        "",
    ]

    def read_lines(relative):
        path = ROOT / relative
        try:
            return path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            return []

    def section(title, relative, patterns):
        lines = read_lines(relative)
        output.extend([f"### {title} — `{relative}`", ""])
        found = 0
        for number, line in enumerate(lines, 1):
            stripped = line.strip()
            if not stripped:
                continue
            for pattern, label in patterns:
                if re.search(pattern, line):
                    output.append(f"- **L{number}** {label}: `{stripped[:180]}`")
                    found += 1
                    break
        if not found:
            output.append("- No matching declarations found.")
        output.append("")

    section("Page structure", "static/index.html", [
        (r'id="usage-page"', "Usage page"),
        (r'id="usage-summary"', "Summary container"),
        (r'id="provider-status"', "Provider status container"),
        (r'id="usage-rows"', "Model rows container"),
        (r'id="refresh-usage"', "Refresh control"),
        (r'class="usage-table-wrap"', "Table wrapper"),
    ])

    section("Frontend behavior", "static/app.js", [
        (r'function showUsage\b', "Page navigation"),
        (r'function showChat\b', "Return navigation"),
        (r'function updateResetCountdowns\b', "Reset countdown renderer"),
        (r'function refreshUsage\b', "Usage data loading and rendering"),
        (r'function isDailyLimitReached\b', "Daily quota status"),
        (r'function hasKnownDailyLimit\b', "Quota availability check"),
        (r'function quotaText\b', "Quota formatting"),
        (r'usageNav\.addEventListener', "Usage navigation event"),
        (r'refresh-usage.*addEventListener|addEventListener.*refreshUsage', "Refresh event"),
        (r'fetch\(["\']/api/usage', "Usage API request"),
    ])

    section("Backend API and refresh", "app.py", [
        (r'@app\.(?:get|post)\(["\']/api/usage', "Usage route"),
        (r'^def run_tool\b', "Manual MCP tool API and document-output verification"),
        (r'^def daily_usage\b', "Usage API handler"),
        (r'^def refresh_usage\b', "Provider refresh handler"),
        (r'^def refresh_openrouter_usage\b', "OpenRouter quota lookup"),
        (r'^def _int_header\b', "Provider header parser"),
        (r'\b(?:get_daily_usage|get_turn_usage|record_usage)\(', "Storage interaction"),
    ])

    section("Chat research source capture", "chat.py", [
        (r"^\s*def execute_with_research_capture\b", "Request-scoped source URL/title capture from search/fetch tool results"),
    ])

    section("Clarification provenance and validation", "intent_assessment.py", [
        (r"^def build_initial_clarification_provenance", "Server-owned provenance anchored to the originating user message"),
        (r"^def build_followup_clarification_provenance", "Validated answer extension for a continuing clarification chain"),
        (r"^def _task_relevant_clarification", "Deterministic task-slot relevance for model-proposed clarification questions"),
        (r"^def _model_answer_compatible", "Independent answer-slot validation before model-confirmed task restoration"),
        (r"^def _clarification_message_clauses", "Complete-message clause splitting for compound clarification replies"),
        (r"^def _contains_cancellation_clause", "Cancellation detection across every clause of a compound response"),
        (r"^def _is_new_task_or_cancel", "Fail-closed rejection of cancellation and unrelated instructions anywhere in a reply"),
        (r"^def is_compound_clarification_task_switch", "Suppresses document execution when a valid answer is compounded with cancellation or a new task"),
        (r"^def has_pending_clarification", "Validated provenance lookup before creating a new task anchor"),
        (r"^def _pending_clarification", "Persisted provenance, digest, task-relevant questions and exact message-sequence validation"),
        (r"^def validated_clarification_context", "Independent fail-closed context validation"),
        (r"^def assess_intent", "Deterministic pending-answer classification"),
        (r"^def assess_intent_with_model", "Model assessment constrained by validated pending-task state"),
    ])

    section("Clarification provenance persistence", "storage.py", [
        (r"^def clarification_provenance_digest", "Canonical metadata integrity digest"),
        (r"^def get_conversation", "Internal read of message IDs and provenance metadata"),
        (r"^def save_message", "Server persistence of assistant-question provenance"),
    ])

    section("Chat clarification and authorization boundary", "chat.py", [
        (r"^def chat", "Validation before restoring the original task and document authorization"),
        (r"build_followup_clarification_provenance", "Continuation state appended only after task relevance is validated"),
        (r"is_task_relevant_clarification\(", "Host-side task relevance gate for initial and follow-up clarification provenance"),
        (r"pending_chain_exists = has_pending_clarification", "Existing pending task prevents unrelated questions from creating a replacement anchor"),
        (r"validated_clarification_context", "Restoration gated by provenance and answer-slot validation"),
        (r"compound_clarification_task_switch", "Compound answer plus task-switch blocks the document execution boundary"),
    ])

    section("Chat document result contract", "document_contract.py", [
        (r"^def document_request_contract\b", "Affirmative creation intent, target formats, prohibitions and artifact counts"),
        (r"^def expected_document_path\b", "Lexical requested destination and symlink-component checks"),
        (r"^def _verify_open_file\b", "Format parsing and requested-content verification"),
        (r"^def _open_home_directory\b", "No-follow traversal from the trusted home-directory descriptor"),
        (r"^def verify_document_artifact\b", "Exact-path, descriptor and file-identity verification"),
        (r"^def extract_research_source_references\b", "Actual search-result and fetched-page source references"),
        (r"^def validate_research_document_sources\b", "Citation URL and displayed-title provenance validation"),
        (r"^def _authorize_overwrite_arguments\b", "Exact-destination user authorization before overwrite-enabled tool execution"),
        (r"^def _overwrite_clause_is_affirmative", "Rejects questions, advice, hypotheticals, conditions and quoted overwrite examples"),
        (r"^def _explicit_overwrite_target", "Extracts only affirmatively authorized exact normalized destinations"),
        (r"^def execute_tracked_document_tool\b", "Chat authorization, exact overwrite consent, citation grounding, format and artifact-count enforcement"),
        (r"^def build_document_completion_reply\b", "Authoritative artifact completion response"),
    ])

    section("MCP document writer", "mcp_server.py", [
        (r"^def _open_document_directory", "Pinned home-relative directory descriptors with no-follow traversal"),
        (r"^def _assert_pinned_document_directory", "Detects destination-component replacement before publication"),
        (r"^def _complete_document_transaction", "Host-verification finalization or atomic rollback of a published artifact"),
        (r"^def mac_create_document\b", "All-format descriptor-staged writer with atomic no-clobber/replace publication"),
        (r"^def mac_finalize_document_transaction", "Internal host verification commit of a pending publication"),
        (r"^def mac_rollback_document_transaction", "Internal rollback when host artifact verification fails"),
    ])

    output.extend([
        "## Document generation and artifact delivery",
        "",
        "1. The chat route captures same-turn web-search results and fetched-page URLs/titles while tools execute.",
        "2. ~document_request_contract~ requires affirmative file-creation intent, resolves requested output formats, and tracks each requested artifact. General prose requests such as ~write about PDF documents~ are not file-creation authorization.",
        "3. Research citation URLs must be present in search results, the fetched page itself, or a user-supplied reference. A displayed Markdown citation label must match the retrieved or user-supplied title; an outgoing link on a fetched page is not itself a retrieved source.",
        "4. ~mac_create_document~ traverses the destination with pinned directory descriptors and no-follow opens, writes to a private descriptor-pinned staging directory, validates staged bytes, and publishes with atomic replacement or no-clobber hard-link creation.",
        "5. Overwrite publication retains the previous inode as a hard-link recovery backup under an exclusive per-destination transaction lock until host verification finalizes or rolls back the transaction.",
        "6. PDF long paragraphs and Markdown tables use page-aware layout. ~LongTable~ permits splitting oversized rows as well as rows between pages and repeats table headers.",
        "7. Chat and manual tool execution use the same host-side artifact verifier before returning a successful document result; verification failure triggers rollback when the published identity is unchanged.",
        "8. CI checks parsing and extracted content; rendered macOS inspection is still needed for pixel-level clipping and readability.",
        "",
    ])

    section("PDF layout and writer regression coverage", "tests/test_document_generation.py", [
        (r"^\s+def test_pdf_paginates_long_paragraphs_and_large_tables_without_losing_citations\b", "Multi-page PDF paragraphs, large tables, repeated headers and source links"),
        (r"^\s+def test_pdf_splits_a_single_oversized_table_row_across_pages\b", "Single oversized row split across pages"),
        (r"^\s+def test_staged_non_pdf_write_preserves_existing_file_on_validation_and_permission_failures\b", "Staged non-PDF validation, write/permission failures and existing-file preservation"),
        (r"^\s+def test_writer_rejects_final_and_intermediate_symlinks_without_following_them\b", "Final and intermediate symlinks are rejected without writing through them"),
        (r"^\s+def test_pinned_directory_component_swap_is_detected_before_publication\b", "Directory-component swap is detected before a write can escape through a symlink"),
        (r"^\s+def test_strict_csv_failure_does_not_publish_or_replace_existing_file\b", "Malformed CSV does not publish or replace an existing file"),
    ])

    section("Authorization, citation and manual-tool regression coverage", "tests/test_chat_document_contract.py", [
        (r"^\s+def test_informational_and_negative_write_requests_never_execute_document_writer\b", "Informational and negative requests cannot invoke the writer"),
        (r"^\s+def test_advisory_questions_about_creation_never_execute_document_writer\b", "Advisory questions cannot authorize document creation"),
        (r"^\s+def test_assistant_directed_creation_request_remains_authorized\b", "Direct assistant-directed creation requests remain permitted"),
        (r"^\s+def test_mixed_advisory_clause_preserves_subsequent_assistant_instruction\b", "A later assistant-directed instruction survives an advisory clause"),
        (r"^\s+def test_empty_and_unicode_user_supplied_source_titles_are_validated\b", "User-supplied empty titles fail closed and exact CJK titles match"),
        (r"^\s+def test_write_file_request_requires_an_explicit_file_target\b", "File-specific write intent versus prose writing"),

        (r"^\s+def test_standalone_spreadsheet_aliases_authorize_xlsx\b", "Standalone spreadsheet, Excel and XLSX aliases resolve to XLSX"),
        (r"^\s+def test_multi_output_execution_matrix_keeps_expected_outputs_independent\b", "PDF and XLSX writers and missing outputs are accounted for independently"),
        (r"^\s+def test_writer_verifier_boundary_has_distinct_outcome_states\b", "Skipped, writer-failed, verification-failed and verified outcomes remain distinct"),
        (r"^\s+def test_multiturn_clarification_restores_both_document_writers\b", "Exact multi-turn clarification reaches both authorized document writers"),
        (r"^\s+def test_third_format_rejection_is_never_attributed_to_both_requested_outputs\b", "Third-format rejection stays separate from each requested output's own state"),
        (r"^\s+def test_initial_photosynthesis_clarification_cannot_create_or_restore_document_provenance\b", "Initial unrelated clarification cannot establish document authorization provenance"),
        (r"^\s+def test_keyword_overlapping_advisory_clarification_cannot_restore_document_provenance\b", "Keyword-overlapping advisory clarification cannot revive a document task"),
        (r"^\s+def test_unrelated_model_followup_after_a_valid_answer_cannot_extend_provenance\b", "Model continuation flag cannot extend provenance for an unrelated follow-up question"),
        (r"^\s+def test_model_answer_for_an_unrelated_response_cannot_restore_pending_document_authorization\b", "Model-classified unrelated response cannot restore prior document authorization"),
        (r"^\s+def test_model_overwrite_true_cannot_replace_existing_file_without_exact_user_consent\b", "Model overwrite flag cannot replace an existing file without exact-path consent"),
        (r"^\s+def test_overwrite_questions_advice_and_hypotheticals_never_authorize_replacement\b", "Questions, advice, hypotheticals and quoted examples cannot authorize overwrite"),
        (r"^\s+def test_affirmative_overwrite_consent_normalizes_supported_destination_forms\b", "Exact overwrite consent normalizes relative, home-relative and absolute destination forms"),
        (r"^\s+def test_overwrite_traversal_does_not_resolve_to_an_authorized_target\b", "Traversal paths cannot resolve to overwrite authorization"),
        (r"^\s+def test_explicit_exact_destination_authorizes_existing_file_overwrite_in_chat\b", "Explicit exact-destination consent permits verified overwrite"),
        (r"^\s+def test_compound_clarification_answers_cannot_restore_pdf_or_xlsx_tools\b", "Compound clarification replies cannot restore pending PDF/XLSX task authorization"),
        (r"^\s+def test_real_writer_rolls_back_existing_file_when_host_verifier_fails_after_publication\b", "Real writer preserves original bytes when host verification fails after publication"),
        (r"^\s+def test_no_clobber_publication_preserves_a_competing_file_created_after_authorization\b", "No-clobber publication preserves a competing file created after authorization"),
        (r"^\s+def test_unapproved_overwrite_for_missing_target_uses_no_clobber_writer_mode\b", "Unapproved overwrite on a missing destination is downgraded to no-clobber"),
        (r"^\s+def test_unrelated_assistant_question_cannot_restore_document_authorization_at_execution_boundary\b", "Unrelated assistant question cannot reach the writer or verifier"),
        (r"^\s+def test_ordinary_assistant_question_does_not_create_task_provenance\b", "Ordinary assistant questions do not acquire task clarification provenance"),
        (r"^\s+def test_source_url_punctuation_changes_are_not_accepted_as_preserved_citations\b", "Exact source URL preservation"),
        (r"^\s+def test_research_source_references_are_collected_from_search_and_fetch_results\b", "Actual search/fetch source-reference collection"),
        (r"^\s+def test_research_document_rejects_fabricated_citation_before_writer_runs\b", "Unsupported citation rejected before writer invocation"),
        (r"^\s+def test_research_document_accepts_retrieved_and_user_supplied_urls\b", "Retrieved and explicitly titled user-supplied sources"),
        (r"^\s+def test_research_citation_rejects_a_title_that_does_not_match_retrieved_source\b", "Mismatched displayed source title rejected"),
        (r"^\s+def test_unfetched_outgoing_link_is_not_accepted_as_a_citation_source\b", "Unfetched outgoing links rejected as source provenance"),
        (r"^\s+def test_user_supplied_url_requires_a_matching_explicit_source_title\b", "Bare user URL cannot justify a descriptive citation title"),
        (r"^\s+def test_research_source_url_without_displayed_title_is_rejected\b", "Research citation URL requires a displayed source title"),
        (r"^\s+def test_unicode_retrieved_source_titles_match_exactly\b", "Unicode source titles remain comparable"),
        (r"^\s+def test_mismatched_chinese_and_japanese_source_titles_are_rejected\b", "Mismatched CJK citation titles are rejected"),
        (r"^\s+def test_citation_labels_and_retrieved_titles_cannot_normalize_to_empty\b", "Empty normalized citation labels and titles are rejected"),
        (r"^\s+def test_manual_document_tool_run_returns_host_verified_artifact\b", "Manual document tool success after host verification"),
        (r"^\s+def test_manual_document_tool_run_rejects_mismatched_writer_path\b", "Manual document tool rejects a mismatched destination"),
    ])

    section("Clarification recovery and task-scope regression coverage", "tests/test_intent_assessment.py", [
        (r"^\s+def test_nonprofit_or_charitable_status_is_a_polar_question\b", "Coordinated nonprofit/charitable descriptors remain polar but genuine choices do not"),
        (r"^\s+def test_exact_multiturn_document_incident_preserves_task_and_both_answers\b", "Exact multi-turn PDF/spreadsheet incident preserves original task and both answers"),
        (r"^\s+def test_unrelated_task_breaks_old_document_clarification_scope\b", "Unrelated new task breaks stale document authorization"),
        (r"^\s+def test_unrelated_no_cannot_recover_authorization_from_old_document_request\b", "Unrelated yes/no cannot inherit an earlier document request"),
        (r"^\s+def test_persisted_question_shape_alone_cannot_establish_task_relevance\b", "Persisted question syntax and keyword overlap cannot establish task relevance"),
        (r"^\s+def test_model_continuation_flag_does_not_authorize_an_unrelated_followup_question\b", "Model continuation flag is not sufficient to authorize a follow-up question"),
        (r"^\s+def test_model_answer_decision_cannot_bind_an_unrelated_substantive_response\b", "Model answer decision cannot bind an unrelated substantive response"),
        (r"^\s+def test_model_answer_rejects_compound_cancellation_and_new_task_clauses\b", "High-confidence model answer cannot hide cancellation or independent task clauses"),
        (r"^\s+def test_validator_independently_rejects_forged_compound_answer_context\b", "Host validator independently rejects a forged compound clarification answer"),
        (r"^\s+def test_unrelated_and_keyword_overlapping_questions_have_no_provenance\b", "Unrelated factual and keyword-overlapping questions remain unbound"),
        (r"^\s+def test_mutated_task_provenance_and_assessment_context_are_rejected\b", "Mutated task IDs, origins, question/answer chains and latest answers fail closed"),
        (r"^\s+def test_cancellation_and_new_assistant_question_break_persisted_chain\b", "Cancellation prevents a later question from inheriting the prior task"),
        (r"^\s+def test_yes_no_to_genuine_either_or_is_not_a_clarification_answer\b", "Yes/no cannot resolve genuine either-or questions"),
        (r"^\s+def test_cancellation_between_clarifications_terminates_the_old_chain\b", "Cancellation terminates the old clarification chain"),
        (r"^\s+def test_stale_or_mutated_assessment_context_is_rejected\b", "Task context is independently matched before restoration"),
        (r"^\s+def test_model_confirmed_substantive_budget_answer_preserves_prior_answers\b", "Model-confirmed substantive answer retains accumulated clarification answers"),
    ])

    section("Usage persistence and aggregation", "storage.py", [
        (r'^def record_usage\b', "Daily quota persistence"),
        (r'^def record_provider_request\b', "Rolling request event persistence"),
        (r'^def get_daily_usage\b', "Daily and rolling usage aggregation"),
        (r'^def record_turn_usage\b', "Turn usage persistence"),
        (r'^def get_turn_usage\b', "Turn statistics aggregation"),
        (r'usage_events', "Rolling usage event table/query"),
        (r'usage_daily', "Daily quota table/query"),
        (r'usage_turns', "Turn statistics table/query"),
    ])

    section("Usage styling", "static/style.css", [
        (r'^\.usage-page\b', "Page layout"),
        (r'^\.usage-heading\b', "Page heading"),
        (r'^\.usage-summary\b', "Summary grid"),
        (r'^\.usage-card\b', "Summary cards"),
        (r'^\.usage-section\b', "Section layout"),
        (r'^\.usage-table', "Model table"),
        (r'^\.provider-status-grid\b', "Provider grid"),
        (r'^\.provider-status-card\b', "Provider cards"),
        (r'@media', "Responsive breakpoint"),
    ])

    output.extend([
        "## Current redesign targets",
        "",
        "| Problem | Implementation to change |",
        "|---|---|",
        "| Model table forces horizontal scrolling | `static/index.html`, `static/app.js`, `static/style.css` |",
        "| Summary cards do not use available width | `static/style.css` |",
        "| Provider cards are visually oversized | `static/style.css` |",
        "| Usage values and unknown limits need clearer presentation | `static/app.js` |",
        "",
        "## How to use this map",
        "",
        "1. Start with the relevant feature section instead of searching the entire repository.",
        "2. Open only the listed source ranges and their immediate dependencies.",
        "3. Change the smallest set of layers necessary.",
        "4. Regenerate the map after edits and verify that its line references still resolve.",
        "5. Treat regex-discovered references as navigation hints; verify behavior in source before changing it.",
        "",
    ])

    (DOCS / "FEATURE_CODE_MAP.md").write_text(
        "\n".join(output).replace("~", chr(96)), encoding="utf-8"
    )


def main():
    DOCS.mkdir(exist_ok=True)
    files = inventory()

    inventory_lines = [
        "# Repository Map",
        "",
        "> Generated by `.venv/bin/python scripts/generate_code_map.py`. Do not edit this file manually.",
        "",
        f"Inventory entries: **{len(files)}** (tracked and visible untracked files).",
        "",
        "| Path | Category | Purpose | Git state |",
        "|---|---|---|---|",
    ]
    inventory_lines += [f"| `{name}` | {category} | {purpose} | {state} |" for name, category, purpose, state in files]
    inventory_lines += [
        "",
        "## Exclusions",
        "",
        "This inventory excludes secrets, local databases, pending-action data, Finder metadata, "
        "Python bytecode, virtual environments, dependency directories, caches, and generated "
        "Tauri output. It lists paths only and never reads secret or user-data contents.",
        "",
        "Ignored local directories such as `.venv/`, `node_modules/`, and `src-tauri/gen/` "
        "are intentionally not expanded.",
        "",
    ]
    (DOCS / "REPOSITORY_MAP.md").write_text("\n".join(inventory_lines), encoding="utf-8")

    symbol_lines = [
        "# Function and Symbol Index",
        "",
        "> Generated by `.venv/bin/python scripts/generate_code_map.py`. Line numbers refer to the current working tree.",
        "",
        "Python symbols are extracted with the standard-library AST. JavaScript and Rust "
        "symbols and constants use declaration-pattern matching; these sections are best-effort and may "
        "not include every nested, overloaded, or dynamically declared symbol.",
        "",
    ]
    for language, suffixes, extractor in [
        ("Python", {".py"}, python_symbols),
        ("JavaScript", {".js"}, js_symbols),
        ("Rust", {".rs"}, rust_symbols),
    ]:
        symbol_lines += [f"## {language}", ""]
        for name, category, purpose, state in files:
            path = ROOT / name
            if path.suffix not in suffixes:
                continue
            symbols = extractor(path)
            if symbols:
                symbol_lines += [f"### `{name}`", "", "| Line | Kind | Symbol |", "|---:|---|---|"]
                symbol_lines += [f"| {line} | {kind} | `{symbol}` |" for line, kind, symbol in symbols]
                symbol_lines.append("")
    (DOCS / "FUNCTION_INDEX.md").write_text("\n".join(symbol_lines), encoding="utf-8")

    local_modules = {Path(name).stem for name, _, _, _ in files if name.endswith(".py")}
    dependency_lines = [
        "# Dependency Map",
        "",
        "> Generated from source imports and declared dependency manifests. Static inventory only; "
        "it does not represent runtime call relationships.",
        "",
        "## Local Python module imports",
        "",
    ]
    for name, _, _, _ in files:
        if not name.endswith(".py"):
            continue
        deps = sorted(imports(ROOT / name) & local_modules - {Path(name).stem})
        dependency_lines += [f"### `{name}`", ""]
        dependency_lines += [f"- `{dep}`" for dep in deps] if deps else ["- No imports of other local Python modules detected."]
        dependency_lines.append("")

    dependency_lines += ["## JavaScript imports", ""]
    js_files = [name for name, _, _, _ in files if name.endswith(".js")]
    for name in js_files:
        deps = sorted(javascript_imports(ROOT / name))
        dependency_lines += [f"### `{name}`", ""]
        dependency_lines += [f"- `{dep}`" for dep in deps] if deps else [
            "- No static ES module imports or CommonJS `require()` calls detected."
        ]
        dependency_lines.append("")

    dependency_lines += ["## Frontend CDN assets", ""]
    cdn_assets = sorted(frontend_external_assets())
    dependency_lines += [f"- `{url}`" for url in cdn_assets] if cdn_assets else [
        "- No external CDN assets detected."
    ]
    dependency_lines.append("")

    dependency_lines += ["## Rust crate imports", ""]
    rust_files = [name for name, _, _, _ in files if name.endswith(".rs")]
    for name in rust_files:
        deps = sorted(rust_imports(ROOT / name))
        dependency_lines += [f"### `{name}`", ""]
        dependency_lines += [f"- `{dep}`" for dep in deps] if deps else [
            "- No top-level `use` declarations detected."
        ]
        dependency_lines.append("")

    dependency_lines += ["## Declared external dependencies", ""]
    for language, entries in declared_dependencies().items():
        dependency_lines += [f"### {language}", ""]
        dependency_lines += [f"- `{entry}`" for entry in entries] if entries else [
            "- No dependencies declared in the inspected manifest."
        ]
        dependency_lines.append("")

    dependency_lines += [
        "## Runtime call relationships",
        "",
        "See [Architecture](ARCHITECTURE.md) and [Data Flow](DATA_FLOW.md). "
        "This generated file deliberately does not infer runtime calls from imports.",
        "",
    ]
    (DOCS / "DEPENDENCY_MAP.md").write_text("\n".join(dependency_lines), encoding="utf-8")

    print(f"Generated docs/REPOSITORY_MAP.md ({len(files)} files)")
    print("Generated docs/FUNCTION_INDEX.md")
    generate_feature_code_map()
    print("Generated docs/FEATURE_CODE_MAP.md")
    print("Generated docs/DEPENDENCY_MAP.md")

if __name__ == "__main__":
    main()
