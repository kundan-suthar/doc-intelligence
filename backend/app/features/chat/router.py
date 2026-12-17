from fastapi import APIRouter,  HTTPException, Depends,status

from app.features.auth.dependencies import get_current_user
from app.features.auth.models import User
from app.database import get_session
from sqlalchemy.ext.asyncio import AsyncSession
from app.features.chat.schema import StartChatRequest

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/start")
async def start_chat( payload: StartChatRequest,user: User = Depends(get_current_user),  session:AsyncSession=Depends(get_session)):
    # get the document by document id
    #
    return {
        "doc_id": payload.document_id,
        "user_id":user.id
    }