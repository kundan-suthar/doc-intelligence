"""Read scanned PDF pages with Amazon Textract, which charges per page."""

import io
import logging
from collections import Counter

import boto3
import pdfplumber
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings

logger = logging.getLogger(__name__)

RENDER_DPI = 200
# Keeps unusually large pages within Textract's size limits.
MAX_IMAGE_SIDE = 3500
# A page with any image and almost no text, or one mostly covered by an image
# with little more than a header, is treated as scanned. Scans that already
# have a text layer are left alone so they are not paid for again.
MIN_TEXT_WITH_IMAGE = 40
MIN_TEXT_WITH_FULL_PAGE_IMAGE = 200
FULL_PAGE_IMAGE_COVERAGE = 0.5

textract = boto3.client(
    "textract",
    region_name="ap-south-1",
    aws_access_key_id=settings.S3_ACCESS_KEY,
    aws_secret_access_key=settings.S3_SECRET_KEY,
    config=Config(
        connect_timeout=settings.OCR_CONNECT_TIMEOUT_SECONDS,
        read_timeout=settings.OCR_READ_TIMEOUT_SECONDS,
        # Textract's default request rate is low, so back off when throttled.
        retries={"mode": "adaptive", "total_max_attempts": 8},
    ),
)


class OcrError(Exception):
    """Scanned pages could not be read. The message is safe to show to users."""


def find_pages_to_ocr(items: list[dict]) -> list[int]:
    text_length: Counter[int] = Counter()
    for item in items:
        text_length[item["page"]] += len(item["content"].strip())

    pages = []
    for item in items:
        if item["type"] != "text" or not item.get("image_count"):
            continue
        minimum_text = (
            MIN_TEXT_WITH_FULL_PAGE_IMAGE
            if item.get("image_coverage", 0.0) >= FULL_PAGE_IMAGE_COVERAGE
            else MIN_TEXT_WITH_IMAGE
        )
        if text_length[item["page"]] < minimum_text:
            pages.append(item["page"])
    return pages


def _render_page(page) -> bytes:
    longest_side = max(float(page.width), float(page.height))
    resolution = min(RENDER_DPI, MAX_IMAGE_SIDE * 72 / longest_side)
    output = io.BytesIO()
    image = page.to_image(resolution=resolution).original.convert("L")
    image.save(output, format="JPEG", quality=90)
    return output.getvalue()


def _read_image(image: bytes) -> str:
    try:
        response = textract.detect_document_text(Document={"Bytes": image})
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code")
        logger.exception("Textract request failed", extra={"provider_error_code": code})
        if code == "AccessDeniedException":
            raise OcrError(
                "Scanned pages could not be read: text recognition is not "
                "enabled for this server."
            ) from error
        raise OcrError("Scanned pages could not be read. Please try again.") from error
    except BotoCoreError as error:
        logger.exception("Textract request failed")
        raise OcrError("Scanned pages could not be read. Please try again.") from error

    return "\n".join(
        block["Text"] for block in response["Blocks"] if block["BlockType"] == "LINE"
    )


def ocr_scanned_pages(pdf_bytes: bytes, items: list[dict]) -> dict[int, str]:
    """Fill in the text of scanned pages in items; return that text by page."""
    if not settings.OCR_ENABLED:
        return {}
    pages = find_pages_to_ocr(items)
    if not pages:
        return {}
    if len(pages) > settings.OCR_MAX_PAGES:
        raise OcrError(
            f"This PDF has {len(pages)} scanned pages; "
            f"the limit is {settings.OCR_MAX_PAGES}."
        )

    logger.info("Reading scanned pages", extra={"ocr_page_count": len(pages)})
    recognized: dict[int, str] = {}
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page_number in pages:
            page = pdf.pages[page_number - 1]
            recognized[page_number] = _read_image(_render_page(page))
            page.close()

    for item in items:
        if item["type"] == "text" and item["page"] in recognized:
            item["ocr_applied"] = True
            # Keep any embedded text if recognition found less than it.
            if len(recognized[item["page"]]) > len(item["content"].strip()):
                item["content"] = recognized[item["page"]]
    return recognized
