from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.chat.repository import create_conversation


async def create_conversation_session(
    title: str,
    document_id: UUID,
    user_id: UUID,
    session: AsyncSession,
):
    return await create_conversation(
        title=title,
        document_id=document_id,
        user_id=user_id,
        session=session,
    )