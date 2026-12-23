from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


def create_chunks(pages: list[dict]) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=150,
        separators=["\n\n", "\n", " ", ""],
        add_start_index=True,
    )

    documents = []

    for item in pages:
        page_number = item["page"]
        content = item["content"]
        if not content.strip():
            continue

        metadata = {"page_number": page_number}
        if item["type"] == "table":
            metadata.update(
                {
                    "type": "table",
                    "table_index": item["table_index"],
                    "row_index": item["row_index"],
                    "section_title": item["section_title"],
                    "employee_group": item["employee_group"],
                    "column_headers": item["column_headers"],
                    "embed_text": item.get("embed_text", content),
                }
            )
            documents.append(Document(page_content=content, metadata=metadata))
            continue

        document = Document(page_content=content, metadata=metadata)
        documents.extend(splitter.split_documents([document]))

    return documents
