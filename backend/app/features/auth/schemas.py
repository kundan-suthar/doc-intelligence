import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserCreate(BaseModel):
    """Validated input for creating a user account."""

    email: EmailStr
    password: str = Field(min_length=8)


class UserRead(BaseModel):
    """Public user fields returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    is_active: bool
    created_at: datetime
    updated_at: datetime


class Token(BaseModel):
    """OAuth2 bearer access token response."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"