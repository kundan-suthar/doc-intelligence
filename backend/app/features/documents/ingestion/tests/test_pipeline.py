from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.features.documents.ingestion import pipeline


@pytest.fixture
def run(monkeypatch):
    doc = SimpleNamespace(
        status="queued", error_message=None, storage_key="k", title="",
        filename="a.pdf", mime_type="application/pdf", page_count=1,
    )
    session = MagicMock(commit=AsyncMock(), rollback=AsyncMock())
    session_factory = MagicMock()
    session_factory.return_value.__aenter__ = AsyncMock(return_value=session)
    session_factory.return_value.__aexit__ = AsyncMock(return_value=False)
    calls = SimpleNamespace(
        doc=doc,
        summary=AsyncMock(return_value={"synopsis": "s", "faqs": [], "title": "t"}),
        embed=AsyncMock(side_effect=lambda texts: [[0.0] for _ in texts]),
        delete=AsyncMock(),
        saved={},
        commit=session.commit,
        store=AsyncMock(),
    )
    monkeypatch.setattr(pipeline, "WorkerSessionLocal", session_factory)
    monkeypatch.setattr(pipeline, "get_doc_by_id", AsyncMock(return_value=doc))
    monkeypatch.setattr(pipeline, "s3", SimpleNamespace(get=AsyncMock(return_value=b"")))
    monkeypatch.setattr(pipeline, "generate_synopsis_and_faqs", calls.summary)
    monkeypatch.setattr(pipeline, "PacedEmbedder", lambda _: SimpleNamespace(embed=calls.embed))
    monkeypatch.setattr(pipeline, "get_saved_chunks", AsyncMock(side_effect=lambda *_: calls.saved))
    monkeypatch.setattr(pipeline, "delete_chunks", calls.delete)
    monkeypatch.setattr(pipeline, "create_doc_chunk", calls.store)

    async def execute(content, image_coverage=0.0):
        item = {
            "type": "text", "page": 1, "content": content,
            "image_count": int(image_coverage > 0), "image_coverage": image_coverage,
        }
        monkeypatch.setattr(pipeline, "extract_pages", lambda _: [item])
        await pipeline.process_document_workflow(str(uuid4()))
        return calls

    execute.calls = calls
    return execute


@pytest.mark.parametrize(
    ("content", "coverage", "message"),
    [("Page 1", 1.0, "scanned"), ("", 0.0, "No extractable text")],
)
async def test_unreadable_pdf_fails_before_any_model_call(
    run, monkeypatch, content, coverage, message
):
    monkeypatch.setattr(pipeline.settings, "OCR_ENABLED", False)
    with pytest.raises(ValueError, match=message):
        await run(content, coverage)

    assert run.calls.doc.status == "failed"
    assert message in run.calls.doc.error_message
    run.calls.summary.assert_not_awaited()
    run.calls.embed.assert_not_awaited()


async def test_readable_pdf_becomes_available(run):
    calls = await run("Introduction\n" + "words " * 300 + "\nResults\n" + "data " * 60)

    assert calls.doc.status == "available"
    assert calls.doc.title == "t"
    assert calls.store.await_count >= 2
    assert all(
        "embed_text" not in call.kwargs["chunk_metadata"]
        for call in calls.store.await_args_list
    )


async def test_scanned_pdf_is_summarised_and_stored_from_ocr_text(run, monkeypatch):
    text = "Recognised sentence from the scan. " * 5

    def fake_ocr(_, items):
        items[0].update(content=text, ocr_applied=True)
        return {1: text}

    monkeypatch.setattr(pipeline, "ocr_scanned_pages", fake_ocr)

    calls = await run("", 1.0)

    assert calls.doc.status == "available"
    assert calls.summary.await_args.args[1] == {1: text}
    assert "Recognised sentence" in calls.store.await_args.kwargs["content"]


LONG_TEXT = "Introduction\n" + "\n".join(f"Sentence number {n} of the text." for n in range(400))


async def test_failed_attempt_keeps_its_chunks_and_the_next_one_continues(run, monkeypatch):
    monkeypatch.setattr(pipeline, "SAVE_EVERY", 2)
    calls = run.calls
    embed = calls.embed.side_effect
    calls.embed.side_effect = [[[0.0], [0.0]], RuntimeError("busy")]
    with pytest.raises(RuntimeError, match="busy"):
        await run(LONG_TEXT)

    assert calls.doc.status == "failed"
    first = {c.kwargs["chunk_index"]: c.kwargs["content"] for c in calls.store.await_args_list}
    assert list(first) == [1, 2]

    # Chunk 2 stands for text that changed since, and 999 for one that is gone.
    calls.saved.update({1: first[1], 2: "old text", 999: "gone"})
    calls.embed.side_effect = embed
    calls.store.reset_mock()
    await run(LONG_TEXT)

    assert calls.doc.status == "available"
    stored = [c.kwargs["chunk_index"] for c in calls.store.await_args_list]
    assert stored == list(range(2, len(stored) + 2)) and len(stored) > 2
    assert sorted(calls.delete.await_args.args[1]) == [2, 999]
    calls.summary.assert_awaited_once()
