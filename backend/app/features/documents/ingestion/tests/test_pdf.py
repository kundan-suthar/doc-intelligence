import pytest

from app.features.documents.ingestion.pdf import _table_row_items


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
