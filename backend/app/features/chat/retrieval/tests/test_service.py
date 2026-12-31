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

    async def get_size(**_: object) -> tuple[int, int]:
        return 1000, 1_000_000

    async def embed_query(_: str) -> list[float]:
        return [0.0] * 1024

    monkeypatch.setattr(
        repository, "get_available_conversation_document_ids", get_document_ids
    )
    monkeypatch.setattr(repository, "get_documents_size", get_size)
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


@pytest.mark.parametrize(
    ("characters", "max_tokens", "budget", "whole"),
    [
        (2_000, 1_000, 20_000, True),
        (2_900, 1_000, 20_000, False),  # over once each chunk's overhead is added
        (2_000, 0, 20_000, False),
        (2_000, 1_000, 1_000, False),  # would leave no room for the conversation
    ],
)
async def test_only_short_documents_are_used_whole(
    monkeypatch: pytest.MonkeyPatch,
    characters: int,
    max_tokens: int,
    budget: int,
    whole: bool,
) -> None:
    document_id, user_id = uuid4(), uuid4()
    calls = []

    async def get_document_ids(**_: object) -> list:
        return [document_id]

    async def get_size(**kwargs: object) -> tuple[int, int]:
        assert kwargs["user_id"] == user_id
        return 2, characters

    async def get_all(**kwargs: object) -> list:
        assert kwargs["user_id"] == user_id
        assert kwargs["document_ids"] == [document_id]
        calls.append("whole")
        return []

    async def search_chunks(**_: object) -> list:
        calls.append("search")
        return []

    async def embed_query(_: str) -> list[float]:
        calls.append("embed")
        return [0.0] * 1024

    monkeypatch.setattr(
        repository, "get_available_conversation_document_ids", get_document_ids
    )
    monkeypatch.setattr(repository, "get_documents_size", get_size)
    monkeypatch.setattr(repository, "get_all_chunks", get_all)
    monkeypatch.setattr(repository, "search_relevant_chunks", search_chunks)
    monkeypatch.setattr(
        "app.features.chat.retrieval.service._embed_query", embed_query
    )
    monkeypatch.setattr(settings, "WHOLE_DOCUMENT_MAX_TOKENS", max_tokens)
    monkeypatch.setattr(settings, "PROMPT_TOKEN_BUDGET", budget)
    monkeypatch.setattr(settings, "PROMPT_CHARS_PER_TOKEN", 3.0)

    await retrieve_document_context(
        conversation_id=uuid4(),
        user_id=user_id,
        query="how many leaves?",
        session=None,  # type: ignore[arg-type]
    )

    assert calls == (["whole"] if whole else ["embed", "search"])
