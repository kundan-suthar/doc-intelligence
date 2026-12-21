import uuid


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
