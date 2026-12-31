from app.features.documents.ingestion.classification import (
    ClassificationResult,
    DocumentType,
    classify_document,
)
from app.features.documents.ingestion.chunking import create_chunks
from app.features.documents.ingestion.profiling import profile_document
from app.features.documents.ingestion.strategies import (
    ChunkingStrategy,
    select_chunking_strategy,
)


def _text(content: str, *, page: int = 1, image_count: int = 0) -> dict:
    return {
        "type": "text",
        "page": page,
        "content": content,
        "image_count": image_count,
    }


def _table_row(content: str, *, page: int = 1, table_index: int = 0) -> dict:
    return {
        "type": "table",
        "page": page,
        "table_index": table_index,
        "content": content,
    }


def _classify(items: list[dict], filename: str = "document.pdf", page_count=1):
    profile = profile_document(
        items,
        filename=filename,
        page_count=page_count,
    )
    return profile, classify_document(profile, items)


def test_plain_text_without_headings_uses_recursive_strategy():
    text = (
        "This document explains a general process in several paragraphs. "
        "It contains descriptive information and practical details without "
        "section headings, tables, or specialized terminology."
    )
    profile, classification = _classify([_text(text)])

    config = select_chunking_strategy(profile, classification)

    assert not profile.has_headings
    assert classification.document_type == DocumentType.GENERAL_TEXT
    assert config.recommended_strategies == (ChunkingStrategy.RECURSIVE,)
    assert not config.used_fallback


def test_structured_pdf_with_multiple_headings_uses_heading_strategy():
    text = (
        "1. Introduction\nThis section describes the purpose and background "
        "of the document in sufficient detail for classification.\n"
        "2. Findings\nThis section records the main findings and conclusions "
        "for readers."
    )
    profile, classification = _classify([_text(text)])

    config = select_chunking_strategy(profile, classification)

    assert profile.has_headings
    assert classification.document_type == DocumentType.GENERAL_TEXT
    assert config.recommended_strategies == (
        ChunkingStrategy.HEADING_BASED,
        ChunkingStrategy.RECURSIVE,
    )


def test_pdf_with_tables_uses_table_aware_strategy():
    items = [
        _text(
            "This document provides an overview of the available options "
            "and explains how to interpret the listed values."
        ),
        _table_row("Plan A | 12 | Active"),
        _table_row("Plan B | 18 | Active"),
        _table_row("Plan C | 24 | Inactive"),
    ]
    profile, classification = _classify(items)

    config = select_chunking_strategy(profile, classification)

    assert profile.table_count == 1
    assert profile.has_repetitive_records
    assert config.recommended_strategies == (ChunkingStrategy.TABLE_AWARE,)


def test_employee_policy_is_classified_from_content():
    text = (
        "This employee policy explains annual leave entitlement, workplace "
        "benefits, and the rules employees should follow during the year."
    )
    profile, classification = _classify([_text(text)])

    assert classification.document_type == DocumentType.EMPLOYEE_POLICY
    assert classification.confidence >= 0.5
    assert profile.text_sufficient


def test_document_with_headings_and_tables_combines_recommendations():
    items = [
        _text(
            "1. Overview\nThis section explains the document and its contents.\n"
            "2. Details\nThis section describes the available options."
        ),
        _table_row("Option | Amount | Status"),
        _table_row("A | 10 | Active"),
    ]
    profile, classification = _classify(items)

    config = select_chunking_strategy(profile, classification)

    assert profile.has_headings
    assert profile.has_tables
    assert config.recommended_strategies == (
        ChunkingStrategy.HEADING_BASED,
        ChunkingStrategy.TABLE_AWARE,
        ChunkingStrategy.RECURSIVE,
    )
    assert config.use_parent_child


def test_scanned_pdf_with_no_extractable_text_recommends_ocr():
    items = [
        _text("", page=1, image_count=1),
        _text("", page=2, image_count=1),
    ]
    profile, classification = _classify(items, page_count=2)

    config = select_chunking_strategy(profile, classification)

    assert profile.has_scanned_pages
    assert classification.document_type == DocumentType.SCANNED_DOCUMENT
    assert config.recommended_strategies == (
        ChunkingStrategy.OCR,
        ChunkingStrategy.LAYOUT_AWARE,
    )
    assert config.requires_ocr


def test_research_paper_uses_heading_and_recursive_strategies():
    text = (
        "Abstract\nThis study presents a detailed analysis of the topic.\n"
        "Introduction\nThe research question and background are described.\n"
        "Methodology\nThe methods and experiments are documented.\n"
        "Results\nThe results and discussion are presented with references."
    )
    profile, classification = _classify([_text(text)])

    config = select_chunking_strategy(profile, classification)

    assert classification.document_type == DocumentType.RESEARCH_PAPER
    assert config.recommended_strategies == (
        ChunkingStrategy.HEADING_BASED,
        ChunkingStrategy.RECURSIVE,
    )


