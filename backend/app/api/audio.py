"""Audio streaming WebSocket endpoint."""

import asyncio
import logging
import uuid
from datetime import datetime
from typing import List, Dict
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException, status, Depends
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.connection_manager import manager
from app.services.vad import vad_processor
from app.services.transcription import transcription_service
from app.services.summarization import summarization_service
from app.services.extraction import extraction_service
from app.api.sse import event_broadcaster
from app.models.database import get_db, AsyncSessionLocal
from app.models.schemas import Meeting, TranscriptSegment, Summary, ActionItem, Decision

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Audio"])


async def process_transcription(
    meeting_id: str,
    chunk_data: bytes,
    chunk_index: int,
    audio_format: str = "webm"
) -> None:
    """
    Process audio chunk through transcription service and store in database.

    This runs as a background task to avoid blocking the WebSocket.

    Args:
        meeting_id: Meeting UUID
        chunk_data: Binary audio data
        chunk_index: Index of this chunk in the meeting
        audio_format: Audio format (webm, wav, etc.)
    """
    try:
        logger.info(
            f"Starting transcription for meeting {meeting_id}, chunk {chunk_index} "
            f"({len(chunk_data)} bytes)"
        )

        # Transcribe the audio chunk
        result = await transcription_service.transcribe_chunk(
            chunk_data=chunk_data,
            chunk_index=chunk_index,
            meeting_id=meeting_id,
            audio_format=audio_format
        )

        # Store transcript segments in database
        async with AsyncSessionLocal() as session:
            try:
                # Update meeting status to in_progress if not already
                stmt = update(Meeting).where(
                    Meeting.id == meeting_id,
                    Meeting.status != "completed"
                ).values(
                    status="in_progress",
                    started_at=datetime.utcnow().timestamp()
                )
                await session.execute(stmt)

                # Store each transcript segment
                for segment in result.get("segments", []):
                    transcript_segment = TranscriptSegment(
                        id=str(uuid.uuid4()),
                        meeting_id=meeting_id,
                        chunk_index=chunk_index,
                        text=segment.get("text", "").strip(),
                        start_time=segment.get("start", 0.0),
                        end_time=segment.get("end", 0.0),
                        speaker_id=None,  # Speaker diarization in future
                        edited=False
                    )
                    session.add(transcript_segment)

                # If no segments, store the full text as one segment
                if not result.get("segments") and result.get("text"):
                    transcript_segment = TranscriptSegment(
                        id=str(uuid.uuid4()),
                        meeting_id=meeting_id,
                        chunk_index=chunk_index,
                        text=result["text"].strip(),
                        start_time=0.0,
                        end_time=result.get("duration", 0.0),
                        speaker_id=None,
                        edited=False
                    )
                    session.add(transcript_segment)

                await session.commit()

                segment_count = len(result.get("segments", [])) or (1 if result.get("text") else 0)
                logger.info(
                    f"Transcription stored for meeting {meeting_id}, chunk {chunk_index}: "
                    f"{segment_count} segment(s), \"{result.get('text', '')[:100]}...\""
                )

                # Broadcast transcript event via SSE
                await event_broadcaster.broadcast(
                    meeting_id=meeting_id,
                    event_type="transcript",
                    data={
                        "chunk_index": chunk_index,
                        "text": result.get("text", ""),
                        "segments": result.get("segments", []),
                        "duration": result.get("duration", 0.0)
                    }
                )

                # Trigger summary update after successful transcription
                await _update_summary(session, meeting_id)

            except Exception as db_error:
                await session.rollback()
                logger.error(
                    f"Database error storing transcription for meeting {meeting_id}, "
                    f"chunk {chunk_index}: {db_error}"
                )
                raise

    except Exception as e:
        logger.error(
            f"Failed to transcribe meeting {meeting_id}, chunk {chunk_index}: {e}"
        )
        # Don't raise - we don't want to crash the WebSocket connection


