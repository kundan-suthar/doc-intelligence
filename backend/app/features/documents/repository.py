from sqlalchemy.ext.asyncio import AsyncSession
from app.features.documents.models import (
    Document,
    DocumentChunk,
    DocumentStatus as DocumentState,
)
from app.features.chat.model import Conversation, ConversationDocument
from uuid import UUID
from sqlalchemy import select , delete
from app.features.documents.schemas import DocumentStatus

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
        status=status,
        synopsis="",
        title=""
    )
    session.add(doc)
    return doc

ACTIVE_STATUSES = (
    DocumentState.PENDING_UPLOAD.value,
    DocumentState.QUEUED.value,
    DocumentState.PROCESSING.value,
    DocumentState.AVAILABLE.value,
)

async def get_existing_document(
    session: AsyncSession, 
    user_id: UUID,
    sha256: str
) -> Document | None:
    stmt = select(Document).where(
        Document.user_id == user_id,
        Document.sha256 == sha256,
        Document.status.in_(ACTIVE_STATUSES),
    ).limit(1)  # older data may already contain several active copies
    return (await session.execute(stmt)).scalar_one_or_none()


async def get_failed_document(
    session: AsyncSession,
    user_id: UUID,
    sha256: str,
) -> Document | None:
    """Return the latest failed copy, locked so only one upload can reuse it."""
    stmt = (
        select(Document)
        .where(
            Document.user_id == user_id,
            Document.sha256 == sha256,
            Document.status == DocumentState.FAILED.value,
        )
        .order_by(Document.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    return (await session.execute(stmt)).scalar_one_or_none()
    


    
async def get_doc_by_id(
    session: AsyncSession,
    doc_id: UUID,
) -> Document | None:
    return await session.get(Document, doc_id)

async def get_all_doc(
    session: AsyncSession,
    user_id: UUID
) -> list[Document]:
    query_stmt = (
        select(Document)
        .where(Document.user_id == user_id)
        .order_by(Document.created_at.desc(), Document.id)
    )
    result =   await session.scalars(query_stmt)
    return  result.all()

async def delete_document_conversations(
    session: AsyncSession,
    doc_id: UUID,
    user_id: UUID,
) -> None:
    """Delete conversations about this document and no other.

    Deleting a document only removes its link to a conversation, which would
    otherwise leave the messages behind.
    """
    linked = select(ConversationDocument.conversation_id).where(
        ConversationDocument.document_id == doc_id
    )
    linked_to_others = select(ConversationDocument.conversation_id).where(
        ConversationDocument.document_id != doc_id
    )
    await session.execute(
        delete(Conversation).where(
            Conversation.user_id == user_id,
            Conversation.id.in_(linked),
            Conversation.id.not_in(linked_to_others),
        )
    )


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


async def create_doc_chunk(
    doc_id: UUID,
    chunk_index: int,
    page_number:int,
    content:str,
    embedding:list[float],
    chunk_metadata:dict,
    session: AsyncSession
)-> DocumentChunk:  
    document_chunk =  DocumentChunk(
        document_id=doc_id,
        chunk_index=chunk_index,
        page_number=page_number,
        content=content,
        embedding=embedding,
        chunk_metadata=chunk_metadata,
    )
    session.add(document_chunk)
    return document_chunk

async def get_saved_chunks(doc_id: UUID, session: AsyncSession) -> dict[int, str]:
    """Return the content of the chunks already saved, by chunk_index."""
    rows = await session.execute(
        select(DocumentChunk.chunk_index, DocumentChunk.content).where(
            DocumentChunk.document_id == doc_id
        )
    )
    return {index: content for index, content in rows}


async def delete_chunks(
    doc_id: UUID, chunk_indexes: list[int], session: AsyncSession
) -> None:
    await session.execute(
        delete(DocumentChunk).where(
            DocumentChunk.document_id == doc_id,
            DocumentChunk.chunk_index.in_(chunk_indexes),
        )
    )


async def get_doc_status(
    session: AsyncSession,
    document_id: UUID,
    user_id: UUID,
) -> dict | None:
    statement = select(
        Document.status,
        Document.synopsis,
        Document.faqs,
    ).where(
        Document.id == document_id,
        Document.user_id == user_id,
    )
    result = await session.execute(statement)
    document = result.mappings().one_or_none()
    if document is None:
        return None

    return {
        "status": document.status,
        "synopsis": document.synopsis,
        "faqs": document.faqs,
    }