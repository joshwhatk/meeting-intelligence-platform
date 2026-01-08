"""Database models and Pydantic schemas."""

from datetime import datetime
from typing import Optional, List
from sqlalchemy import Column, String, Integer, Float, Boolean, Text, ForeignKey, Index
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.types import JSON
from pydantic import BaseModel, Field, ConfigDict
import uuid

from app.models.database import Base


# ============================================================================
# SQLAlchemy Database Models
# ============================================================================


class Meeting(Base):
    """Meeting database model."""

    __tablename__ = "meetings"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String(255), nullable=False)
    agenda = Column(Text, nullable=True)
    status = Column(String(50), default="in_progress", nullable=False)
    started_at = Column(Float, nullable=True)  # Unix timestamp
    ended_at = Column(Float, nullable=True)  # Unix timestamp
    created_at = Column(Float, default=lambda: datetime.utcnow().timestamp(), nullable=False)

    # Relationships
    segments = relationship("TranscriptSegment", back_populates="meeting", cascade="all, delete-orphan")
    summaries = relationship("Summary", back_populates="meeting", cascade="all, delete-orphan")
    action_items = relationship("ActionItem", back_populates="meeting", cascade="all, delete-orphan")
    decisions = relationship("Decision", back_populates="meeting", cascade="all, delete-orphan")


class TranscriptSegment(Base):
    """Transcript segment database model."""

    __tablename__ = "transcript_segments"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    meeting_id = Column(String(36), ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False)
    chunk_index = Column(Integer, nullable=False)
    text = Column(Text, nullable=False)
    start_time = Column(Float, nullable=False)
    end_time = Column(Float, nullable=False)
    speaker_id = Column(String(100), nullable=True)  # Future: for diarization
    edited = Column(Boolean, default=False)
    edited_by = Column(String(36), nullable=True)  # Future: user ID
    edited_at = Column(Float, nullable=True)
    created_at = Column(Float, default=lambda: datetime.utcnow().timestamp(), nullable=False)

    # Relationships
    meeting = relationship("Meeting", back_populates="segments")

    # Indexes
    __table_args__ = (
        Index("idx_segments_meeting", "meeting_id", "chunk_index"),
    )


class Summary(Base):
    """Meeting summary database model."""

    __tablename__ = "summaries"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    meeting_id = Column(String(36), ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False)
    version = Column(Integer, nullable=False)
    bullets = Column(JSON, nullable=False)  # List[str]
    source_segment_ids = Column(JSON, nullable=True)  # List[str] - segment IDs used
    created_at = Column(Float, default=lambda: datetime.utcnow().timestamp(), nullable=False)

    # Relationships
    meeting = relationship("Meeting", back_populates="summaries")

    # Indexes
    __table_args__ = (
        Index("idx_summaries_meeting_version", "meeting_id", "version", unique=True),
    )


class ActionItem(Base):
    """Action item database model."""

    __tablename__ = "action_items"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    meeting_id = Column(String(36), ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False)
    description = Column(Text, nullable=False)
    owner = Column(String(255), nullable=True)
    due_date = Column(String(50), nullable=True)  # ISO date string
    status = Column(String(50), default="pending")  # pending, in_progress, done
    source_segment_id = Column(String(36), nullable=True)
    confidence = Column(Float, nullable=True)  # 0.0-1.0 confidence score
    created_at = Column(Float, default=lambda: datetime.utcnow().timestamp(), nullable=False)

    # Relationships
    meeting = relationship("Meeting", back_populates="action_items")

    # Indexes
    __table_args__ = (
        Index("idx_action_items_meeting", "meeting_id"),
    )


class Decision(Base):
    """Decision database model."""

    __tablename__ = "decisions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    meeting_id = Column(String(36), ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False)
    description = Column(Text, nullable=False)
    confidence = Column(Float, nullable=True)  # 0.0-1.0 confidence score
    source_segment_id = Column(String(36), nullable=True)
    created_at = Column(Float, default=lambda: datetime.utcnow().timestamp(), nullable=False)

    # Relationships
    meeting = relationship("Meeting", back_populates="decisions")

    # Indexes
    __table_args__ = (
        Index("idx_decisions_meeting", "meeting_id"),
    )


# ============================================================================
# Pydantic Schemas for API
# ============================================================================


class MeetingCreate(BaseModel):
    """Schema for creating a new meeting."""

    title: str = Field(..., min_length=1, max_length=255, description="Meeting title")
    agenda: Optional[str] = Field(None, description="Meeting agenda or objectives")


class MeetingUpdate(BaseModel):
    """Schema for updating a meeting."""

    title: Optional[str] = Field(None, min_length=1, max_length=255)
    agenda: Optional[str] = None
    status: Optional[str] = Field(None, pattern="^(in_progress|completed)$")
    started_at: Optional[float] = None
    ended_at: Optional[float] = None


class MeetingResponse(BaseModel):
    """Schema for meeting response."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    agenda: Optional[str]
    status: str
    started_at: Optional[float]
    ended_at: Optional[float]
    created_at: float


class TranscriptSegmentResponse(BaseModel):
    """Schema for transcript segment response."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    meeting_id: str
    chunk_index: int
    text: str
    start_time: float
    end_time: float
    speaker_id: Optional[str]
    edited: bool
    edited_at: Optional[float]
    created_at: float


class SummaryResponse(BaseModel):
    """Schema for summary response."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    meeting_id: str
    version: int
    bullets: List[str]
    created_at: float


class ActionItemResponse(BaseModel):
    """Schema for action item response."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    meeting_id: str
    description: str
    owner: Optional[str]
    due_date: Optional[str]
    status: str
    confidence: Optional[float]
    created_at: float


class DecisionResponse(BaseModel):
    """Schema for decision response."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    meeting_id: str
    description: str
    confidence: Optional[float]
    created_at: float


class MeetingDetailResponse(MeetingResponse):
    """Schema for detailed meeting response with relationships."""

    segments: List[TranscriptSegmentResponse] = []
    summaries: List[SummaryResponse] = []
    action_items: List[ActionItemResponse] = []
    decisions: List[DecisionResponse] = []
