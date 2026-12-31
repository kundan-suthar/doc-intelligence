import re
from collections.abc import Callable

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.features.documents.ingestion.profiling import is_heading
from app.features.documents.ingestion.strategies import (
    ChunkingStrategy,
    ChunkingStrategyConfig,
)

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150
MIN_SECTION_SIZE = 200
MAX_SECTION_TITLE_LENGTH = 120

# "1. Term", "2.1 Fees", "Section 3: Payment"; not "Section 3 of this agreement".
_CLAUSE_START = re.compile(
    r"^\s*(?:"
    r"\d+(?:\.\d+)*[.)]\s+\S"
    r"|\d+(?:\.\d+)+\s+\S"
    r"|(?i:article|section|clause|schedule)\s+(?:\d+(?:\.\d+)*|[IVXLC]+)"
    r"(?:\s*[.:)\u2013-]|\s*$|\s+[A-Z])"
    r")"
)


def _is_clause_start(line: str) -> bool:
    return bool(_CLAUSE_START.match(line)) or is_heading(line)


_SECTION_STARTS: dict[ChunkingStrategy, Callable[[str], bool]] = {
    ChunkingStrategy.CLAUSE_BASED: _is_clause_start,
    ChunkingStrategy.HEADING_BASED: is_heading,
}


def resolve_text_strategy(
    strategy_config: ChunkingStrategyConfig | None,
) -> ChunkingStrategy:
    """Return the strategy create_chunks applies to text outside tables.

    Table rows are always kept whole. Strategies with no text splitter of their
    own (OCR, layout, spreadsheet) use recursive splitting.
    """
    if strategy_config is not None:
        for strategy in strategy_config.recommended_strategies:
            if strategy in _SECTION_STARTS:
                return strategy
    return ChunkingStrategy.RECURSIVE


def _split_sections(
    content: str,
    is_section_start: Callable[[str], bool],
    current_title: str,
) -> list[tuple[int, str, str]]:
    """Split text into (offset, title, text) sections without dropping any text.

    Text before the first heading belongs to current_title, the section still
    open from the previous page.
    """
    sections: list[tuple[int, str, str]] = []
    offset = 0
    for line in content.splitlines(keepends=True):
        if is_section_start(line):
            title = line.strip()[:MAX_SECTION_TITLE_LENGTH]
            sections.append((offset, title, line))
        elif sections:
            start, title, text = sections[-1]
            sections[-1] = (start, title, text + line)
        else:
            sections.append((offset, current_title, line))
        offset += len(line)

    # Headings alone and short list items are poor chunks: join them to the next.
    merged: list[tuple[int, str, str]] = []
    for start, title, text in sections:
        if merged and len(merged[-1][2]) < MIN_SECTION_SIZE:
            previous_start, previous_title, previous_text = merged[-1]
            text = previous_text + text
            if len(text) <= CHUNK_SIZE and previous_title:
                title = previous_title
            merged[-1] = (previous_start, title, text)
        else:
            merged.append((start, title, text))
    return merged


def create_chunks(
    pages: list[dict],
    strategy_config: ChunkingStrategyConfig | None = None,
) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", " ", ""],
        add_start_index=True,
    )

    is_section_start = _SECTION_STARTS.get(resolve_text_strategy(strategy_config))
    current_title = ""
    documents = []

    for item in pages:
        page_number = item["page"]
        content = item["content"]
        if not content.strip():
            continue

        metadata = {"page_number": page_number}
        if strategy_config is not None:
            metadata["document_strategy"] = strategy_config.to_dict()

        if item["type"] == "table":
            metadata.update(
                {
                    "type": "table",
                    "table_index": item["table_index"],
                    "row_index": item["row_index"],
                    "section_title": item["section_title"],
                    "group_label": item["group_label"],
                    "column_headers": item["column_headers"],
                    "embed_text": item.get("embed_text", content),
                }
            )
            documents.append(Document(page_content=content, metadata=metadata))
            continue

        if is_section_start is None:
            document = Document(page_content=content, metadata=metadata)
            documents.extend(splitter.split_documents([document]))
            continue

        for start, title, text in _split_sections(
            content, is_section_start, current_title
        ):
            document = Document(page_content=text, metadata=metadata)
            for chunk in splitter.split_documents([document]):
                chunk.metadata["start_index"] += start
                if title:
                    chunk.metadata["section_title"] = title
                    if not chunk.page_content.startswith(title):
                        chunk.metadata["embed_text"] = f"{title}\n{chunk.page_content}"
                documents.append(chunk)

        for line in content.splitlines():
            if is_section_start(line):
                current_title = line.strip()[:MAX_SECTION_TITLE_LENGTH]

    return documents
