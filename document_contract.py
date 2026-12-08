"""Host-side request contracts and verification for chat-created files."""
import csv
import html
from html.parser import HTMLParser
import os
from pathlib import Path
import re
import stat
from urllib.parse import quote

FORMAT_LABELS = {
    "pdf": "PDF",
    "docx": "Word document",
    "xlsx": "Excel workbook",
    "pptx": "PowerPoint presentation",
    "csv": "CSV",
    "txt": "plain-text file",
    "md": "Markdown file",
    "html": "HTML file",
}
FORMAT_PATTERNS = {
    "pdf": r"\bpdf\b",
    "docx": r"\b(?:docx|word(?:\s+(?:document|file))?)\b",
    "xlsx": r"\b(?:xlsx|excel(?:\s+(?:workbook|spreadsheet))?)\b",
    "pptx": r"\b(?:pptx|powerpoint(?:\s+(?:presentation|deck))?)\b",
    "csv": r"\bcsv\b",
    "txt": r"\b(?:txt|plain[- ]text(?:\s+file)?)\b",
    "md": r"\b(?:markdown|md)\b",
    "html": r"\bhtml\b",
}
CREATION_VERBS = r"\b(?:create|make|generate|prepare|produce|export|save|write|convert|turn)\b"
CREATION_OBJECTS = (
    r"\b(?:document|pdf|report|spreadsheet|file|xlsx|docx|pptx|"
    r"presentation|slides?|csv|markdown|plain[- ]text|html|word|excel|powerpoint)\b"
)
SUCCESS_PREFIX = "Document created successfully:"
_NEGATED_CREATION = re.compile(
    r"\b(?:do\s+not|did\s+not|don't|didn't|dont|never|avoid|without|"
    r"not\s+asking\s+you\s+to|not\s+requesting)\b"
    r"(?:\s+\w+){0,7}\s+"
    r"\b(?:create|make|generate|prepare|produce|export|save|write|convert|turn)\w*\b",
    re.IGNORECASE,
)
_INSTRUCTIONAL_REQUEST = re.compile(
    r"\b(?:how\s+(?:do\s+i|can\s+i|could\s+i|to)|"
    r"explain\s+how(?:\s+to|\s+i\s+can)?|show\s+me\s+how(?:\s+to)?|"
    r"steps?\s+to|guide(?:\s+me)?\s+to|tutorial\s+(?:on|for))\b"
    r".{0,120}\b(?:create|make|generate|prepare|produce|export|save|write|convert)\w*\b"
    r".{0,60}\b(?:document|pdf|report|spreadsheet|file|xlsx|docx|pptx|"
    r"presentation|slides?|csv|markdown|plain[- ]text|html|word|excel|powerpoint)\b",
    re.IGNORECASE,
)
_DESTINATION_INTRO = re.compile(
    r"\b(?:as|to|into|in)\s+(?:(?:a|an|the|editable|plain|standard|"
    r"microsoft|ms|office)\s+){0,3}$",
    re.IGNORECASE,
)
_SOURCE_INTRO = re.compile(
    r"\b(?:from|based\s+on|using|with\s+the\s+source|source\s+format)\b",
    re.IGNORECASE,
)
_CLAUSE_END = re.compile(r"[.!?;\n]")


def _format_occurrences(text):
    occurrences = []
    for fmt, pattern in FORMAT_PATTERNS.items():
        for match in re.finditer(pattern, text, re.IGNORECASE):
            occurrences.append((match.start(), match.end(), fmt))
    return sorted(occurrences)


def _requested_output_formats(text, occurrences):
    """Separate target formats from source formats and retain shared targets."""
    destination_positions = []
    for start, end, fmt in occurrences:
        prefix = text[max(0, start - 64):start]
        intro = _DESTINATION_INTRO.search(prefix)
        if intro:
            destination_positions.append((start, end, fmt))

    if destination_positions:
        first_target = min(item[0] for item in destination_positions)
        clause_end = _CLAUSE_END.search(text, first_target)
        limit = clause_end.start() if clause_end else len(text)
        source = _SOURCE_INTRO.search(text, first_target, limit)
        if source:
            limit = min(limit, source.start())
        return tuple(dict.fromkeys(
            fmt for start, _, fmt in occurrences
            if first_target <= start < limit
        ))

    source = _SOURCE_INTRO.search(text)
    if source:
        # In "create a PDF from this DOCX", only the format before "from"
        # can be the requested output. A source-only request has no target.
        return tuple(dict.fromkeys(
            fmt for start, _, fmt in occurrences if start < source.start()
        ))

    return tuple(dict.fromkeys(fmt for _, _, fmt in occurrences))


