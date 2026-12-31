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


def _row_values(row: list[str]) -> list[str]:
    """Non-empty cells, ignoring a leading enumeration marker such as "i."."""
    values = [cell for cell in row if cell]
    if len(values) > 1 and row[0] and _ENUMERATION_MARKER.fullmatch(row[0]):
        return values[1:]
    return values


def _find_header_index(data: list[list[str]]) -> int | None:
    """Return the header row, or None when no usable header precedes any data.

    Rows with a single value above the header are titles or group labels, so the
    header is the first row with several values. Choosing the fullest row instead
    would discard data whenever a data row has more cells than the header.
    """
    header_index = next(
        (index for index, row in enumerate(data) if len(_row_values(row)) >= 2),
        0,
    )
    has_data = any(any(row) for row in data[header_index + 1 :])
    return header_index if any(data[header_index]) and has_data else None


def _table_row_items(
    data: list[list[str]],
    *,
    page_number: int,
    table_index: int,
    section_title: str,
) -> list[dict]:
    header_index = _find_header_index(data)
    if header_index is None:
        # Keep every row under generic column names rather than losing text.
        header_row = [""] * max(len(row) for row in data)
        group_rows, data_rows = [], data
    else:
        header_row = data[header_index]
        group_rows, data_rows = data[:header_index], data[header_index + 1 :]
    headers = [
        cell or f"Column {index + 1}" for index, cell in enumerate(header_row)
    ]

    group_values = [
        _ENUMERATION_PREFIX.sub("", cell).strip()
        for row in group_rows
        for cell in _row_values(row)
    ]
    group_values = [value for value in group_values if value]
    group_label = "; ".join(group_values)

    items = []
    for row_index, row in enumerate(data_rows, start=1):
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
        context = []
        if section_title:
            context.append(f"Section: {section_title}")
        if group_label:
            context.append(f"Group: {group_label}")
        content = "\n".join([*context, *fields])
        items.append(
            {
                "type": "table",
                "page": page_number,
                "table_index": table_index,
                "row_index": row_index,
                "section_title": section_title,
                "group_label": group_label,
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
            page_area = page.width * page.height
            image_area = sum(
                max(0, image["x1"] - image["x0"])
                * max(0, image["bottom"] - image["top"])
                for image in page.images
            )
            items.append(
                {
                    "type": "text",
                    "page": page_no,
                    "content": text,
                    "image_count": len(page.images),
                    "image_coverage": (
                        min(image_area / page_area, 1.0) if page_area else 0.0
                    ),
                }
            )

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