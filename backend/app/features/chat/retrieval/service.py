import asyncio
import logging
import math
from uuid import UUID

from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    ConnectTimeoutError,
    ReadTimeoutError,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.chat import repository
from app.features.chat.retrieval.types import RetrievedChunk
from app.features.documents.ingestion.embeddings import (
    EMBEDDING_DIMENSIONS,
    embeddings,
)

logger = logging.getLogger(__name__)

RATE_LIMIT_ERROR_CODES = {
    "ProvisionedThroughputExceededException",
    "ServiceQuotaExceededException",
    "ThrottlingException",
    "TooManyRequestsException",
}


class QueryEmbeddingError(Exception):
    """The query embedding provider failed."""


class QueryEmbeddingRateLimited(QueryEmbeddingError):
    """The query embedding provider rate-limited the request."""


class QueryEmbeddingTimedOut(QueryEmbeddingError):
    """The query embedding request exceeded its time limit."""


class QueryEmbeddingDimensionMismatch(QueryEmbeddingError):
    """The query embedding has an unexpected number of dimensions."""


async def retrieve_document_context(
    *,
    conversation_id: UUID,
    user_id: UUID,
    query: str,
    session: AsyncSession,
    top_k: int | None = None,
    relevance_threshold: float | None = None,
) -> list[RetrievedChunk]:
    """Retrieve relevant chunks only from documents linked to an owned conversation."""
    result_limit = settings.RETRIEVAL_TOP_K if top_k is None else top_k
    minimum_relevance = (
        settings.RETRIEVAL_RELEVANCE_THRESHOLD
        if relevance_threshold is None
        else relevance_threshold
    )
    if not 1 <= result_limit <= 50:
        raise ValueError("top_k must be between 1 and 50")
    if not -1 <= minimum_relevance <= 1:
        raise ValueError("relevance_threshold must be between -1 and 1")
    if not query.strip():
        raise ValueError("query must not be blank")

    document_ids = await repository.get_available_conversation_document_ids(
        conversation_id=conversation_id,
        user_id=user_id,
        session=session,
    )
    print("related docs:", document_ids)
    query_embedding = await _embed_query(query)

    candidates = await repository.search_relevant_chunks(
        conversation_id=conversation_id,
        user_id=user_id,
        document_ids=document_ids,
        query_embedding=query_embedding,
        top_k=result_limit,
        relevance_threshold=minimum_relevance,
        session=session,
    )
    print("top candidates: ", candidates)
    authorized_document_ids = set(document_ids)
    results: list[RetrievedChunk] = []
    for candidate in candidates:
        if candidate.document_id not in authorized_document_ids:
            continue

        relevance_score = 1.0 - candidate.distance
        if not math.isfinite(relevance_score):
            raise QueryEmbeddingError("Vector search returned an invalid score")
        if relevance_score < minimum_relevance:
            continue

        results.append(
            RetrievedChunk(
                chunk_id=candidate.chunk_id,
                document_id=candidate.document_id,
                page_number=candidate.page_number,
                content=candidate.content,
                metadata=dict(candidate.metadata),
                document_title=candidate.document_title,
                relevance_score=relevance_score,
            )
        )

    results.sort(key=lambda result: (-result.relevance_score, str(result.chunk_id)))
    return results[:result_limit]


async def _embed_query(query: str) -> list[float]:
    try:
        async with asyncio.timeout(settings.EMBEDDING_TIMEOUT_SECONDS):
            vector = await embeddings.aembed_query(query.strip())
    except (TimeoutError, ConnectTimeoutError, ReadTimeoutError) as error:
        logger.warning("Query embedding timed out", exc_info=True)
        raise QueryEmbeddingTimedOut("Query embedding timed out") from error
    except ClientError as error:
        error_code = error.response.get("Error", {}).get("Code")
        if error_code in RATE_LIMIT_ERROR_CODES:
            logger.warning(
                "Query embedding was rate limited",
                extra={"provider_error_code": error_code},
            )
            raise QueryEmbeddingRateLimited(
                "Query embedding provider rate limit exceeded"
            ) from error
        logger.exception(
            "Query embedding provider request failed",
            extra={"provider_error_code": error_code},
        )
        raise QueryEmbeddingError("Query embedding provider failed") from error
    except (BotoCoreError, ValueError) as error:
        logger.exception("Query embedding provider request failed")
        raise QueryEmbeddingError("Query embedding provider failed") from error

    try:
        dimensions = len(vector)
    except TypeError as error:
        raise QueryEmbeddingDimensionMismatch(
            "Query embedding did not return a vector"
        ) from error
    if dimensions != EMBEDDING_DIMENSIONS:
        raise QueryEmbeddingDimensionMismatch(
            f"Expected {EMBEDDING_DIMENSIONS} embedding dimensions, got {dimensions}"
        )

    if any(
        isinstance(value, bool) or not isinstance(value, (int, float))
        for value in vector
    ):
        raise QueryEmbeddingError("Query embedding contains non-numeric values")
    if any(not math.isfinite(value) for value in vector):
        raise QueryEmbeddingError("Query embedding contains non-finite values")
    return [float(value) for value in vector]
