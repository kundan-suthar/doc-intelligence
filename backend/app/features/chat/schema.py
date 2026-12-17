from pydantic import BaseModel

class StartChatRequest(BaseModel):
    document_id: str
