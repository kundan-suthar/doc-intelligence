from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal, get_session
from app.features.auth.dependencies import get_current_user
from app.features.auth.models import User
from app.features.chat.context import (
    PromptTokenBudgetExceeded,
    build_conversation_context,
)
from app.features.chat.repository import (
    ConversationDocumentsUnavailable,
    ConversationNotBelongToUser,
    ConversationNotFound,
    DocumentNotBelongToUser,
    DocumentNotFound,
    DocumentNotReady,
    list_conversation_messages,
    delete_conversation,
    list_conversations,
)
from app.features.chat.model import Conversation
from app.features.chat.schema import (
    ChatQuery,
    CitationRead,
    ConversationListItem,
    ConversationRead,
    MessageRead,
    StartChatRequest,
)
from app.features.chat.service import create_conversation_session
from app.features.chat.retrieval.service import (
    QueryEmbeddingError,
    QueryEmbeddingRateLimited,
    QueryEmbeddingTimedOut,
    retrieve_document_context,
)
from app.features.chat.streaming import stream_conversation_response
from app.features.documents.ingestion.document_summaries import llm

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



@router.get("/conversations")
async def get_conversations(
    document_id: UUID | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[ConversationListItem]:
    """List the user's conversations, or only those about a document, latest first."""
    conversations = await list_conversations(user.id, session, document_id)
    return [
        ConversationListItem(
            id=conversation.id,
            title=conversation.title,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            document_id=linked_id,
        )
        for conversation, linked_id in conversations
    ]


@router.delete(
    "/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def remove_conversation(
    conversation_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Delete a conversation and its messages. The document stays."""
    try:
        await delete_conversation(conversation_id, user.id, session)
    except ConversationNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        ) from exc
    except ConversationNotBelongToUser as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Conversation does not belong to the current user",
        ) from exc


@router.get("/conversations/{conversation_id}/messages")
async def get_messages(
    conversation_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[MessageRead]:
    """Return a conversation's messages, oldest first."""
    try:
        messages = await list_conversation_messages(conversation_id, user.id, session)
    except ConversationNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        ) from exc
    except ConversationNotBelongToUser as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Conversation does not belong to the current user",
        ) from exc
    return [
        MessageRead(
            id=message.id,
            role=message.role,
            content=message.content,
            status=message.status,
            created_at=message.created_at,
            citations=[
                CitationRead(
                    source_id=citation.source_id,
                    page_number=citation.page_number,
                    text=text,
                )
                for citation, text in citations
            ],
        )
        for message, citations in messages
    ]


@router.post(
    "/converse",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": (
                "SSE stream with message_start, token, citation, "
                "message_complete, or error events."
            ),
            "content": {
                "text/event-stream": {
                    "schema": {"type": "string"},
                    "examples": {
                        "message_start": {
                            "value": (
                                'event: message_start\n'
                                'data: {"type":"message_start","message_id":"..."}\n\n'
                            )
                        },
                        "token": {
                            "value": (
                                'event: token\n'
                                'data: {"type":"token","delta":"Answer"}\n\n'
                            )
                        },
                        "citation": {
                            "value": (
                                'event: citation\n'
                                'data: {"type":"citation","source_id":"S1",'
                                '"document_id":"...","page_number":1}\n\n'
                            )
                        },
                        "message_complete": {
                            "value": (
                                'event: message_complete\n'
                                'data: {"type":"message_complete",'
                                '"finish_reason":"stop"}\n\n'
                            )
                        },
                        "error": {
                            "value": (
                                'event: error\n'
                                'data: {"type":"error","code":"provider_unavailable",'
                                '"message":"The answer service is temporarily unavailable.",'
                                '"retryable":true}\n\n'
                            )
                        },
                    },
                }
            },
        },
        401: {"description": "Missing or invalid bearer credentials."},
        403: {"description": "The conversation belongs to another user."},
        404: {"description": "The conversation does not exist."},
        409: {"description": "The conversation has no available linked documents."},
        413: {"description": "The prompt exceeds the configured token budget."},
        422: {"description": "Invalid request body."},
        503: {"description": "The embedding provider is unavailable."},
        504: {"description": "The embedding provider timed out."},
    },
)
async def start_converse(
    payload: ChatQuery,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    user_id = user.id
    try:
        chunks = await retrieve_document_context(
            conversation_id=payload.conversation_id,
            user_id=user_id,
            query=payload.query,
            session=session,
        )
        prompt = await build_conversation_context(
            conversation_id=payload.conversation_id,
            user_id=user_id,
            current_query=payload.query,
            retrieved_chunks=chunks,
            session=session,
        )
        
    except ConversationNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        ) from exc
    except ConversationNotBelongToUser as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Conversation does not belong to the current user",
        ) from exc
    except ConversationDocumentsUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Conversation documents are not available for chat",
        ) from exc
    except PromptTokenBudgetExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="The prompt exceeds the configured token budget",
        ) from exc
    except QueryEmbeddingTimedOut as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="The embedding service timed out",
        ) from exc
    except (QueryEmbeddingRateLimited, QueryEmbeddingError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The embedding service is temporarily unavailable",
        ) from exc

    await session.rollback()
    return StreamingResponse(
        stream_conversation_response(
            conversation_id=payload.conversation_id,
            user_id=user_id,
            query=payload.query,
            prompt=prompt,
            session_factory=AsyncSessionLocal,
            llm_client=llm,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )