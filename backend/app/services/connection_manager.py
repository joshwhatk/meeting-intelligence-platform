"""WebSocket connection manager for audio streaming."""

import logging
from typing import Dict, List
from fastapi import WebSocket
from datetime import datetime

logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    Manages active WebSocket connections and audio buffers for meetings.
    """

    def __init__(self):
        """Initialize connection manager."""
        # Active WebSocket connections: {meeting_id: [WebSocket, ...]}
        self.active_connections: Dict[str, List[WebSocket]] = {}

        # Audio buffers: {meeting_id: bytearray}
        self.audio_buffers: Dict[str, bytearray] = {}

        # Connection metadata: {meeting_id: {connection_time, chunk_count}}
        self.connection_metadata: Dict[str, Dict] = {}

        logger.info("ConnectionManager initialized")

    async def connect(self, meeting_id: str, websocket: WebSocket) -> None:
        """
        Accept and register a new WebSocket connection.

        Args:
            meeting_id: Meeting UUID
            websocket: WebSocket connection
        """
        await websocket.accept()

        # Initialize data structures for this meeting if needed
        if meeting_id not in self.active_connections:
            self.active_connections[meeting_id] = []
            self.audio_buffers[meeting_id] = bytearray()
            self.connection_metadata[meeting_id] = {
                "connection_time": datetime.utcnow().timestamp(),
                "chunk_count": 0,
                "total_bytes": 0,
            }

        self.active_connections[meeting_id].append(websocket)

        logger.info(
            f"Client connected to meeting {meeting_id}. "
            f"Total connections: {len(self.active_connections[meeting_id])}"
        )

    def disconnect(self, meeting_id: str, websocket: WebSocket) -> None:
        """
        Unregister a WebSocket connection.

        Args:
            meeting_id: Meeting UUID
            websocket: WebSocket connection
        """
        if meeting_id in self.active_connections:
            if websocket in self.active_connections[meeting_id]:
                self.active_connections[meeting_id].remove(websocket)

                logger.info(
                    f"Client disconnected from meeting {meeting_id}. "
                    f"Remaining connections: {len(self.active_connections[meeting_id])}"
                )

                # Clean up if no more connections for this meeting
                if not self.active_connections[meeting_id]:
                    self._cleanup_meeting(meeting_id)

    def _cleanup_meeting(self, meeting_id: str) -> None:
        """
        Clean up all data structures for a meeting with no active connections.

        Args:
            meeting_id: Meeting UUID
        """
        # Log final statistics before cleanup
        if meeting_id in self.connection_metadata:
            metadata = self.connection_metadata[meeting_id]
            logger.info(
                f"Cleaning up meeting {meeting_id}. "
                f"Total chunks received: {metadata['chunk_count']}, "
                f"Total bytes: {metadata['total_bytes']}"
            )

        # Remove from all tracking structures
        self.active_connections.pop(meeting_id, None)
        self.audio_buffers.pop(meeting_id, None)
        self.connection_metadata.pop(meeting_id, None)

        logger.info(f"Meeting {meeting_id} data structures cleaned up")

    def add_audio_chunk(self, meeting_id: str, audio_data: bytes) -> None:
        """
        Add audio chunk to the buffer for a meeting.

        Args:
            meeting_id: Meeting UUID
            audio_data: Binary audio data
        """
        if meeting_id not in self.audio_buffers:
            logger.warning(
                f"Received audio for meeting {meeting_id} with no active connection. "
                f"Initializing buffer."
            )
            self.audio_buffers[meeting_id] = bytearray()
            self.connection_metadata[meeting_id] = {
                "connection_time": datetime.utcnow().timestamp(),
                "chunk_count": 0,
                "total_bytes": 0,
            }

        # Append to buffer
        self.audio_buffers[meeting_id].extend(audio_data)

        # Update metadata
        self.connection_metadata[meeting_id]["chunk_count"] += 1
        self.connection_metadata[meeting_id]["total_bytes"] += len(audio_data)

        logger.debug(
            f"Meeting {meeting_id}: Received chunk {self.connection_metadata[meeting_id]['chunk_count']} "
            f"({len(audio_data)} bytes). Total buffer: {len(self.audio_buffers[meeting_id])} bytes"
        )

    def get_audio_buffer(self, meeting_id: str) -> bytearray:
        """
        Get the current audio buffer for a meeting.

        Args:
            meeting_id: Meeting UUID

        Returns:
            Audio buffer as bytearray
        """
        return self.audio_buffers.get(meeting_id, bytearray())

    def clear_audio_buffer(self, meeting_id: str) -> int:
        """
        Clear the audio buffer for a meeting and return the size that was cleared.

        Args:
            meeting_id: Meeting UUID

        Returns:
            Size of buffer that was cleared in bytes
        """
        if meeting_id in self.audio_buffers:
            buffer_size = len(self.audio_buffers[meeting_id])
            self.audio_buffers[meeting_id] = bytearray()
            logger.debug(f"Cleared audio buffer for meeting {meeting_id} ({buffer_size} bytes)")
            return buffer_size
        return 0

    def get_buffer_size(self, meeting_id: str) -> int:
        """
        Get the current size of the audio buffer for a meeting.

        Args:
            meeting_id: Meeting UUID

        Returns:
            Buffer size in bytes
        """
        return len(self.audio_buffers.get(meeting_id, bytearray()))

    def get_connection_count(self, meeting_id: str) -> int:
        """
        Get the number of active connections for a meeting.

        Args:
            meeting_id: Meeting UUID

        Returns:
            Number of active connections
        """
        return len(self.active_connections.get(meeting_id, []))

    def get_metadata(self, meeting_id: str) -> Dict:
        """
        Get metadata for a meeting's audio session.

        Args:
            meeting_id: Meeting UUID

        Returns:
            Dictionary with connection metadata
        """
        return self.connection_metadata.get(meeting_id, {})

    def get_all_active_meetings(self) -> List[str]:
        """
        Get list of all meeting IDs with active connections.

        Returns:
            List of meeting IDs
        """
        return list(self.active_connections.keys())


# Global connection manager instance
manager = ConnectionManager()
