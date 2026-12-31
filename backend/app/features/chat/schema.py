
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class StartChatRequest(BaseModel):
    document_id: UUID
    title: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=255),
    ]


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str | None
    created_at: datetime
    updated_at: datetime


class ConversationListItem(ConversationRead):
    document_id: UUID


class CitationRead(BaseModel):
    source_id: str | None
    page_number: int | None
    text: str


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: Literal["user", "assistant"]
    content: str
    status: Literal["pending", "streaming", "completed", "failed"]
    created_at: datetime
    citations: list[CitationRead]


class ChatQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=4000),
    ]
    conversation_id: UUID


class MessageStartEvent(BaseModel):
    type: Literal["message_start"] = "message_start"
    message_id: UUID
    conversation_id: UUID


class TokenEvent(BaseModel):
    type: Literal["token"] = "token"
    message_id: UUID
    delta: str = Field(min_length=1)


class CitationEvent(BaseModel):
    type: Literal["citation"] = "citation"
    message_id: UUID
    citation_id: UUID
    source_id: str
    chunk_id: UUID
    document_id: UUID
    document_title: str
    page_number: int | None
    text: str
    metadata: dict[str, object]


class MessageCompleteEvent(BaseModel):
    type: Literal["message_complete"] = "message_complete"
    message_id: UUID
    finish_reason: Literal["stop", "length"]
    model_name: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


class ErrorEvent(BaseModel):
    type: Literal["error"] = "error"
    message_id: UUID | None = None
    code: str
    message: str
    retryable: bool