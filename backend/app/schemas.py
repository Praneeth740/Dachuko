
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# Incoming data: registration
class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


# Incoming data: login
class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


# Outgoing data: public user information
class UserResponse(BaseModel):
    id: UUID
    email: EmailStr
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# Outgoing data: access token
class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    
# Incoming data: create a document
class DocumentCreate(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


# Outgoing data: document information
class DocumentResponse(BaseModel):
    id: UUID
    original_url: str
    title: str | None
    status: str
    error_code: str | None
    error_message: str | None
    attempts: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)