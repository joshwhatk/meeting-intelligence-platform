#!/usr/bin/env python3
"""Test Whisper API integration from within Docker container."""

import asyncio
from io import BytesIO
from pydub import AudioSegment
from app.services.transcription import transcription_service


async def test_whisper_api():
    """Test actual Whisper API call with generated audio."""
    print("=" * 70)
    print("Testing OpenAI Whisper API Integration")
    print("=" * 70)

    # Check service initialization
    print("\n1. Service Initialization")
    print(f"   ✓ Model: {transcription_service.model}")
    health = await transcription_service.health_check()
    print(f"   ✓ Health check: {'PASSED' if health else 'FAILED'}")

    if not health:
        print("\n   ✗ Error: OpenAI API key not configured")
        print("   Update OPENAI_API_KEY in .env file with your actual key")
        return False

    # Generate test audio
    print("\n2. Generating Test Audio")
    print("   Creating 3 seconds of silence...")

    silence = AudioSegment.silent(duration=3000)  # 3 seconds
    audio_io = BytesIO()
    silence.export(audio_io, format="wav")
    audio_data = audio_io.getvalue()

    print(f"   ✓ Generated: {len(audio_data)} bytes (WAV format)")

    # Test API call
    print("\n3. Testing Whisper API Call")
    print("   Sending audio to OpenAI...")
    print("   (This may take 5-15 seconds)")

    try:
        result = await transcription_service.transcribe_audio(
            audio_data=audio_data,
            audio_format="wav"
        )

        print("\n   ✅ API call successful!")
        print(f"   Text: \"{result['text']}\"")
        print(f"   Duration: {result['duration']:.2f}s")
        print(f"   Language: {result['language']}")
        print(f"   Segments: {len(result['segments'])}")

        if result['text']:
            print(f"   Note: Silence may produce empty transcript")

        # Show statistics
        stats = transcription_service.get_statistics()
        print(f"\n4. Service Statistics")
        print(f"   Total transcriptions: {stats['total_transcriptions']}")
        print(f"   Successful: {stats['successful_transcriptions']}")
        print(f"   Failed: {stats['failed_transcriptions']}")
        print(f"   Success rate: {stats['success_rate']}%")
        print(f"   Avg API time: {stats['average_api_time']:.2f}s")

        print("\n" + "=" * 70)
        print("✅ All tests passed!")
        print("=" * 70)
        print("\nWhisper API is working correctly.")
        print("Ready to integrate with audio pipeline in Step 7.")

        return True

    except Exception as e:
        print(f"\n   ✗ API call failed: {e}")
        print(f"\n   This could mean:")
        print(f"   1. Invalid API key")
        print(f"   2. No API credits remaining")
        print(f"   3. Network connectivity issue")
        print(f"   4. OpenAI service issue")

        stats = transcription_service.get_statistics()
        print(f"\n4. Service Statistics")
        print(f"   Total attempts: {stats['total_transcriptions']}")
        print(f"   Failed: {stats['failed_transcriptions']}")

        return False


if __name__ == "__main__":
    success = asyncio.run(test_whisper_api())
    exit(0 if success else 1)
