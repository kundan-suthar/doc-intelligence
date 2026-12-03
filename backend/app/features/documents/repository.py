from sqlalchemy.ext.asyncio import AsyncSession
from app.features.documents.models import Document
from uuid import UUID
from sqlalchemy import select , delete

class FileDontBelong(Exception):
    """Raised when document dont belong to current User"""

async def create(
    session: AsyncSession,
    user_id: UUID,
    filename: str,
    storage_key: str,
    mime_type: str,
    file_size: int,
    sha256: str,
    page_count: int,
    status: str,
) -> Document:
    doc = Document(
        user_id=user_id, 
        filename=filename, 
        storage_key=storage_key, 
        mime_type=mime_type,
        file_size=file_size,
        sha256=sha256,
        page_count=page_count,
        status=status
    )
    session.add(doc)
    return doc

ACTIVE_STATUSES = ("pending_upload", "available")

async def get_existing_document(
    session: AsyncSession, 
    # user_id: UUID, 
    sha256: str
) -> Document | None:
    stmt = select(Document).where(
        # Document.user_id == user_id,
        Document.sha256 == sha256,
        Document.status.in_(ACTIVE_STATUSES),
    )
    return (await session.execute(stmt)).scalar_one_or_none()
    


    
async def get_doc_by_id(
    session: AsyncSession,
    docid: UUID,
) -> Document | None:
    return await session.get(Document, docid)

async def get_all_doc(
    session: AsyncSession,
    user_id: UUID
) -> list[Document]:
    query_stmt = select(Document).where(Document.user_id == user_id)
    result =   await session.scalars(query_stmt)
    return  result.all()

async def delete_document(
    session: AsyncSession,
    doc_id: UUID,
    user_id: UUID,
) -> bool:
    statement = delete(Document).where(
        Document.id == doc_id,
        Document.user_id == user_id,
    )
    result = await session.execute(statement)
    return result.rowcount == 1