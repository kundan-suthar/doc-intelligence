import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator, Sequence
from contextlib import aclosing
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol
from uuid import UUID, uuid4

import anyio
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    ConnectTimeoutError,
    ReadTimeoutError,
)
from langchain_core.messages import AIMessageChunk, BaseMessage
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.features.chat.context import (
    CitationReference,
    ConversationPrompt,
    resolve_citation_ids,
)
from app.features.chat.model import (
    Conversation,
    Message,
    MessageCitation,
    MessageRole,
    MessageStatus,
)
from app.features.chat.schema import (
    CitationEvent,
    ErrorEvent,
    MessageCompleteEvent,
    MessageStartEvent,
    TokenEvent,
)

logger = logging.getLogger(__name__)

RATE_LIMIT_ERROR_CODES = {
    "ProvisionedThroughputExceededException",
    "ServiceQuotaExceededException",
    "ThrottlingException",
    "TooManyRequestsException",
}
SOURCE_MARKER = re.compile(r"\[(S\d+)\]")


class StreamingChatModel(Protocol):
    model: str

    def astream(
        self,
        input: Sequence[BaseMessage],
    ) -> AsyncIterator[AIMessageChunk]: ...


async def stream_conversation_response(
    *,
    conversation_id: UUID,
    user_id: UUID,
    query: str,
    prompt: ConversationPrompt,
    session_factory: async_sessionmaker[AsyncSession],
    llm_client: StreamingChatModel,
) -> AsyncIterator[bytes]:
    message_id = uuid4()
    model_name = (
        getattr(llm_client, "model", None)
        if prompt.insufficient_evidence_response is None
        else None
    )
    assistant_message_persisted = False
    answer_parts: list[str] = []
    input_tokens: int | None = None
    output_tokens: int | None = None
    finish_reason: Literal["stop", "length"] = "stop"

    try:
        await _persist_message_pair(
            session_factory=session_factory,
            conversation_id=conversation_id,
            user_id=user_id,
            message_id=message_id,
            query=query,
            model_name=model_name,
        )
        assistant_message_persisted = True
        yield encode_sse(
            MessageStartEvent(
                message_id=message_id,
                conversation_id=conversation_id,
            )
        )

        if prompt.insufficient_evidence_response is not None:
            answer = prompt.insufficient_evidence_response
            answer_parts.append(answer)
            yield encode_sse(TokenEvent(message_id=message_id, delta=answer))
        else:
            if not prompt.messages:
                raise RuntimeError("Conversation prompt is empty")

            marker_filter = CitationMarkerFilter(prompt.source_references)
            provider_stream = llm_client.astream(prompt.messages)
            async with asyncio.timeout(settings.LLM_GENERATION_TIMEOUT_SECONDS):
                async with aclosing(provider_stream):
                    async for chunk in provider_stream:
                        text = _chunk_text(chunk)
                        safe_text = marker_filter.feed(text)
                        if safe_text:
                            answer_parts.append(safe_text)
                            yield encode_sse(
                                TokenEvent(message_id=message_id, delta=safe_text)
                            )
                        input_tokens, output_tokens = _read_usage(
                            chunk,
                            input_tokens=input_tokens,
                            output_tokens=output_tokens,
                        )
                        finish_reason = _read_finish_reason(
                            chunk,
                            default=finish_reason,
                        )

            trailing_text = marker_filter.feed("", final=True)
            if trailing_text:
                answer_parts.append(trailing_text)
                yield encode_sse(
                    TokenEvent(message_id=message_id, delta=trailing_text)
                )
            if not "".join(answer_parts).strip():
                raise RuntimeError("The answer provider returned no text")

        answer = "".join(answer_parts)
        used_source_ids = (
            marker_filter.used_source_ids
            if prompt.insufficient_evidence_response is None
            else []
        )
        citation_references = resolve_citation_ids(
            used_source_ids,
            prompt.source_references,
        )
        persisted_citations = await _persist_completed_message(
            session_factory=session_factory,
            message_id=message_id,
            answer=answer,
            model_name=model_name,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            citations=citation_references,
        )
    except asyncio.CancelledError:
        if assistant_message_persisted:
            # The client has disconnected, so without a shield this save would
            # be cancelled too and the partial answer lost.
            with anyio.CancelScope(shield=True):
                await _persist_failed_message(
                    session_factory=session_factory,
                    message_id=message_id,
                    partial_answer="".join(answer_parts),
                    model_name=model_name,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                )
        raise
    except Exception as error:
        logger.exception("Conversation generation failed")
        if assistant_message_persisted:
            await _persist_failed_message(
                session_factory=session_factory,
                message_id=message_id,
                partial_answer="".join(answer_parts),
                model_name=model_name,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
        yield encode_sse(_public_error_event(message_id, error))
        return

    for citation, citation_id in persisted_citations:
        yield encode_sse(
            CitationEvent(
                message_id=message_id,
                citation_id=citation_id,
                source_id=citation.source_id,
                chunk_id=citation.chunk_id,
                document_id=citation.document_id,
                document_title=citation.document_title,
                page_number=citation.page_number,
                text=citation.text,
                metadata=citation.metadata,
            )
        )

    yield encode_sse(
        MessageCompleteEvent(
            message_id=message_id,
            finish_reason=finish_reason,
            model_name=model_name,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
    )


async def _persist_message_pair(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    conversation_id: UUID,
    user_id: UUID,
    message_id: UUID,
    query: str,
    model_name: str | None,
) -> None:
    async with session_factory() as session:
        conversation = await session.get(Conversation, conversation_id)
        if conversation is None or conversation.user_id != user_id:
            raise RuntimeError("The conversation is no longer available")
        created_at = datetime.now(UTC)
        conversation.updated_at = created_at
        session.add(
            Message(
                id=uuid4(),
                conversation_id=conversation_id,
                role=MessageRole.USER.value,
                content=query,
                status=MessageStatus.COMPLETED.value,
                created_at=created_at,
            )
        )
        session.add(
            Message(
                id=message_id,
                conversation_id=conversation_id,
                role=MessageRole.ASSISTANT.value,
                content="",
                status=MessageStatus.STREAMING.value,
                model_name=model_name,
                created_at=created_at + timedelta(microseconds=1),
            )
        )
        await session.commit()


async def _persist_completed_message(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    message_id: UUID,
    answer: str,
    model_name: str | None,
    input_tokens: int | None,
    output_tokens: int | None,
    citations: list[CitationReference],
) -> list[tuple[CitationReference, UUID]]:
    persisted_citations = [
        (citation, uuid4())
        for citation in citations
    ]
    async with session_factory() as session:
        message = await session.get(Message, message_id)
        if message is None or message.status != MessageStatus.STREAMING.value:
            raise RuntimeError("The assistant message is not in a streaming state")

        message.content = answer
        message.status = MessageStatus.COMPLETED.value
        message.model_name = model_name
        message.input_tokens = input_tokens
        message.output_tokens = output_tokens
        for citation, citation_id in persisted_citations:
            session.add(
                MessageCitation(
                    id=citation_id,
                    message_id=message_id,
                    chunk_id=citation.chunk_id,
                    source_id=citation.source_id,
                    page_number=citation.page_number,
                )
            )
        await session.commit()
    return persisted_citations


async def _persist_failed_message(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    message_id: UUID,
    partial_answer: str,
    model_name: str | None,
    input_tokens: int | None,
    output_tokens: int | None,
) -> None:
    try:
        async with session_factory() as session:
            message = await session.get(Message, message_id)
            if message is None or message.status != MessageStatus.STREAMING.value:
                return
            message.content = partial_answer
            message.status = MessageStatus.FAILED.value
            message.model_name = model_name
            message.input_tokens = input_tokens
            message.output_tokens = output_tokens
            await session.commit()
    except Exception:
        logger.exception("Failed to persist the failed assistant message")


def encode_sse(event: BaseModel) -> bytes:
    payload = json.dumps(
        event.model_dump(mode="json"),
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return f"event: {event.type}\ndata: {payload}\n\n".encode("utf-8")


def _chunk_text(chunk: AIMessageChunk) -> str:
    if isinstance(chunk.content, str):
        return chunk.content
    if not isinstance(chunk.content, list):
        return ""

    text_parts: list[str] = []
    for block in chunk.content:
        if isinstance(block, str):
            text_parts.append(block)
        elif isinstance(block, dict) and block.get("type") == "text":
            text = block.get("text")
            if isinstance(text, str):
                text_parts.append(text)
    return "".join(text_parts)


def _read_usage(
    chunk: AIMessageChunk,
    *,
    input_tokens: int | None,
    output_tokens: int | None,
) -> tuple[int | None, int | None]:
    usage = chunk.usage_metadata or {}
    if isinstance(usage.get("input_tokens"), int):
        input_tokens = usage["input_tokens"]
    if isinstance(usage.get("output_tokens"), int):
        output_tokens = usage["output_tokens"]
    return input_tokens, output_tokens


def _read_finish_reason(
    chunk: AIMessageChunk,
    *,
    default: Literal["stop", "length"],
) -> Literal["stop", "length"]:
    stop_reason = chunk.response_metadata.get("stopReason")
    if stop_reason == "max_tokens":
        return "length"
    if stop_reason:
        return "stop"
    return default


def _public_error_event(message_id: UUID, error: Exception) -> ErrorEvent:
    if isinstance(error, (TimeoutError, ConnectTimeoutError, ReadTimeoutError)):
        return ErrorEvent(
            message_id=message_id,
            code="provider_timeout",
            message="The answer service timed out.",
            retryable=True,
        )
    if isinstance(error, ClientError):
        error_code = error.response.get("Error", {}).get("Code")
        if error_code in RATE_LIMIT_ERROR_CODES:
            return ErrorEvent(
                message_id=message_id,
                code="provider_rate_limited",
                message="The answer service is busy. Try again later.",
                retryable=True,
            )
        return ErrorEvent(
            message_id=message_id,
            code="provider_unavailable",
            message="The answer service is temporarily unavailable.",
            retryable=True,
        )
    if isinstance(error, BotoCoreError):
        return ErrorEvent(
            message_id=message_id,
            code="provider_connection_failed",
            message="The answer service could not be reached.",
            retryable=True,
        )
    return ErrorEvent(
        message_id=message_id,
        code="generation_failed",
        message="The response could not be completed.",
        retryable=False,
    )


class CitationMarkerFilter:
    def __init__(self, source_references: dict[str, CitationReference]) -> None:
        self._allowed_source_ids = set(source_references)
        self._buffer = ""
        self.used_source_ids: list[str] = []

    def feed(self, text: str, *, final: bool = False) -> str:
        self._buffer += text
        output: list[str] = []

        while self._buffer:
            opening = self._buffer.find("[")
            if opening < 0:
                output.append(self._buffer)
                self._buffer = ""
                break
            if opening > 0:
                output.append(self._buffer[:opening])
                self._buffer = self._buffer[opening:]

            closing = self._buffer.find("]")
            if closing >= 0:
                marker = self._buffer[: closing + 1]
                match = SOURCE_MARKER.fullmatch(marker)
                if match is None:
                    output.append(marker)
                elif match.group(1) in self._allowed_source_ids:
                    output.append(marker)
                    if match.group(1) not in self.used_source_ids:
                        self.used_source_ids.append(match.group(1))
                self._buffer = self._buffer[closing + 1 :]
                continue

            if not final and re.fullmatch(r"\[S\d*", self._buffer):
                break
            if final:
                output.append(self._buffer)
                self._buffer = ""
                break
            output.append("[")
            self._buffer = self._buffer[1:]

        return "".join(output)
