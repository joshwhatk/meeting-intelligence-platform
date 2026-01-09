"""
Generate test audio file with speech for integration testing.

Uses gTTS (Google Text-to-Speech) to generate audio from text.
"""

import sys
from pathlib import Path

try:
    from gtts import gTTS
    import pydub
    from pydub import AudioSegment
except ImportError:
    print("❌ Required packages not found.")
    print("   Install with: pip install gtts pydub")
    sys.exit(1)


def generate_test_audio(output_path: str = "test_audio/meeting_sample.wav"):
    """
    Generate a test audio file with meeting conversation.

    Args:
        output_path: Path to save the audio file
    """
    print("🎙️  Generating test audio with speech...")

    # Meeting conversation text (action items and decisions)
    conversation = """
    Hello everyone, welcome to our Q2 planning meeting.
    Today we need to make some important decisions about our upcoming project.

    First, let's discuss the technology stack.
    I propose we use React for the frontend framework.
    It has great community support and our team is familiar with it.
    Does anyone have objections? Great, so we'll go with React.

    Now for the backend, I think we should use Python with FastAPI.
    It's fast, has automatic API documentation, and works well with async operations.
    Let's make that our official decision.

    For action items, John, can you prepare a detailed timeline by Thursday?
    Please include the budget breakdown and resource allocation.

    Lisa, you'll coordinate with the design team to get mockups for the new features.
    We need those by end of next week.

    I'll also need everyone to review the technical spec document over the weekend.
    Please leave comments if you have any concerns.

    One more decision - we need to choose between cloud deployment or on-premise.
    After reviewing the costs, I believe cloud deployment is more cost effective.
    Let's go with AWS for our cloud platform.

    Finally, our target launch date. I'm proposing June 1st for the beta launch.
    This gives us eight weeks for development and testing.
    Is everyone comfortable with that timeline? Excellent.

    Sarah, can you set up the project tracking board in Jira by Monday?
    Make sure to add all the epics and stories we discussed.

    Alright, that wraps up our planning meeting.
    Thanks everyone for your input.
    Let's make this quarter a success!
    """

    # Create output directory
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    # Generate speech
    print(f"   Converting text to speech...")
    tts = gTTS(text=conversation, lang='en', slow=False)

    # Save as MP3 first (gTTS native format)
    temp_mp3 = output_file.parent / "temp.mp3"
    tts.save(str(temp_mp3))

    print(f"   Converting to WAV format...")
    # Convert to WAV for better compatibility
    audio = AudioSegment.from_mp3(str(temp_mp3))
    audio.export(str(output_file), format="wav")

    # Clean up temp file
    temp_mp3.unlink()

    # Get file info
    file_size = output_file.stat().st_size
    duration = len(audio) / 1000.0  # Convert to seconds

    print(f"✅ Test audio generated successfully!")
    print(f"   File: {output_file}")
    print(f"   Size: {file_size:,} bytes ({file_size / 1024 / 1024:.2f} MB)")
    print(f"   Duration: {duration:.1f} seconds")
    print(f"   Sample rate: {audio.frame_rate} Hz")
    print(f"   Channels: {audio.channels}")

    print(f"\n📝 Audio content includes:")
    print(f"   - Multiple decisions (React, FastAPI, AWS, launch date)")
    print(f"   - Multiple action items with owners (John, Lisa, Sarah)")
    print(f"   - Due dates (Thursday, Monday, end of week)")
    print(f"   - Complete meeting structure (intro, discussion, conclusion)")

    return str(output_file)


def generate_short_test_audio(output_path: str = "test_audio/short_sample.wav"):
    """
    Generate a shorter test audio (for faster testing).

    Args:
        output_path: Path to save the audio file
    """
    print("🎙️  Generating short test audio...")

    conversation = """
    Let's discuss the project timeline.
    John will prepare the document by Thursday.
    We've decided to use React for the frontend.
    That concludes our meeting.
    """

    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    tts = gTTS(text=conversation, lang='en', slow=False)
    temp_mp3 = output_file.parent / "temp_short.mp3"
    tts.save(str(temp_mp3))

    audio = AudioSegment.from_mp3(str(temp_mp3))
    audio.export(str(output_file), format="wav")
    temp_mp3.unlink()

    print(f"✅ Short test audio generated: {output_file}")
    print(f"   Duration: {len(audio) / 1000.0:.1f} seconds")

    return str(output_file)


if __name__ == "__main__":
    try:
        # Generate both full and short versions
        full_audio = generate_test_audio()
        print()
        short_audio = generate_short_test_audio()

        print(f"\n{'='*80}")
        print("AUDIO FILES READY FOR TESTING")
        print(f"{'='*80}")
        print(f"\nFull meeting audio: {full_audio}")
        print(f"Short test audio: {short_audio}")
        print(f"\nUsage:")
        print(f"  python test_e2e_integration.py {full_audio}")
        print(f"  python test_e2e_integration.py {short_audio}")

    except Exception as e:
        print(f"\n❌ Error generating audio: {e}")
        print(f"\nAlternative: Provide your own audio file")
        print(f"  python test_e2e_integration.py /path/to/your/audio.wav")
        sys.exit(1)