async def _update_summary(session: AsyncSession, meeting_id: str) -> None:
    """
    Update meeting summary with latest transcripts.

    Args:
        session: Database session
        meeting_id: Meeting UUID
    """
    try:
        # Get meeting details
        meeting_result = await session.execute(
            select(Meeting).where(Meeting.id == meeting_id)
        )
        meeting = meeting_result.scalar_one_or_none()

        if not meeting:
            logger.warning(f"Meeting {meeting_id} not found for summary update")
            return

        # Get all transcript segments
        segments_result = await session.execute(
            select(TranscriptSegment)
            .where(TranscriptSegment.meeting_id == meeting_id)
            .order_by(TranscriptSegment.chunk_index)
        )
        segments = segments_result.scalars().all()

        if not segments:
            logger.debug(f"No transcripts yet for meeting {meeting_id}, skipping summary")
            return

        # Get current summary (latest version)
        summary_result = await session.execute(
            select(Summary)
            .where(Summary.meeting_id == meeting_id)
            .order_by(Summary.version.desc())
        )
        current_summary_obj = summary_result.scalar_one_or_none()
        current_bullets = current_summary_obj.bullets if current_summary_obj else None

        # Prepare transcript segments for summarization
        segment_dicts = [
            {
                "chunk_index": seg.chunk_index,
                "text": seg.text,
                "start_time": seg.start_time,
                "end_time": seg.end_time,
            }
            for seg in segments
        ]

        # Prepare meeting context
        meeting_context = {
            "title": meeting.title,
            "agenda": meeting.agenda,
        }

        logger.info(
            f"Generating summary for meeting {meeting_id}: "
            f"{len(segments)} segments, current_version={current_summary_obj.version if current_summary_obj else 0}"
        )

        # Generate summary
        summary_result = await summarization_service.summarize_meeting(
            meeting_id=meeting_id,
            transcript_segments=segment_dicts,
            current_summary=current_bullets,
            meeting_context=meeting_context
        )

        # Store new summary version
        new_version = (current_summary_obj.version + 1) if current_summary_obj else 1
        source_segment_ids = [seg.id for seg in segments]

        new_summary = Summary(
            id=str(uuid.uuid4()),
            meeting_id=meeting_id,
            version=new_version,
            bullets=summary_result["bullets"],
            source_segment_ids=source_segment_ids,
            created_at=datetime.utcnow().timestamp()
        )
        session.add(new_summary)
        await session.commit()

        logger.info(
            f"Summary updated for meeting {meeting_id}: "
            f"version {new_version}, {len(summary_result['bullets'])} bullets"
        )
        logger.debug(f"Summary bullets: {summary_result['bullets']}")

        # Broadcast summary event via SSE
        await event_broadcaster.broadcast(
            meeting_id=meeting_id,
            event_type="summary",
            data={
                "version": new_version,
                "bullets": summary_result["bullets"]
            }
        )

        # Extract action items and decisions after summary
        await _extract_items(session, meeting_id, segment_dicts, meeting_context)

    except Exception as e:
        logger.error(f"Failed to update summary for meeting {meeting_id}: {e}")
        # Don't raise - summary failure shouldn't block transcription


async def _extract_items(
    session: AsyncSession,
    meeting_id: str,
    transcript_segments: List[Dict],
    meeting_context: Dict
) -> None:
    """
    Extract action items and decisions from transcripts.

    Args:
        session: Database session
        meeting_id: Meeting UUID
        transcript_segments: List of transcript segment dicts
        meeting_context: Meeting metadata
    """
    try:
        logger.info(f"Extracting action items and decisions for meeting {meeting_id}")

        # Extract from transcripts
        extraction_result = await extraction_service.extract_from_meeting(
            meeting_id=meeting_id,
            transcript_segments=transcript_segments,
            meeting_context=meeting_context
        )

        # Store action items
        for item_data in extraction_result.get("action_items", []):
            action_item = ActionItem(
                id=str(uuid.uuid4()),
                meeting_id=meeting_id,
                description=item_data["description"],
                owner=item_data.get("owner"),
                due_date=item_data.get("due_date"),
                status="pending",
                confidence=item_data.get("confidence", 0.8),
                source_segment_ids=extraction_result.get("source_segment_ids", []),
                created_at=datetime.utcnow().timestamp()
            )
            session.add(action_item)

        # Store decisions
        for decision_data in extraction_result.get("decisions", []):
            decision = Decision(
                id=str(uuid.uuid4()),
                meeting_id=meeting_id,
                description=decision_data["description"],
                confidence=decision_data.get("confidence", 0.8),
                source_segment_ids=extraction_result.get("source_segment_ids", []),
                created_at=datetime.utcnow().timestamp()
            )
            session.add(decision)

        await session.commit()

        action_items_data = extraction_result.get("action_items", [])
        decisions_data = extraction_result.get("decisions", [])

        logger.info(
            f"Extraction complete for meeting {meeting_id}: "
            f"{len(action_items_data)} action items, "
            f"{len(decisions_data)} decisions"
        )

        # Broadcast action items via SSE
        for item_data in action_items_data:
            await event_broadcaster.broadcast(
                meeting_id=meeting_id,
                event_type="action_item",
                data=item_data
            )

        # Broadcast decisions via SSE
        for decision_data in decisions_data:
            await event_broadcaster.broadcast(
                meeting_id=meeting_id,
                event_type="decision",
                data=decision_data
            )

    except Exception as e:
        logger.error(f"Failed to extract items for meeting {meeting_id}: {e}")
        # Don't raise - extraction failure shouldn't block other processing


