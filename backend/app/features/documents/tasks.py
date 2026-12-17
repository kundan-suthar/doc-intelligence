import asyncio

from app.celery_app import celery_app
from app.features.documents.ingestion.pipeline import process_document_workflow


@celery_app.task
def process_document(doc_id: str):
    asyncio.run(process_document_workflow(doc_id=doc_id))
    return "it was success..................."
