import io
import re

import pdfplumber


def clean(cell) -> str:
    return " ".join((cell or "").split()).replace("|", "\\|")


_SECTION_HEADING = re.compile(r"^\s*\d+(?:\.\d+)*[.)]?\s+\S.*$")
_ENUMERATION_MARKER = re.compile(r"^(?:[ivxlcdm]+|\d+)[.)]?$", re.IGNORECASE)
_ENUMERATION_PREFIX = re.compile(r"^(?:[ivxlcdm]+|\d+)[.)]\s+", re.IGNORECASE)


def _section_heading_before(lines: list[dict], table_top: float) -> str | None:
    headings = [
        line["text"].strip()
        for line in lines
        if line["bottom"] <= table_top
        and _SECTION_HEADING.match(line["text"].strip())
    ]
    return headings[-1] if headings else None


def _table_row_items(
    data: list[list[str]],
    *,
    page_number: int,
    table_index: int,
    section_title: str,
) -> list[dict]:
    nonempty_counts = [sum(bool(cell) for cell in row) for row in data]
    header_index = max(range(len(data)), key=nonempty_counts.__getitem__)
    headers = [
        cell or f"Column {index + 1}"
        for index, cell in enumerate(data[header_index])
    ]

    group_values = [
        _ENUMERATION_PREFIX.sub("", cell).strip()
        for row in data[:header_index]
        for cell in row
        if cell and not _ENUMERATION_MARKER.fullmatch(cell)
    ]
    group_values = [value for value in group_values if value]
    employee_group = "; ".join(group_values) or "Not specified in source"

    items = []
    for row_index, row in enumerate(data[header_index + 1 :], start=1):
        if not any(row):
            continue

        fields = [
            f"{header}: {row[index] if index < len(row) and row[index] else 'Not specified in source'}"
            for index, header in enumerate(headers)
        ]
        fields.extend(
            f"Column {index + 1}: {value}"
            for index, value in enumerate(row[len(headers) :], start=len(headers))
            if value
        )
        content = "\n".join(
            (
                f"Section: {section_title or 'Not specified in source'}",
                f"Employee group: {employee_group}",
                *fields,
            )
        )
        items.append(
            {
                "type": "table",
                "page": page_number,
                "table_index": table_index,
                "row_index": row_index,
                "section_title": section_title,
                "employee_group": employee_group,
                "column_headers": headers,
                "content": content,
                "embed_text": content,
            }
        )

    return items


def inside(obj, bbox) -> bool:
    x = (obj["x0"] + obj["x1"]) / 2
    y = (obj["top"] + obj["bottom"]) / 2
    return bbox[0] <= x <= bbox[2] and bbox[1] <= y <= bbox[3]


def extract_pages(pdf_bytes: bytes) -> list[dict]:
    items = []
    current_section_title = ""

    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page_no, page in enumerate(pdf.pages, start=1):
            lines = page.extract_text_lines()
            tables = []
            for table in page.find_tables():
                data = [[clean(c) for c in r] for r in table.extract()]
                if len(data) >= 2:  # otherwise leave it as normal text
                    tables.append((table.bbox, data))

            text = page.filter(
                lambda o: o["object_type"] != "char"
                or not any(inside(o, bbox) for bbox, _ in tables)
            ).extract_text() or ""
            items.append({"type": "text", "page": page_no, "content": text})

            for idx, (bbox, data) in enumerate(tables):
                heading = _section_heading_before(lines, bbox[1])
                if heading:
                    current_section_title = heading
                items.extend(
                    _table_row_items(
                        data,
                        page_number=page_no,
                        table_index=idx,
                        section_title=current_section_title,
                    )
                )

    return items