import asyncio
import logging
from uuid import UUID

# Ensure User metadata is registered before worker code loads Document.
from app.features.auth import models as _auth_models
from app.core.config import settings
from app.core.worker_database import WorkerSessionLocal
from app.features.documents.ingestion.chunking import (
    create_chunks,
    resolve_text_strategy,
)
from app.features.documents.ingestion.embeddings import PacedEmbedder
from app.features.documents.ingestion.ocr import ocr_scanned_pages
from app.features.documents.ingestion.pdf import extract_pages
from app.features.documents.ingestion.profiling import profile_document
from app.features.documents.ingestion.classification import (
    DocumentType,
    classify_document,
)
from app.features.documents.ingestion.strategies import select_chunking_strategy
from app.features.documents.ingestion.document_summaries import generate_synopsis_and_faqs
from app.features.documents.repository import (
    create_doc_chunk,
    delete_chunks,
    get_doc_by_id,
    get_saved_chunks,
)
from app.features.documents.models import DocumentStatus
from app.features.documents.storage import s3

logger = logging.getLogger(__name__)

# Chunks embedded between saves; a failure loses at most this many.
SAVE_EVERY = 100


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
            items = await asyncio.to_thread(extract_pages, pdf_bytes)
            ocr_text = await asyncio.to_thread(ocr_scanned_pages, pdf_bytes, items)
            profile = profile_document(
                items,
                filename=doc.filename,
                mime_type=doc.mime_type,
                page_count=doc.page_count,
            )
            classification = classify_document(profile, items)
            strategy_config = select_chunking_strategy(profile, classification)
            text_strategy = resolve_text_strategy(strategy_config)

            logger.info(
                "Document profile created",
                extra={
                    "document_format": profile.document_format,
                    "page_count": profile.page_count,
                    "character_count": profile.character_count,
                    "heading_count": profile.heading_count,
                    "table_count": profile.table_count,
                    "has_scanned_pages": profile.has_scanned_pages,
                    "has_repetitive_records": profile.has_repetitive_records,
                    "extraction_reliable": profile.extraction_reliable,
                },
            )
            logger.info(
                "Document classified",
                extra={
                    "document_type": classification.document_type.value,
                    "classification_confidence": classification.confidence,
                    "classification_reasons": list(classification.reasons),
                },
            )
            logger.info(
                "Chunking strategy selected",
                extra={
                    "recommended_strategies": [
                        strategy.value
                        for strategy in strategy_config.recommended_strategies
                    ],
                    "fallback_strategy": strategy_config.fallback_strategy.value,
                    "used_fallback": strategy_config.used_fallback,
                    "text_strategy": text_strategy.value,
                    "requires_ocr": strategy_config.requires_ocr,
                },
            )

            # Reject unreadable documents before paying for any model call.
            if (
                not settings.OCR_ENABLED
                and classification.document_type == DocumentType.SCANNED_DOCUMENT
            ):
                raise ValueError(
                    "This PDF appears to be scanned images without readable text. "
                    "Text recognition is turned off."
                )

            chunks = await asyncio.to_thread(
                create_chunks,
                items,
                strategy_config,
            )
            if not chunks:
                raise ValueError("No extractable text found in this PDF")

            if not doc.title:  # already there when continuing a failed attempt
                data = await generate_synopsis_and_faqs(pdf_bytes, ocr_text)
                doc.synopsis = data["synopsis"]
                doc.faqs = data["faqs"]
                doc.title = data["title"]
                await session.commit()

            # pop embed_text so it isn't stored in chunk_metadata
            texts = [c.metadata.pop("embed_text", c.page_content) for c in chunks]
            numbered = list(enumerate(zip(chunks, texts), start=1))

            # Keep what an earlier attempt saved, unless the text now differs.
            saved = await get_saved_chunks(document_id, session)
            done = {
                index
                for index, (chunk, _) in numbered
                if saved.get(index) == chunk.page_content
            }
            await delete_chunks(document_id, list(saved.keys() - done), session)
            await session.commit()

            todo = [entry for entry in numbered if entry[0] not in done]
            logger.info("Embedding %d chunks, %d already saved", len(todo), len(done))
            embedder = PacedEmbedder(settings.EMBEDDING_CALLS_PER_MINUTE)
            for start in range(0, len(todo), SAVE_EVERY):
                batch = todo[start : start + SAVE_EVERY]
                vectors = await embedder.embed([text for _, (_, text) in batch])
                for (index, (chunk, _)), vector in zip(batch, vectors):
                    await create_doc_chunk(
                        doc_id=document_id,
                        chunk_index=index,
                        page_number=chunk.metadata["page_number"],
                        content=chunk.page_content,
                        embedding=vector,
                        chunk_metadata=chunk.metadata,
                        session=session,
                    )
                await session.commit()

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
