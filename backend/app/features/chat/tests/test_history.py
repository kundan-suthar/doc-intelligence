from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from pgvector.sqlalchemy import Vector
from sqlalchemy import event, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.ext.compiler import compiles

from app.database import get_session
from app.features.auth.dependencies import get_current_user
from app.features.auth.models import User
from app.features.chat.model import (
    Conversation,
    ConversationDocument,
    Message,
    MessageCitation,
)
from app.features.documents import service
from app.features.documents.models import Document, DocumentChunk
from app.features.documents.storage import StorageError
from app.main import app
from app.models.base import Base

NOW = datetime(2026, 1, 1, tzinfo=UTC)


@compiles(JSONB, "sqlite")
def _jsonb(element, compiler, **kwargs):
    return "JSON"


@compiles(Vector, "sqlite")
def _vector(element, compiler, **kwargs):
    return "TEXT"


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite://")

    @event.listens_for(engine.sync_engine, "connect")
    def _enforce_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with AsyncSession(engine, expire_on_commit=False) as db_session:
        yield db_session
    await engine.dispose()


@pytest.fixture
async def client(session, monkeypatch):
    """A client signed in as client.user; change it to act as someone else."""
    monkeypatch.setattr(
        service,
        "s3",
        SimpleNamespace(
            get_doc_url=AsyncMock(return_value="url"),
            get=AsyncMock(return_value=b"%PDF-data"),
            delete=AsyncMock(),
        ),
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        http.user = await _user(session)
        app.dependency_overrides[get_session] = lambda: session
        app.dependency_overrides[get_current_user] = lambda: http.user
        yield http
    app.dependency_overrides.clear()


async def _user(session) -> User:
    user = User(id=uuid4(), email=f"{uuid4()}@example.com", hashed_password="x")
    session.add(user)
    await session.commit()
    return user


async def _document(session, user, filename="a.pdf", age=0) -> Document:
    document = Document(
        user_id=user.id, filename=filename, storage_key="k", mime_type="application/pdf",
        file_size=1, sha256=uuid4().hex, status="available", synopsis="About leave",
        faqs=["Why?"], title="Leave", created_at=NOW - timedelta(days=age),
    )
    session.add(document)
    await session.commit()
    return document


async def _conversation(session, user, *documents, title="Chat", age=0) -> Conversation:
    conversation = Conversation(
        user_id=user.id, title=title, updated_at=NOW - timedelta(days=age)
    )
    session.add(conversation)
    await session.flush()
    for document in documents:
        session.add(
            ConversationDocument(
                conversation_id=conversation.id, document_id=document.id
            )
        )
    await session.commit()
    return conversation


async def _answered_question(session, conversation, document) -> None:
    chunk = DocumentChunk(document_id=document.id, chunk_index=1, content="x")
    question = Message(
        conversation_id=conversation.id, role="user", content="How many?",
        status="completed", created_at=NOW,
    )
    answer = Message(
        conversation_id=conversation.id, role="assistant", content="Seven [S2].",
        status="completed", created_at=NOW + timedelta(seconds=1),
    )
    session.add_all([chunk, answer, question])
    await session.flush()
    session.add(
        MessageCitation(
            message_id=answer.id, chunk_id=chunk.id, source_id="S2", page_number=4
        )
    )
    await session.commit()


async def test_document_list_has_details_and_only_own_documents(client, session):
    await _document(session, client.user, "old.pdf", age=2)
    await _document(session, client.user, "new.pdf")
    await _document(session, await _user(session), "other.pdf")

    documents = (await client.get("/documents/all")).json()

    assert [document["filename"] for document in documents] == ["new.pdf", "old.pdf"]
    assert documents[0]["status"] == "available"
    assert documents[0]["synopsis"] == "About leave"
    assert documents[0]["faqs"] == ["Why?"]


async def test_conversations_are_listed_per_document_latest_first(client, session):
    document = await _document(session, client.user)
    other = await _document(session, client.user)
    await _conversation(session, client.user, document, title="old", age=1)
    await _conversation(session, client.user, document, title="new")
    await _conversation(session, client.user, other, title="elsewhere")

    response = await client.get(f"/chat/conversations?document_id={document.id}")
    client.user = await _user(session)
    as_stranger = await client.get(f"/chat/conversations?document_id={document.id}")

    assert [item["title"] for item in response.json()] == ["new", "old"]
    assert as_stranger.json() == []


async def test_all_own_conversations_are_listed_once_with_their_document(client, session):
    document = await _document(session, client.user)
    other = await _document(session, client.user)
    stranger = await _user(session)
    await _conversation(session, client.user, document, title="old", age=1)
    await _conversation(session, client.user, other, title="new")
    await _conversation(session, client.user, document, other, title="shared", age=2)
    await _conversation(
        session, stranger, await _document(session, stranger), title="not mine"
    )

    items = (await client.get("/chat/conversations")).json()

    assert [item["title"] for item in items] == ["new", "old", "shared"]
    assert [item["document_id"] for item in items[:2]] == [str(other.id), str(document.id)]


async def test_messages_are_returned_in_order_with_citations(client, session):
    document = await _document(session, client.user)
    conversation = await _conversation(session, client.user, document)
    await _answered_question(session, conversation, document)

    messages = (await client.get(f"/chat/conversations/{conversation.id}/messages")).json()

    assert [message["content"] for message in messages] == ["How many?", "Seven [S2]."]
    assert messages[0]["citations"] == []
    assert messages[1]["citations"] == [
        {"source_id": "S2", "page_number": 4, "text": "x"}
    ]


async def test_messages_of_another_user_are_refused(client, session):
    document = await _document(session, client.user)
    conversation = await _conversation(session, client.user, document)
    client.user = await _user(session)

    refused = await client.get(f"/chat/conversations/{conversation.id}/messages")
    missing = await client.get(f"/chat/conversations/{uuid4()}/messages")

    assert refused.status_code == 403
    assert missing.status_code == 404


async def test_deleting_a_conversation_keeps_the_document_and_other_chats(client, session):
    document = await _document(session, client.user)
    conversation = await _conversation(session, client.user, document)
    await _answered_question(session, conversation, document)
    await _conversation(session, client.user, document, title="kept")
    path = f"/chat/conversations/{conversation.id}"

    owner = client.user
    client.user = await _user(session)
    refused = await client.delete(path)
    client.user = owner
    deleted = await client.delete(path)
    again = await client.delete(path)

    assert [refused.status_code, deleted.status_code, again.status_code] == [403, 204, 404]
    assert (await session.scalars(select(Conversation.title))).all() == ["kept"]
    assert await session.scalar(select(func.count()).select_from(Message)) == 0
    assert await session.scalar(select(func.count()).select_from(MessageCitation)) == 0
    assert await session.scalar(select(func.count()).select_from(Document)) == 1


async def test_deleting_a_document_deletes_only_its_own_conversations(client, session):
    document = await _document(session, client.user)
    other = await _document(session, client.user)
    conversation = await _conversation(session, client.user, document)
    await _answered_question(session, conversation, document)
    await _conversation(session, client.user, document, other, title="shared")
    await _conversation(session, client.user, other, title="elsewhere")

    response = await client.delete(f"/documents/{document.id}")

    assert response.status_code == 204
    titles = (await session.scalars(select(Conversation.title))).all()
    assert sorted(titles) == ["elsewhere", "shared"]
    assert await session.scalar(select(func.count()).select_from(Message)) == 0


async def test_pdf_file_is_served_only_to_its_owner(client, session):
    document = await _document(session, client.user)

    served = await client.get(f"/documents/{document.id}/file")
    client.user = await _user(session)
    refused = await client.get(f"/documents/{document.id}/file")
    missing = await client.get(f"/documents/{uuid4()}/file")

    assert served.content == b"%PDF-data"
    assert served.headers["content-type"] == "application/pdf"
    assert refused.status_code == 403
    assert missing.status_code == 404


async def test_storage_failure_is_reported(client, session):
    document = await _document(session, client.user)
    service.s3.get.side_effect = StorageError("download failed")

    response = await client.get(f"/documents/{document.id}/file")

    assert response.status_code == 502
