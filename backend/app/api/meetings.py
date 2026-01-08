"""Meeting CRUD endpoints."""

from datetime import datetime
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.database import get_db
from app.models.schemas import (
    Meeting,
    MeetingCreate,
    MeetingUpdate,
    MeetingResponse,
    MeetingDetailResponse,
)

router = APIRouter(prefix="/meetings", tags=["Meetings"])


@router.post("", response_model=MeetingResponse, status_code=status.HTTP_201_CREATED)
async def create_meeting(
    meeting_data: MeetingCreate,
    db: AsyncSession = Depends(get_db),
) -> Meeting:
    """
    Create a new meeting.

    Args:
        meeting_data: Meeting creation data
        db: Database session

    Returns:
        Created meeting
    """
    meeting = Meeting(
        title=meeting_data.title,
        agenda=meeting_data.agenda,
        status="in_progress",
        started_at=datetime.utcnow().timestamp(),
    )

    db.add(meeting)
    await db.commit()
    await db.refresh(meeting)

    return meeting


@router.get("", response_model=List[MeetingResponse])
async def list_meetings(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
) -> List[Meeting]:
    """
    List all meetings with pagination.

    Args:
        skip: Number of records to skip
        limit: Maximum number of records to return
        db: Database session

    Returns:
        List of meetings
    """
    result = await db.execute(
        select(Meeting)
        .order_by(Meeting.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    meetings = result.scalars().all()
    return list(meetings)


@router.get("/{meeting_id}", response_model=MeetingResponse)
async def get_meeting(
    meeting_id: str,
    db: AsyncSession = Depends(get_db),
) -> Meeting:
    """
    Get a specific meeting by ID.

    Args:
        meeting_id: Meeting UUID
        db: Database session

    Returns:
        Meeting details

    Raises:
        HTTPException: If meeting not found
    """
    result = await db.execute(
        select(Meeting).where(Meeting.id == meeting_id)
    )
    meeting = result.scalar_one_or_none()

    if not meeting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Meeting with id {meeting_id} not found",
        )

    return meeting


@router.get("/{meeting_id}/detail", response_model=MeetingDetailResponse)
async def get_meeting_detail(
    meeting_id: str,
    db: AsyncSession = Depends(get_db),
) -> Meeting:
    """
    Get a specific meeting with all related data (segments, summaries, actions, decisions).

    Args:
        meeting_id: Meeting UUID
        db: Database session

    Returns:
        Detailed meeting information

    Raises:
        HTTPException: If meeting not found
    """
    result = await db.execute(
        select(Meeting)
        .where(Meeting.id == meeting_id)
        .options(
            selectinload(Meeting.segments),
            selectinload(Meeting.summaries),
            selectinload(Meeting.action_items),
            selectinload(Meeting.decisions),
        )
    )
    meeting = result.scalar_one_or_none()

    if not meeting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Meeting with id {meeting_id} not found",
        )

    return meeting


@router.patch("/{meeting_id}", response_model=MeetingResponse)
async def update_meeting(
    meeting_id: str,
    meeting_data: MeetingUpdate,
    db: AsyncSession = Depends(get_db),
) -> Meeting:
    """
    Update a meeting.

    Args:
        meeting_id: Meeting UUID
        meeting_data: Meeting update data
        db: Database session

    Returns:
        Updated meeting

    Raises:
        HTTPException: If meeting not found
    """
    result = await db.execute(
        select(Meeting).where(Meeting.id == meeting_id)
    )
    meeting = result.scalar_one_or_none()

    if not meeting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Meeting with id {meeting_id} not found",
        )

    # Update fields if provided
    update_data = meeting_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(meeting, field, value)

    await db.commit()
    await db.refresh(meeting)

    return meeting


@router.delete("/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_meeting(
    meeting_id: str,
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Delete a meeting and all related data.

    Args:
        meeting_id: Meeting UUID
        db: Database session

    Raises:
        HTTPException: If meeting not found
    """
    result = await db.execute(
        select(Meeting).where(Meeting.id == meeting_id)
    )
    meeting = result.scalar_one_or_none()

    if not meeting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Meeting with id {meeting_id} not found",
        )

    await db.delete(meeting)
    await db.commit()


@router.get("/{meeting_id}/transcript", response_model=List[MeetingDetailResponse])
async def get_meeting_transcript(
    meeting_id: str,
    db: AsyncSession = Depends(get_db),
):
    """
    Get all transcript segments for a meeting.

    Args:
        meeting_id: Meeting UUID
        db: Database session

    Returns:
        List of transcript segments ordered by chunk_index

    Raises:
        HTTPException: If meeting not found
    """
    # First check if meeting exists
    result = await db.execute(
        select(Meeting).where(Meeting.id == meeting_id)
    )
    meeting = result.scalar_one_or_none()

    if not meeting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Meeting with id {meeting_id} not found",
        )

    # Get all segments for this meeting
    from app.models.schemas import TranscriptSegment

    result = await db.execute(
        select(TranscriptSegment)
        .where(TranscriptSegment.meeting_id == meeting_id)
        .order_by(TranscriptSegment.chunk_index)
    )
    segments = result.scalars().all()

    return list(segments)
