import uuid


from pydantic import BaseModel, ConfigDict, EmailStr, Field




class DocumentRead(BaseModel):
    """Public user fields returned by the API."""

    model_config = ConfigDict(from_attributes=True)
    
    pdf_file: bytes



