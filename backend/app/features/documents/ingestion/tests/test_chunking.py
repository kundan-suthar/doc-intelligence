from app.features.documents.ingestion.chunking import (
    create_chunks,
    resolve_text_strategy,
)
from app.features.documents.ingestion.classification import DocumentType
from app.features.documents.ingestion.pdf import _table_row_items
from app.features.documents.ingestion.strategies import (
    ChunkingStrategy,
    ChunkingStrategyConfig,
)


def _config(*strategies: ChunkingStrategy) -> ChunkingStrategyConfig:
    return ChunkingStrategyConfig(
        document_type=DocumentType.GENERAL_TEXT,
        document_format="pdf",
        recommended_strategies=strategies,
        use_parent_child=False,
        requires_ocr=False,
        confidence=1.0,
    )


HEADINGS = _config(ChunkingStrategy.HEADING_BASED, ChunkingStrategy.RECURSIVE)
CLAUSES = _config(ChunkingStrategy.CLAUSE_BASED, ChunkingStrategy.RECURSIVE)


def _page(content: str, page: int = 1) -> dict:
    return {"type": "text", "page": page, "content": content}


def _body(word: str, count: int = 60) -> str:
    return " ".join(f"{word}{index}" for index in range(count))


def test_sections_are_not_mixed_in_one_chunk():
    text = f"Introduction\n{_body('intro')}\nResults\n{_body('result')}"

    chunks = create_chunks([_page(text)], HEADINGS)

    assert [c.metadata["section_title"] for c in chunks] == ["Introduction", "Results"]
    assert "result0" not in chunks[0].page_content


def test_long_section_keeps_its_title_and_offsets():
    text = f"Introduction\n{_body('intro')}\nResults\n{_body('result', 400)}"

    chunks = create_chunks([_page(text)], HEADINGS)

    results = [c for c in chunks if c.metadata["section_title"] == "Results"]
    assert len(results) > 1
    assert all(c.metadata["embed_text"].startswith("Results\n") for c in results[1:])
    for chunk in chunks:
        assert text[chunk.metadata["start_index"] :].startswith(chunk.page_content)


def test_section_title_carries_over_to_next_page():
    chunks = create_chunks(
        [_page(f"Results\n{_body('a')}"), _page(_body("b"), page=2)], HEADINGS
    )

    assert chunks[1].metadata["page_number"] == 2
    assert chunks[1].metadata["section_title"] == "Results"


def test_clauses_are_split_but_references_to_them_are_not():
    text = (
        f"1. {_body('payment')}\nas described in\nSection 9 of this agreement\n"
        f"Section 2 Termination\n{_body('termination')}"
    )

    chunks = create_chunks([_page(text)], CLAUSES)

    assert len(chunks) == 2
    assert "Section 9 of this agreement" in chunks[0].page_content
    assert chunks[1].metadata["section_title"] == "Section 2 Termination"


def test_short_list_items_are_joined_without_losing_text():
    text = "\n".join(f"{number}. Item number {number}" for number in range(1, 30))

    chunks = create_chunks([_page(text)], HEADINGS)

    assert len(chunks) < 6
    assert "\n".join(c.page_content for c in chunks) == text


def test_strategy_without_a_text_splitter_uses_recursive():
    assert resolve_text_strategy(CLAUSES) == ChunkingStrategy.CLAUSE_BASED
    assert (
        resolve_text_strategy(_config(ChunkingStrategy.OCR)) == ChunkingStrategy.RECURSIVE
    )
    assert resolve_text_strategy(None) == ChunkingStrategy.RECURSIVE


def test_table_rows_only_contain_context_found_in_the_document():
    def content(data, section=""):
        rows = _table_row_items(data, page_number=1, table_index=0, section_title=section)
        return create_chunks(rows, HEADINGS)[0].page_content

    assert content([["Item", "Price"], ["Pen", "5"]]) == "Item: Pen\nPrice: 5"
    assert content(
        [["i.", "Workmen"], ["Leave", "Days"], ["Casual", "7"]], "2. Leave"
    ) == "Section: 2. Leave\nGroup: Workmen\nLeave: Casual\nDays: 7"
