from uuid import uuid4

import pytest

from app.core.config import settings
from app.features.chat import repository
from app.features.chat.retrieval.service import (
    _keyword_terms,
    retrieve_document_context,
)
from app.features.chat.retrieval.types import RetrievalCandidate


def test_keyword_terms_ignores_common_question_words() -> None:
    assert _keyword_terms("what is the version of this document?") == ["version"]


@pytest.mark.parametrize(
    ("match_type", "expected_count"),
    [("semantic", 0), ("keyword", 1)],
)
async def test_keyword_fallback_can_return_below_threshold_match(
    monkeypatch: pytest.MonkeyPatch,
    match_type: str,
    expected_count: int,
) -> None:
    conversation_id = uuid4()
    user_id = uuid4()
    document_id = uuid4()
    candidate = RetrievalCandidate(
        chunk_id=uuid4(),
        document_id=document_id,
        page_number=1,
        content="Version: 2.0",
        metadata={},
        document_title="Policy",
        distance=0.85,
        match_type=match_type,
    )

    async def get_document_ids(**_: object) -> list:
        return [document_id]

    async def search_chunks(**kwargs: object) -> list[RetrievalCandidate]:
        assert kwargs["keyword_terms"] == ["version"]
        assert kwargs["relevance_threshold"] == 0.3
        return [candidate]

    async def embed_query(_: str) -> list[float]:
        return [0.0] * 1024

    monkeypatch.setattr(
        repository, "get_available_conversation_document_ids", get_document_ids
    )
    monkeypatch.setattr(repository, "search_relevant_chunks", search_chunks)
    monkeypatch.setattr(
        "app.features.chat.retrieval.service._embed_query", embed_query
    )
    monkeypatch.setattr(settings, "RETRIEVAL_TOP_K", 5)
    monkeypatch.setattr(settings, "RETRIEVAL_RELEVANCE_THRESHOLD", 0.3)

    chunks = await retrieve_document_context(
        conversation_id=conversation_id,
        user_id=user_id,
        query="what is the version of this document?",
        session=None,  # type: ignore[arg-type]
    )

    assert len(chunks) == expected_count
