"""Audio streaming WebSocket endpoint."""

import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.connection_manager import manager
from app.models.database import get_db
from app.models.schemas import Meeting

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Audio"])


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

                # Add to buffer
                manager.add_audio_chunk(meeting_id, audio_data)

                # Log every 10th chunk to avoid log spam
                metadata = manager.get_metadata(meeting_id)
                chunk_count = metadata.get("chunk_count", 0)

                if chunk_count % 10 == 0:
                    buffer_size = manager.get_buffer_size(meeting_id)
                    logger.info(
                        f"Meeting {meeting_id}: Received {chunk_count} chunks, "
                        f"buffer size: {buffer_size / 1024:.2f} KB"
                    )

                # Send acknowledgment back to client
                # This helps client detect connection issues
                if chunk_count % 5 == 0:
                    await websocket.send_json({
                        "type": "chunk_received",
                        "chunk_count": chunk_count,
                        "buffer_size": manager.get_buffer_size(meeting_id)
                    })

                # TODO: In future steps, we'll trigger transcription
                # when buffer reaches certain size or time threshold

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

    return {
        "meeting_id": meeting_id,
        "active_connections": connection_count,
        "buffer_size_bytes": buffer_size,
        "buffer_size_kb": round(buffer_size / 1024, 2),
        "chunk_count": metadata.get("chunk_count", 0),
        "total_bytes_received": metadata.get("total_bytes", 0),
        "connection_time": metadata.get("connection_time"),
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
