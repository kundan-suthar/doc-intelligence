import io
import re
from dataclasses import dataclass

import pdfplumber


def clean(cell) -> str:
    return " ".join((cell or "").split()).replace("|", "\\|")


_SECTION_HEADING = re.compile(r"^\s*\d+(?:\.\d+)*[.)]?\s+\S.*$")
_ENUMERATION_MARKER = re.compile(r"^(?:[ivxlcdm]+|\d+)[.)]?$", re.IGNORECASE)
_ENUMERATION_PREFIX = re.compile(r"^(?:[ivxlcdm]+|\d+)[.)]\s+", re.IGNORECASE)


_PLAIN_NUMBER = re.compile(r"^[^\w\s]?\d[\d.,]*%?$")
_YEAR = re.compile(r"^(?:19|20)\d{2}$")
_MAX_EXTRA_HEADER_ROWS = 2


@dataclass(frozen=True)
class _Cell:
    x0: float
    top: float
    x1: float
    bottom: float
    text: str

    def repeats(self, other: "_Cell") -> bool:
        """Whether this is a border drawn inside another cell with the same text."""
        return (
            self != other
            and self.text == other.text
            and other.x0 <= self.x0
            and other.top <= self.top
            and other.x1 >= self.x1
            and other.bottom >= self.bottom
        )


def _table_cells(table) -> list[list[_Cell]]:
    return [
        [
            _Cell(*bbox, clean(text))
            for bbox, text in zip(row.cells, values)
            if bbox is not None
        ]
        for row, values in zip(table.rows, table.extract())
    ]


def _header_end(rows: list[list[_Cell]], header_index: int) -> int:
    """Return the index after the header, which can be several rows high.

    Rows belong to the header while they sit beside one of its taller cells. A
    plain number means the first row is data whose label spans several rows.
    """
    bottom = max(cell.bottom for cell in rows[header_index])
    end = header_index + 1
    while end < len(rows) and (
        not rows[end] or min(cell.top for cell in rows[end]) < bottom - 1
    ):
        end += 1
    has_number = any(
        _PLAIN_NUMBER.match(cell.text) and not _YEAR.match(cell.text)
        for row in rows[header_index:end]
        for cell in row
    )
    if has_number or end - header_index - 1 > _MAX_EXTRA_HEADER_ROWS:
        return header_index + 1
    return end


def _align_columns(rows: list[list[_Cell]]) -> list[list[str]] | None:
    """Rebuild a table on the columns its data rows use, with one header row.

    Some PDFs draw extra borders inside header cells, or stack and merge header
    cells. Read by position in the row, their names end up on the wrong values.
    Returns None when the table has no header, data or columns to align.
    """
    cells = [cell for row in rows for cell in row]
    rows = [
        [cell for cell in row if not any(cell.repeats(other) for other in cells)]
        for row in rows
    ]
    header_index = next(
        (
            index
            for index, row in enumerate(rows)
            if len(_row_values([cell.text for cell in row])) >= 2
        ),
        None,
    )
    if header_index is None:
        return None
    header_end = _header_end(rows, header_index)
    lefts = sorted({cell.x0 for row in rows[header_end:] for cell in row})
    if len(lefts) < 2:
        return None
    right = max(cell.x1 for row in rows for cell in row)
    centers = [(left + end) / 2 for left, end in zip(lefts, [*lefts[1:], right])]

    def column_at(x: float) -> int:
        return max((i for i, left in enumerate(lefts) if left <= x), default=0)

    def place(row: list[_Cell]) -> list[str]:
        values: list[list[str]] = [[] for _ in lefts]
        for cell in row:
            if cell.text:
                values[column_at(cell.x0)].append(cell.text)
        return [" ".join(value) for value in values]

    names: list[list[str]] = [[] for _ in lefts]
    for cell in (cell for row in rows[header_index:header_end] for cell in row):
        if not cell.text:
            continue
        # A name above several columns applies to each of them.
        covered = [i for i, x in enumerate(centers) if cell.x0 <= x <= cell.x1]
        for index in covered or [column_at((cell.x0 + cell.x1) / 2)]:
            names[index].append(cell.text)

    titles = [place(row) for row in rows[:header_index]]
    body = [[" ".join(name) for name in names], *map(place, rows[header_end:])]
    used = [i for i in range(len(lefts)) if any(row[i] for row in [*titles, *body])]
    if len(used) < 2:
        return None
    return [[row[i] for i in used] for row in [*titles, *body]]


def _table_data(table) -> list[list[str]]:
    aligned = _align_columns(_table_cells(table))
    if aligned is not None:
        return aligned
    return [[clean(cell) for cell in row] for row in table.extract()]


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
                if len(table.rows) >= 2:  # otherwise leave it as normal text
                    tables.append((table.bbox, _table_data(table)))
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

            # Pages stay in memory until closed: about 8 MB each.
            page.close()

    return items