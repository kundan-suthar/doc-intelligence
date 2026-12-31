from dataclasses import dataclass, field
from enum import Enum

from app.features.documents.ingestion.classification import (
    ClassificationResult,
    DocumentType,
)
from app.features.documents.ingestion.profiling import DocumentProfile


class ChunkingStrategy(str, Enum):
    RECURSIVE = "recursive"
    HEADING_BASED = "heading_based"
    TABLE_AWARE = "table_aware"
    OCR = "ocr"
    LAYOUT_AWARE = "layout_aware"
    CLAUSE_BASED = "clause_based"
    SPREADSHEET_AWARE = "spreadsheet_aware"


@dataclass(frozen=True)
class ChunkingStrategyConfig:
    document_type: DocumentType
    document_format: str
    recommended_strategies: tuple[ChunkingStrategy, ...]
    use_parent_child: bool
    requires_ocr: bool
    confidence: float
    fallback_strategy: ChunkingStrategy = ChunkingStrategy.RECURSIVE
    used_fallback: bool = False
    options: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "document_type": self.document_type.value,
            "document_format": self.document_format,
            "recommended_strategies": [
                strategy.value for strategy in self.recommended_strategies
            ],
            "use_parent_child": self.use_parent_child,
            "requires_ocr": self.requires_ocr,
            "confidence": self.confidence,
            "fallback_strategy": self.fallback_strategy.value,
            "used_fallback": self.used_fallback,
            "options": dict(self.options),
        }


def select_chunking_strategy(
    profile: DocumentProfile,
    classification: ClassificationResult,
) -> ChunkingStrategyConfig:
    document_type = classification.document_type
    requires_ocr = profile.has_scanned_pages or (
        document_type == DocumentType.SCANNED_DOCUMENT
    )
    use_parent_child = False
    used_fallback = False

    if requires_ocr:
        strategies = (ChunkingStrategy.OCR, ChunkingStrategy.LAYOUT_AWARE)
    elif (
        document_type == DocumentType.UNKNOWN_MIXED
        or not profile.text_sufficient
    ):
        strategies = (ChunkingStrategy.RECURSIVE,)
        used_fallback = True
    elif document_type == DocumentType.SPREADSHEET:
        strategies = (ChunkingStrategy.SPREADSHEET_AWARE,)
    elif document_type == DocumentType.LEGAL_DOCUMENT:
        legal_strategies = [ChunkingStrategy.CLAUSE_BASED]
        if profile.has_tables:
            legal_strategies.append(ChunkingStrategy.TABLE_AWARE)
        legal_strategies.append(ChunkingStrategy.RECURSIVE)
        strategies = tuple(legal_strategies)
        use_parent_child = True
    elif document_type == DocumentType.RESEARCH_PAPER:
        research_strategies = [ChunkingStrategy.HEADING_BASED]
        if profile.has_tables:
            research_strategies.append(ChunkingStrategy.TABLE_AWARE)
        research_strategies.append(ChunkingStrategy.RECURSIVE)
        strategies = tuple(research_strategies)
        use_parent_child = profile.has_headings
    elif profile.has_headings and profile.has_tables:
        strategies = (
            ChunkingStrategy.HEADING_BASED,
            ChunkingStrategy.TABLE_AWARE,
            ChunkingStrategy.RECURSIVE,
        )
        use_parent_child = True
    elif profile.has_tables:
        strategies = (ChunkingStrategy.TABLE_AWARE,)
    elif profile.has_headings:
        strategies = (ChunkingStrategy.HEADING_BASED, ChunkingStrategy.RECURSIVE)
    else:
        strategies = (ChunkingStrategy.RECURSIVE,)

    return ChunkingStrategyConfig(
        document_type=document_type,
        document_format=profile.document_format,
        recommended_strategies=strategies,
        use_parent_child=use_parent_child,
        requires_ocr=requires_ocr,
        confidence=classification.confidence,
        used_fallback=used_fallback,
    )
