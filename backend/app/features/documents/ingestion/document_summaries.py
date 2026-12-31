import io
from pypdf import PdfReader
from botocore.config import Config
from langchain_aws import ChatBedrockConverse

from app.core.config import settings
from app.features.documents.schemas import DocumentSummary

llm = ChatBedrockConverse(
    model="apac.amazon.nova-pro-v1:0",
    region_name="ap-south-1",
    aws_access_key_id=settings.S3_ACCESS_KEY,
    aws_secret_access_key=settings.S3_SECRET_KEY,
    temperature=0.2,
    max_tokens=1000,
    config=Config(
        connect_timeout=settings.LLM_CONNECT_TIMEOUT_SECONDS,
        read_timeout=settings.LLM_READ_TIMEOUT_SECONDS,
    ),
)






async def generate_synopsis_and_faqs(
    pdf_bytes: bytes,
    ocr_text: dict[int, str] | None = None,
):
    """Summarise the PDF, using ocr_text (by page number) for scanned pages."""
    ocr_text = ocr_text or {}
    reader = PdfReader(io.BytesIO(pdf_bytes))

    total_pages = len(reader.pages)

    if total_pages <= 10:
        selected_pages = range(total_pages)
    else:
        selected_pages = sorted(set([
            0, 1, 2,
            total_pages // 4,
            total_pages // 2,
            (3 * total_pages) // 4,
            total_pages - 2,
            total_pages - 1
        ]))

    extracted_text = []

    for page_num in selected_pages:
        text = (
            ocr_text.get(page_num + 1)
            or reader.pages[page_num].extract_text()
            or ""
        )

        extracted_text.append(
            f"Page {page_num + 1}:\n{text}"
        )

    document_text = "\n\n".join(extracted_text)

    prompt = f"""
    Generate a concise synopsis and FAQs for this document.

    Requirements:
    - Explain what the document is about.
    - Identify its main purpose.
    - Highlight important topics.
    - Keep synopsis between 100-150 words.
    - Generate exactly 3 relevant FAQs.
    - FAQs must be based only on the document.
    - Do not invent information.
    - Create a title for conversation based on given Document.
    - keep title length in 3 to 5 words.

    Document:
    {document_text}
    """
    
    structured_llm = llm.with_structured_output(DocumentSummary)

    response = await structured_llm.ainvoke(prompt)

    return response.model_dump()