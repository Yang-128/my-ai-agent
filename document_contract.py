"""Host-side verification for files created by chat tool calls."""
from pathlib import Path
from urllib.parse import quote
import re

FORMAT_LABELS = {
    "pdf": "PDF", "docx": "DOCX", "xlsx": "XLSX", "pptx": "PPTX",
    "csv": "CSV", "txt": "TXT", "md": "Markdown", "html": "HTML",
}
FORMAT_PATTERNS = {
    "pdf": (r"\bpdf\b", r"\.pdf\b"),
    "docx": (r"\bdocx\b", r"\bword\s+(?:document|file)\b"),
    "xlsx": (r"\bxlsx\b", r"\bexcel(?:\s+workbook)?\b"),
    "pptx": (r"\bpptx\b", r"\bpowerpoint\b"),
    "csv": (r"\bcsv\b", r"\.csv\b"),
    "txt": (r"\btxt\b", r"\bplain[- ]text\b", r"\btext file\b"),
    "md": (r"\bmarkdown\b", r"\.md\b"),
    "html": (r"\bhtml\b", r"\.html\b"),
}
CREATION_VERBS = r"\b(?:create|make|generate|prepare|produce|export|save|write|convert|turn)\b"
CREATION_OBJECTS = (
    r"\b(?:document|pdf|report|spreadsheet|file|xlsx|docx|pptx|"
    r"presentation|slides?|csv|markdown|plain[- ]text|html)\b"
)
SUCCESS_PREFIX = "Document created successfully:"


def document_request_contract(message):
    """Return whether a file was requested and any explicitly named formats."""
    text = str(message or "")
    format_hits = {
        fmt: match.start()
        for fmt, patterns in FORMAT_PATTERNS.items()
        if (match := next(
            (re.search(pattern, text, re.IGNORECASE) for pattern in patterns
             if re.search(pattern, text, re.IGNORECASE)),
            None,
        ))
    }
    formats = tuple(format_hits)
    destination = list(re.finditer(
        r"\b(?:as|to|into)\s+(?:a|an|the)?\s*(pdf|docx|xlsx|pptx|csv|txt|markdown|html)\b",
        text,
        re.IGNORECASE,
    ))
    if destination:
        formats = tuple(dict.fromkeys(
            "md" if match.group(1).lower() == "markdown" else match.group(1).lower()
            for match in destination
        ))
    else:
        source_marker = re.search(r"\b(?:from|based on|using)\b", text, re.IGNORECASE)
        if source_marker:
            output_formats = tuple(
                fmt for fmt, position in format_hits.items()
                if position < source_marker.start()
            )
            formats = output_formats
    if re.search(
        r"\b(?:don't|do not|never)\s+(?:create|make|generate|prepare|produce|export|save|write|convert|turn)\b",
        text,
        re.IGNORECASE,
    ):
        return {"requested": False, "formats": (), "prohibited": True}
    if re.search(
        r"\b(?:how\s+(?:do|can|could|to)|steps?\s+to)\b.{0,80}"
        r"\b(?:create|make|generate|prepare|produce|export|save|write|convert)\b.{0,50}"
        r"\b(?:document|pdf|report|spreadsheet|file|xlsx|docx|pptx|presentation|slides?|csv|markdown|html)\b",
        text,
        re.IGNORECASE,
    ):
        return {"requested": False, "formats": formats}

    requested = bool(
        re.search(CREATION_VERBS, text, re.IGNORECASE)
        and re.search(CREATION_OBJECTS, text, re.IGNORECASE)
    )
    return {"requested": requested, "formats": formats}


