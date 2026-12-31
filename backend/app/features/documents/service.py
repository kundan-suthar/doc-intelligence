from fastapi import HTTPException, UploadFile, Depends
from app.features.auth.models import User
from app.features.documents.storage import s3
from app.features.documents.tasks import process_document
from io import BytesIO
from pypdf import PdfReader

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.documents.repository import create, get_doc_by_id, get_all_doc, delete_document, delete_document_conversations, get_existing_document, get_failed_document
from app.features.documents.models import Document, DocumentStatus
from app.features.documents.schemas import DocumentListItem
import uuid 
import hashlib
import logging
logger = logging.getLogger(__name__)

class FileDoesNotBelong(Exception):
    """Raised when document dont belong to current User"""

class FileDoesNotExist(Exception):
    """Raised when document dont belong to current User"""

class FileAlreadyExists(Exception):
    """Raised when document dont belong to current User"""

class InvalidPdf(ValueError):
    """Raised when an uploaded PDF cannot be processed"""

PDF_MAGIC = b"%PDF-"

async def calculate_file_hash(file:bytes) -> str:
    content = file
    sha256_hash = hashlib.sha256(content).hexdigest()
    return sha256_hash

def validate_pdf(file_data: bytes) -> int:
    try:
        reader = PdfReader(BytesIO(file_data), strict=True)
        # Counting the pages of an encrypted PDF fails, so check this first.
        if reader.is_encrypted:
            raise InvalidPdf("Encrypted PDFs are not supported")
        page_count = len(reader.pages)
    except InvalidPdf:
        raise
    except Exception as error:  # malformed files raise many exception types
        raise InvalidPdf("Invalid or corrupted PDF") from error

    if page_count == 0:
        raise InvalidPdf("PDF contains no pages")

    return page_count

async def read_validated_pdf(file: UploadFile, max_bytes: int) -> bytes:
    data = await file.read(max_bytes + 1)   # read one byte past the limit
    if not data:
        raise HTTPException(400, "Empty file")
    if len(data) > max_bytes:
        raise HTTPException(413, "File too large")
    
    if not data.startswith(PDF_MAGIC):
        raise HTTPException(415, "Only PDF files are allowed")
    return data

async def _delete_quietly(key: str) -> None:
    """Best-effort compensating action. Must never mask the original error."""
    try:
        await s3.delete(key)
    except Exception:
        logger.exception("Failed to clean up orphaned S3 object", extra={"key": key})
        

async def upload_pdf(
        file:bytes,  
        user:User, 
        session: AsyncSession,
        filename: str, 
        mime_type: str,
        file_size:int
        ) -> Document:
    key =  s3.build_key(user.id)
    sha_file = await calculate_file_hash(file=file)
    existing_document = await get_existing_document(
        session=session,
        user_id=user.id,
        sha256=sha_file,
    )
    if existing_document:
        raise FileAlreadyExists("this file already exists in knowledge base.")
    upload_attempted = False
    page_count = validate_pdf(file)
    # Reuse a failed copy: chunks it already saved don't have to be embedded again.
    doc = await get_failed_document(session=session, user_id=user.id, sha256=sha_file)
    if doc is not None:
        key = doc.storage_key
        doc.filename = filename
        doc.status = DocumentStatus.PENDING_UPLOAD.value
        doc.error_message = None
    else:
        doc = await create(
            session=session,
            user_id=user.id,
            filename=filename,
            storage_key=key,
            mime_type=mime_type,
            file_size=file_size,
            sha256=sha_file,
            page_count=page_count,
            status=DocumentStatus.PENDING_UPLOAD.value,
        )
    await session.commit()
    
    try:
        upload_attempted = True
        await s3.upload(key, file, 'application/pdf')
        
    except Exception as e:
        doc.status = DocumentStatus.FAILED.value
        doc.error_message = str(e)[:500]
        await session.commit()
        logger.exception("Document upload failed", extra={"key": key})
        await session.rollback()          
        if upload_attempted:
            await _delete_quietly(key)  
        raise Exception(500, "failed to upload document")
    doc.status = DocumentStatus.QUEUED.value
    await session.flush()
    await session.refresh(doc)
    await session.commit()
    process_document.delay(str(doc.id))
    return doc



async def get_pdf(
    session: AsyncSession,
    document_id: uuid.UUID,
    user_id: uuid.UUID,
) -> str:

    doc = await get_doc_by_id(session=session,doc_id=document_id)
    
    if doc is None:
        raise FileDoesNotExist("Document not found")
   
    if doc.user_id != user_id:
        raise FileDoesNotBelong("Document does not belong to this user")

    return await s3.get_doc_url(doc.storage_key)


async def get_pdf_file(
    session: AsyncSession,
    document_id: uuid.UUID,
    user_id: uuid.UUID,
) -> bytes:
    doc = await get_doc_by_id(session=session, doc_id=document_id)
    if doc is None:
        raise FileDoesNotExist("Document not found")
    if doc.user_id != user_id:
        raise FileDoesNotBelong("Document does not belong to this user")
    return await s3.get(doc.storage_key)




async def get_all_pdf(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> list[DocumentListItem]:
    docs = await get_all_doc(session=session, user_id=user_id)
    files: list[DocumentListItem] = []
    for doc in docs:
        file_url = await s3.get_doc_url(doc.storage_key)
        files.append(
            DocumentListItem(
                id=doc.id,
                filename=doc.filename,
                title=doc.title,
                status=doc.status,
                synopsis=doc.synopsis,
                faqs=doc.faqs,
                page_count=doc.page_count,
                created_at=doc.created_at,
                pdf_url=file_url,
            )
        )
    return files

async def delete_document_by_id(
    session: AsyncSession,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
) -> None:

    doc = await get_doc_by_id(session=session,doc_id=document_id)
   
    if doc is None:
        raise FileDoesNotExist("Document not found")

    if doc.user_id != user_id:
        raise FileDoesNotBelong("Document does not belong to this user")

        
    try:

        await s3.delete(doc.storage_key)
        await delete_document_conversations(
            session=session,
            doc_id=document_id,
            user_id=user_id,
        )
        deleted = await delete_document(
            session=session,
            doc_id=document_id,
            user_id=user_id,
        )
        if not deleted:
            raise FileDoesNotExist("Document not found")

        await session.commit()
    except Exception:
        logger.exception("Document deletion failed", extra={"key": doc.storage_key})
        await session.rollback()
        raise
