from app.celery_app import celery_app
from uuid import UUID
from app.features.documents.repository import get_doc_by_id, create_doc_chunk, delete_duplicate_chunk
from app.core.worker_database import WorkerSessionLocal
import time
import asyncio
import io
from pypdf import PdfReader
from app.features.documents.storage import S3Storage
from app.database import settings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document
from langchain_aws import BedrockEmbeddings
import app.features.auth.models
from app.features.documents.models import DocumentChunk




embeddings = BedrockEmbeddings(
    model_id="amazon.titan-embed-text-v2:0",
    region_name="ap-south-1",
    model_kwargs={
        "dimensions": 1024,
        "normalize": True,
    }
)

s3 = S3Storage(
    bucket=settings.S3_BUCKET_NAME,
    region=settings.S3_REGION,
    access_key=settings.S3_ACCESS_KEY,
    secret_key=settings.S3_SECRET_KEY,
)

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

        documents.extend(
            splitter.split_documents([document])
        )

    return documents

@celery_app.task
def process_document(
    doc_id:str
    ):
    #fetch document from s3 using doc_id
    #using langchain to load the pdf - chunk it to tokens - chunk to be converted in vectors- vectors to be stored in vector db
    asyncio.run(process_document_workflow(doc_id=doc_id))
    return "it was success..................."

def extract_pages(pdf_bytes: bytes, doc_id: str) -> list[tuple[int, str]]:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    info = reader.metadata

    pdf_metadata = {
        "title": info.title if info else None,
        "author": info.author if info else None,
        "subject": info.subject if info else None,
        "keywords": info.get("/Keywords") if info else None,
        "creator": info.creator if info else None,
        "producer": info.producer if info else None,
        "creation_date": (
            info.creation_date.isoformat()
            if info and info.creation_date else None
        ),
        "modification_date": (
            info.modification_date.isoformat()
            if info and info.modification_date else None
        ),
        "page_count": len(reader.pages),
    }
    print("pdf metadata....................",pdf_metadata)
 
    return [(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]
    


async def process_document_workflow(doc_id:str):
    async with WorkerSessionLocal() as session:
        try:
            doc = await get_doc_by_id(session=session,doc_id=doc_id)
            if doc is None:
                raise ValueError(f"Document not found: {doc_id}")
            print(" printintg from the task.............")
            print(doc.storage_key)
            pdf_bytes = await s3.get(doc.storage_key)
            page_list = await asyncio.to_thread(extract_pages, pdf_bytes, doc_id)
            chunked_text = await asyncio.to_thread(create_chunks, page_list)
            texts = [chunk.page_content for chunk in chunked_text]
            vectors = await embeddings.aembed_documents(texts)

            
            doc.status = "processing"
            doc.error_message = None
            await session.commit()
            document_chunks = []
            await delete_duplicate_chunk(doc_id=doc_id, session=session)
            for index, (chunk, vector) in enumerate(zip(chunked_text, vectors)):

                document_chunk = DocumentChunk(
                    document_id=doc_id,
                    chunk_index=index + 1,
                    page_number=chunk.metadata["page_number"],
                    content=chunk.page_content,
                    embedding=vector,
                    chunk_metadata=chunk.metadata,
                )

                document_chunks.append(document_chunk)

            session.add_all(document_chunks)
            # Mark document processing as completed
            doc.status = "available"
            await session.commit()

        except Exception as e:
            await session.rollback()

            doc = await get_doc_by_id(session=session, doc_id=doc_id)

            if doc:
                doc.status = "failed"
                doc.error_message = str(e)[:2000]
                await session.commit()

            raise
        
        
    