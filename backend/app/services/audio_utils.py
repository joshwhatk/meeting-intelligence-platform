"""Audio processing utilities for format conversion and manipulation."""

import io
import logging
from typing import Optional
from pydub import AudioSegment

logger = logging.getLogger(__name__)


class AudioFormatConverter:
    """Handles audio format conversion and normalization."""

    @staticmethod
    def webm_to_wav(webm_data: bytes) -> bytes:
        """
        Convert WebM audio to WAV format.

        Args:
            webm_data: Binary WebM audio data

        Returns:
            WAV audio data as bytes

        Raises:
            ValueError: If conversion fails
        """
        try:
            # Create BytesIO object from WebM data
            webm_io = io.BytesIO(webm_data)

            # Load audio (pydub auto-detects format)
            audio = AudioSegment.from_file(webm_io, format="webm")

            # Convert to WAV
            wav_io = io.BytesIO()
            audio.export(wav_io, format="wav")

            # Get bytes
            wav_data = wav_io.getvalue()

            logger.debug(
                f"Converted WebM to WAV: {len(webm_data)} bytes → {len(wav_data)} bytes"
            )

            return wav_data

        except Exception as e:
            logger.error(f"Error converting WebM to WAV: {e}")
            raise ValueError(f"Audio conversion failed: {e}")

    @staticmethod
    def normalize_audio(
        audio_data: bytes,
        input_format: str = "webm",
        target_sample_rate: int = 16000,
        target_channels: int = 1,
    ) -> bytes:
        """
        Normalize audio to specific format parameters.

        Args:
            audio_data: Binary audio data
            input_format: Input audio format (webm, wav, mp3, etc.)
            target_sample_rate: Target sample rate in Hz (default: 16000 for Whisper)
            target_channels: Target channel count (1=mono, 2=stereo)

        Returns:
            Normalized audio data as bytes in WAV format

        Raises:
            ValueError: If normalization fails
        """
        try:
            # Load audio
            audio_io = io.BytesIO(audio_data)
            audio = AudioSegment.from_file(audio_io, format=input_format)

            # Convert to mono if needed
            if audio.channels != target_channels:
                if target_channels == 1:
                    audio = audio.set_channels(1)
                else:
                    audio = audio.set_channels(target_channels)
                logger.debug(f"Converted channels: {audio.channels} → {target_channels}")

            # Resample if needed
            if audio.frame_rate != target_sample_rate:
                audio = audio.set_frame_rate(target_sample_rate)
                logger.debug(f"Resampled: {audio.frame_rate} Hz → {target_sample_rate} Hz")

            # Export as WAV
            output_io = io.BytesIO()
            audio.export(output_io, format="wav")

            normalized_data = output_io.getvalue()

            logger.debug(
                f"Normalized audio: {len(audio_data)} bytes → {len(normalized_data)} bytes "
                f"({target_sample_rate}Hz, {target_channels}ch)"
            )

            return normalized_data

        except Exception as e:
            logger.error(f"Error normalizing audio: {e}")
            raise ValueError(f"Audio normalization failed: {e}")

    @staticmethod
    def get_audio_duration(audio_data: bytes, format: str = "webm") -> float:
        """
        Get duration of audio data in seconds.

        Args:
            audio_data: Binary audio data
            format: Audio format

        Returns:
            Duration in seconds

        Raises:
            ValueError: If duration cannot be determined
        """
        try:
            audio_io = io.BytesIO(audio_data)
            audio = AudioSegment.from_file(audio_io, format=format)
            duration = len(audio) / 1000.0  # Convert milliseconds to seconds

            logger.debug(f"Audio duration: {duration:.2f}s ({len(audio_data)} bytes)")

            return duration

        except Exception as e:
            logger.error(f"Error getting audio duration: {e}")
            raise ValueError(f"Could not determine audio duration: {e}")

    @staticmethod
    def concatenate_audio_chunks(chunks: list[bytes], format: str = "webm") -> bytes:
        """
        Concatenate multiple audio chunks into a single audio segment.

        Args:
            chunks: List of binary audio data chunks
            format: Audio format of chunks

        Returns:
            Concatenated audio data as bytes in WAV format

        Raises:
            ValueError: If concatenation fails
        """
        try:
            if not chunks:
                raise ValueError("No audio chunks provided")

            # Load first chunk
            first_io = io.BytesIO(chunks[0])
            combined = AudioSegment.from_file(first_io, format=format)

            # Append remaining chunks
            for chunk_data in chunks[1:]:
                chunk_io = io.BytesIO(chunk_data)
                chunk_audio = AudioSegment.from_file(chunk_io, format=format)
                combined += chunk_audio

            # Export as WAV
            output_io = io.BytesIO()
            combined.export(output_io, format="wav")

            concatenated_data = output_io.getvalue()
            duration = len(combined) / 1000.0

            logger.info(
                f"Concatenated {len(chunks)} chunks: "
                f"duration={duration:.2f}s, size={len(concatenated_data)} bytes"
            )

            return concatenated_data

        except Exception as e:
            logger.error(f"Error concatenating audio chunks: {e}")
            raise ValueError(f"Audio concatenation failed: {e}")

    @staticmethod
    def remove_silence(
        audio_data: bytes,
        format: str = "webm",
        silence_thresh: int = -40,  # dB
        min_silence_len: int = 500,  # milliseconds
    ) -> bytes:
        """
        Remove silence from audio (optional, for future use).

        Args:
            audio_data: Binary audio data
            format: Audio format
            silence_thresh: Silence threshold in dB
            min_silence_len: Minimum silence length to remove in ms

        Returns:
            Audio data with silence removed as bytes in WAV format

        Raises:
            ValueError: If silence removal fails
        """
        try:
            from pydub.silence import split_on_silence

            audio_io = io.BytesIO(audio_data)
            audio = AudioSegment.from_file(audio_io, format=format)

            # Split on silence
            chunks = split_on_silence(
                audio,
                min_silence_len=min_silence_len,
                silence_thresh=silence_thresh,
                keep_silence=100,  # Keep 100ms of silence at edges
            )

            if not chunks:
                logger.warning("No audio chunks after silence removal, returning original")
                return audio_data

            # Concatenate non-silent chunks
            combined = chunks[0]
            for chunk in chunks[1:]:
                combined += chunk

            # Export
            output_io = io.BytesIO()
            combined.export(output_io, format="wav")

            processed_data = output_io.getvalue()

            original_duration = len(audio) / 1000.0
            processed_duration = len(combined) / 1000.0

            logger.info(
                f"Removed silence: {original_duration:.2f}s → {processed_duration:.2f}s "
                f"({original_duration - processed_duration:.2f}s removed)"
            )

            return processed_data

        except Exception as e:
            logger.error(f"Error removing silence: {e}")
            raise ValueError(f"Silence removal failed: {e}")


# Global converter instance
converter = AudioFormatConverter()
