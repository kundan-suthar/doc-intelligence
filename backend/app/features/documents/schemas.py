import uuid
from datetime import datetime


from pydantic import BaseModel, ConfigDict, EmailStr, Field




class DocumentRead(BaseModel):
    """Public user fields returned by the API."""

    model_config = ConfigDict(from_attributes=True)
    
    pdf_file: bytes


class DocumentSummary(BaseModel):
    synopsis: str = Field(
        description="A concise 200 word summary of the document."
    )

    faqs: list[str] = Field(
        description="Three important questions based on the document."
    )
    title: str = Field(
        description="Create a title for converstation based on given document."
    )

class DocumentListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    title: str
    status: str
    synopsis: str
    faqs: list[str]
    page_count: int | None
    created_at: datetime
    pdf_url: str


class DocumentStatus(BaseModel):
    status:str = Field(
        description="status for particular document entry"
    )
    synopsis: str = Field(
        description="A concise 200 word summary of the document."
    )

    faqs: list[str] = Field(
        description="Three important questions based on the document."
    )
