import pytest

from app.features.documents.ingestion.pdf import (
    _align_columns,
    _Cell,
    _table_row_items,
)


def _rows(data: list[list[str]]) -> list[dict]:
    return _table_row_items(data, page_number=1, table_index=0, section_title="")


@pytest.mark.parametrize("fullest_row", [1, 2, 3])
def test_header_is_kept_when_a_data_row_has_more_cells(fullest_row):
    data = [["Item", "Price", ""], ["Pen", "5", ""], ["Book", "9", ""], ["Total", "14", ""]]
    data[fullest_row][2] = "USD"

    items = _rows(data)

    assert len(items) == 3
    assert all(item["column_headers"] == ["Item", "Price", "Column 3"] for item in items)
    assert "Item: Pen\nPrice: 5" in items[0]["content"]
    assert "Item: Total\nPrice: 14" in items[2]["content"]
    assert "Column 3: USD" in items[fullest_row - 1]["content"]


def test_group_label_above_header_is_preserved():
    items = _rows([["i.", "Workmen", ""], ["Leave", "Days", "Notes"], ["Casual", "7", ""]])

    assert [item["group_label"] for item in items] == ["Workmen"]
    assert items[0]["column_headers"] == ["Leave", "Days", "Notes"]


def test_year_columns_are_headers():
    items = _rows([["", "2023", "2024"], ["Revenue", "10", "12"]])

    assert len(items) == 1
    assert "2023: 10\n2024: 12" in items[0]["content"]


@pytest.mark.parametrize(
    "data",
    [
        [["Price list", ""], ["Pen", "5"]],
        [["", ""], ["Pen", "5"]],
        [["Pen", "5"], ["", ""]],
        [["", ""], ["Price list", ""], ["Pen", "5"]],
        [["", ""], ["Price list", ""], ["Pen", ""]],
    ],
)
def test_no_cell_is_lost_without_a_usable_header(data):
    content = "\n".join(item["content"] for item in _rows(data))

    assert all(cell in content for row in data for cell in row if cell)


def _cell(x0, x1, row, text="", *, height=1):
    return _Cell(x0, row * 20, x1, (row + height) * 20, text)


def test_extra_borders_inside_header_cells_do_not_shift_names():
    """The header of a real leave policy: 8 bordered areas above 3 data columns."""
    rows = [
        [_cell(45, 50, 0), _cell(50, 543, 0, "i. For all staff"), _cell(543, 548, 0)],
        [
            _cell(45, 152, 1, "Leave Type", height=2),
            _cell(50, 147, 1, "Leave Type"),
            _cell(152, 158, 1, height=2),
            _cell(158, 345, 1, "No of leaves in the"),
            _cell(345, 350, 1, height=2),
            _cell(350, 356, 1, height=2),
            _cell(356, 543, 1, "Maximum carried"),
            _cell(543, 548, 1, height=2),
        ],
        [_cell(158, 345, 2, "year"), _cell(356, 543, 2, "forward")],
        [_cell(45, 152, 3, "Casual"), _cell(152, 350, 3, "6 + 6"), _cell(350, 548, 3, "None")],
    ]

    items = _rows(_align_columns(rows))

    assert [item["content"] for item in items] == [
        "Group: For all staff\n"
        "Leave Type: Casual\nNo of leaves in the year: 6 + 6\nMaximum carried forward: None"
    ]


def test_name_above_several_columns_applies_to_each():
    rows = [
        [_cell(0, 100, 0, "Leave", height=2), _cell(100, 300, 0, "Days")],
        [_cell(100, 200, 1, "2023"), _cell(200, 300, 1, "2024")],
        [_cell(0, 100, 2, "Casual"), _cell(100, 200, 2, "7"), _cell(200, 300, 2, "8")],
    ]

    assert _align_columns(rows) == [["Leave", "Days 2023", "Days 2024"], ["Casual", "7", "8"]]


def test_row_label_spanning_several_data_rows_is_not_a_header():
    """A table continued from another page starts with data, not with a header."""
    rows = [
        [_cell(0, 100, 0, "Leave", height=2), _cell(100, 200, 0, "Casual"), _cell(200, 300, 0, "7")],
        [_cell(100, 200, 1, "Sick"), _cell(200, 300, 1, "5")],
        [_cell(0, 100, 2, "Other"), _cell(100, 200, 2, "Marriage"), _cell(200, 300, 2, "3")],
    ]

    assert _align_columns(rows) == [
        ["Leave", "Casual", "7"],
        ["", "Sick", "5"],
        ["Other", "Marriage", "3"],
    ]


def test_plain_table_is_unchanged_and_merged_cell_keeps_its_place():
    rows = [
        [_cell(0, 100, 0, "Item"), _cell(100, 200, 0, "Price"), _cell(200, 300, 0, "Notes")],
        [_cell(0, 100, 1, "Pen"), _cell(100, 200, 1, "5"), _cell(200, 300, 1)],
        [_cell(0, 200, 2, "Discontinued"), _cell(200, 300, 2, "2023")],
    ]

    assert _align_columns(rows) == [
        ["Item", "Price", "Notes"],
        ["Pen", "5", ""],
        ["Discontinued", "", "2023"],
    ]


def test_table_without_a_header_or_columns_is_left_alone():
    assert _align_columns([[_cell(0, 200, 0, "Title")], [_cell(0, 200, 1, "Text")]]) is None
    assert _align_columns([[_cell(0, 100, 0, "A"), _cell(100, 200, 0, "B")]]) is None
