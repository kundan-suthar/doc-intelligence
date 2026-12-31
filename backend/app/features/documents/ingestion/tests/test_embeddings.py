from types import SimpleNamespace

import pytest
from botocore.exceptions import ClientError

from app.features.documents.ingestion import embeddings as module


def _error(code):
    return ClientError({"Error": {"Code": code, "Message": "no"}}, "InvokeModel")


@pytest.fixture
def bedrock(monkeypatch):
    """A fake Bedrock with a fake clock, so that no test really waits."""
    state = SimpleNamespace(now=100.0, called_at=[], errors=[])

    async def sleep(seconds):
        state.now += max(seconds, 0)

    async def embed(text):
        state.called_at.append(state.now)
        if state.errors:
            raise state.errors.pop(0)
        return [float(text)]

    monkeypatch.setattr(module, "asyncio", SimpleNamespace(
        sleep=sleep, gather=module.asyncio.gather, Semaphore=module.asyncio.Semaphore,
    ))
    monkeypatch.setattr(module, "time", SimpleNamespace(monotonic=lambda: state.now))
    monkeypatch.setattr(module, "embeddings", SimpleNamespace(aembed_query=embed))
    return state


async def test_calls_are_spread_out_across_batches_and_keep_their_order(bedrock):
    embedder = module.PacedEmbedder(calls_per_minute=60)

    vectors = await embedder.embed(["1", "2", "3"]) + await embedder.embed(["4"])

    assert vectors == [[1.0], [2.0], [3.0], [4.0]]
    gaps = [b - a for a, b in zip(bedrock.called_at, bedrock.called_at[1:])]
    assert min(gaps) >= 1


async def test_refused_call_waits_and_is_tried_again(bedrock):
    bedrock.errors = [_error("ThrottlingException")] * 4

    assert await module.PacedEmbedder(600).embed(["7"]) == [[7.0]]
    assert bedrock.called_at[-1] - bedrock.called_at[0] >= 5 + 15 + 30 + 60


async def test_gives_up_with_a_clear_message(bedrock):
    bedrock.errors = [_error("ThrottlingException")] * 50

    with pytest.raises(module.EmbeddingBusyError, match="Upload the same PDF again"):
        await module.PacedEmbedder(600).embed(["7"])
    assert len(bedrock.called_at) == len(module.RETRY_WAITS_SECONDS) + 1


async def test_other_errors_are_not_retried(bedrock):
    bedrock.errors = [_error("AccessDeniedException")]

    with pytest.raises(ClientError):
        await module.PacedEmbedder(600).embed(["7"])
    assert len(bedrock.called_at) == 1
