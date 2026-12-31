from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.chat.model import (
    Conversation,
    ConversationDocument,
    Message,
    MessageCitation,
    MessageRole,
    MessageStatus,
)
from app.features.chat.retrieval.types import RetrievalCandidate, RetrievedChunk
from app.features.documents.models import (
    Document,
    DocumentChunk,
    DocumentStatus,
)


class DocumentNotFound(Exception):
    """The requested document does not exist."""


class DocumentNotBelongToUser(Exception):
    """The requested document belongs to another user."""


class DocumentNotReady(Exception):
    """The requested document is not ready for chat."""


class ConversationNotFound(Exception):
    """The requested conversation does not exist."""


class ConversationNotBelongToUser(Exception):
    """The requested conversation belongs to another user."""


class ConversationDocumentsUnavailable(Exception):
    """The conversation has no documents available for retrieval."""


async def _get_owned_conversation(
    conversation_id: UUID,
    user_id: UUID,
    session: AsyncSession,
) -> Conversation:
    conversation = await session.get(Conversation, conversation_id)
    if conversation is None:
        raise ConversationNotFound
    if conversation.user_id != user_id:
        raise ConversationNotBelongToUser
    return conversation


async def create_conversation(
    title: str,
    document_id: UUID,
    user_id: UUID,
    session: AsyncSession,
) -> Conversation:
    document = await session.get(Document, document_id)
    if document is None:
        raise DocumentNotFound
    if document.user_id != user_id:
        raise DocumentNotBelongToUser
    if document.status != DocumentStatus.AVAILABLE:
        raise DocumentNotReady

    conversation = Conversation(user_id=user_id, title=title)
    session.add(conversation)
    await session.flush()
    session.add(
        ConversationDocument(
            conversation_id=conversation.id,
            document_id=document_id,
        )
    )
    await session.commit()

    return conversation


async def list_conversations(
    user_id: UUID,
    session: AsyncSession,
    document_id: UUID | None = None,
) -> list[tuple[Conversation, UUID]]:
    """Return the user's conversations with their document's id, latest first.

    Give document_id to list only the conversations about that document.
    """
    links = select(ConversationDocument.document_id).where(
        ConversationDocument.conversation_id == Conversation.id
    )
    if document_id is not None:
        links = links.where(ConversationDocument.document_id == document_id)
    # One document each, so a conversation about several is listed once.
    first_document_id = (
        links.order_by(ConversationDocument.created_at, ConversationDocument.document_id)
        .limit(1)
        .scalar_subquery()
    )
    rows = await session.execute(
        select(Conversation, first_document_id)
        .where(Conversation.user_id == user_id, links.exists())
        .order_by(Conversation.updated_at.desc(), Conversation.id)
    )
    return [(conversation, linked_id) for conversation, linked_id in rows]


async def delete_conversation(
    conversation_id: UUID,
    user_id: UUID,
    session: AsyncSession,
) -> None:
    """Delete an owned conversation; its messages and citations go with it."""
    conversation = await _get_owned_conversation(conversation_id, user_id, session)
    await session.delete(conversation)
    await session.commit()


async def list_conversation_messages(
    conversation_id: UUID,
    user_id: UUID,
    session: AsyncSession,
) -> list[tuple[Message, list[tuple[MessageCitation, str]]]]:
    """Return an owned conversation's messages, oldest first.

    Each comes with its citations and the document text they refer to.
    """
    await _get_owned_conversation(conversation_id, user_id, session)
    messages = (
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at, Message.id)
        )
    ).all()
    citations: dict[UUID, list[tuple[MessageCitation, str]]] = {
        message.id: [] for message in messages
    }
    rows = await session.execute(
        select(MessageCitation, DocumentChunk.content)
        .join(Message, Message.id == MessageCitation.message_id)
        .join(DocumentChunk, DocumentChunk.id == MessageCitation.chunk_id)
        .where(Message.conversation_id == conversation_id)
        .order_by(MessageCitation.source_id)
    )
    for citation, text in rows:
        citations[citation.message_id].append((citation, text))
    return [(message, citations[message.id]) for message in messages]


async def get_available_conversation_document_ids(
    conversation_id: UUID,
    user_id: UUID,
    session: AsyncSession,
) -> list[UUID]:
    await _get_owned_conversation(conversation_id, user_id, session)

    statement = (
        select(Document.id, Document.status)
        .join(
            ConversationDocument,
            ConversationDocument.document_id == Document.id,
        )
        .where(
            ConversationDocument.conversation_id == conversation_id,
            Document.user_id == user_id,
        )
        .order_by(Document.id)
    )
    documents = (await session.execute(statement)).all()

    if not documents or any(
        status != DocumentStatus.AVAILABLE.value for _, status in documents
    ):
        raise ConversationDocumentsUnavailable

    return [document_id for document_id, _ in documents]


