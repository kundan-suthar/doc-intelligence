from fastapi import APIRouter, File, UploadFile, HTTPException, Depends,status
from app.features.documents.service import (
    read_validated_pdf, 
    upload_pdf, 
    get_pdf,
    get_pdf_file,
    get_all_pdf, 
    delete_document_by_id,
    FileDoesNotBelong,
    FileDoesNotExist,
    FileAlreadyExists,
    InvalidPdf,
)
from app.features.documents.repository import get_doc_status
from app.features.documents.storage import StorageError
from app.features.documents.schemas import DocumentListItem
from app.database import settings
from app.database import get_session
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Response

from app.features.auth.dependencies import get_current_user
from app.features.auth.models import User

import uuid

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/", status_code=201)
async def upload_doc(user: User = Depends(get_current_user),  session:AsyncSession=Depends(get_session), file: UploadFile = File(...)):
    """upload the document to s3 bucket"""
    try:

        file_data = await read_validated_pdf(file, settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024)
        res = await upload_pdf(file=file_data, user=user, session=session, filename=file.filename,mime_type=file.content_type, file_size=file.size )
        return {"id":res.id, "filename":file.filename, "content_type":file.content_type}
    except FileAlreadyExists as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc
    except InvalidPdf as exc:
            raise HTTPException(
                status_code=422,
                detail=str(exc),
            ) from exc

    
@router.get("/all")
async def get_all_documents(
    session:AsyncSession=Depends(get_session),
    user: User = Depends(get_current_user)
) -> list[DocumentListItem]:
    return await get_all_pdf(session=session, user_id=user.id)
    
@router.get("/{document_id}")
async def get_doc(
    document_id:uuid.UUID, 
    session:AsyncSession=Depends(get_session),
    user: User = Depends(get_current_user)
):
    """retrieve the document from s3 bucket"""
    try:
        pdf_url = await get_pdf(
            session=session,
            document_id=document_id,
            user_id=user.id,
        )
        return {"pdf_url": pdf_url}
    except FileDoesNotBelong as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except FileDoesNotExist as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get("/{document_id}/file", response_class=Response)
async def get_doc_file(
    document_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> Response:
    """Return the PDF itself, so the web app needs no access to the bucket."""
    try:
        content = await get_pdf_file(
            session=session,
            document_id=document_id,
            user_id=user.id,
        )
    except FileDoesNotBelong as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except FileDoesNotExist as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The PDF could not be loaded from storage",
        ) from exc
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Cache-Control": "private, no-store"},
    )


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def delete_doc(
    document_id:uuid.UUID,
    session:AsyncSession=Depends(get_session),
    user:User = Depends(get_current_user)
):
    try:
        await delete_document_by_id(
            session=session,
            document_id=document_id,
            user_id=user.id,
        )
    except FileDoesNotBelong as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except FileDoesNotExist as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)



@router.get(
    "/status/{document_id}",
)
async def doc_status(   
    document_id:uuid.UUID,
    session:AsyncSession=Depends(get_session),
    user:User = Depends(get_current_user)
    ):
    try:
        document = await get_doc_status(
                    session=session,
                    document_id=document_id,
                    user_id=user.id,
                )
        if document is None:
                raise HTTPException(
                    status_code=404,
                    detail="Document not found"
                )
    except:
        raise
    return document