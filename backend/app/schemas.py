from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---------- Chat ----------
class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class ChatResponse(BaseModel):
    answer: str
    questions_left_today: int


# ---------- Quiz attempts ----------
Difficulty = Literal["easy", "medium", "hard"]


class QuizAttemptCreate(BaseModel):
    topic: str = Field(min_length=1, max_length=100)
    difficulty: Difficulty
    score: int = Field(ge=0)
    total: int = Field(ge=1, le=50)


class QuizAttempt(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    topic: str
    difficulty: Difficulty
    score: int
    total: int
    percentage: float
    created_at: datetime


# ---------- Documents ----------
class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    size_bytes: int
    page_count: int
    chunk_count: int
    created_at: datetime


class ChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chunk_index: int
    page_number: int
    content: str


class SearchResultOut(BaseModel):
    document_id: int
    filename: str
    page_number: int
    chunk_index: int
    content: str
    score: float  # 1 = same meaning, 0 = unrelated


# ---------- Users ----------
class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
