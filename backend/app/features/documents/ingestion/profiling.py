import mimetypes
import re
from collections import Counter, defaultdict
from dataclasses import dataclass


MIN_EXTRACTED_CHARACTERS = 80
MIN_HEADING_LINE_LENGTH = 3

FORMAT_BY_EXTENSION = {
    "pdf": "pdf",
    "doc": "doc",
    "docx": "docx",
    "txt": "txt",
    "html": "html",
    "htm": "html",
    "xls": "xls",
    "xlsx": "xlsx",
    "csv": "csv",
}
FORMAT_BY_MIME_TYPE = {
    "application/pdf": "pdf",
    "application/msword": "doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "text/plain": "txt",
    "text/html": "html",
    "application/vnd.ms-excel": "xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "text/csv": "csv",
}
SPREADSHEET_FORMATS = frozenset({"xls", "xlsx", "csv"})

_NUMBERED_HEADING = re.compile(r"^\s*\d+(?:\.\d+)*[.)]?\s+\S.{1,100}$")
_MARKDOWN_HEADING = re.compile(r"^\s*#{1,6}\s+\S")
_UPPERCASE_HEADING = re.compile(r"^[A-Z][A-Z0-9\s:&/-]{3,70}$")
_COMMON_HEADINGS = frozenset(
    {
        "abstract",
        "background",
        "conclusion",
        "discussion",
        "introduction",
        "literature review",
        "methodology",
        "methods",
        "references",
        "results",
    }
)
_WORD = re.compile(r"\b[\w'-]+\b")


@dataclass(frozen=True)
class DocumentProfile:
    document_format: str
    page_count: int | None
    character_count: int
    word_count: int
    heading_count: int
    has_headings: bool
    table_count: int
    table_row_count: int
    has_tables: bool
    has_scanned_pages: bool
    scanned_page_count: int
    is_structured: bool
    has_repetitive_records: bool
    text_sufficient: bool
    extraction_reliable: bool
    extraction_confidence: float


def _document_format(filename: str, mime_type: str | None) -> str:
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension in FORMAT_BY_EXTENSION:
        return FORMAT_BY_EXTENSION[extension]

    normalized_mime_type = (mime_type or "").split(";", 1)[0].strip().lower()
    if normalized_mime_type in FORMAT_BY_MIME_TYPE:
        return FORMAT_BY_MIME_TYPE[normalized_mime_type]

    guessed_mime_type, _ = mimetypes.guess_type(filename)
    return FORMAT_BY_MIME_TYPE.get(guessed_mime_type or "", "unknown")


def is_heading(line: str) -> bool:
    normalized = line.strip()
    if len(normalized) < MIN_HEADING_LINE_LENGTH or len(normalized) > 120:
        return False

    return bool(
        _NUMBERED_HEADING.match(normalized)
        or _MARKDOWN_HEADING.match(normalized)
        or _UPPERCASE_HEADING.fullmatch(normalized)
        or normalized.casefold() in _COMMON_HEADINGS
    )


def profile_document(
    items: list[dict],
    *,
    filename: str,
    mime_type: str | None = None,
    page_count: int | None = None,
) -> DocumentProfile:
    document_format = _document_format(filename, mime_type)
    text_parts: list[str] = []
    text_by_page: Counter[int] = Counter()
    images_by_page: Counter[int] = Counter()
    image_coverage_by_page: dict[int, float] = defaultdict(float)
    observed_pages: set[int] = set()
    ocr_pages: set[int] = set()
    table_ids: set[tuple[int | None, int | None]] = set()
    table_row_count = 0

    for item in items:
        item_page = item.get("page")
        page_number = item_page if isinstance(item_page, int) else None
        if page_number is not None:
            observed_pages.add(page_number)
            if item.get("ocr_applied"):
                ocr_pages.add(page_number)

        if item.get("type") == "table":
            table_ids.add((page_number, item.get("table_index")))
            table_row_count += 1
        elif item.get("type") == "text":
            content = item.get("content")
            if isinstance(content, str):
                text_parts.append(content)
                if page_number is not None:
                    text_by_page[page_number] += len(content.strip())

        image_count = item.get("image_count", 0)
        if page_number is not None and isinstance(image_count, int):
            images_by_page[page_number] += image_count
            coverage = item.get("image_coverage", 0.0)
            if isinstance(coverage, (int, float)):
                image_coverage_by_page[page_number] = max(
                    image_coverage_by_page[page_number],
                    float(coverage),
                )

    all_text = "\n".join(
        [*text_parts]
        + [
            item["content"]
            for item in items
            if item.get("type") == "table" and isinstance(item.get("content"), str)
        ]
    )
    character_count = len(all_text.strip())
    word_count = len(_WORD.findall(all_text))
    headings = {
        line.strip()
        for content in text_parts
        for line in content.splitlines()
        if is_heading(line)
    }
    table_count = len(table_ids)

    resolved_page_count = page_count or (max(observed_pages) if observed_pages else None)
    scanned_pages = {
        page
        for page in observed_pages
        if document_format == "pdf"
        and page not in ocr_pages
        and (
            image_coverage_by_page[page] >= 0.5
            or (images_by_page[page] > 0 and text_by_page[page] < 40)
        )
    }
    scanned_page_count = len(scanned_pages)
    text_sufficient = character_count >= MIN_EXTRACTED_CHARACTERS
    extraction_reliable = text_sufficient and scanned_page_count == 0

    delimited_line_counts = Counter()
    for content in text_parts:
        for line in content.splitlines():
            delimiter_count = max(line.count(","), line.count("|"), line.count("\t"))
            if delimiter_count >= 1:
                delimited_line_counts[delimiter_count] += 1

    has_repetitive_records = (
        table_row_count >= 3
        or any(line_count >= 3 for line_count in delimited_line_counts.values())
    )
    has_headings = len(headings) >= 2
    has_tables = table_count > 0
    is_structured = (
        has_headings
        or has_tables
        or (
            document_format in SPREADSHEET_FORMATS
            and has_repetitive_records
        )
    )

    page_count_for_confidence = resolved_page_count or max(len(observed_pages), 1)
    pages_with_text = sum(
        text_by_page[page] >= MIN_EXTRACTED_CHARACTERS
        for page in observed_pages
    )
    coverage = (
        pages_with_text / page_count_for_confidence
        if observed_pages
        else (1.0 if text_sufficient else 0.0)
    )
    length_score = min(character_count / max(page_count_for_confidence * 200, 1), 1.0)
    scanned_penalty = scanned_page_count / page_count_for_confidence
    extraction_confidence = round(
        max(0.0, min(1.0, length_score * coverage * (1.0 - scanned_penalty))),
        3,
    )

    return DocumentProfile(
        document_format=document_format,
        page_count=resolved_page_count,
        character_count=character_count,
        word_count=word_count,
        heading_count=len(headings),
        has_headings=has_headings,
        table_count=table_count,
        table_row_count=table_row_count,
        has_tables=has_tables,
        has_scanned_pages=scanned_page_count > 0,
        scanned_page_count=scanned_page_count,
        is_structured=is_structured,
        has_repetitive_records=has_repetitive_records,
        text_sufficient=text_sufficient,
        extraction_reliable=extraction_reliable,
        extraction_confidence=extraction_confidence,
    )
