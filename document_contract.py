"""Host-side request contracts and verification for chat-created files."""
import csv
from collections import Counter
import html
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path
import re
import stat
import unicodedata
from urllib.parse import quote, urlsplit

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
    "xlsx": r"\b(?:xlsx|spreadsheet|excel(?:\s+(?:workbook|spreadsheet))?)\b",
    "pptx": r"\b(?:pptx|powerpoint(?:\s+(?:presentation|deck))?)\b",
    "csv": r"\bcsv\b",
    "txt": r"\b(?:txt|plain[- ]text(?:\s+file)?)\b",
    "md": r"\b(?:markdown|md)\b",
    "html": r"\bhtml\b",
}
_FILE_OBJECT_WORDS = (
    r"(?:document|pdf|report|spreadsheet|file|xlsx|docx|pptx|"
    r"presentation|slides?|csv|markdown|plain[- ]text|html|word|excel|powerpoint)"
)
# "Write about ..." normally means produce prose in chat, not save an artifact.
# Only treat "write" as a file action when it directly names a document/output,
# or explicitly directs content into a supported file format.
_WRITE_FILE_LOOKAHEAD = (
    rf"(?=\s+(?:(?:(?:me|us|a|an|the|this|that|out|up|one|two|three|four|"
    rf"five|six|seven|eight|nine|ten|separate|distinct|different|individual|"
    rf"short|brief|detailed|formal|full|complete|\d+)\s+){{0,5}}{_FILE_OBJECT_WORDS}\b"
    rf"|(?:this|that|it)\s+(?:out\s+)?(?:as|to|into)\s+(?:a\s+|an\s+|the\s+)?"
    rf"(?:pdf|docx|xlsx|pptx|csv|markdown|plain[- ]text|html)\b))"
)
_CREATION_ACTION_WORDS = (
    rf"(?:create|make|generate|prepare|produce|export|save|convert|turn|write{_WRITE_FILE_LOOKAHEAD})"
)
CREATION_VERBS = rf"\b{_CREATION_ACTION_WORDS}\b"
CREATION_OBJECTS = (
    r"\b(?:document|pdf|report|spreadsheet|file|xlsx|docx|pptx|"
    r"presentation|slides?|csv|markdown|plain[- ]text|html|word|excel|powerpoint)\b"
)
SUCCESS_PREFIX = "Document created successfully:"
_CREATION_ACTION = re.compile(CREATION_VERBS, re.IGNORECASE)
_CREATION_OBJECT = re.compile(CREATION_OBJECTS, re.IGNORECASE)
_NEGATED_CREATION = re.compile(
    r"\b(?:(?:there\s+is\s+)?no\s+need(?:\s+for\s+you)?\s+to|"
    r"must\s+not|mustn't|should\s+not|shouldn't|do\s+not|don't|dont|"
    r"did\s+not|didn't|never|avoid|without|not\s+asking\s+you\s+to|"
    r"not\s+requesting(?:\s+you)?\s+to|"
    r"(?:can|could|would|will|should|do|does|did)\s+you\s+not|"
    r"prefer(?:s|red)?\s+not\s+to|(?:would\s+rather|rather)\s+not(?:\s+to)?|"
    r"not(?:\s+to)?)\b"
    rf"(?:\s+\w+){{0,7}}?\s+{_CREATION_ACTION_WORDS}\w*\b",
    re.IGNORECASE,
)
_INSTRUCTIONAL_CUE = re.compile(
    r"\b(?:how\s+(?:do\s+i|can\s+i|could\s+i|do\s+you|can\s+you|to)\b|"
    r"explain\s+how(?:\s+to)?\b|show(?:\s+me)?\s+how(?:\s+to)?\b|"
    r"tell\s+me\s+how(?:\s+to)?\b|steps?\s+to\b|"
    r"guide(?:\s+me)?\s+to\b|tutorial\s+(?:on|for)\b)",
    re.IGNORECASE,
)
# User-directed advisory/ability questions and first-person intentions describe
# the user's possible action, not an instruction for the assistant to create.
_ADVISORY_CREATION_CUE = re.compile(
    r"\b(?:"
    r"(?:should|can|could|may|might|would)\s+(?:i|we)\s+"
    rf"{_CREATION_ACTION_WORDS}\b|"
    r"(?:i|we)\s+(?:(?:should|can|could|may|might|would|will|need|want|plan|intend|prefer)\s+(?:to\s+)?|"
    r"am\s+(?:going|planning|intending|about)\s+to\s+|"
    r"are\s+(?:going|planning|intending|about)\s+to\s+)"
    rf"{_CREATION_ACTION_WORDS}\b|"
    r"(?:i|we)\s+would\s+(?:like|love|prefer)\s+to\s+"
    rf"{_CREATION_ACTION_WORDS}\b|"
    r"(?:i|we)['’]d\s+(?:like|love|prefer)\s+to\s+"
    rf"{_CREATION_ACTION_WORDS}\b|"
    r"(?:i['’]m|we['’]re)\s+(?:going|planning|intending|about)\s+to\s+"
    rf"{_CREATION_ACTION_WORDS}\b|"
    r"(?:would|is|was)\s+it\s+(?:be\s+)?(?:a\s+)?"
    r"(?:good|wise|sensible)\s+idea\s+for\s+(?:me|us)\s+to\s+"
    rf"{_CREATION_ACTION_WORDS}\b|"
    r"(?:whether|if)\s+(?:(?:i|we)\s+)?"
    r"(?:(?:should|can|could|may|might|would)\s+)?(?:to\s+)?"
    rf"{_CREATION_ACTION_WORDS}\b"
    r")",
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
_CONTENT_INTRO = re.compile(
    r"\b(?:about|regarding|covering|containing|including|describing|explaining|"
    r"focused\s+on|on\s+the\s+topic\s+of)\b",
    re.IGNORECASE,
)
_CLAUSE_END = re.compile(r"[.!?;\n]")
_CONTRAST = re.compile(r"\b(?:but|however|instead|yet|rather)\b", re.IGNORECASE)
_ARTIFACT_COUNTS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}