def verify_document_artifact(output, arguments):
    """Independently verify a successful MCP result against the saved file."""
    fmt = str(arguments.get("format") or "docx").strip().lower().lstrip(".")
    if fmt not in FORMAT_LABELS:
        return {"success": False, "format": fmt, "error": f"Unsupported document format: {fmt or '(empty)'}."}

    result_text = str(output or "").strip()
    if not result_text.startswith(SUCCESS_PREFIX):
        return {
            "success": False,
            "format": fmt,
            "error": result_text or "The document tool returned no success confirmation.",
        }

    reported_path = result_text[len(SUCCESS_PREFIX):].strip()
    if not reported_path or "\n" in reported_path or "\r" in reported_path:
        return {
            "success": False,
            "format": fmt,
            "error": "The document tool did not return one unambiguous saved file path.",
        }

    candidate = Path(reported_path).expanduser()
    if not candidate.is_absolute():
        return {"success": False, "format": fmt, "error": "The document tool returned a non-absolute saved file path."}
    if candidate.is_symlink():
        return {"success": False, "format": fmt, "error": "The reported output path is a symbolic link."}

    try:
        target = candidate.resolve(strict=True)
        if not target.is_file():
            raise ValueError("The reported output path is not a regular file.")
        if not target.is_relative_to(Path.home().resolve()):
            raise ValueError("The reported output path is outside the permitted home directory.")
        if target.suffix.lower() != f".{fmt}":
            raise ValueError(f"The saved file extension {target.suffix or '(none)'} does not match {fmt.upper()}.")
        size = target.stat().st_size
        if size <= 0:
            raise ValueError("The saved file is empty.")

        if fmt == "pdf":
            from pypdf import PdfReader
            with target.open("rb") as stream:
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
            if not zipfile.is_zipfile(target):
                raise ValueError("The saved DOCX is not a valid Office package.")
            Document(str(target))
        elif fmt == "xlsx":
            import zipfile
            from openpyxl import load_workbook
            if not zipfile.is_zipfile(target):
                raise ValueError("The saved XLSX is not a valid Office package.")
            workbook = load_workbook(target, read_only=True, data_only=True)
            try:
                if not workbook.sheetnames:
                    raise ValueError("The saved XLSX contains no worksheets.")
            finally:
                workbook.close()
        elif fmt == "pptx":
            import zipfile
            from pptx import Presentation
            if not zipfile.is_zipfile(target):
                raise ValueError("The saved PPTX is not a valid Office package.")
            presentation = Presentation(str(target))
            if not presentation.slides:
                raise ValueError("The saved PPTX contains no slides.")
        else:
            text = target.read_text(encoding="utf-8-sig")
            if not text.strip():
                raise ValueError("The saved text document is empty.")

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
            "success": True, "format": fmt, "path": str(target),
            "size": size, "library_path": library_path,
        }
    except Exception as error:
        return {
            "success": False, "format": fmt,
            "error": f"Output verification failed: {type(error).__name__}: {error}",
        }


def execute_tracked_document_tool(
    executor, name, arguments, user_message, reference_time,
    request_contract, outcomes,
):
    """Run a chat tool and record a verified document outcome when applicable."""
    if name != "mcp_mac_create_document":
        return executor(name, arguments, user_message, reference_time)

    arguments = dict(arguments)
    fmt = str(arguments.get("format") or "docx").strip().lower().lstrip(".")
    if request_contract.get("prohibited"):
        error = "The user explicitly asked not to create a document."
        outcomes.append({"success": False, "format": fmt, "error": error})
        raise ValueError(error)
    requested_formats = request_contract.get("formats", ())
    if requested_formats and fmt not in requested_formats:
        expected = ", ".join(FORMAT_LABELS[item] for item in requested_formats)
        error = (
            f"The user requested {expected}; refusing to create a {fmt.upper() or 'unknown-format'} "
            "substitute."
        )
        outcomes.append({"success": False, "format": fmt, "error": error})
        raise ValueError(error)

    try:
        output = executor(name, arguments, user_message, reference_time)
    except Exception as error:
        outcomes.append({
            "success": False, "format": fmt,
            "error": f"Document creation failed: {type(error).__name__}: {error}",
        })
        raise

    outcome = verify_document_artifact(output, arguments)
    outcomes.append(outcome)
    if not outcome["success"]:
        raise RuntimeError(outcome["error"])
    return output


def build_document_completion_reply(request_contract, outcomes):
    """Render host-verified artifact results; do not trust model success claims."""
    requested = bool(request_contract.get("requested"))
    if not requested and not outcomes:
        return None

    expected_formats = list(request_contract.get("formats") or ())
    if not expected_formats:
        expected_formats = list(dict.fromkeys(
            item.get("format") for item in outcomes if item.get("format")
        ))
    if not expected_formats:
        return "I couldn't confirm that a document was created. No output file is verified as saved."

    verified = {}
    for item in outcomes:
        if item.get("success"):
            verified[item["format"]] = item

    missing = [fmt for fmt in expected_formats if fmt not in verified]
    lines = []
    if verified:
        heading = "Created and verified:" if not missing else "Created and verified (the full request is not yet complete):"
        lines.append(heading)
        for fmt in expected_formats:
            item = verified.get(fmt)
            if not item:
                continue
            import html
            path = html.escape(str(item["path"])).replace(chr(96), "&#96;")
            line = f"- **{FORMAT_LABELS.get(fmt, fmt.upper())}** — <code>{path}</code> ({item['size']:,} bytes)"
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
            "The requested file was not created or could not be verified. "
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