def document_request_contract(message):
    """Return creation intent, all explicit targets, and any prohibited formats."""
    text = str(message or "")
    occurrences = _format_occurrences(text)
    formats = _requested_output_formats(text, occurrences)

    negative_matches = list(_NEGATED_CREATION.finditer(text))
    prohibited_formats = []
    prohibited_all = False
    intent_text = text
    for match in reversed(negative_matches):
        intent_text = intent_text[:match.start()] + " " * (match.end() - match.start()) + intent_text[match.end():]

        clause_end = _CLAUSE_END.search(text, match.end())
        limit = clause_end.start() if clause_end else len(text)
        contrast = re.search(r"\b(?:but|however|instead|yet|rather)\b", text, re.IGNORECASE)
        if contrast and match.end() <= contrast.start() < limit:
            limit = contrast.start()
        mentioned = [
            fmt for start, _, fmt in occurrences
            if match.end() <= start < limit
        ]
        prohibited_formats.extend(mentioned)
        if not mentioned:
            tail = text[match.end():limit]
            if re.search(r"\b(?:any|all|a|the)?\s*(?:documents?|files?|artifacts?)\b", tail, re.IGNORECASE):
                prohibited_all = True

    prohibited_formats = tuple(dict.fromkeys(prohibited_formats))
    instructional = bool(_INSTRUCTIONAL_REQUEST.search(text))
    requested = bool(
        re.search(CREATION_VERBS, intent_text, re.IGNORECASE)
        and re.search(CREATION_OBJECTS, intent_text, re.IGNORECASE)
        and not instructional
    )

    # A negative-only request is not a creation request. Mixed instructions
    # such as "create a PDF but do not create a DOCX" retain the positive PDF.
    negative_only = bool(negative_matches and not requested)
    contract = {"requested": requested, "formats": () if negative_only else formats}
    if prohibited_all or negative_only:
        contract["prohibited"] = True
    elif prohibited_formats:
        contract["prohibited_formats"] = prohibited_formats
    return contract


def expected_document_path(arguments):
    """Mirror the MCP writer's filename/folder normalization for provenance checks."""
    fmt = str(arguments.get("format") or "docx").strip().lower().lstrip(".")
    if fmt not in FORMAT_LABELS:
        raise ValueError(f"Unsupported document format: {fmt or '(empty)'}.")
    raw_filename = arguments.get("filename")
    if not isinstance(raw_filename, str) or not raw_filename.strip():
        raise ValueError("A valid requested filename is required.")
    filename = Path(raw_filename.strip()).name
    filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", filename).strip(" .")
    if not filename:
        raise ValueError("A valid requested filename is required.")
    if not filename.lower().endswith(f".{fmt}"):
        filename = f"{filename}.{fmt}"

    folder = arguments.get("folder", "Documents/My AI Agent")
    if not isinstance(folder, str):
        raise ValueError("The requested document folder is invalid.")
    home = Path.home().resolve()
    destination_folder = (home / folder).resolve()
    if not destination_folder.is_relative_to(home):
        raise ValueError("The requested document folder is outside the home directory.")
    target = (destination_folder / filename).resolve()
    if not target.is_relative_to(home) or target.parent != destination_folder:
        raise ValueError("The requested output file is outside the permitted destination.")
    return fmt, target


class _VisibleTextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        if data and data.strip():
            self.parts.append(data.strip())


