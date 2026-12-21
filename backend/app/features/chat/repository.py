from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.chat.model import Conversation, ConversationDocument
from app.features.documents.models import Document, DocumentStatus


class DocumentNotFound(Exception):
    """The requested document does not exist."""


class DocumentNotBelongToUser(Exception):
    """The requested document belongs to another user."""


class DocumentNotReady(Exception):
    """The requested document is not ready for chat."""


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