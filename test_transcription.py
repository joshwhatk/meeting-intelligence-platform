#!/usr/bin/env python3
"""Test OpenAI Whisper transcription service."""

import asyncio
import sys
import os
from io import BytesIO

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "backend"))

from app.services.transcription import TranscriptionService
from pydub import AudioSegment
from pydub.generators import Sine


async def test_transcription_with_silence():
    """Test transcription service with generated silence."""
    print("=" * 70)
    print("Testing Whisper Transcription Service")
    print("=" * 70)

    # Initialize service
    service = TranscriptionService()
    print("\n✓ TranscriptionService initialized")

    # Check API key is configured
    health = await service.health_check()
    print(f"✓ Health check: {'PASSED' if health else 'FAILED'}")

    if not health:
        print("\n✗ Error: OpenAI API key not configured properly")
        print("  Check your .env file and ensure OPENAI_API_KEY is set")
        return

    # Generate a short audio file with silence
    # Whisper needs at least some audio to process
    print("\n📊 Generating test audio (5 seconds of silence)...")

    # Create 5 seconds of silence (Whisper may return empty/no speech detected)
    silence = AudioSegment.silent(duration=5000)  # 5 seconds

    # Export as WebM
    audio_io = BytesIO()
    silence.export(audio_io, format="wav")
    audio_data = audio_io.getvalue()

    print(f"✓ Generated audio: {len(audio_data)} bytes (WAV format)")

    # Test transcription
    print("\n🎙️  Sending audio to Whisper API...")
    print("   (This may take 5-15 seconds)")

    try:
        result = await service.transcribe_audio(
            audio_data=audio_data,
            audio_format="wav"
        )

        print("\n✅ Transcription successful!")
        print(f"   Text: \"{result['text']}\"")
        print(f"   Duration: {result['duration']:.2f}s")
        print(f"   Language: {result['language']}")
        print(f"   Segments: {len(result['segments'])}")

        if result['segments']:
            print("\n   Segment details:")
            for seg in result['segments'][:3]:  # Show first 3
                print(f"     - [{seg['start']:.1f}s-{seg['end']:.1f}s]: \"{seg['text']}\"")

        # Show statistics
        stats = service.get_statistics()
        print(f"\n📈 Service Statistics:")
        print(f"   Total transcriptions: {stats['total_transcriptions']}")
        print(f"   Successful: {stats['successful_transcriptions']}")
        print(f"   Failed: {stats['failed_transcriptions']}")
        print(f"   Success rate: {stats['success_rate']}%")
        print(f"   Avg API time: {stats['average_api_time']:.2f}s")

        print("\n✓ Test completed successfully!")

    except Exception as e:
        print(f"\n✗ Transcription failed: {e}")
        stats = service.get_statistics()
        print(f"\n📈 Service Statistics:")
        print(f"   Total attempts: {stats['total_transcriptions']}")
        print(f"   Failed: {stats['failed_transcriptions']}")
        raise


async def test_transcription_with_tone():
    """Test transcription with a tone (won't transcribe words, but tests API)."""
    print("\n" + "=" * 70)
    print("Testing with generated tone (440Hz)")
    print("=" * 70)

    service = TranscriptionService()

    # Generate a 3-second tone at 440Hz (A note)
    print("\n📊 Generating test audio (3 seconds of 440Hz tone)...")
    tone = Sine(440).to_audio_segment(duration=3000)

    # Export as WAV
    audio_io = BytesIO()
    tone.export(audio_io, format="wav")
    audio_data = audio_io.getvalue()

    print(f"✓ Generated audio: {len(audio_data)} bytes (WAV format)")

    print("\n🎙️  Sending audio to Whisper API...")

    try:
        result = await service.transcribe_audio(
            audio_data=audio_data,
            audio_format="wav"
        )

        print("\n✅ Transcription successful!")
        print(f"   Text: \"{result['text']}\"")
        print(f"   Duration: {result['duration']:.2f}s")
        print(f"   Note: Tone audio won't produce speech transcription")

        print("\n✓ Test completed successfully!")

    except Exception as e:
        print(f"\n✗ Transcription failed: {e}")
        raise


async def main():
    """Run all tests."""
    print("\n🎯 Whisper API Integration Tests\n")

    # Test 1: Silence
    await test_transcription_with_silence()

    # Test 2: Tone (optional - uncomment to run)
    # await test_transcription_with_tone()

    print("\n" + "=" * 70)
    print("All tests completed!")
    print("=" * 70)
    print("\nNext steps:")
    print("  1. Test with real microphone audio in Step 7")
    print("  2. Verify transcripts are stored in database")
    print("  3. Check transcription latency under load")


if __name__ == "__main__":
    asyncio.run(main())
