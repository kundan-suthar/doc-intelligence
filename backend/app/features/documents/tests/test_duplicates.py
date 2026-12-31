from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy import insert, select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB

from app.features.auth.models import User
from app.features.documents import service
from app.features.documents.models import Document, DocumentStatus
from app.features.documents.repository import get_existing_document


@compiles(JSONB, "sqlite")
def _jsonb_as_json(element, compiler, **kwargs):
    return "JSON"


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as connection:
        await connection.run_sync(Document.__table__.create)
        # SQLite ignores the index's postgresql_where and would cover every status.
        await connection.execute(text("DROP INDEX uq_user_content_available"))
    async with AsyncSession(engine, expire_on_commit=False) as db_session:
        yield db_session
    await engine.dispose()


async def _add(session, user_id, status):
    await session.execute(
        insert(Document).values(
            user_id=user_id, filename="a.pdf", storage_key="k",
            mime_type="application/pdf", file_size=1, sha256="hash",
            status=status.value, synopsis="", title="", faqs=[],
        )
    )


@pytest.mark.parametrize("status", list(DocumentStatus))
async def test_only_failed_documents_can_be_uploaded_again(session, status):
    user_id = uuid4()
    await _add(session, user_id, status)

    existing = await get_existing_document(session, user_id, "hash")

    assert (existing is None) == (status == DocumentStatus.FAILED)


async def test_other_users_document_is_not_a_duplicate(session):
    await _add(session, uuid4(), DocumentStatus.AVAILABLE)

    assert await get_existing_document(session, uuid4(), "hash") is None


async def test_several_existing_copies_do_not_crash(session):
    user_id = uuid4()
    await _add(session, user_id, DocumentStatus.AVAILABLE)
    await _add(session, user_id, DocumentStatus.PROCESSING)

    assert await get_existing_document(session, user_id, "hash") is not None


async def test_upload_checks_duplicates_for_the_uploading_user(monkeypatch):
    lookup = AsyncMock(return_value=object())
    monkeypatch.setattr(service, "get_existing_document", lookup)
    user = User(id=uuid4())

    with pytest.raises(service.FileAlreadyExists):
        await service.upload_pdf(b"x", user, AsyncMock(), "a.pdf", "application/pdf", 1)

    assert lookup.await_args.kwargs["user_id"] == user.id


async def test_uploading_a_failed_pdf_again_reuses_its_entry(session, monkeypatch):
    user = User(id=uuid4())
    await _add(session, user.id, DocumentStatus.FAILED)
    await _add(session, uuid4(), DocumentStatus.FAILED)
    upload, queue = AsyncMock(), MagicMock()
    monkeypatch.setattr(service, "calculate_file_hash", AsyncMock(return_value="hash"))
    monkeypatch.setattr(service, "validate_pdf", lambda _: 1)
    monkeypatch.setattr(service.s3, "upload", upload)
    monkeypatch.setattr(service.process_document, "delay", queue)

    doc = await service.upload_pdf(b"x", user, session, "b.pdf", "application/pdf", 1)

    documents = (await session.scalars(select(Document))).all()
    assert len(documents) == 2
    assert (doc.user_id, doc.status, doc.filename) == (user.id, "queued", "b.pdf")
    assert upload.await_args.args[0] == "k"
    queue.assert_called_once_with(str(doc.id))
