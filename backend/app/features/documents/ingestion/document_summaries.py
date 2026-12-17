import io
from pypdf import PdfReader
from langchain_aws import ChatBedrockConverse

llm = ChatBedrockConverse(
    model="apac.amazon.nova-lite-v1:0",
    region_name="ap-south-1",
    temperature=0.2,
    max_tokens=1000
)


from pydantic import BaseModel, Field

class DocumentSummary(BaseModel):
    synopsis: str = Field(
        description="A concise 200 word summary of the document."
    )

    faqs: list[str] = Field(
        description="Three important questions based on the document."
    )





async def generate_synopsis_and_faqs(pdf_bytes):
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
        text = reader.pages[page_num].extract_text() or ""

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

    Document:
    {document_text}
    """
    
    structured_llm = llm.with_structured_output(DocumentSummary)

    response = await structured_llm.ainvoke(prompt)

    return response.model_dump()