def _format_occurrences(text):
    occurrences = []
    for fmt, pattern in FORMAT_PATTERNS.items():
        for match in re.finditer(pattern, text, re.IGNORECASE):
            occurrences.append((match.start(), match.end(), fmt))
    return sorted(occurrences)


def _mask_span(characters, start, end):
    for index in range(max(0, start), min(len(characters), end)):
        characters[index] = " "


def _clause_end(text, position):
    match = _CLAUSE_END.search(text, position)
    return match.start() if match else len(text)


def _explicit_artifact_count(text, action_end, format_start):
    prefix = text[max(action_end, format_start - 64):format_start]
    match = re.search(
        r"\b(?P<count>\d+|one|two|three|four|five|six|seven|eight|nine|ten)"
        r"\s+(?:(?:separate|distinct|different|individual)\s+)?"
        r"(?:[A-Za-z][\w-]*\s+){0,2}$",
        prefix,
        re.IGNORECASE,
    )
    if not match:
        return None
    value = match.group("count").lower()
    count = int(value) if value.isdigit() else _ARTIFACT_COUNTS[value]
    return count if count > 1 else None


def document_request_contract(message):
    """Return affirmative creation intent and one entry per requested artifact."""
    text = str(message or "")
    occurrences = _format_occurrences(text)
    masked = list(text)
    negative_matches = list(_NEGATED_CREATION.finditer(text))
    prohibited_formats = []

    for match in negative_matches:
        end = _clause_end(text, match.end())
        contrast = _CONTRAST.search(text, match.end(), end)
        mask_end = contrast.start() if contrast else end
        prohibited_formats.extend(
            fmt for start, _, fmt in occurrences
            if match.end() <= start < mask_end
        )
        _mask_span(masked, match.start(), mask_end)

    # An instructional clause is not permission to create a file, even when
    # its format name occurs earlier in the same question.
    instructional_matches = list(_INSTRUCTIONAL_CUE.finditer(text))
    for match in instructional_matches:
        _mask_span(masked, match.start(), _clause_end(text, match.end()))

    # Remove only the first-person/advisory action cue. Masking the rest of
    # the sentence would also discard a later, separate assistant-directed request.
    advisory_matches = list(_ADVISORY_CREATION_CUE.finditer(text))
    for match in advisory_matches:
        _mask_span(masked, match.start(), match.end())

    intent_text = "".join(masked)
    actions = list(_CREATION_ACTION.finditer(intent_text))
    artifacts = []

    for action_index, action in enumerate(actions):
        clause_end = _clause_end(text, action.end())
        next_action = next(
            (
                candidate.start()
                for candidate in actions[action_index + 1:]
                if candidate.start() < clause_end
            ),
            clause_end,
        )
        segment_end = min(clause_end, next_action)
        segment = intent_text[action.end():segment_end]
        candidates = [
            item for item in occurrences
            if action.end() <= item[0] < segment_end
            and intent_text[item[0]:item[1]].strip()
        ]
        has_creation_object = bool(_CREATION_OBJECT.search(segment))
        if not candidates and not has_creation_object:
            continue

        destination_positions = []
        for start, end, fmt in candidates:
            prefix = text[max(action.end(), start - 90):start]
            if _DESTINATION_INTRO.search(prefix):
                destination_positions.append((start, end, fmt))

        if destination_positions:
            first_target = min(item[0] for item in destination_positions)
            target_candidates = [
                item for item in candidates if item[0] >= first_target
            ]
        else:
            source = _SOURCE_INTRO.search(text, action.end(), segment_end)
            limit = source.start() if source else segment_end
            content_intro = _CONTENT_INTRO.search(text, action.end(), limit)
            if content_intro:
                limit = content_intro.start()
            target_candidates = [item for item in candidates if item[0] < limit]

        # Count each target format independently. Repeated target mentions
        # represent separate files unless an explicit quantity specifies the
        # total number of same-format artifacts.
        by_format = {}
        for start, _, fmt in target_candidates:
            by_format.setdefault(fmt, []).append(start)
        for fmt, positions in by_format.items():
            explicit_count = _explicit_artifact_count(
                text, action.end(), positions[0]
            )
            count = explicit_count or len(positions)
            artifacts.extend([fmt] * count)

    requested = bool(actions and (
        any(
            _CREATION_OBJECT.search(
                intent_text[action.end():_clause_end(text, action.end())]
            )
            for action in actions
        )
        or artifacts
    ))
    negative_only = bool(negative_matches and not requested)
    if not requested:
        artifacts = []

    prohibited_formats = tuple(dict.fromkeys(prohibited_formats))
    formats = tuple(dict.fromkeys(artifacts))
    contract = {
        "requested": requested,
        "formats": formats,
        "artifacts": tuple(artifacts),
    }
    if negative_only:
        contract["prohibited"] = True
    elif prohibited_formats:
        contract["prohibited_formats"] = prohibited_formats
    return contract


def _normalise_home_path(path):
    home = Path.home().resolve()
    candidate = Path(path).expanduser()
    if ".." in candidate.parts:
        raise ValueError("Parent-directory traversal is not permitted in document paths.")
    if not candidate.is_absolute():
        candidate = home / candidate
    candidate = Path(os.path.abspath(os.fspath(candidate)))
    if not candidate.is_relative_to(home):
        raise ValueError("The requested document path is outside the home directory.")
    return home, candidate


def _reject_symlink_components(path):
    home, candidate = _normalise_home_path(path)
    current = home
    for part in candidate.relative_to(home).parts:
        current = current / part
        try:
            metadata = current.lstat()
        except FileNotFoundError:
            break
        if stat.S_ISLNK(metadata.st_mode):
            raise ValueError(f"Symbolic links are not allowed in document paths: {current}")
    return candidate