def test_legal_document_uses_clause_and_recursive_strategies():
    text = (
        "This agreement is a contract between the parties. Whereas the "
        "parties agree to the following terms, clause 4 describes termination "
        "and the governing law."
    )
    profile, classification = _classify([_text(text)])

    config = select_chunking_strategy(profile, classification)

    assert classification.document_type == DocumentType.LEGAL_DOCUMENT
    assert config.recommended_strategies == (
        ChunkingStrategy.CLAUSE_BASED,
        ChunkingStrategy.RECURSIVE,
    )
    assert config.use_parent_child


def test_excel_with_repetitive_tabular_content_is_classified_as_spreadsheet():
    items = [
        _table_row("Employee | Department | Salary", table_index=0),
        _table_row("Alex | Sales | 50000", table_index=0),
        _table_row("Jamie | Support | 48000", table_index=0),
        _table_row("Morgan | Finance | 52000", table_index=0),
    ]
    profile, classification = _classify(items, filename="payroll.xlsx")

    config = select_chunking_strategy(profile, classification)

    assert profile.document_format == "xlsx"
    assert classification.document_type == DocumentType.SPREADSHEET
    assert config.recommended_strategies == (
        ChunkingStrategy.SPREADSHEET_AWARE,
    )


def test_conflicting_category_signals_are_classified_as_unknown_mixed():
    text = (
        "This agreement and contract discuss an abstract methodology. "
        "The document contains enough supporting text to assess its content."
    )
    profile, classification = _classify([_text(text)])

    config = select_chunking_strategy(profile, classification)

    assert classification.document_type == DocumentType.UNKNOWN_MIXED
    assert config.recommended_strategies == (ChunkingStrategy.RECURSIVE,)
    assert config.used_fallback


def test_insufficient_extracted_text_returns_unknown_classification():
    profile, classification = _classify([_text("Too short")])

    assert not profile.text_sufficient
    assert classification.document_type == DocumentType.UNKNOWN_MIXED
    assert classification.confidence == 0.0
    assert classification.reasons == ("insufficient_extracted_text",)


def test_scanned_page_detected_from_large_image_coverage():
    items = [
        {
            **_text("Recognized OCR text. " * 6, image_count=1),
            "image_coverage": 0.85,
        }
    ]
    profile, classification = _classify(items)

    assert profile.has_scanned_pages
    assert classification.document_type == DocumentType.GENERAL_TEXT
    config = select_chunking_strategy(profile, classification)
    assert config.requires_ocr
    assert config.recommended_strategies == (
        ChunkingStrategy.OCR,
        ChunkingStrategy.LAYOUT_AWARE,
    )


def test_readable_page_with_large_image_keeps_document_strategy():
    clause = (
        "This agreement is a contract between the parties. It describes "
        "termination, indemnity and the governing law in full detail."
    )
    items = [
        {**_text(clause, page=1, image_count=1), "image_coverage": 0.9},
        _text(clause, page=2),
        _text(clause, page=3),
    ]
    profile, classification = _classify(items, page_count=3)

    config = select_chunking_strategy(profile, classification)

    assert classification.document_type == DocumentType.LEGAL_DOCUMENT
    assert not config.requires_ocr
    assert config.recommended_strategies == (
        ChunkingStrategy.CLAUSE_BASED,
        ChunkingStrategy.RECURSIVE,
    )


def test_selector_uses_recursive_fallback_for_unknown_classification():
    profile, _ = _classify(
        [
            _text(
                "This document has enough extracted text to create a profile, "
                "but its content does not identify a reliable category."
            )
        ]
    )
    classification = ClassificationResult(
        document_type=DocumentType.UNKNOWN_MIXED,
        confidence=0.0,
        reasons=("classification_failed",),
    )

    config = select_chunking_strategy(profile, classification)

    assert config.recommended_strategies == (ChunkingStrategy.RECURSIVE,)
    assert config.fallback_strategy == ChunkingStrategy.RECURSIVE
    assert config.used_fallback


def test_strategy_configuration_is_attached_to_chunks():
    items = [
        _text(
            "1. Introduction\nThis section explains the background and "
            "purpose of the document in sufficient detail for future use.\n"
            "2. Details\nThis section records the relevant information."
        )
    ]
    profile, classification = _classify(items)
    config = select_chunking_strategy(profile, classification)

    chunks = create_chunks(items, config)

    assert chunks
    assert chunks[0].metadata["document_strategy"] == config.to_dict()
