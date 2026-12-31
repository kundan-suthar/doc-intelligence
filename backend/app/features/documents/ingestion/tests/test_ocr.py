import io
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from botocore.exceptions import ClientError
from PIL import Image

from app.features.documents.ingestion import document_summaries, ocr
from app.features.documents.ingestion.pdf import extract_pages
from app.features.documents.ingestion.profiling import profile_document


def _scanned_pdf(pages: int = 1) -> bytes:
    images = [Image.new("RGB", (850, 1100), "white") for _ in range(pages)]
    output = io.BytesIO()
    images[0].save(output, format="PDF", save_all=True, append_images=images[1:])
    return output.getvalue()


@pytest.fixture
def textract(monkeypatch):
    client = MagicMock()
    client.detect_document_text.return_value = {
        "Blocks": [
            {"BlockType": "PAGE"},
            {"BlockType": "LINE", "Text": "First line"},
            {"BlockType": "WORD", "Text": "First"},
            {"BlockType": "LINE", "Text": "Second line"},
        ]
    }
    monkeypatch.setattr(ocr, "textract", client)
    monkeypatch.setattr(ocr.settings, "OCR_ENABLED", True)
    monkeypatch.setattr(ocr.settings, "OCR_MAX_PAGES", 2)
    return client


def test_scanned_pages_are_rendered_and_filled_in(textract):
    pdf = _scanned_pdf(2)
    items = extract_pages(pdf)

    recognized = ocr.ocr_scanned_pages(pdf, items)

    assert recognized == {1: "First line\nSecond line", 2: "First line\nSecond line"}
    assert [item["content"] for item in items] == list(recognized.values())
    sent = textract.detect_document_text.call_args.kwargs["Document"]["Bytes"]
    image = Image.open(io.BytesIO(sent))
    assert image.format == "JPEG"
    assert max(image.size) <= ocr.MAX_IMAGE_SIDE + 1
    assert not profile_document(items, filename="a.pdf").has_scanned_pages


@pytest.mark.parametrize(
    ("text_length", "image_count", "coverage", "expected"),
    [
        (0, 1, 1.0, [1]),
        (100, 1, 1.0, [1]),  # scan with only a digital header
        (500, 1, 1.0, []),  # scan that already has a text layer
        (100, 1, 0.1, []),  # normal page with a logo
        (0, 0, 0.0, []),  # blank page
    ],
)
def test_only_pages_needing_ocr_are_paid_for(text_length, image_count, coverage, expected):
    item = {
        "type": "text", "page": 1, "content": "x" * text_length,
        "image_count": image_count, "image_coverage": coverage,
    }

    assert ocr.find_pages_to_ocr([item]) == expected


def test_page_limit_is_checked_before_any_request(textract):
    pdf = _scanned_pdf(3)

    with pytest.raises(ocr.OcrError, match="3 scanned pages; the limit is 2"):
        ocr.ocr_scanned_pages(pdf, extract_pages(pdf))

    textract.detect_document_text.assert_not_called()


def test_disabled_ocr_makes_no_request(textract, monkeypatch):
    monkeypatch.setattr(ocr.settings, "OCR_ENABLED", False)
    pdf = _scanned_pdf()

    assert ocr.ocr_scanned_pages(pdf, extract_pages(pdf)) == {}
    textract.detect_document_text.assert_not_called()


def test_missing_permission_gives_a_clear_error(textract):
    textract.detect_document_text.side_effect = ClientError(
        {"Error": {"Code": "AccessDeniedException", "Message": "arn:secret"}},
        "DetectDocumentText",
    )
    pdf = _scanned_pdf()

    with pytest.raises(ocr.OcrError, match="not enabled for this server"):
        ocr.ocr_scanned_pages(pdf, extract_pages(pdf))


async def test_summary_prompt_uses_ocr_text(monkeypatch):
    invoke = AsyncMock(return_value=MagicMock())
    llm = MagicMock()
    llm.with_structured_output.return_value = SimpleNamespace(ainvoke=invoke)
    monkeypatch.setattr(document_summaries, "llm", llm)

    await document_summaries.generate_synopsis_and_faqs(
        _scanned_pdf(), {1: "Recognised text"}
    )

    assert "Page 1:\nRecognised text" in invoke.await_args.args[0]