@router.websocket("/ws/audio/{meeting_id}")
async def audio_websocket(meeting_id: str, websocket: WebSocket):
    """
    WebSocket endpoint for streaming audio data from client.

    This endpoint receives binary audio chunks from the client's microphone
    and accumulates them in a buffer for processing.

    Args:
        meeting_id: Meeting UUID
        websocket: WebSocket connection

    Protocol:
        - Client connects with meeting_id
        - Client sends binary audio data in chunks (typically 1-second intervals)
        - Server accumulates audio in buffer
        - Server processes audio chunks when buffer reaches threshold
        - Connection remains open until client disconnects or meeting ends
    """
    # First, verify the meeting exists
    # We need to do this before accepting the WebSocket connection
    # Note: For prototype, we'll accept first and check after
    # In production, you might want to validate before accepting

    await manager.connect(meeting_id, websocket)
    vad_processor.initialize_meeting(meeting_id)
    logger.info(f"WebSocket connection established for meeting {meeting_id}")

    try:
        # Send initial acknowledgment
        await websocket.send_json({
            "type": "connection_established",
            "meeting_id": meeting_id,
            "message": "Audio streaming started"
        })

        # Main loop: receive audio data
        while True:
            try:
                # Receive binary audio data
                audio_data = await websocket.receive_bytes()

                # Add to connection manager buffer
                manager.add_audio_chunk(meeting_id, audio_data)

                # Process through VAD to get complete chunks
                complete_chunks = await vad_processor.process_chunk(meeting_id, audio_data)

                # If we have complete chunks ready, transcribe them
                if complete_chunks:
                    vad_stats = vad_processor.get_statistics(meeting_id)
                    chunk_index = vad_stats.get("chunk_count", 0)

                    logger.info(
                        f"Meeting {meeting_id}: {len(complete_chunks)} audio chunk(s) ready for transcription"
                    )

                    # Spawn transcription tasks in background (non-blocking)
                    for i, chunk_data in enumerate(complete_chunks):
                        # Calculate correct chunk index for this chunk
                        current_chunk_index = chunk_index - len(complete_chunks) + i + 1

                        # Spawn as background task
                        asyncio.create_task(
                            process_transcription(
                                meeting_id=meeting_id,
                                chunk_data=chunk_data,
                                chunk_index=current_chunk_index,
                                audio_format="webm"
                            )
                        )

                        logger.debug(
                            f"Spawned transcription task for meeting {meeting_id}, "
                            f"chunk {current_chunk_index}"
                        )

                # Log every 10th chunk to avoid log spam
                metadata = manager.get_metadata(meeting_id)
                chunk_count = metadata.get("chunk_count", 0)

                if chunk_count % 10 == 0:
                    vad_stats = vad_processor.get_statistics(meeting_id)
                    logger.info(
                        f"Meeting {meeting_id}: Received {chunk_count} network chunks, "
                        f"VAD processed {vad_stats.get('chunk_count', 0)} complete chunks, "
                        f"buffer: {vad_stats.get('current_buffer_duration', 0):.1f}s"
                    )

                # Send acknowledgment back to client
                # This helps client detect connection issues
                if chunk_count % 5 == 0:
                    vad_stats = vad_processor.get_statistics(meeting_id)
                    await websocket.send_json({
                        "type": "chunk_received",
                        "chunk_count": chunk_count,
                        "buffer_size": manager.get_buffer_size(meeting_id),
                        "vad_chunks_ready": vad_stats.get("chunk_count", 0),
                        "vad_buffer_duration": round(vad_stats.get("current_buffer_duration", 0), 1)
                    })

            except WebSocketDisconnect:
                logger.info(f"Client disconnected from meeting {meeting_id}")
                break
            except Exception as e:
                logger.error(f"Error processing audio chunk for meeting {meeting_id}: {e}")
                # Send error message to client
                try:
                    await websocket.send_json({
                        "type": "error",
                        "message": str(e)
                    })
                except:
                    pass
                break

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected during setup for meeting {meeting_id}")
    except Exception as e:
        logger.error(f"Unexpected error in audio websocket for meeting {meeting_id}: {e}")
    finally:
        # Finalize VAD processing - get any remaining audio
        remaining_audio = await vad_processor.finalize_meeting(meeting_id)
        if remaining_audio:
            vad_stats = vad_processor.get_statistics(meeting_id)
            final_chunk_index = vad_stats.get("chunk_count", 0) + 1

            logger.info(
                f"Meeting {meeting_id}: Final audio chunk available ({len(remaining_audio)} bytes)"
            )

            # Transcribe final chunk (blocking - we're closing anyway)
            try:
                await process_transcription(
                    meeting_id=meeting_id,
                    chunk_data=remaining_audio,
                    chunk_index=final_chunk_index,
                    audio_format="webm"
                )
                logger.info(f"Final chunk transcribed for meeting {meeting_id}")
            except Exception as e:
                logger.error(f"Failed to transcribe final chunk for meeting {meeting_id}: {e}")

        # Clean up connection
        manager.disconnect(meeting_id, websocket)

        # Log final statistics
        metadata = manager.get_metadata(meeting_id)
        if metadata:
            logger.info(
                f"Meeting {meeting_id} WebSocket closed. "
                f"Total chunks: {metadata.get('chunk_count', 0)}, "
                f"Total bytes: {metadata.get('total_bytes', 0)}"
            )


