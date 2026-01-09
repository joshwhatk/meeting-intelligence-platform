"""Server-Sent Events (SSE) endpoint for real-time updates."""

import asyncio
import logging
from typing import Dict, AsyncGenerator
from fastapi import APIRouter, HTTPException, status
from sse_starlette.sse import EventSourceResponse
import json

logger = logging.getLogger(__name__)

router = APIRouter(tags=["SSE"])


class EventBroadcaster:
    """
    Manages SSE event queues for multiple meetings.

    Each meeting can have multiple connected clients.
    Events are broadcast to all clients connected to a meeting.
    """

    def __init__(self):
        """Initialize the event broadcaster."""
        # meeting_id -> list of asyncio.Queue
        self.meeting_queues: Dict[str, list[asyncio.Queue]] = {}
        logger.info("EventBroadcaster initialized")

    def add_client(self, meeting_id: str) -> asyncio.Queue:
        """
        Add a client queue for a meeting.

        Args:
            meeting_id: Meeting UUID

        Returns:
            asyncio.Queue for this client
        """
        if meeting_id not in self.meeting_queues:
            self.meeting_queues[meeting_id] = []

        queue = asyncio.Queue(maxsize=100)
        self.meeting_queues[meeting_id].append(queue)

        client_count = len(self.meeting_queues[meeting_id])
        logger.info(f"Client connected to meeting {meeting_id}. Total clients: {client_count}")

        return queue

    def remove_client(self, meeting_id: str, queue: asyncio.Queue):
        """
        Remove a client queue when disconnected.

        Args:
            meeting_id: Meeting UUID
            queue: The queue to remove
        """
        if meeting_id in self.meeting_queues:
            if queue in self.meeting_queues[meeting_id]:
                self.meeting_queues[meeting_id].remove(queue)

            # Clean up empty meeting queue lists
            if not self.meeting_queues[meeting_id]:
                del self.meeting_queues[meeting_id]
                logger.info(f"No more clients for meeting {meeting_id}, cleaned up")
            else:
                client_count = len(self.meeting_queues[meeting_id])
                logger.info(
                    f"Client disconnected from meeting {meeting_id}. "
                    f"Remaining clients: {client_count}"
                )

    async def broadcast(self, meeting_id: str, event_type: str, data: dict):
        """
        Broadcast an event to all clients connected to a meeting.

        Args:
            meeting_id: Meeting UUID
            event_type: Type of event (transcript, summary, action_item, decision)
            data: Event data as dictionary
        """
        if meeting_id not in self.meeting_queues:
            logger.debug(f"No clients connected to meeting {meeting_id}, skipping broadcast")
            return

        event = {
            "type": event_type,
            "data": data
        }

        # Broadcast to all clients
        queues = self.meeting_queues[meeting_id].copy()  # Copy to avoid modification during iteration
        for queue in queues:
            try:
                # Non-blocking put - if queue is full, skip
                queue.put_nowait(event)
            except asyncio.QueueFull:
                logger.warning(
                    f"Queue full for meeting {meeting_id}, "
                    f"dropping {event_type} event"
                )

        logger.info(
            f"Broadcast {event_type} event to {len(queues)} client(s) "
            f"for meeting {meeting_id}"
        )

    def get_active_meetings(self) -> list[str]:
        """
        Get list of meetings with active SSE connections.

        Returns:
            List of meeting IDs
        """
        return list(self.meeting_queues.keys())

    def get_client_count(self, meeting_id: str) -> int:
        """
        Get number of connected clients for a meeting.

        Args:
            meeting_id: Meeting UUID

        Returns:
            Number of connected clients
        """
        return len(self.meeting_queues.get(meeting_id, []))


# Global event broadcaster instance
event_broadcaster = EventBroadcaster()


async def event_generator(meeting_id: str) -> AsyncGenerator:
    """
    Generate SSE events for a meeting.

    Args:
        meeting_id: Meeting UUID

    Yields:
        SSE events as dictionaries
    """
    queue = event_broadcaster.add_client(meeting_id)

    try:
        # Send initial connection event
        yield {
            "event": "connected",
            "data": json.dumps({
                "meeting_id": meeting_id,
                "message": "SSE connection established"
            })
        }

        # Stream events from the queue
        while True:
            try:
                # Wait for events with timeout to allow periodic checks
                event = await asyncio.wait_for(queue.get(), timeout=30.0)

                # Send the event
                yield {
                    "event": event["type"],
                    "data": json.dumps(event["data"])
                }

            except asyncio.TimeoutError:
                # Send keepalive comment every 30 seconds
                yield {
                    "comment": "keepalive"
                }

    except asyncio.CancelledError:
        logger.info(f"SSE connection cancelled for meeting {meeting_id}")
        raise
    finally:
        # Clean up on disconnect
        event_broadcaster.remove_client(meeting_id, queue)


@router.get("/stream/{meeting_id}")
async def stream_events(meeting_id: str):
    """
    SSE endpoint for real-time meeting updates.

    Streams events for:
    - transcript: New transcript segments
    - summary: Updated meeting summary
    - action_item: New action items
    - decision: New decisions

    Args:
        meeting_id: Meeting UUID

    Returns:
        EventSourceResponse streaming events

    Example:
        ```javascript
        const eventSource = new EventSource('/stream/{meeting_id}');

        eventSource.addEventListener('transcript', (event) => {
            const data = JSON.parse(event.data);
            console.log('New transcript:', data);
        });

        eventSource.addEventListener('summary', (event) => {
            const data = JSON.parse(event.data);
            console.log('Updated summary:', data);
        });
        ```
    """
    logger.info(f"SSE connection request for meeting {meeting_id}")

    # Note: We don't validate meeting exists here to avoid blocking
    # The client will simply not receive events if the meeting doesn't exist

    return EventSourceResponse(
        event_generator(meeting_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        }
    )


@router.get("/stream/{meeting_id}/status")
async def stream_status(meeting_id: str):
    """
    Get SSE connection status for a meeting.

    Args:
        meeting_id: Meeting UUID

    Returns:
        Status information
    """
    client_count = event_broadcaster.get_client_count(meeting_id)

    return {
        "meeting_id": meeting_id,
        "connected_clients": client_count,
        "has_active_connections": client_count > 0
    }


@router.get("/stream/active")
async def list_active_streams():
    """
    List all meetings with active SSE connections.

    Returns:
        List of meetings with connection counts
    """
    active_meetings = event_broadcaster.get_active_meetings()

    streams = [
        {
            "meeting_id": meeting_id,
            "connected_clients": event_broadcaster.get_client_count(meeting_id)
        }
        for meeting_id in active_meetings
    ]

    return {
        "active_stream_count": len(streams),
        "streams": streams
    }
