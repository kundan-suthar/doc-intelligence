import asyncio
import logging
import random
import time

from botocore.config import Config
from botocore.exceptions import ClientError
from langchain_aws import BedrockEmbeddings

from app.core.config import settings

logger = logging.getLogger(__name__)

EMBEDDING_DIMENSIONS = 1024
MAX_CONCURRENT_CALLS = 8
# Waits after AWS refuses a call, on top of the client's own quick retries.
# AWS limits calls per minute, so the later waits last a full minute.
RETRY_WAITS_SECONDS = (5, 15, 30, 60, 60, 60)
RETRYABLE_ERROR_CODES = {
    "ThrottlingException",
    "TooManyRequestsException",
    "ServiceUnavailableException",
}

embeddings = BedrockEmbeddings(
    model_id="amazon.titan-embed-text-v2:0",
    region_name="ap-south-1",
    aws_access_key_id=settings.S3_ACCESS_KEY,
    aws_secret_access_key=settings.S3_SECRET_KEY,
    model_kwargs={
        "dimensions": EMBEDDING_DIMENSIONS,
        "normalize": True,
    },
    config=Config(
        connect_timeout=settings.EMBEDDING_CONNECT_TIMEOUT_SECONDS,
        read_timeout=settings.EMBEDDING_READ_TIMEOUT_SECONDS,
        retries={
            "mode": "standard",
            "total_max_attempts": settings.EMBEDDING_MAX_ATTEMPTS,
        },
    ),
)


class EmbeddingBusyError(Exception):
    """AWS kept refusing calls. The message is safe to show to users."""


class PacedEmbedder:
    """Embeds texts at a steady rate. Use one for a whole document."""

    def __init__(self, calls_per_minute: int):
        self._interval = 60 / calls_per_minute
        self._next_call_at = 0.0
        self._slots = asyncio.Semaphore(MAX_CONCURRENT_CALLS)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return list(await asyncio.gather(*(self._embed_one(text) for text in texts)))

    async def _embed_one(self, text: str) -> list[float]:
        async with self._slots:
            for wait in (*RETRY_WAITS_SECONDS, None):
                await self._wait_for_turn()
                try:
                    return await embeddings.aembed_query(text)
                except ClientError as error:
                    code = error.response.get("Error", {}).get("Code")
                    if code not in RETRYABLE_ERROR_CODES:
                        raise
                    if wait is None:
                        raise EmbeddingBusyError(
                            "The AI service is too busy right now. Upload the same "
                            "PDF again later to continue where it stopped."
                        ) from error
                    logger.warning("Embedding refused (%s); waiting %ss", code, wait)
                    self._pause(wait + random.uniform(0, 1))

    async def _wait_for_turn(self) -> None:
        # Look again after sleeping: another call may have started a pause.
        while (delay := self._next_call_at - time.monotonic()) > 0:
            await asyncio.sleep(delay)
        self._next_call_at = time.monotonic() + self._interval

    def _pause(self, seconds: float) -> None:
        """Hold back every call, since the limit is shared by all of them."""
        self._next_call_at = max(self._next_call_at, time.monotonic() + seconds)
