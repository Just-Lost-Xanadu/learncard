from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import SecretStr, BaseModel, ConfigDict, EmailStr, Field, model_validator

Mode = Literal["exam", "defense", "understand", "glossary", "template", "import", "extract"]


# ---------------------------------------------------------------- 认证
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=64)
    nickname: str | None = Field(default=None, max_length=64)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    expires_in: int


class DeepSeekIn(BaseModel):
    api_key: SecretStr


class UserOut(BaseModel):
    is_guest: bool
    guest_expires_at: datetime | None
    model_enabled: bool = False
    personal_key: bool = False
    id: int
    email: str
    nickname: str | None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------- 资料
class DocumentOut(BaseModel):
    id: int
    deck_id: int | None
    preview: bool
    attempt: int
    card_limit: int | None
    filename: str
    file_type: str
    mode: str
    status: str
    char_count: int
    chunk_count: int
    card_count: int
    error_msg: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class UploadOut(BaseModel):
    document_id: int
    task_id: str


# ---------------------------------------------------------------- 卡片
class CardOut(BaseModel):
    id: int
    document_id: int
    source_chunk_id: int | None
    kind: str
    question: str
    answer: str
    paused: bool
    favorite: bool
    edited_by_user: bool
    interval_days: int
    next_review_at: datetime | None

    model_config = {"from_attributes": True}


class CardPatch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    @model_validator(mode="after")
    def require_update(self):
        if self.question is None and self.answer is None:
            raise ValueError("请填写问题或答案")
        return self

    question: str | None = Field(default=None, min_length=1)
    answer: str | None = Field(default=None, min_length=1)


class SourceOut(BaseModel):
    chunk_id: int
    content: str
    char_start: int
    char_end: int
    before: str
    after: str


class ChunkOut(BaseModel):
    id: int
    idx: int
    content: str
    char_start: int
    char_end: int
    is_table: bool

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------- 复习
class ReviewNextOut(BaseModel):
    cards: list[CardOut]
    due_total: int


class ReviewSubmitIn(BaseModel):
    card_id: int
    rating: int = Field(ge=0, le=5)


class ReviewSubmitOut(BaseModel):
    card_id: int
    interval_days: int
    next_review_at: datetime


# ---------------------------------------------------------------- 统计
class DailyPoint(BaseModel):
    date: str
    reviewed: int


class StatsOut(BaseModel):
    total_cards: int
    due_today: int
    mastered: int
    streak_days: int
    daily: list[DailyPoint]
    heatmap: list[DailyPoint]
    daily_goal: int
    unseen: int
    learning: int
    consolidating: int


class DeckIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)


class DeckOut(DeckIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class MoveIn(BaseModel):
    deck_id: int | None


class PositionIn(BaseModel):
    chunk_id: int


class RecentOut(PositionIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    filename: str
    idx: int
    chunk_count: int
    card_count: int
    viewed_at: datetime


class NewCard(PositionIn):
    model_config = ConfigDict(str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=1000)
    answer: str = Field(min_length=1, max_length=10000)


class GoalIn(BaseModel):
    daily_goal: int = Field(ge=1, le=500)


class Enrollment(BaseModel):
    card_ids: list[int] = Field(min_length=1, max_length=3000)
    active: bool


class Favorite(BaseModel):
    favorite: bool