@router.get("/audio/stats/{meeting_id}")
async def get_audio_stats(meeting_id: str):
    """
    Get audio streaming statistics for a meeting.

    Args:
        meeting_id: Meeting UUID

    Returns:
        Statistics about audio streaming session
    """
    if meeting_id not in manager.get_all_active_meetings():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No active audio session for meeting {meeting_id}"
        )

    metadata = manager.get_metadata(meeting_id)
    buffer_size = manager.get_buffer_size(meeting_id)
    connection_count = manager.get_connection_count(meeting_id)
    vad_stats = vad_processor.get_statistics(meeting_id)

    return {
        "meeting_id": meeting_id,
        "active_connections": connection_count,
        "buffer_size_bytes": buffer_size,
        "buffer_size_kb": round(buffer_size / 1024, 2),
        "chunk_count": metadata.get("chunk_count", 0),
        "total_bytes_received": metadata.get("total_bytes", 0),
        "connection_time": metadata.get("connection_time"),
        "vad": {
            "processed_chunks": vad_stats.get("chunk_count", 0),
            "total_duration_seconds": round(vad_stats.get("total_duration_seconds", 0), 1),
            "current_buffer_duration": round(vad_stats.get("current_buffer_duration", 0), 1),
            "current_buffer_size": vad_stats.get("current_buffer_size", 0),
        }
    }


@router.get("/audio/active")
async def get_active_sessions():
    """
    Get list of all meetings with active audio sessions.

    Returns:
        List of active meeting IDs with their statistics
    """
    active_meetings = manager.get_all_active_meetings()

    sessions = []
    for meeting_id in active_meetings:
        metadata = manager.get_metadata(meeting_id)
        sessions.append({
            "meeting_id": meeting_id,
            "active_connections": manager.get_connection_count(meeting_id),
            "buffer_size_bytes": manager.get_buffer_size(meeting_id),
            "chunk_count": metadata.get("chunk_count", 0),
            "connection_time": metadata.get("connection_time"),
        })

    return {
        "active_session_count": len(sessions),
        "sessions": sessions
    }


@router.post("/audio/clear/{meeting_id}")
async def clear_audio_buffer(meeting_id: str):
    """
    Manually clear the audio buffer for a meeting.

    Useful for testing or recovery scenarios.

    Args:
        meeting_id: Meeting UUID

    Returns:
        Size of buffer that was cleared
    """
    if meeting_id not in manager.get_all_active_meetings():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No active audio session for meeting {meeting_id}"
        )

    cleared_bytes = manager.clear_audio_buffer(meeting_id)

    logger.info(f"Manually cleared audio buffer for meeting {meeting_id} ({cleared_bytes} bytes)")

    return {
        "meeting_id": meeting_id,
        "cleared_bytes": cleared_bytes,
        "cleared_kb": round(cleared_bytes / 1024, 2),
        "message": "Audio buffer cleared successfully"
    }