def _verify_open_file(stream, target, fmt):
    """Parse through one open file descriptor rather than reopening a pathname."""
    stream.seek(0)
    if fmt == "pdf":
        from pypdf import PdfReader

        if stream.read(5) != b"%PDF-":
            raise ValueError("The saved file does not have a valid PDF signature.")
        stream.seek(0)
        reader = PdfReader(stream, strict=True)
        if not reader.pages:
            raise ValueError("The saved PDF contains no pages.")
        if not any((page.extract_text() or "").strip() for page in reader.pages):
            raise ValueError("The saved PDF contains no readable text.")
    elif fmt == "docx":
        import zipfile
        from docx import Document

        if not zipfile.is_zipfile(stream):
            raise ValueError("The saved DOCX is not a valid Office package.")
        stream.seek(0)
        document = Document(stream)
        visible = [paragraph.text for paragraph in document.paragraphs]
        visible.extend(
            cell.text
            for table in document.tables
            for row in table.rows
            for cell in row.cells
        )
        if not any(value.strip() for value in visible):
            raise ValueError("The saved DOCX contains no readable text.")
    elif fmt == "xlsx":
        import zipfile
        from openpyxl import load_workbook

        if not zipfile.is_zipfile(stream):
            raise ValueError("The saved XLSX is not a valid Office package.")
        stream.seek(0)
        workbook = load_workbook(stream, read_only=True, data_only=True)
        try:
            if not workbook.sheetnames:
                raise ValueError("The saved XLSX contains no worksheets.")
            has_cells = any(
                value is not None and str(value).strip()
                for sheet in workbook.worksheets
                for row in sheet.iter_rows(values_only=True)
                for value in row
            )
            if not has_cells:
                raise ValueError("The saved XLSX contains no readable cell values.")
        finally:
            workbook.close()
    elif fmt == "pptx":
        import zipfile
        from pptx import Presentation

        if not zipfile.is_zipfile(stream):
            raise ValueError("The saved PPTX is not a valid Office package.")
        stream.seek(0)
        presentation = Presentation(stream)
        if not presentation.slides:
            raise ValueError("The saved PPTX contains no slides.")
        has_text = any(
            getattr(shape, "text", "").strip()
            for slide in presentation.slides
            for shape in slide.shapes
        )
        if not has_text:
            raise ValueError("The saved PPTX contains no readable slide text.")
    else:
        stream.seek(0)
        text = stream.read().decode("utf-8-sig")
        if not text.strip():
            raise ValueError("The saved text document is empty.")
        if fmt == "csv":
            rows = list(csv.reader(text.splitlines()))
            if not rows or not any(cell.strip() for row in rows for cell in row):
                raise ValueError("The saved CSV contains no readable cells.")
        elif fmt == "html":
            parser = _VisibleTextParser()
            parser.feed(text)
            if not parser.parts:
                raise ValueError("The saved HTML contains no readable text.")

    return True


def verify_document_artifact(output, arguments):
    """Verify the exact requested destination and parse bytes through a stable descriptor."""
    try:
        fmt, expected = expected_document_path(arguments)
        result_text = str(output or "").strip()
        if not result_text.startswith(SUCCESS_PREFIX):
            return {
                "success": False,
                "format": fmt,
                "error": result_text or "The document tool returned no success confirmation.",
            }

        reported_path = result_text[len(SUCCESS_PREFIX):].strip()
        if not reported_path or "\n" in reported_path or "\r" in reported_path:
            raise ValueError("The document tool did not return one unambiguous saved file path.")
        candidate = Path(reported_path).expanduser()
        if not candidate.is_absolute():
            raise ValueError("The document tool returned a non-absolute saved file path.")
        if candidate.is_symlink():
            raise ValueError("The reported output path is a symbolic link.")
        target = candidate.resolve(strict=True)
        if target != expected:
            raise ValueError(
                "The reported output path does not match the requested filename and folder."
            )
        if not target.is_relative_to(Path.home().resolve()):
            raise ValueError("The reported output path is outside the permitted home directory.")

        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(target, flags)
        try:
            before = os.fstat(descriptor)
            if not stat.S_ISREG(before.st_mode):
                raise ValueError("The reported output path is not a regular file.")
            if before.st_size <= 0:
                raise ValueError("The saved file is empty.")
            path_before = os.stat(target, follow_symlinks=False)
            if stat.S_ISLNK(path_before.st_mode) or (
                path_before.st_dev, path_before.st_ino
            ) != (before.st_dev, before.st_ino):
                raise ValueError("The saved file changed while verification was starting.")

            with os.fdopen(os.dup(descriptor), "rb") as stream:
                _verify_open_file(stream, target, fmt)

            after = os.fstat(descriptor)
            path_after = os.stat(target, follow_symlinks=False)
            identity_before = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            identity_after = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
            path_identity = (path_after.st_dev, path_after.st_ino)
            if identity_before != identity_after or path_identity != (before.st_dev, before.st_ino):
                raise ValueError("The saved file changed during verification; output identity is unstable.")
            size = after.st_size
        finally:
            os.close(descriptor)

        library_path = None
        try:
            from app import DOCUMENTS_ROOT

            root = Path(DOCUMENTS_ROOT).resolve()
            relative = target.relative_to(root)
            if not any(part.startswith(".") for part in relative.parts):
                library_path = relative.as_posix()
        except (ImportError, ValueError, OSError):
            pass

        return {
            "success": True,
            "format": fmt,
            "path": str(target),
            "size": size,
            "library_path": library_path,
        }
    except Exception as error:
        return {
            "success": False,
            "format": str(arguments.get("format") or "docx").strip().lower().lstrip("."),
            "error": f"Output verification failed: {type(error).__name__}: {error}",
        }


