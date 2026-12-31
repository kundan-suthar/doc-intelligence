import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4

import anyio
from langchain_core.messages import AIMessageChunk, HumanMessage

from app.features.chat import streaming
from app.features.chat.context import ConversationPrompt


async def test_partial_answer_is_saved_when_the_client_disconnects(monkeypatch):
    saved = []

    async def save(**values):
        await asyncio.sleep(0)  # a real save awaits the database
        saved.append(values["partial_answer"])

    class EndlessModel:
        model = "test"

        async def astream(self, _):
            yield AIMessageChunk(content="Partial")
            await asyncio.sleep(60)

    monkeypatch.setattr(streaming, "_persist_message_pair", AsyncMock())
    monkeypatch.setattr(streaming, "_persist_failed_message", save)
    stream = streaming.stream_conversation_response(
        conversation_id=uuid4(),
        user_id=uuid4(),
        query="q",
        prompt=ConversationPrompt((HumanMessage("q"),), {}, 1),
        session_factory=None,
        llm_client=EndlessModel(),
    )

    # Starlette stops a streaming response by cancelling its task group.
    async with anyio.create_task_group() as group:

        async def respond():
            async for event in stream:
                if b"Partial" in event:
                    group.cancel_scope.cancel()

        group.start_soon(respond)

    assert saved == ["Partial"]
