from fastapi import APIRouter, Depends, HTTPException, status

from app.features.auth.dependencies import get_current_user
from app.features.auth.models import User
from app.database import get_session
from app.features.chat.repository import (
    DocumentNotBelongToUser,
    DocumentNotFound,
    DocumentNotReady,
)
from app.features.chat.model import Conversation
from app.features.chat.schema import ConversationRead, StartChatRequest
from app.features.chat.service import create_conversation_session
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post(
    "/start",
    status_code=status.HTTP_201_CREATED,
    response_model=ConversationRead,
)
async def start_chat(
    payload: StartChatRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Conversation:
    try:
        return await create_conversation_session(
            title=payload.title,
            user_id=user.id,
            session=session,
            document_id=payload.document_id,
        )
    except DocumentNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        ) from exc
    except DocumentNotBelongToUser as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Document does not belong to the current user",
        ) from exc
    except DocumentNotReady as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document is not ready for chat",
        ) from exc