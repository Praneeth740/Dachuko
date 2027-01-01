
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


class InstagramCapture(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    title: str | None = Field(default=None, max_length=500)
    text: str = Field(min_length=1, max_length=25000)
    author: str | None = Field(default=None, max_length=200)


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
    source_platform: str
    content_type: str
    source_metadata: dict

    model_config = ConfigDict(from_attributes=True)

class SearchResult(BaseModel):
    document_id: UUID
    title: str | None
    url: str
    chunk_index: int
    snippet: str
    similarity: float
    start_seconds: float | None = None
    end_seconds: float | None = None
    timestamp_url: str | None = None

class KeywordSearchResult(BaseModel):
    document_id: UUID
    title: str | None
    url: str
    chunk_index: int
    snippet: str
    relevance: float
    start_seconds: float | None = None
    end_seconds: float | None = None
    timestamp_url: str | None = None

class HybridSearchResult(BaseModel):
    document_id: UUID
    title: str | None
    url: str
    chunk_index: int
    snippet: str
    rrf_score: float
    start_seconds: float | None = None
    end_seconds: float | None = None
    timestamp_url: str | None = None

class DocumentSearchResult(BaseModel):
    document_id: UUID
    title: str | None
    url: str
    source_platform: str
    content_type: str
    rrf_score: float
    matched_passages_count: int
    best_match_snippet: str
    best_match_start_seconds: float | None = None
    timestamp_url: str | None = None
    best_match_modality: str
    best_match_extraction_method: str | None = None


class DocumentMatchResult(BaseModel):
    document_id: UUID
    title: str | None
    url: str
    chunk_index: int
    snippet: str
    rrf_score: float
    modality: str
    extraction_method: str | None = None
    start_seconds: float | None = None
    end_seconds: float | None = None
    timestamp_url: str | None = None
    
class DocumentContentResponse(BaseModel):
    id: UUID
    title: str | None
    original_url: str
    status: str
    content: str | None

    model_config = ConfigDict(from_attributes=True)

# Incoming data: create a collection
class CollectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)


# Outgoing data: collection information
class CollectionResponse(BaseModel):
    id: UUID
    name: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class CollectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class CollectionResponse(BaseModel):
    id: UUID
    name: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CollectionDocumentCreate(BaseModel):
    document_id: UUID