async def get_recent_conversation_messages(
    *,
    conversation_id: UUID,
    user_id: UUID,
    limit: int,
    session: AsyncSession,
    exclude_message_id: UUID | None = None,
) -> list[Message]:
    await _get_owned_conversation(conversation_id, user_id, session)
    if limit < 0:
        raise ValueError("limit must not be negative")
    if limit == 0:
        return []

    statement = select(Message).where(
        Message.conversation_id == conversation_id,
        Message.role.in_(
            (MessageRole.USER.value, MessageRole.ASSISTANT.value)
        ),
        Message.status == MessageStatus.COMPLETED.value,
    )
    if exclude_message_id is not None:
        statement = statement.where(Message.id != exclude_message_id)

    statement = (
        statement
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(limit)
    )
    result = await session.execute(statement)
    return list(reversed(result.scalars().all()))


async def get_documents_size(
    *,
    document_ids: list[UUID],
    user_id: UUID,
    session: AsyncSession,
) -> tuple[int, int]:
    """Return how many chunks the user's documents have, and their total characters."""
    chunk_count, characters = (
        await session.execute(
            select(
                func.count(DocumentChunk.id),
                func.coalesce(func.sum(func.length(DocumentChunk.content)), 0),
            )
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.document_id.in_(document_ids),
                Document.user_id == user_id,
            )
        )
    ).one()
    return chunk_count, characters


async def get_all_chunks(
    *,
    document_ids: list[UUID],
    user_id: UUID,
    session: AsyncSession,
) -> list[RetrievedChunk]:
    """Return every chunk of the user's documents, in reading order."""
    rows = await session.execute(
        select(
            DocumentChunk.id,
            DocumentChunk.document_id,
            DocumentChunk.page_number,
            DocumentChunk.content,
            DocumentChunk.chunk_metadata,
            Document.title,
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.document_id.in_(document_ids),
            Document.user_id == user_id,
        )
        .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
    )
    return [
        RetrievedChunk(
            chunk_id=row.id,
            document_id=row.document_id,
            page_number=row.page_number,
            content=row.content,
            metadata=dict(row.chunk_metadata or {}),
            document_title=row.title,
            relevance_score=1.0,
        )
        for row in rows
    ]


async def search_relevant_chunks(
    *,
    conversation_id: UUID,
    user_id: UUID,
    document_ids: list[UUID],
    query_embedding: list[float],
    keyword_terms: list[str],
    top_k: int,
    relevance_threshold: float,
    session: AsyncSession,
) -> list[RetrievalCandidate]:
    if not document_ids:
        return []

    distance = DocumentChunk.embedding.cosine_distance(query_embedding)
    linked_document_ids = (
        select(ConversationDocument.document_id)
        .join(
            Conversation,
            Conversation.id == ConversationDocument.conversation_id,
        )
        .where(
            ConversationDocument.conversation_id == conversation_id,
            Conversation.user_id == user_id,
        )
    )
    candidate_columns = (
        DocumentChunk.id.label("chunk_id"),
        DocumentChunk.document_id,
        DocumentChunk.page_number,
        DocumentChunk.content,
        DocumentChunk.chunk_metadata,
        Document.title.label("document_title"),
        distance.label("distance"),
    )
    authorized_chunk_filters = (
        DocumentChunk.document_id.in_(document_ids),
        DocumentChunk.document_id.in_(linked_document_ids),
        Document.user_id == user_id,
        Document.status == DocumentStatus.AVAILABLE.value,
        DocumentChunk.embedding.is_not(None),
    )
    statement = (
        select(*candidate_columns)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            *authorized_chunk_filters,
            distance <= 1.0 - relevance_threshold,
        )
        .order_by(distance.asc(), DocumentChunk.id.asc())
        .limit(top_k)
    )
    rows = (await session.execute(statement)).all()
    match_type = "semantic"

    if not rows and keyword_terms:
        keyword_matches = or_(
            *(
                DocumentChunk.content.ilike(f"%{term}%")
                for term in keyword_terms
            )
        )
        fallback_statement = (
            select(*candidate_columns)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(*authorized_chunk_filters, keyword_matches)
            .order_by(distance.asc(), DocumentChunk.id.asc())
            .limit(top_k)
        )
        rows = (await session.execute(fallback_statement)).all()
        match_type = "keyword"

    return [
        RetrievalCandidate(
            chunk_id=row.chunk_id,
            document_id=row.document_id,
            page_number=row.page_number,
            content=row.content,
            metadata=dict(row.chunk_metadata or {}),
            document_title=row.document_title,
            distance=float(row.distance),
            match_type=match_type,
        )
        for row in rows
    ]