def execute_tracked_document_tool(
    executor, name, arguments, user_message, reference_time,
    request_contract, outcomes,
):
    """Run a chat tool only when the user requested creation; verify its output."""
    if name != "mcp_mac_create_document":
        return executor(name, arguments, user_message, reference_time)

    arguments = dict(arguments)
    fmt = str(arguments.get("format") or "docx").strip().lower().lstrip(".")
    if request_contract.get("prohibited"):
        error = "The user explicitly asked not to create a document."
        outcomes.append({"success": False, "format": fmt, "error": error})
        raise ValueError(error)
    if not request_contract.get("requested"):
        error = (
            "Document creation was not executed because the user's message "
            "does not request creating a document."
        )
        outcomes.append({"success": False, "format": fmt, "error": error})
        raise ValueError(error)

    prohibited_formats = request_contract.get("prohibited_formats", ())
    if fmt in prohibited_formats:
        error = f"The user explicitly prohibited creating a {FORMAT_LABELS.get(fmt, fmt.upper())}."
        outcomes.append({"success": False, "format": fmt, "error": error})
        raise ValueError(error)

    requested_formats = request_contract.get("formats", ())
    if requested_formats and fmt not in requested_formats:
        expected = ", ".join(FORMAT_LABELS[item] for item in requested_formats)
        error = (
            f"The user requested {expected}; refusing to create a {FORMAT_LABELS.get(fmt, fmt.upper())} substitute."
        )
        outcomes.append({"success": False, "format": fmt, "error": error})
        raise ValueError(error)

    try:
        output = executor(name, arguments, user_message, reference_time)
    except Exception as error:
        outcomes.append({
            "success": False,
            "format": fmt,
            "error": f"Document creation failed: {type(error).__name__}: {error}",
        })
        raise

    outcome = verify_document_artifact(output, arguments)
    outcomes.append(outcome)
    if not outcome["success"]:
        raise RuntimeError(outcome["error"])
    return output


def build_document_completion_reply(request_contract, outcomes):
    """Render host-verified results and account for every expected output format."""
    requested = bool(request_contract.get("requested"))
    if not requested and not outcomes:
        return None

    expected_formats = list(request_contract.get("formats") or ())
    if not expected_formats:
        expected_formats = list(dict.fromkeys(
            item.get("format") for item in outcomes if item.get("format")
        ))
    if not expected_formats:
        if request_contract.get("prohibited"):
            return "No document was created because the request did not authorize document creation."
        return "I couldn't confirm that a document was created. No output file is verified as saved."

    verified = {}
    for item in outcomes:
        if item.get("success"):
            verified[item["format"]] = item

    missing = [fmt for fmt in expected_formats if fmt not in verified]
    lines = []
    if verified:
        heading = (
            "Created and verified:"
            if not missing else
            "Created and verified (the full request is not yet complete):"
        )
        lines.append(heading)
        for fmt in expected_formats:
            item = verified.get(fmt)
            if not item:
                continue
            safe_path = html.escape(str(item["path"])).replace(chr(96), "&#96;")
            line = (
                f"- **{FORMAT_LABELS.get(fmt, fmt.upper())}** — "
                f"<code>{safe_path}</code> ({item['size']:,} bytes)"
            )
            library_path = item.get("library_path")
            if library_path:
                encoded = quote(library_path, safe="/")
                if fmt == "pdf":
                    line += (
                        f" · [Open PDF](/api/documents/pdf?path={encoded})"
                        f" · [Download original](/api/documents/download?path={encoded})"
                    )
                else:
                    line += f" · [Download original](/api/documents/download?path={encoded})"
            lines.append(line)

    if missing:
        lines.append(
            "Not created or not verified:"
            if verified else
            "The requested files were not created or could not be verified. "
            "No output file is verified as saved:"
        )
        for fmt in missing:
            failure = next(
                (item for item in reversed(outcomes)
                 if not item.get("success") and item.get("format") == fmt),
                None,
            )
            if failure is None:
                failure = next(
                    (item for item in reversed(outcomes) if not item.get("success")),
                    None,
                )
            reason = (
                str(failure.get("error", "No successful document-tool result was received."))
                if failure else "No successful document-tool result was received."
            )
            reason = " ".join(reason.split())[:700]
            lines.append(f"- **{FORMAT_LABELS.get(fmt, fmt.upper())}** — {reason}")

    return "\n\n".join(lines)
