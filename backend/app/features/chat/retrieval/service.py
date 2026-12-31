import asyncio
import logging
import math
import re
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

_KEYWORD_STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "can",
    "could",
    "did",
    "do",
    "does",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "me",
    "of",
    "on",
    "or",
    "please",
    "show",
    "tell",
    "that",
    "the",
    "this",
    "to",
    "was",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "with",
    "would",
    "document",
}

# What each chunk adds to the prompt besides its text: source ID, title, page.
_CHUNK_OVERHEAD_CHARS = 200
# The rest of the budget is for the instructions, question and conversation.
_WHOLE_DOCUMENT_BUDGET_SHARE = 0.6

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
    """Return the evidence for a question from an owned conversation's documents.

    Short documents are returned whole: an answer often depends on passages that
    don't resemble the question. Longer ones are searched.
    """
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
    if await _fits_in_prompt(document_ids, user_id, session):
        return await repository.get_all_chunks(
            document_ids=document_ids,
            user_id=user_id,
            session=session,
        )

    query_embedding = await _embed_query(query)

    candidates = await repository.search_relevant_chunks(
        conversation_id=conversation_id,
        user_id=user_id,
        document_ids=document_ids,
        query_embedding=query_embedding,
        keyword_terms=_keyword_terms(query),
        top_k=result_limit,
        relevance_threshold=minimum_relevance,
        session=session,
    )
    authorized_document_ids = set(document_ids)
    results: list[RetrievedChunk] = []
    for candidate in candidates:
        if candidate.document_id not in authorized_document_ids:
            continue

        relevance_score = 1.0 - candidate.distance
        if not math.isfinite(relevance_score):
            raise QueryEmbeddingError("Vector search returned an invalid score")
        if (
            candidate.match_type == "semantic"
            and relevance_score < minimum_relevance
        ):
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


async def _fits_in_prompt(
    document_ids: list[UUID],
    user_id: UUID,
    session: AsyncSession,
) -> bool:
    max_tokens = min(
        settings.WHOLE_DOCUMENT_MAX_TOKENS,
        settings.PROMPT_TOKEN_BUDGET * _WHOLE_DOCUMENT_BUDGET_SHARE,
    )
    if max_tokens <= 0:
        return False
    chunk_count, characters = await repository.get_documents_size(
        document_ids=document_ids,
        user_id=user_id,
        session=session,
    )
    characters += chunk_count * _CHUNK_OVERHEAD_CHARS
    return chunk_count > 0 and characters <= max_tokens * settings.PROMPT_CHARS_PER_TOKEN


def _keyword_terms(query: str) -> list[str]:
    terms = re.findall(r"[^\W_]+", query.casefold())
    return list(
        dict.fromkeys(
            term
            for term in terms
            if len(term) >= 3 and term not in _KEYWORD_STOP_WORDS
        )
    )[:8]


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
