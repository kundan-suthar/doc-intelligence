from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from app.features.chat.repository import search_relevant_chunks


class _Result:
    def __init__(self, rows: list[SimpleNamespace]) -> None:
        self._rows = rows

    def all(self) -> list[SimpleNamespace]:
        return self._rows


class _Session:
    def __init__(self, fallback_row: SimpleNamespace) -> None:
        self.statements = []
        self._fallback_row = fallback_row

    async def execute(self, statement: object) -> _Result:
        self.statements.append(statement)
        if len(self.statements) == 1:
            return _Result([])
        return _Result([self._fallback_row])


@pytest.mark.asyncio
async def test_keyword_fallback_runs_only_after_empty_semantic_search() -> None:
    conversation_id = uuid4()
    user_id = uuid4()
    document_id = uuid4()
    session = _Session(
        SimpleNamespace(
            chunk_id=uuid4(),
            document_id=document_id,
            page_number=1,
            content="Version: 2.0",
            chunk_metadata={},
            document_title="Policy",
            distance=0.85,
        )
    )

    candidates = await search_relevant_chunks(
        conversation_id=conversation_id,
        user_id=user_id,
        document_ids=[document_id],
        query_embedding=[0.0] * 1024,
        keyword_terms=["version"],
        top_k=5,
        relevance_threshold=0.3,
        session=session,  # type: ignore[arg-type]
    )

    assert len(session.statements) == 2
    fallback_sql = str(
        session.statements[1].compile(dialect=postgresql.dialect())
    )
    assert "document_chunks.content ILIKE" in fallback_sql
    assert "document_chunks.embedding IS NOT NULL" in fallback_sql
    assert candidates[0].match_type == "keyword"
    assert candidates[0].distance == 0.85
