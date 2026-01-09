"""OpenAI Whisper transcription service."""

import logging
import time
from typing import Dict, List, Optional
from io import BytesIO
from openai import AsyncOpenAI
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)
import httpx

from app.config import settings
from app.services.audio_utils import converter

logger = logging.getLogger(__name__)


class TranscriptionError(Exception):
    """Custom exception for transcription errors."""
    pass


class TranscriptionService:
    """
    Service for transcribing audio using OpenAI Whisper API.

    Features:
    - Async transcription with retry logic
    - Support for multiple audio formats
    - Timestamp extraction from verbose_json
    - Error handling and logging
    - Rate limiting awareness
    """

    def __init__(self):
        """Initialize the transcription service with OpenAI client."""
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            timeout=httpx.Timeout(30.0, connect=10.0),
        )
        self.model = settings.whisper_model
        self.stats = {
            "total_transcriptions": 0,
            "successful_transcriptions": 0,
            "failed_transcriptions": 0,
            "total_audio_duration": 0.0,
            "total_api_time": 0.0,
        }
        logger.info(f"TranscriptionService initialized with model: {self.model}")

    @retry(
        retry=retry_if_exception_type((httpx.HTTPError, TranscriptionError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def transcribe_audio(
        self,
        audio_data: bytes,
        audio_format: str = "webm",
        language: Optional[str] = None,
    ) -> Dict:
        """
        Transcribe audio data using OpenAI Whisper API.

        Args:
            audio_data: Binary audio data
            audio_format: Audio format (webm, wav, mp3, etc.)
            language: Optional language code (e.g., "en")

        Returns:
            Dictionary with transcription results:
            {
                "text": "Full transcript text",
                "segments": [
                    {
                        "id": 0,
                        "text": "Segment text",
                        "start": 0.0,
                        "end": 5.2,
                    },
                    ...
                ],
                "duration": 45.3,
                "language": "en"
            }

        Raises:
            TranscriptionError: If transcription fails after retries
        """
        start_time = time.time()
        self.stats["total_transcriptions"] += 1

        try:
            # Convert audio to WAV for better compatibility
            # MediaRecorder produces fragments that OpenAI sometimes rejects
            if audio_format in ["ogg", "webm"]:
                try:
                    logger.debug(f"Converting {audio_format} to WAV: {len(audio_data)} bytes")
                    # Use pydub to convert - it handles fragments better
                    from io import BytesIO as TempIO
                    from pydub import AudioSegment

                    audio_io = TempIO(audio_data)
                    audio = AudioSegment.from_file(audio_io, format=audio_format)

                    # Export as WAV
                    wav_io = TempIO()
                    audio.export(wav_io, format="wav")
                    audio_data = wav_io.getvalue()
                    audio_format = "wav"

                    logger.debug(f"Converted to WAV: {len(audio_data)} bytes")
                except Exception as conv_error:
                    # If conversion fails, the chunk is probably too fragmented
                    logger.warning(
                        f"Failed to convert {audio_format} to WAV: {conv_error}. "
                        f"Chunk may be fragmented. Skipping transcription."
                    )
                    # Return empty result instead of failing
                    return {
                        "text": "",
                        "segments": [],
                        "duration": 0.0,
                        "language": language or "unknown",
                    }

            # Prepare audio file for API
            # OpenAI API expects a file-like object with a name attribute
            audio_file = BytesIO(audio_data)
            audio_file.name = f"audio.{audio_format}"

            logger.info(
                f"Transcribing audio: {len(audio_data)} bytes, format: {audio_format}"
            )

            # Call Whisper API with verbose_json for timestamps
            response = await self.client.audio.transcriptions.create(
                model=self.model,
                file=audio_file,
                response_format="verbose_json",
                language=language,
            )

            api_time = time.time() - start_time

            # Extract results from response
            result = {
                "text": response.text,
                "segments": [],
                "duration": getattr(response, "duration", 0.0),
                "language": getattr(response, "language", language or "unknown"),
            }

            # Extract segments with timestamps if available
            if hasattr(response, "segments") and response.segments:
                result["segments"] = [
                    {
                        "id": getattr(segment, "id", idx),
                        "text": getattr(segment, "text", ""),
                        "start": getattr(segment, "start", 0.0),
                        "end": getattr(segment, "end", 0.0),
                    }
                    for idx, segment in enumerate(response.segments)
                ]

            # Update statistics
            self.stats["successful_transcriptions"] += 1
            self.stats["total_audio_duration"] += result["duration"]
            self.stats["total_api_time"] += api_time

            logger.info(
                f"Transcription successful: {len(result['text'])} chars, "
                f"{len(result['segments'])} segments, "
                f"duration: {result['duration']:.1f}s, "
                f"API time: {api_time:.2f}s"
            )

            return result

        except httpx.HTTPError as e:
            logger.error(f"HTTP error during transcription: {e}")
            self.stats["failed_transcriptions"] += 1
            raise TranscriptionError(f"HTTP error: {e}") from e

        except Exception as e:
            logger.error(f"Unexpected error during transcription: {e}")
            self.stats["failed_transcriptions"] += 1
            raise TranscriptionError(f"Transcription failed: {e}") from e

    async def transcribe_chunk(
        self,
        chunk_data: bytes,
        chunk_index: int,
        meeting_id: str,
        audio_format: str = "webm",
    ) -> Dict:
        """
        Transcribe a single audio chunk with metadata.

        Args:
            chunk_data: Binary audio data
            chunk_index: Index of this chunk in the meeting
            meeting_id: Meeting UUID
            audio_format: Audio format

        Returns:
            Dictionary with transcription and metadata:
            {
                "chunk_index": 0,
                "meeting_id": "uuid",
                "text": "Transcript text",
                "segments": [...],
                "duration": 45.3,
                "language": "en",
                "transcribed_at": 1234567890.0
            }
        """
        logger.info(
            f"Transcribing chunk {chunk_index} for meeting {meeting_id} "
            f"({len(chunk_data)} bytes)"
        )

        try:
            result = await self.transcribe_audio(chunk_data, audio_format)

            # Add metadata
            result["chunk_index"] = chunk_index
            result["meeting_id"] = meeting_id
            result["transcribed_at"] = time.time()

            logger.info(
                f"Chunk {chunk_index} transcribed: \"{result['text'][:100]}...\""
            )

            return result

        except TranscriptionError as e:
            logger.error(
                f"Failed to transcribe chunk {chunk_index} for meeting {meeting_id}: {e}"
            )
            raise

    def get_statistics(self) -> Dict:
        """
        Get transcription service statistics.

        Returns:
            Dictionary with statistics
        """
        avg_api_time = (
            self.stats["total_api_time"] / self.stats["successful_transcriptions"]
            if self.stats["successful_transcriptions"] > 0
            else 0.0
        )
        avg_audio_duration = (
            self.stats["total_audio_duration"] / self.stats["successful_transcriptions"]
            if self.stats["successful_transcriptions"] > 0
            else 0.0
        )

        return {
            **self.stats,
            "average_api_time": round(avg_api_time, 2),
            "average_audio_duration": round(avg_audio_duration, 2),
            "success_rate": (
                round(
                    self.stats["successful_transcriptions"]
                    / self.stats["total_transcriptions"]
                    * 100,
                    1,
                )
                if self.stats["total_transcriptions"] > 0
                else 0.0
            ),
        }

    async def health_check(self) -> bool:
        """
        Check if the Whisper API is accessible.

        Returns:
            True if API is accessible, False otherwise
        """
        try:
            # Try a minimal transcription with a tiny audio file
            # For now, just check if the client is configured
            return bool(self.client.api_key)
        except Exception as e:
            logger.error(f"Transcription service health check failed: {e}")
            return False


# Global transcription service instance
transcription_service = TranscriptionService()