def expected_document_path(arguments):
    """Derive a lexical destination without dereferencing a final-component symlink."""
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
    home, destination_folder = _normalise_home_path(Path(folder).expanduser())
    _reject_symlink_components(destination_folder)
    target = destination_folder / filename
    _reject_symlink_components(target)
    if target.parent != destination_folder:
        raise ValueError("The requested output file must be directly inside its destination folder.")
    return fmt, target


class _VisibleTextParser(HTMLParser):
    _SUPPRESSED_TAGS = {"head", "script", "style", "template", "noscript"}
    _VOID_TAGS = {
        "area", "base", "br", "col", "embed", "hr", "img", "input",
        "link", "meta", "param", "source", "track", "wbr",
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.stack = []
        self.suppressed_depth = 0

    def handle_starttag(self, tag, attrs):
        attributes = {key.lower(): value for key, value in attrs}
        style = str(attributes.get("style") or "").lower().replace(" ", "")
        hidden = (
            tag.lower() in self._SUPPRESSED_TAGS
            or "hidden" in attributes
            or str(attributes.get("aria-hidden") or "").lower() == "true"
            or "display:none" in style
            or "visibility:hidden" in style
        )
        if (
            tag.lower() == "a"
            and not hidden
            and self.suppressed_depth == 0
            and str(attributes.get("href") or "").startswith(("http://", "https://"))
        ):
            self.parts.append(str(attributes["href"]))
        if tag.lower() not in self._VOID_TAGS:
            self.stack.append((tag.lower(), hidden))
            if hidden:
                self.suppressed_depth += 1

    def handle_endtag(self, tag):
        tag = tag.lower()
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                removed = self.stack[index:]
                self.stack = self.stack[:index]
                self.suppressed_depth -= sum(1 for _, hidden in removed if hidden)
                self.suppressed_depth = max(0, self.suppressed_depth)
                break

    def handle_data(self, data):
        if self.suppressed_depth == 0 and data and data.strip():
            self.parts.append(data.strip())


def _normalised_content(value):
    return re.sub(r"[\W_]+", "", str(value or "").casefold())


def _expected_values(fmt, expected_content):
    if not isinstance(expected_content, str) or not expected_content.strip():
        return []
    if fmt == "xlsx":
        data = json.loads(expected_content)
        return [
            str(value)
            for sheet in data.get("sheets", [])
            for row in sheet.get("rows", [])
            for value in row
            if value is not None and str(value).strip()
        ]
    if fmt == "pptx":
        data = json.loads(expected_content)
        values = []
        for slide in data.get("slides", []):
            title = slide.get("title")
            body = slide.get("body")
            if title is not None and str(title).strip():
                values.append(str(title))
            if body is not None and str(body).strip():
                values.extend(line.strip() for line in str(body).splitlines() if line.strip())
        return values
    if fmt == "csv":
        rows = list(csv.reader(io.StringIO(expected_content, newline=""), strict=True))
        return [cell for row in rows for cell in row if cell.strip()]
    if fmt == "html":
        parser = _VisibleTextParser()
        parser.feed(expected_content)
        return parser.parts
    if fmt in {"pdf", "docx"}:
        # The writer renders Markdown headings/lists into plain text.
        values = []
        for line in expected_content.splitlines():
            value = line.strip()
            value = re.sub(r"^#{1,6}\s+", "", value)
            value = re.sub(r"^[-*]\s+", "", value)
            value = re.sub(r"^\d+[.)]\s+", "", value)
            value = re.sub(r"\*\*(.*?)\*\*", r"\1", value)
            value = re.sub(r"__(.*?)__", r"\1", value)
            value = value.replace("`", "")
            if value:
                values.append(value)
        return values
    return [expected_content]


def _require_expected_values(expected_values, actual_text, fmt):
    actual_tokens = re.findall(r"\w+", str(actual_text or "").casefold())
    missing = []
    if fmt == "pdf":
        # LongTable can repeat its header while splitting one oversized row.
        # That inserts valid header tokens between segments of a single cell,
        # so PDF preservation is checked by token multiplicity rather than by
        # requiring every source row/cell to remain one contiguous text run.
        required_counts = Counter(
            token
            for value in expected_values
            for token in re.findall(r"\w+", str(value or "").casefold())
        )
        available_counts = Counter(actual_tokens)
        missing = [
            token
            for token, count in required_counts.items()
            for _ in range(max(0, count - available_counts[token]))
        ]
    else:
        required_counts = {}
        for value in expected_values:
            tokens = tuple(re.findall(r"\w+", str(value or "").casefold()))
            if tokens:
                required_counts[tokens] = required_counts.get(tokens, 0) + 1

        available_counts = {}
        for phrase in required_counts:
            size = len(phrase)
            available_counts[phrase] = sum(
                tuple(actual_tokens[index:index + size]) == phrase
                for index in range(max(0, len(actual_tokens) - size + 1))
            )
        missing = [
            " ".join(phrase)
            for phrase, count in required_counts.items()
            for _ in range(max(0, count - available_counts[phrase]))
        ]
    if missing:
        preview = ", ".join(repr(value[:48]) for value in missing[:3])
        raise ValueError(
            f"The saved {FORMAT_LABELS.get(fmt, fmt.upper())} does not contain "
            f"all requested content; missing {len(missing)} value(s): {preview}."
        )

    # Token matching catches omitted text; exact URL matching additionally
    # prevents punctuation or path substitutions from silently changing a citation.
    expected_urls = []
    for value in expected_values:
        expected_urls.extend(
            re.findall(r"https?://[^\s<>)]+", str(value), re.IGNORECASE)
        )
    compact_actual = re.sub(r"\s+", "", str(actual_text or ""))
    missing_urls = [
        url.rstrip(".,;:!?")
        for url in expected_urls
        if url.rstrip(".,;:!?") not in compact_actual
    ]
    if missing_urls:
        preview = ", ".join(repr(url[:100]) for url in missing_urls[:3])
        raise ValueError(
            f"The saved {FORMAT_LABELS.get(fmt, fmt.upper())} changed or omitted "
            f"{len(missing_urls)} source URL(s): {preview}."
        )


def _verify_open_file(stream, target, fmt, expected_content=None):
    """Parse bytes from the pinned descriptor and compare retained requested content."""
    expected_values = _expected_values(fmt, expected_content)
    stream.seek(0)

    if fmt == "pdf":
        from pypdf import PdfReader

        if stream.read(5) != b"%PDF-":
            raise ValueError("The saved file does not have a valid PDF signature.")
        stream.seek(0)
        reader = PdfReader(stream, strict=True)
        if not reader.pages:
            raise ValueError("The saved PDF contains no pages.")
        extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
        if not extracted.strip():
            raise ValueError("The saved PDF contains no readable text.")
        _require_expected_values(expected_values, extracted, fmt)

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
        extracted = "\n".join(visible)
        if not extracted.strip():
            raise ValueError("The saved DOCX contains no readable text.")
        _require_expected_values(expected_values, extracted, fmt)

    elif fmt == "xlsx":
        import zipfile
        from openpyxl import load_workbook

        if not zipfile.is_zipfile(stream):
            raise ValueError("The saved XLSX is not a valid Office package.")
        stream.seek(0)
        # data_only=False preserves formula expressions when no cached value exists.
        workbook = load_workbook(stream, read_only=True, data_only=False)
        try:
            if not workbook.sheetnames:
                raise ValueError("The saved XLSX contains no worksheets.")
            values = [
                str(value)
                for sheet in workbook.worksheets
                for row in sheet.iter_rows(values_only=True)
                for value in row
                if value is not None and str(value).strip()
            ]
            if not values:
                raise ValueError("The saved XLSX contains no readable cell values or formulas.")
            _require_expected_values(expected_values, "\n".join(values), fmt)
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
        visible = [
            getattr(shape, "text", "").strip()
            for slide in presentation.slides
            for shape in slide.shapes
            if getattr(shape, "text", "").strip()
        ]
        extracted = "\n".join(visible)
        if not extracted.strip():
            raise ValueError("The saved PPTX contains no readable slide text.")
        _require_expected_values(expected_values, extracted, fmt)

    else:
        stream.seek(0)
        text = stream.read().decode("utf-8-sig")
        if not text.strip():
            raise ValueError("The saved text document is empty.")
        if fmt == "csv":
            rows = list(csv.reader(io.StringIO(text, newline=""), strict=True))
            if not rows or not any(cell.strip() for row in rows for cell in row):
                raise ValueError("The saved CSV contains no readable cells.")
            expected_rows = (
                list(csv.reader(io.StringIO(expected_content, newline=""), strict=True))
                if isinstance(expected_content, str) and expected_content.strip()
                else []
            )
            if expected_rows and rows != expected_rows:
                raise ValueError("The saved CSV rows or cells do not match the requested content.")
        elif fmt == "html":
            parser = _VisibleTextParser()
            parser.feed(text)
            extracted = "\n".join(parser.parts)
            if not extracted.strip():
                raise ValueError("The saved HTML contains no visible text.")
            _require_expected_values(expected_values, extracted, fmt)
        else:
            _require_expected_values(expected_values, text, fmt)

    return True


def _open_home_directory(path):
    """Open each directory component relative to a trusted home-directory descriptor."""
    home = Path.home().resolve()
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = home / candidate
    candidate = Path(os.path.abspath(os.fspath(candidate)))
    if not candidate.is_relative_to(home):
        raise ValueError("The output directory is outside the permitted home directory.")

    directory_flag = getattr(os, "O_DIRECTORY", 0)
    nofollow_flag = getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(home, os.O_RDONLY | directory_flag)
    try:
        for component in candidate.relative_to(home).parts:
            next_descriptor = os.open(
                component,
                os.O_RDONLY | directory_flag | nofollow_flag,
                dir_fd=descriptor,
            )
            os.close(descriptor)
            descriptor = next_descriptor
        return descriptor
    except Exception:
        os.close(descriptor)
        raise


def verify_document_artifact(output, arguments):
    """Verify the requested destination, then parse through stable directory/file descriptors."""
    parent_descriptor = None
    descriptor = None
    try:
        fmt, expected = expected_document_path(arguments)
        result_text = str(output or "").strip()
        if not result_text.startswith(SUCCESS_PREFIX):
            return {
                "success": False,
                "format": fmt,
                "error": result_text or "The document tool returned no success confirmation.",
            }

        output_lines = result_text.splitlines()
        reported_path = output_lines[0][len(SUCCESS_PREFIX):].strip()
        transaction_id = None
        if len(output_lines) > 2:
            raise ValueError("The document tool returned unexpected publication metadata.")
        if len(output_lines) == 2:
            transaction_match = re.fullmatch(
                r"Transaction:\s*([0-9a-f]{32})",
                output_lines[1].strip(),
            )
            if not transaction_match:
                raise ValueError("The document tool returned invalid transaction metadata.")
            transaction_id = transaction_match.group(1)
        if not reported_path or "\n" in reported_path or "\r" in reported_path:
            raise ValueError("The document tool did not return one unambiguous saved file path.")
        candidate = Path(reported_path).expanduser()
        if not candidate.is_absolute():
            raise ValueError("The document tool returned a non-absolute saved file path.")
        candidate = Path(os.path.abspath(os.fspath(candidate)))
        if candidate != expected:
            raise ValueError(
                "The reported output path does not match the requested filename and folder."
            )

        _reject_symlink_components(candidate)
        parent_descriptor = _open_home_directory(candidate.parent)
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(candidate.name, flags, dir_fd=parent_descriptor)
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("The reported output path is not a regular file.")
        if before.st_size <= 0:
            raise ValueError("The saved file is empty.")
        path_before = os.stat(
            candidate.name, dir_fd=parent_descriptor, follow_symlinks=False
        )
        if stat.S_ISLNK(path_before.st_mode) or (
            path_before.st_dev, path_before.st_ino
        ) != (before.st_dev, before.st_ino):
            raise ValueError("The saved file changed while verification was starting.")

        with os.fdopen(os.dup(descriptor), "rb") as stream:
            _verify_open_file(stream, candidate, fmt, arguments.get("content"))

        after = os.fstat(descriptor)
        path_after = os.stat(
            candidate.name, dir_fd=parent_descriptor, follow_symlinks=False
        )
        identity_before = (
            before.st_dev, before.st_ino, before.st_size,
            before.st_mtime_ns, before.st_ctime_ns,
        )
        identity_after = (
            after.st_dev, after.st_ino, after.st_size,
            after.st_mtime_ns, after.st_ctime_ns,
        )
        path_identity = (path_after.st_dev, path_after.st_ino)
        if identity_before != identity_after or path_identity != (
            before.st_dev, before.st_ino
        ):
            raise ValueError(
                "The saved file changed during verification; output identity is unstable."
            )
        size = after.st_size

        library_path = None
        try:
            from app import DOCUMENTS_ROOT

            root = Path(DOCUMENTS_ROOT).resolve()
            relative = candidate.relative_to(root)
            if not any(part.startswith(".") for part in relative.parts):
                library_path = relative.as_posix()
        except (ImportError, ValueError, OSError):
            pass

        return {
            "success": True,
            "format": fmt,
            "path": str(candidate),
            "size": size,
            "library_path": library_path,
            **({"transaction_id": transaction_id} if transaction_id else {}),
        }
    except Exception as error:
        return {
            "success": False,
            "format": str(arguments.get("format") or "docx").strip().lower().lstrip("."),
            "error": f"Output verification failed: {type(error).__name__}: {error}",
        }
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if parent_descriptor is not None:
            os.close(parent_descriptor)


def _normalise_source_url(value):
    value = str(value or "").strip().rstrip(".,;:!?)]}")
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        return None
    if parsed.username or parsed.password:
        return None
    return parsed._replace(
        scheme=parsed.scheme.lower(),
        netloc=parsed.netloc.lower(),
    ).geturl()


def _document_urls(value):
    return {
        url
        for match in re.findall(r"https?://[^\s<>\"')\]]+", str(value or ""), re.IGNORECASE)
        if (url := _normalise_source_url(match))
    }


_MARKDOWN_SOURCE_LINK = re.compile(
    r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
    re.IGNORECASE,
)


def _markdown_source_links(value):
    links = []
    for label, raw_url in _MARKDOWN_SOURCE_LINK.findall(str(value or "")):
        url = _normalise_source_url(raw_url)
        label = " ".join(label.split())
        if url and label:
            links.append({"url": url, "label": label})
    return links


def _normalise_source_label(value):
    """Normalize a citation title while retaining Unicode letters/numbers and marks."""
    normalized = unicodedata.normalize("NFKC", str(value or "")).casefold()
    characters = [
        character
        for character in normalized
        if unicodedata.category(character)[0] in {"L", "N", "M"}
    ]
    if not any(unicodedata.category(character)[0] in {"L", "N"} for character in characters):
        return ""
    return "".join(characters)


def extract_research_source_references(tool_name, output):
    """Collect only actual search results or the fetched page itself, never outgoing links."""
    if tool_name not in {"mcp_web_search", "mcp_web_fetch"}:
        return []

    try:
        payload = json.loads(str(output or ""))
    except (TypeError, ValueError, json.JSONDecodeError):
        return []
    if not isinstance(payload, dict):
        return []

    if tool_name == "mcp_web_search":
        results = payload.get("results")
        candidates = (
            [item for item in results if isinstance(item, dict)]
            if isinstance(results, list) else []
        )
    else:
        # A fetched page's own URL/title is retrieved. Its outgoing anchors are
        # merely links advertised by that page and are not provenance for a
        # separate destination until that destination is fetched or searched.
        candidates = [payload]

    references = []
    seen = set()
    for item in candidates:
        url = _normalise_source_url(item.get("url"))
        if not url or url in seen:
            continue
        seen.add(url)
        title = " ".join(str(item.get("title") or "").split())
        references.append({"url": url, "title": title[:300]})
    return references


def validate_research_document_sources(content, user_message, source_references):
    """Validate research URLs and displayed citation labels against retrieved titles."""
    research_request = bool(re.search(
        r"\b(?:research|sources|citations?|references?|source\s+(?:citations?|references?|links?|urls?)|"
        r"official\s+(?:website|source)|look\s+up|retrieved\s+information|extracted\s+(?:information|data))\b",
        str(user_message or ""),
        re.IGNORECASE,
    ))
    has_source_section = bool(re.search(
        r"(?im)^\s{0,3}(?:#{1,6}\s*)?(?:sources?|references?|citations?)\s*:?\s*$",
        str(content or ""),
    ))
    if not research_request and not has_source_section:
        return

    cited_urls = _document_urls(content)
    if not cited_urls:
        raise ValueError(
            "The research document has no source URLs to verify. "
            "Retrieve sources or include user-supplied source URLs before creating it."
        )

    retrieved = {}
    for reference in source_references or ():
        if not isinstance(reference, dict):
            continue
        url = _normalise_source_url(reference.get("url"))
        if not url:
            continue
        title = " ".join(str(reference.get("title") or "").split())
        entry = retrieved.setdefault(url, set())
        if title:
            entry.add(title)

    user_links = {}
    for link in _markdown_source_links(user_message):
        user_links.setdefault(link["url"], set()).add(link["label"])
    user_urls = _document_urls(user_message)

    unsupported = sorted(cited_urls - set(retrieved) - user_urls)
    if unsupported:
        preview = ", ".join(unsupported[:3])
        remaining = len(unsupported) - min(len(unsupported), 3)
        suffix = f" and {remaining} more" if remaining else ""
        raise ValueError(
            "The research document contains citation URL(s) that were not present "
            "in the user's supplied references or this turn's actual search/fetch results: "
            f"{preview}{suffix}. Retrieve these sources or remove the unsupported citations."
        )

    source_links = _markdown_source_links(content)
    labelled_urls = {link["url"] for link in source_links}
    unlabelled = sorted(cited_urls - labelled_urls)
    if unlabelled:
        preview = ", ".join(unlabelled[:3])
        raise ValueError(
            "Every research source URL must appear as a titled Markdown citation link; "
            "bare or unlabelled URLs cannot establish source-title integrity: "
            f"{preview}. Add a descriptive [source title](URL) citation."
        )

    for link in source_links:
        url = link["url"]
        label = link["label"]
        normalized_label = _normalise_source_label(label)
        if not normalized_label:
            raise ValueError(
                f"Citation label {label!r} must contain at least one Unicode letter or number."
            )
        if url in retrieved:
            titles = retrieved[url]
            if not titles:
                # No title was returned by search/fetch. Do not let the model
                # invent one; the bare URL can be shown until a titled source
                # is available or the user supplies an explicit title.
                if _normalise_source_url(label) != url:
                    raise ValueError(
                        f"Citation label {label!r} has no retrieved source title for {url}. "
                        "Fetch a titled source or use the URL itself as the citation label."
                    )
            else:
                normalized_titles = {
                    normalized_title
                    for normalized_title in (
                        _normalise_source_label(title) for title in titles
                    )
                    if normalized_title
                }
                if not normalized_titles:
                    raise ValueError(
                        f"Retrieved citation title for {url} contains no Unicode letters or numbers."
                    )
                if normalized_label not in normalized_titles:
                    raise ValueError(
                        f"Citation label {label!r} does not match the retrieved title "
                    f"for {url}. Expected one of: {', '.join(sorted(titles))}."
                )
        else:
            supplied_titles = user_links.get(url, set())
            if not supplied_titles:
                raise ValueError(
                    f"The user supplied {url} without a source title. "
                    "Ask for or obtain an explicit title before using a descriptive citation label."
                )
            normalized_supplied_titles = {
                normalized_title
                for normalized_title in (
                    _normalise_source_label(title) for title in supplied_titles
                )
                if normalized_title
            }
            if not normalized_supplied_titles:
                raise ValueError(
                    f"User-supplied citation title for {url} contains no Unicode letters or numbers."
                )
            if normalized_label not in normalized_supplied_titles:
                raise ValueError(
                    f"Citation label {label!r} does not match the title supplied by the user "
                    f"for {url}. Expected one of: {', '.join(sorted(supplied_titles))}."
                )



_OVERWRITE_AUTH_RE = re.compile(r"\b(?:overwrite|replace|write over)\b", re.IGNORECASE)
_OVERWRITE_EXT_RE = r"(?:pdf|docx|xlsx|pptx|csv|txt|md|html)"


def _overwrite_clause_is_affirmative(user_message: str, action_start: int) -> bool:
    """Require a direct user instruction; a mention, question or hypothetical is not consent."""
    if "?" in user_message:
        return False
    prefix = user_message[:action_start]
    quote_pairs = (("'", "'"), ('"', '"'), ("“", "”"), ("‘", "’"))
    for opening, closing in quote_pairs:
        if prefix.count(opening) > prefix.count(closing):
            return False

    clause_start = max(
        prefix.rfind("."),
        prefix.rfind("!"),
        prefix.rfind("?"),
        prefix.rfind(";"),
        prefix.rfind("\n"),
    )
    clause_prefix = prefix[clause_start + 1:]
    normalized = clause_prefix.casefold()
    if re.search(
        r"\b(?:if|whether|suppose|hypothetically|for\s+example|for\s+instance|"
        r"e\.g\.|such\s+as|imagine|consider|wonder|advisable|sensible|"
        r"should\s+(?:i|we|you)|would\s+it\s+(?:be|make)|"
        r"could\s+(?:i|we|you)|do\s+you\s+think)\b",
        normalized,
    ):
        return False
    if re.search(
        r"\b(?:do\s+not|don't|dont|never|avoid|without|not\s+to)\b[^.!?]{0,100}$",
        normalized,
    ):
        return False

    standalone = re.fullmatch(
        r"\s*(?:(?:and|then|also)\s+)?(?:please\s+|kindly\s+)?"
        r"(?:go\s+ahead\s+and\s+)?",
        clause_prefix,
        re.IGNORECASE,
    )
    combined_creation = re.fullmatch(
        r"\s*(?:please\s+)?(?:create|generate|make|prepare|produce|save|write|draft)\b"
        r"[^.!?;\n]{0,260}\b(?:and|then)\s+(?:please\s+)?",
        clause_prefix,
        re.IGNORECASE,
    )
    explicit_authorization = re.fullmatch(
        r"\s*i\s+(?:authorize|authorise|approve|consent\s+to|"
        r"want\s+you\s+to|need\s+you\s+to|would\s+like\s+you\s+to)\s+",
        clause_prefix,
        re.IGNORECASE,
    )
    return bool(standalone or combined_creation or explicit_authorization)


def _explicit_overwrite_target(user_message):
    """Return a destination only for an unambiguous affirmative overwrite instruction."""
    if not isinstance(user_message, str) or not user_message.strip():
        return None

    for action in _OVERWRITE_AUTH_RE.finditer(user_message):
        if not _overwrite_clause_is_affirmative(user_message, action.start()):
            continue
        tail = user_message[action.end():action.end() + 360]

        quoted = re.search(
            r"""['"]((?:~/|/)?[^'"\n]{1,260}\.(?:""" + _OVERWRITE_EXT_RE + r"""))['"]""",
            tail,
            re.IGNORECASE,
        )
        raw_target = quoted.group(1).strip() if quoted else None

        if raw_target is None:
            path_after_intro = re.search(
                r"\b(?:at|to|named|called)\s+((?:~/|/)?[^,;!?\n]{1,260}?\." + _OVERWRITE_EXT_RE + r")(?=$|[\s,;!?])",
                tail,
                re.IGNORECASE,
            )
            simple_filename = re.search(
                r"(?<![\w./])([A-Za-z0-9_.-]+\." + _OVERWRITE_EXT_RE + r")(?![\w.-])",
                tail,
                re.IGNORECASE,
            )
            candidate = path_after_intro.group(1) if path_after_intro else (
                simple_filename.group(1) if simple_filename else None
            )
            raw_target = candidate.strip().strip("'\"") if candidate else None

        if not raw_target:
            continue
        try:
            if ".." in Path(raw_target).parts:
                continue
            home = Path.home().resolve()
            if raw_target.startswith("~/"):
                target = home / raw_target[2:]
            elif Path(raw_target).is_absolute():
                target = Path(raw_target)
            elif "/" in raw_target or "\\" in raw_target:
                target = home / raw_target
            else:
                target = home / "Documents" / "My AI Agent" / raw_target
            target = Path(os.path.abspath(os.fspath(target)))
            if target.is_relative_to(home):
                return target
        except (OSError, TypeError, ValueError):
            continue
    return None

def _authorize_overwrite_arguments(arguments, user_message, outcomes, fmt):
    """Require explicit consent for the exact existing destination before writing."""
    overwrite = arguments.get("overwrite", False)
    if type(overwrite) is not bool:
        error = "Document overwrite authorization must be a boolean."
        outcomes.append({
            "success": False, "format": fmt, "status": "skipped", "error": error,
        })
        raise ValueError(error)
    if not overwrite:
        return

    _, destination = expected_document_path(arguments)
    authorized_target = _explicit_overwrite_target(user_message)
    if destination.exists() and authorized_target != destination:
        error = (
            "Overwrite was rejected because the user did not explicitly authorize "
            f"replacement of this exact destination: {destination}"
        )
        outcomes.append({
            "success": False,
            "format": fmt,
            "status": "skipped",
            "error": error,
        })
        raise ValueError(error)

    # Preserve no-clobber creation if the model requested overwrite but there
    # is no existing file and the user did not authorize this exact path. A
    # concurrent file appearing after this check will therefore not be replaced.
    if authorized_target != destination:
        arguments["overwrite"] = False


def execute_tracked_document_tool(
    executor, name, arguments, user_message, reference_time,
    request_contract, outcomes, source_references=None,
):
    """Run only authorized document calls, enforce artifact counts, and verify results."""
    if name != "mcp_mac_create_document":
        return executor(name, arguments, user_message, reference_time)

    arguments = dict(arguments)
    fmt = str(arguments.get("format") or "docx").strip().lower().lstrip(".")
    if request_contract.get("prohibited"):
        error = "The user explicitly asked not to create a document."
        outcomes.append({"success": False, "format": fmt, "status": "skipped", "error": error})
        raise ValueError(error)
    if not request_contract.get("requested"):
        error = (
            "Document creation was not executed because the user's message "
            "does not request creating a document."
        )
        outcomes.append({"success": False, "format": fmt, "status": "skipped", "error": error})
        raise ValueError(error)

    prohibited_formats = request_contract.get("prohibited_formats", ())
    if fmt in prohibited_formats:
        error = f"The user explicitly prohibited creating a {FORMAT_LABELS.get(fmt, fmt.upper())}."
        outcomes.append({"success": False, "format": fmt, "status": "skipped", "error": error})
        raise ValueError(error)

    _authorize_overwrite_arguments(arguments, user_message, outcomes, fmt)

    requested_formats = request_contract.get("formats", ())
    if requested_formats and fmt not in requested_formats:
        expected = ", ".join(FORMAT_LABELS[item] for item in requested_formats)
        error = (
            f"The user requested {expected}; refusing to create a "
            f"{FORMAT_LABELS.get(fmt, fmt.upper())} substitute."
        )
        substitution_outcome = {
            "success": False,
            "format": fmt,
            "status": "skipped",
            "error": error,
        }
        # Preserve single-output attribution (for example, PDF vs Word).
        # With multiple requested outputs, no particular replacement target
        # has been established, so this event remains independent.
        if len(requested_formats) == 1:
            substitution_outcome["required_formats"] = list(requested_formats)
        outcomes.append(substitution_outcome)
        raise ValueError(error)

    expected_artifacts = request_contract.get("artifacts", ())
    expected_count = expected_artifacts.count(fmt) if expected_artifacts else None
    prior_attempts = sum(1 for item in outcomes if item.get("format") == fmt)
    if expected_count is not None and prior_attempts >= expected_count:
        error = (
            f"The request contains {expected_count} {FORMAT_LABELS.get(fmt, fmt.upper())} "
            "artifact(s); refusing an additional unrequested file."
        )
        outcomes.append({"success": False, "format": fmt, "status": "skipped", "error": error})
        raise ValueError(error)

    try:
        validate_research_document_sources(
            arguments.get("content", ""),
            user_message,
            source_references or (),
        )
    except Exception as error:
        outcomes.append({
            "success": False,
            "format": fmt,
            "status": "skipped",
            "error": f"Document request validation failed: {type(error).__name__}: {error}",
        })
        raise

    # The MCP writer keeps the original hard-link backup and an exclusive
    # per-destination transaction lock until this host verifier finalizes it.
    arguments["retain_transaction"] = True
    try:
        output = executor(name, arguments, user_message, reference_time)
    except Exception as error:
        outcomes.append({
            "success": False,
            "format": fmt,
            "status": "writer_failed",
            "error": f"Document creation failed: {type(error).__name__}: {error}",
        })
        raise

    transaction_match = re.search(
        r"(?:^|\n)Transaction:\s*([0-9a-f]{32})\s*$",
        str(output or ""),
    )
    transaction_id = transaction_match.group(1) if transaction_match else None
    try:
        outcome = verify_document_artifact(output, arguments)
    except Exception as error:
        outcome = {
            "success": False,
            "format": fmt,
            "status": "verification_failed",
            "error": f"Output verification failed: {type(error).__name__}: {error}",
        }
    if not isinstance(outcome, dict):
        outcome = {
            "success": False,
            "format": fmt,
            "status": "verification_failed",
            "error": "Output verification failed: verifier returned an invalid result.",
        }
    outcome.setdefault("format", fmt)
    outcome.setdefault("success", False)
    outcome.setdefault("status", "verified" if outcome["success"] else "verification_failed")
    outcomes.append(outcome)
    transaction_id = outcome.get("transaction_id") or transaction_id
    if transaction_id:
        transaction_arguments = {
            "path": str(outcome.get("path") or expected_document_path(arguments)[1]),
            "transaction_id": transaction_id,
        }
        action = "finalize" if outcome["success"] else "rollback"
        try:
            executor(
                f"mcp_mac_{action}_document_transaction",
                transaction_arguments,
                user_message,
                reference_time,
            )
        except Exception as transaction_error:
            outcome["transaction_error"] = (
                f"Document transaction {action} failed: "
                f"{type(transaction_error).__name__}: {transaction_error}"
            )
            if not outcome["success"]:
                outcome["error"] = (
                    f"{outcome.get('error') or 'Output verification failed.'} "
                    f"Previous content remains in the hidden recovery backup when available. "
                    f"{outcome['transaction_error']}"
                )
    if not outcome["success"]:
        raise RuntimeError(outcome.get("error") or "Output verification failed.")
    return str(output).splitlines()[0]


def build_document_completion_reply(request_contract, outcomes):
    """Render each distinct verified artifact and account for every requested artifact."""
    requested = bool(request_contract.get("requested"))
    if not requested and not outcomes:
        return None

    expected_artifacts = list(request_contract.get("artifacts") or ())
    if not expected_artifacts:
        expected_artifacts = list(request_contract.get("formats") or ())
    if not expected_artifacts:
        expected_artifacts = list(dict.fromkeys(
            item.get("format") for item in outcomes if item.get("format")
        ))
    if not expected_artifacts:
        if request_contract.get("prohibited"):
            return "No document was created because the request did not authorize document creation."
        return "I couldn't confirm that a document was created. No output file is verified as saved."

    verified_by_format = {}
    seen_paths = set()
    for item in outcomes:
        if not item.get("success") or not item.get("path"):
            continue
        path_key = os.path.normcase(os.path.abspath(str(item["path"])))
        if path_key in seen_paths:
            continue
        seen_paths.add(path_key)
        verified_by_format.setdefault(item["format"], []).append(item)

    expected_counts = {}
    for fmt in expected_artifacts:
        expected_counts[fmt] = expected_counts.get(fmt, 0) + 1
    verified_counts = {
        fmt: len(items) for fmt, items in verified_by_format.items()
    }
    missing_counts = {
        fmt: max(0, count - verified_counts.get(fmt, 0))
        for fmt, count in expected_counts.items()
    }
    is_missing = any(missing_counts.values())
    lines = []
    verified_items = [
        item
        for fmt in expected_counts
        for item in verified_by_format.get(fmt, [])[:expected_counts[fmt]]
    ]

    if verified_items:
        heading = (
            "Created and verified:"
            if not is_missing else
            "Created and verified (the full request is not yet complete):"
        )
        lines.append(heading)
        for item in verified_items:
            fmt = item["format"]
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

    if is_missing:
        lines.append(
            "Not created or not verified:"
            if verified_items else
            "The requested files were not created or could not be verified. "
            "No output file is verified as saved:"
        )
        for fmt, count in missing_counts.items():
            if not count:
                continue
            format_outcomes = [
                item for item in outcomes
                if item.get("format") == fmt
                or fmt in item.get("required_formats", ())
            ]
            failure = next(
                (item for item in reversed(format_outcomes) if not item.get("success")),
                None,
            )
            if failure is not None:
                reason = str(
                    failure.get("error")
                    or "The requested output failed before verification."
                )
            elif not format_outcomes:
                reason = "This requested output was not attempted."
            else:
                reason = "No distinct verified artifact was produced for this requested output."
            reason = " ".join(reason.split())[:700]
            label = FORMAT_LABELS.get(fmt, fmt.upper())
            suffix = f" ({count} remaining)"
            lines.append(f"- **{label}**{suffix} — {reason}")

    expected_format_set = set(expected_counts)
    unrelated_substitutions = [
        item for item in outcomes
        if (
            item.get("status") == "skipped"
            and item.get("format")
            and item.get("format") not in expected_format_set
            and "substitute" in str(item.get("error", "")).casefold()
            and not item.get("required_formats")
        )
    ]
    if unrelated_substitutions:
        lines.append(
            "Rejected additional format attempts "
            "(not attributed to requested outputs):"
        )
        for item in unrelated_substitutions:
            rejected_label = FORMAT_LABELS.get(
                item["format"], item["format"].upper()
            )
            rejected_reason = " ".join(
                str(item.get("error") or "The format was not requested.").split()
            )[:700]
            lines.append(f"- **{rejected_label}** — {rejected_reason}")

    return "\n\n".join(lines)
