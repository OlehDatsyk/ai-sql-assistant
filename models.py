"""
models.py
Pydantic request/response schemas and SQLAlchemy ORM models for the AI SQL Assistant.
"""

from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, Field
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean
from sqlalchemy.orm import declarative_base

Base = declarative_base()


# ---------------------------------------------------------------------------
# SQLAlchemy ORM Models
# ---------------------------------------------------------------------------

class QueryHistory(Base):
    """Stores every SQL operation performed by a user (generate / explain / optimize / etc.)."""
    __tablename__ = "query_history"

    id = Column(Integer, primary_key=True, index=True)
    operation = Column(String(50), nullable=False)          # generate | explain | optimize | validate | format | convert
    natural_language = Column(Text, nullable=True)
    input_sql = Column(Text, nullable=True)
    output_sql = Column(Text, nullable=True)
    dialect = Column(String(30), default="sqlite")
    explanation = Column(Text, nullable=True)
    engine_used = Column(String(30), default="rule-based")  # rule-based | openai | anthropic | gemini
    created_at = Column(DateTime, default=datetime.utcnow)


class Template(Base):
    """Reusable SQL query templates / library entries."""
    __tablename__ = "templates"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(150), nullable=False)
    category = Column(String(50), nullable=False)   # e-commerce, hr, finance, etc.
    description = Column(Text, nullable=True)
    sql_query = Column(Text, nullable=False)
    dialect = Column(String(30), default="sqlite")
    is_builtin = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Lesson(Base):
    """AI Tutor lesson content, cached for reuse."""
    __tablename__ = "lessons"

    id = Column(Integer, primary_key=True, index=True)
    topic = Column(String(100), nullable=False, unique=True)
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    difficulty = Column(String(20), default="beginner")
    created_at = Column(DateTime, default=datetime.utcnow)


class UserPreference(Base):
    """Simple single-tenant key/value preference store (theme, default dialect, etc.)."""
    __tablename__ = "user_preferences"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(100), nullable=False, unique=True)
    value = Column(String(255), nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------

class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=3, description="Natural language description of the desired query")
    dialect: str = Field("sqlite", description="Target SQL dialect")
    schema_context: Optional[str] = Field(None, description="Optional table/column context to ground generation")


class GenerateResponse(BaseModel):
    sql: str
    explanation: str
    dialect: str
    engine_used: str
    confidence: float


class ExplainRequest(BaseModel):
    sql: str = Field(..., min_length=3)
    dialect: str = Field("sqlite")


class ExplainResponse(BaseModel):
    summary: str
    breakdown: List[dict]
    dialect: str
    engine_used: str


class OptimizeRequest(BaseModel):
    sql: str = Field(..., min_length=3)
    dialect: str = Field("sqlite")


class OptimizeResponse(BaseModel):
    original_sql: str
    optimized_sql: str
    suggestions: List[dict]
    complexity_score: int
    dialect: str


class ValidateRequest(BaseModel):
    sql: str = Field(..., min_length=1)
    dialect: str = Field("sqlite")


class ValidateResponse(BaseModel):
    is_valid: bool
    errors: List[dict]
    warnings: List[dict]
    risk_level: str


class FormatRequest(BaseModel):
    sql: str = Field(..., min_length=1)
    dialect: str = Field("sqlite")


class FormatResponse(BaseModel):
    formatted_sql: str


class ConvertRequest(BaseModel):
    sql: str = Field(..., min_length=1)
    source_dialect: str = Field("sqlite")
    target_dialect: str = Field("postgresql")


class ConvertResponse(BaseModel):
    converted_sql: str
    notes: List[str]


class PlaygroundRunRequest(BaseModel):
    sql: str = Field(..., min_length=1)


class PlaygroundRunResponse(BaseModel):
    columns: List[str]
    rows: List[List[Optional[str]]]
    row_count: int
    execution_time_ms: float
    message: Optional[str] = None


class PlaygroundResetResponse(BaseModel):
    message: str


class HistoryItem(BaseModel):
    id: int
    operation: str
    natural_language: Optional[str]
    input_sql: Optional[str]
    output_sql: Optional[str]
    dialect: str
    engine_used: str
    created_at: datetime

    class Config:
        from_attributes = True


class TemplateItem(BaseModel):
    id: int
    title: str
    category: str
    description: Optional[str]
    sql_query: str
    dialect: str

    class Config:
        from_attributes = True


class LessonRequest(BaseModel):
    topic: str = Field(..., description="Topic key, e.g. 'joins', 'indexes', 'window_functions'")


class LessonResponse(BaseModel):
    topic: str
    title: str
    content: str
    difficulty: str
    engine_used: str


class SettingsUpdateRequest(BaseModel):
    key: str
    value: str


class HealthResponse(BaseModel):
    status: str
    version: str
    database: str
    ai_configured: bool
    timestamp: datetime
