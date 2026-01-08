"""Voice Activity Detection and audio chunk assembly."""

import logging
from typing import List, Dict, Optional
from datetime import datetime
from app.config import settings
from app.services.audio_utils import converter

logger = logging.getLogger(__name__)


class VADProcessor:
    """
    Voice Activity Detection processor with chunk assembly.

    For MVP, this uses a simplified time-based chunking approach.
    Future versions can integrate ML-based VAD (Silero, Pyannote, etc.)
    """

    def __init__(self):
        """Initialize VAD processor with configuration from settings."""
        # Chunk size configuration (in bytes, approximate)
        # Assuming 16kHz mono, 16-bit: ~32KB/second
        self.min_chunk_duration = settings.min_chunk_duration_seconds  # 3 seconds
        self.max_chunk_duration = settings.max_chunk_duration_seconds  # 45 seconds

        # Estimated bytes per second (16kHz mono 16-bit WAV)
        # Sample rate: 16000 Hz
        # Bits per sample: 16
        # Channels: 1
        # Bytes per second = 16000 * 16 / 8 * 1 = 32000 bytes/sec
        self.bytes_per_second = settings.audio_sample_rate * 2  # 16-bit = 2 bytes per sample

        self.min_chunk_bytes = int(self.min_chunk_duration * self.bytes_per_second)
        self.max_chunk_bytes = int(self.max_chunk_duration * self.bytes_per_second)

        # Per-meeting state tracking
        self.meeting_states: Dict[str, Dict] = {}

        logger.info(
            f"VADProcessor initialized: "
            f"min_duration={self.min_chunk_duration}s ({self.min_chunk_bytes} bytes), "
            f"max_duration={self.max_chunk_duration}s ({self.max_chunk_bytes} bytes)"
        )

    def initialize_meeting(self, meeting_id: str) -> None:
        """
        Initialize state tracking for a new meeting.

        Args:
            meeting_id: Meeting UUID
        """
        self.meeting_states[meeting_id] = {
            "buffer": bytearray(),
            "chunk_count": 0,
            "last_chunk_time": datetime.utcnow().timestamp(),
            "total_processed_bytes": 0,
            "total_duration_seconds": 0.0,
        }
        logger.info(f"Initialized VAD state for meeting {meeting_id}")

    def cleanup_meeting(self, meeting_id: str) -> None:
        """
        Clean up state for a meeting.

        Args:
            meeting_id: Meeting UUID
        """
        if meeting_id in self.meeting_states:
            state = self.meeting_states[meeting_id]
            logger.info(
                f"Cleaning up VAD state for meeting {meeting_id}: "
                f"{state['chunk_count']} chunks processed, "
                f"{state['total_duration_seconds']:.1f}s total duration"
            )
            del self.meeting_states[meeting_id]

    async def process_chunk(
        self, meeting_id: str, audio_data: bytes
    ) -> List[bytes]:
        """
        Process incoming audio chunk and determine if complete chunks are ready.

        This is a simplified time-based approach for MVP.
        It accumulates audio until the buffer reaches the max size threshold,
        then returns the buffer as a complete chunk.

        Args:
            meeting_id: Meeting UUID
            audio_data: Binary audio data (WebM/Opus format from client)

        Returns:
            List of complete audio chunks ready for transcription (as WAV bytes)
        """
        # Initialize meeting state if needed
        if meeting_id not in self.meeting_states:
            self.initialize_meeting(meeting_id)

        state = self.meeting_states[meeting_id]
        complete_chunks = []

        # Add audio to buffer
        state["buffer"].extend(audio_data)
        state["total_processed_bytes"] += len(audio_data)

        buffer_size = len(state["buffer"])

        logger.debug(
            f"Meeting {meeting_id}: Added {len(audio_data)} bytes. "
            f"Buffer size: {buffer_size} bytes ({buffer_size / self.bytes_per_second:.1f}s)"
        )

        # Check if buffer has reached max threshold
        if buffer_size >= self.max_chunk_bytes:
            # Extract chunk
            chunk_data = bytes(state["buffer"])

            # Convert to WAV format for Whisper API
            try:
                # For prototype, we'll pass through assuming it's already in correct format
                # In production, you'd use: wav_data = converter.normalize_audio(chunk_data, "webm")
                # For now, just pass the raw data (Whisper API is quite flexible)
                complete_chunks.append(chunk_data)

                # Update state
                state["chunk_count"] += 1
                state["last_chunk_time"] = datetime.utcnow().timestamp()

                # Estimate duration (rough approximation)
                chunk_duration = buffer_size / self.bytes_per_second
                state["total_duration_seconds"] += chunk_duration

                logger.info(
                    f"Meeting {meeting_id}: Complete chunk #{state['chunk_count']} ready. "
                    f"Size: {buffer_size} bytes (~{chunk_duration:.1f}s). "
                    f"Total duration: {state['total_duration_seconds']:.1f}s"
                )

                # Clear buffer
                state["buffer"] = bytearray()

            except Exception as e:
                logger.error(f"Error processing chunk for meeting {meeting_id}: {e}")
                # Don't clear buffer on error, will try again with more data

        # Check if buffer has been accumulating for too long without reaching max size
        # This ensures we don't wait forever if audio rate is slower than expected
        time_since_last_chunk = datetime.utcnow().timestamp() - state["last_chunk_time"]

        if buffer_size >= self.min_chunk_bytes and time_since_last_chunk > self.max_chunk_duration:
            # Force chunk extraction even if below max size
            chunk_data = bytes(state["buffer"])

            try:
                complete_chunks.append(chunk_data)

                state["chunk_count"] += 1
                state["last_chunk_time"] = datetime.utcnow().timestamp()

                chunk_duration = buffer_size / self.bytes_per_second
                state["total_duration_seconds"] += chunk_duration

                logger.info(
                    f"Meeting {meeting_id}: Forced chunk extraction (timeout). "
                    f"Chunk #{state['chunk_count']}, size: {buffer_size} bytes"
                )

                state["buffer"] = bytearray()

            except Exception as e:
                logger.error(f"Error in forced chunk extraction for meeting {meeting_id}: {e}")

        return complete_chunks

    def get_buffer_size(self, meeting_id: str) -> int:
        """
        Get current buffer size for a meeting.

        Args:
            meeting_id: Meeting UUID

        Returns:
            Buffer size in bytes
        """
        if meeting_id not in self.meeting_states:
            return 0
        return len(self.meeting_states[meeting_id]["buffer"])

    def get_buffer_duration(self, meeting_id: str) -> float:
        """
        Get estimated duration of buffered audio.

        Args:
            meeting_id: Meeting UUID

        Returns:
            Duration in seconds
        """
        buffer_size = self.get_buffer_size(meeting_id)
        return buffer_size / self.bytes_per_second if self.bytes_per_second > 0 else 0.0

    def get_statistics(self, meeting_id: str) -> Dict:
        """
        Get processing statistics for a meeting.

        Args:
            meeting_id: Meeting UUID

        Returns:
            Dictionary with statistics
        """
        if meeting_id not in self.meeting_states:
            return {}

        state = self.meeting_states[meeting_id]
        return {
            "chunk_count": state["chunk_count"],
            "total_processed_bytes": state["total_processed_bytes"],
            "total_duration_seconds": state["total_duration_seconds"],
            "current_buffer_size": len(state["buffer"]),
            "current_buffer_duration": self.get_buffer_duration(meeting_id),
            "last_chunk_time": state["last_chunk_time"],
        }

    async def finalize_meeting(self, meeting_id: str) -> Optional[bytes]:
        """
        Finalize processing for a meeting and return any remaining buffered audio.

        Args:
            meeting_id: Meeting UUID

        Returns:
            Any remaining audio data, or None if buffer is empty
        """
        if meeting_id not in self.meeting_states:
            return None

        state = self.meeting_states[meeting_id]
        buffer_size = len(state["buffer"])

        if buffer_size == 0:
            self.cleanup_meeting(meeting_id)
            return None

        # Return remaining buffer if it meets minimum size
        if buffer_size >= self.min_chunk_bytes:
            chunk_data = bytes(state["buffer"])

            logger.info(
                f"Meeting {meeting_id}: Finalizing with remaining buffer "
                f"({buffer_size} bytes, {buffer_size / self.bytes_per_second:.1f}s)"
            )

            self.cleanup_meeting(meeting_id)
            return chunk_data
        else:
            logger.info(
                f"Meeting {meeting_id}: Finalizing, discarding small buffer "
                f"({buffer_size} bytes, below minimum)"
            )
            self.cleanup_meeting(meeting_id)
            return None


# Global VAD processor instance
vad_processor = VADProcessor()
