from dataclasses import dataclass
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class RetrievalCandidate:
    chunk_id: UUID
    document_id: UUID
    page_number: int | None
    content: str
    metadata: dict[str, Any]
    document_title: str
    distance: float


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: UUID
    document_id: UUID
    page_number: int | None
    content: str
    metadata: dict[str, Any]
    document_title: str
    relevance_score: float
