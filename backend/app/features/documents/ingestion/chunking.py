from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


def create_chunks(pages: list[tuple[int, str]]) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=150,
        separators=["\n\n", "\n", " ", ""],
        add_start_index=True,
    )

    documents = []

    for page_number, content in pages:
        if not content.strip():
            continue

        document = Document(
            page_content=content,
            metadata={
                "page_number": page_number,
            },
        )

        documents.extend(splitter.split_documents([document]))

    return documents
