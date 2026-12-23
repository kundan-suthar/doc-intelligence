import asyncio
from uuid import UUID

# Ensure User metadata is registered before worker code loads Document.
from app.features.auth import models as _auth_models
from app.core.worker_database import WorkerSessionLocal
from app.features.documents.ingestion.chunking import create_chunks
from app.features.documents.ingestion.embeddings import embeddings
from app.features.documents.ingestion.pdf import extract_pages
from app.features.documents.ingestion.document_summaries import generate_synopsis_and_faqs
from app.features.documents.repository import (
    create_doc_chunk,
    delete_duplicate_chunk,
    get_doc_by_id,
)
from app.features.documents.models import DocumentStatus
from app.features.documents.storage import s3

async def process_document_workflow(doc_id: str):
    document_id = UUID(doc_id)
    async with WorkerSessionLocal() as session:
        try:
            # doc = await get_doc_by_id(session=session, doc_id=document_id)
            # if doc is None:
            #     raise ValueError(f"Document not found: {doc_id}")
            # pdf_bytes = await s3.get(doc.storage_key)
            # data = await generate_synopsis_and_faqs(pdf_bytes)
            # page_list = await asyncio.to_thread(extract_pages, pdf_bytes)
            # chunked_text = await asyncio.to_thread(create_chunks, page_list)
            # texts = [chunk.page_content for chunk in chunked_text]
            # vectors = await embeddings.aembed_documents(texts)

            # doc.status = DocumentStatus.PROCESSING.value
            # doc.error_message = None
            # doc.synopsis = data["synopsis"]
            # doc.faqs = data["faqs"]
            # doc.title = data["title"]
            # await session.commit()
            # await delete_duplicate_chunk(doc_id=document_id, session=session)
            # for index, (chunk, vector) in enumerate(zip(chunked_text, vectors)):
            #     await create_doc_chunk(
            #         doc_id=document_id,
            #         chunk_index=index + 1,
            #         page_number=chunk.metadata["page_number"],
            #         content=chunk.page_content,
            #         embedding=vector,
            #         chunk_metadata=chunk.metadata,
            #         session=session,
            #     )

            # doc.status = DocumentStatus.AVAILABLE.value
            # await session.commit()
            doc = await get_doc_by_id(session=session, doc_id=document_id)
            if doc is None:
                raise ValueError(f"Document not found: {doc_id}")

            # mark PROCESSING before the slow work
            doc.status = DocumentStatus.PROCESSING.value
            doc.error_message = None
            await session.commit()

            pdf_bytes = await s3.get(doc.storage_key)
            data = await generate_synopsis_and_faqs(pdf_bytes)
            items = await asyncio.to_thread(extract_pages, pdf_bytes)
            chunks = await asyncio.to_thread(create_chunks, items)
            if not chunks:
                raise ValueError("No extractable text (scanned PDF?)")

            # pop embed_text so it isn't stored in chunk_metadata
            texts = [c.metadata.pop("embed_text", c.page_content) for c in chunks]
            vectors = await embeddings.aembed_documents(texts)

            doc.synopsis = data["synopsis"]
            doc.faqs = data["faqs"]
            doc.title = data["title"]

            await delete_duplicate_chunk(doc_id=document_id, session=session)
            for index, (chunk, vector) in enumerate(zip(chunks, vectors), start=1):
                await create_doc_chunk(
                    doc_id=document_id,
                    chunk_index=index,
                    page_number=chunk.metadata["page_number"],
                    content=chunk.page_content,
                    embedding=vector,
                    chunk_metadata=chunk.metadata,
                    session=session,
                )

            doc.status = DocumentStatus.AVAILABLE.value
            await session.commit()

        except Exception as e:
            await session.rollback()

            doc = await get_doc_by_id(session=session, doc_id=document_id)

            if doc:
                doc.status = DocumentStatus.FAILED.value
                doc.error_message = str(e)[:2000]
                await session.commit()

            raise
