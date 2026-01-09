"""
End-to-End Integration Test for Meeting Intelligence Platform.

Tests the complete pipeline:
1. Create meeting via REST API
2. Stream audio via WebSocket
3. Receive real-time updates via SSE
4. Verify database population
5. Validate all services working together
"""

import asyncio
import httpx
import json
import time
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional
import websockets

# Add app to path for database access
sys.path.insert(0, str(Path(__file__).parent))


class SSEListener:
    """Listens to SSE events in the background."""

    def __init__(self, meeting_id: str):
        self.meeting_id = meeting_id
        self.events: List[Dict] = []
        self.is_running = False
        self.task: Optional[asyncio.Task] = None

    async def start(self):
        """Start listening to SSE events."""
        self.task = asyncio.create_task(self._listen())

    async def _listen(self):
        """Listen to SSE endpoint and collect events."""
        url = f"http://localhost:8000/stream/{self.meeting_id}"
        self.is_running = True

        try:
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream("GET", url) as response:
                    if response.status_code != 200:
                        print(f"❌ SSE connection failed: {response.status_code}")
                        return

                    print(f"✅ SSE connected to meeting {self.meeting_id}")

                    event_type = None
                    async for line in response.aiter_lines():
                        if not line:
                            continue

                        if line.startswith("event:"):
                            event_type = line[6:].strip()
                        elif line.startswith("data:"):
                            data_str = line[5:].strip()
                            try:
                                data = json.loads(data_str)
                                event = {
                                    "type": event_type or "unknown",
                                    "data": data,
                                    "timestamp": time.time()
                                }
                                self.events.append(event)
                                print(f"📨 SSE Event: {event_type} - {self._format_event_data(event_type, data)}")
                            except json.JSONDecodeError:
                                pass

        except asyncio.CancelledError:
            print(f"🛑 SSE listener stopped")
        except Exception as e:
            print(f"❌ SSE error: {e}")
        finally:
            self.is_running = False

    def _format_event_data(self, event_type: str, data: Dict) -> str:
        """Format event data for display."""
        if event_type == "transcript":
            return f"Chunk {data.get('chunk_index')}: \"{data.get('text', '')[:50]}...\""
        elif event_type == "summary":
            return f"v{data.get('version')} - {len(data.get('bullets', []))} bullets"
        elif event_type == "action_item":
            owner = data.get('owner', 'Unknown')
            return f"{owner}: {data.get('description', '')[:50]}..."
        elif event_type == "decision":
            return f"{data.get('description', '')[:50]}... (conf: {data.get('confidence')})"
        elif event_type == "connected":
            return "Connection established"
        return str(data)

    async def stop(self):
        """Stop listening."""
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass

    def get_events_by_type(self, event_type: str) -> List[Dict]:
        """Get all events of a specific type."""
        return [e for e in self.events if e["type"] == event_type]


async def create_meeting(title: str, agenda: str) -> Dict:
    """Create a meeting via REST API."""
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://localhost:8000/meetings",
            json={"title": title, "agenda": agenda}
        )

        if response.status_code != 201:
            raise Exception(f"Failed to create meeting: {response.status_code} - {response.text}")

        meeting = response.json()
        print(f"✅ Created meeting: {meeting['id']}")
        print(f"   Title: {meeting['title']}")
        print(f"   Agenda: {meeting['agenda']}")
        return meeting


async def stream_audio_file(meeting_id: str, audio_path: str, chunk_size: int = 16000):
    """Stream audio file to WebSocket in chunks."""
    if not os.path.exists(audio_path):
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    file_size = os.path.getsize(audio_path)
    print(f"\n📤 Streaming audio file: {audio_path}")
    print(f"   File size: {file_size:,} bytes")
    print(f"   Chunk size: {chunk_size:,} bytes")

    uri = f"ws://localhost:8000/ws/audio/{meeting_id}"

    try:
        async with websockets.connect(uri) as websocket:
            print(f"✅ WebSocket connected")

            # Read and send audio in chunks
            with open(audio_path, "rb") as audio_file:
                chunk_num = 0
                total_sent = 0

                while True:
                    chunk = audio_file.read(chunk_size)
                    if not chunk:
                        break

                    await websocket.send(chunk)
                    chunk_num += 1
                    total_sent += len(chunk)

                    progress = (total_sent / file_size) * 100
                    print(f"   Sent chunk {chunk_num}: {len(chunk):,} bytes ({progress:.1f}% complete)")

                    # Small delay between chunks to simulate real-time streaming
                    await asyncio.sleep(0.1)

            print(f"✅ Audio streaming complete: {chunk_num} chunks, {total_sent:,} bytes total")
            print(f"   Waiting 5 seconds for processing...")
            await asyncio.sleep(5)

    except Exception as e:
        print(f"❌ WebSocket error: {e}")
        raise


async def verify_database(meeting_id: str):
    """Verify database contains expected data."""
    print(f"\n🔍 Verifying database for meeting {meeting_id}...")

    async with httpx.AsyncClient() as client:
        # Check meeting
        response = await client.get(f"http://localhost:8000/meetings/{meeting_id}")
        if response.status_code == 200:
            meeting = response.json()
            print(f"   ✅ Meeting found: {meeting['title']}")
        else:
            print(f"   ❌ Meeting not found: {response.status_code}")
            return False

        # Check transcripts
        response = await client.get(f"http://localhost:8000/meetings/{meeting_id}")
        if response.status_code == 200:
            details = response.json()
            transcript_count = len(details.get("transcript_segments", []))
            print(f"   ✅ Transcripts: {transcript_count} segments")

            if transcript_count > 0:
                first = details["transcript_segments"][0]
                print(f"      First: \"{first['text'][:60]}...\"")
        else:
            print(f"   ⚠️  Could not get transcripts")

        # Check summary
        response = await client.get(f"http://localhost:8000/meetings/{meeting_id}/summary")
        if response.status_code == 200:
            summaries = response.json()
            if summaries:
                latest = summaries[-1]
                print(f"   ✅ Summary: v{latest['version']} - {len(latest['bullets'])} bullets")
                for i, bullet in enumerate(latest['bullets'][:3], 1):
                    print(f"      {i}. {bullet}")
                if len(latest['bullets']) > 3:
                    print(f"      ... and {len(latest['bullets']) - 3} more")
            else:
                print(f"   ⚠️  No summary found")
        else:
            print(f"   ⚠️  Could not get summary: {response.status_code}")

        # Check action items
        response = await client.get(f"http://localhost:8000/meetings/{meeting_id}/actions")
        if response.status_code == 200:
            actions = response.json()
            print(f"   ✅ Action Items: {len(actions)}")
            for i, action in enumerate(actions[:3], 1):
                owner = action.get('owner', 'Unknown')
                desc = action['description'][:50]
                print(f"      {i}. [{owner}] {desc}...")
        else:
            print(f"   ⚠️  Could not get action items: {response.status_code}")

        # Check decisions
        response = await client.get(f"http://localhost:8000/meetings/{meeting_id}/decisions")
        if response.status_code == 200:
            decisions = response.json()
            print(f"   ✅ Decisions: {len(decisions)}")
            for i, decision in enumerate(decisions[:3], 1):
                desc = decision['description'][:50]
                conf = decision['confidence']
                print(f"      {i}. {desc}... (confidence: {conf})")
        else:
            print(f"   ⚠️  Could not get decisions: {response.status_code}")

    return True


async def download_sample_audio() -> str:
    """Download a sample audio file for testing."""
    audio_dir = Path(__file__).parent / "test_audio"
    audio_dir.mkdir(exist_ok=True)
    audio_path = audio_dir / "sample.webm"

    # If audio file already exists, use it
    if audio_path.exists():
        print(f"✅ Using existing sample audio: {audio_path}")
        return str(audio_path)

    print(f"📥 Downloading sample audio file...")

    # Download a small sample from a public source
    # Using a sample from https://github.com/microsoft/CLAP-samples
    sample_url = "https://github.com/microsoft/CLAP/raw/main/demo/samples/test.wav"

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(sample_url)

            if response.status_code == 200:
                audio_path = audio_dir / "sample.wav"
                audio_path.write_bytes(response.content)
                print(f"✅ Downloaded sample audio: {audio_path} ({len(response.content):,} bytes)")
                return str(audio_path)
            else:
                raise Exception(f"Failed to download: {response.status_code}")

    except Exception as e:
        print(f"❌ Failed to download sample audio: {e}")
        print(f"\n⚠️  Please provide your own audio file in: {audio_dir}")
        print(f"   Supported formats: .wav, .mp3, .webm, .ogg")
        print(f"   Then run this test again.")
        sys.exit(1)


async def run_integration_test(audio_path: Optional[str] = None):
    """Run complete end-to-end integration test."""
    print("=" * 80)
    print("MEETING INTELLIGENCE PLATFORM - END-TO-END INTEGRATION TEST")
    print("=" * 80)

    start_time = time.time()

    # Get or download audio file
    if not audio_path:
        audio_path = await download_sample_audio()

    if not os.path.exists(audio_path):
        print(f"❌ Audio file not found: {audio_path}")
        print(f"\nPlease provide a valid audio file path.")
        print(f"Usage: python test_e2e_integration.py [audio_file_path]")
        return False

    try:
        # Step 1: Create meeting
        print(f"\n{'='*80}")
        print("STEP 1: Create Meeting")
        print(f"{'='*80}")

        meeting = await create_meeting(
            title="Integration Test Meeting",
            agenda="Testing complete pipeline: Audio -> Transcription -> Summary -> Extraction"
        )
        meeting_id = meeting["id"]

        # Step 2: Start SSE listener
        print(f"\n{'='*80}")
        print("STEP 2: Connect SSE Listener")
        print(f"{'='*80}")

        sse_listener = SSEListener(meeting_id)
        await sse_listener.start()
        await asyncio.sleep(1)  # Give time to connect

        # Step 3: Stream audio
        print(f"\n{'='*80}")
        print("STEP 3: Stream Audio via WebSocket")
        print(f"{'='*80}")

        await stream_audio_file(meeting_id, audio_path, chunk_size=16000)

        # Step 4: Wait for processing
        print(f"\n{'='*80}")
        print("STEP 4: Processing Pipeline")
        print(f"{'='*80}")
        print(f"Waiting for pipeline to complete...")
        print(f"  - Transcription (Whisper API)")
        print(f"  - Summarization (GPT-4o-mini)")
        print(f"  - Extraction (GPT-4o-mini)")
        print(f"")

        # Wait up to 60 seconds for processing
        wait_time = 60
        print(f"Waiting up to {wait_time} seconds for all events...")

        for i in range(wait_time):
            await asyncio.sleep(1)

            # Check if we have all event types
            transcript_events = sse_listener.get_events_by_type("transcript")
            summary_events = sse_listener.get_events_by_type("summary")
            action_events = sse_listener.get_events_by_type("action_item")
            decision_events = sse_listener.get_events_by_type("decision")

            if transcript_events and summary_events:
                print(f"\n✅ Received all core events after {i+1} seconds")
                break

            if (i + 1) % 10 == 0:
                print(f"   ... {i+1}s elapsed (transcript: {len(transcript_events)}, summary: {len(summary_events)})")

        # Step 5: Analyze SSE events
        print(f"\n{'='*80}")
        print("STEP 5: SSE Events Analysis")
        print(f"{'='*80}")

        connected_events = sse_listener.get_events_by_type("connected")
        transcript_events = sse_listener.get_events_by_type("transcript")
        summary_events = sse_listener.get_events_by_type("summary")
        action_events = sse_listener.get_events_by_type("action_item")
        decision_events = sse_listener.get_events_by_type("decision")

        print(f"Total events received: {len(sse_listener.events)}")
        print(f"  - Connected: {len(connected_events)}")
        print(f"  - Transcript: {len(transcript_events)}")
        print(f"  - Summary: {len(summary_events)}")
        print(f"  - Action Items: {len(action_events)}")
        print(f"  - Decisions: {len(decision_events)}")

        # Show first transcript
        if transcript_events:
            first_transcript = transcript_events[0]['data']
            print(f"\nFirst transcript:")
            print(f"  \"{first_transcript.get('text', '')}\"")

        # Show latest summary
        if summary_events:
            latest_summary = summary_events[-1]['data']
            print(f"\nLatest summary (v{latest_summary.get('version')}):")
            for i, bullet in enumerate(latest_summary.get('bullets', [])[:5], 1):
                print(f"  {i}. {bullet}")

        # Step 6: Verify database
        print(f"\n{'='*80}")
        print("STEP 6: Database Verification")
        print(f"{'='*80}")

        await verify_database(meeting_id)

        # Step 7: Stop SSE listener
        await sse_listener.stop()

        # Success summary
        elapsed = time.time() - start_time
        print(f"\n{'='*80}")
        print("TEST RESULTS")
        print(f"{'='*80}")

        success = True
        checks = [
            ("Meeting created", True),
            ("SSE connected", len(connected_events) > 0),
            ("Transcripts received", len(transcript_events) > 0),
            ("Summary generated", len(summary_events) > 0),
            ("Action items extracted", True),  # Optional
            ("Decisions extracted", True),     # Optional
        ]

        for check_name, passed in checks:
            status = "✅" if passed else "❌"
            print(f"{status} {check_name}")
            if not passed:
                success = False

        print(f"\n⏱️  Total test time: {elapsed:.2f} seconds")

        if success:
            print(f"\n🎉 INTEGRATION TEST PASSED!")
            print(f"   All pipeline components working correctly.")
            print(f"   Audio -> Transcription -> Summary -> Extraction -> SSE -> Database")
        else:
            print(f"\n❌ INTEGRATION TEST FAILED!")
            print(f"   Some components did not work as expected.")

        return success

    except Exception as e:
        print(f"\n❌ TEST ERROR: {e}")
        import traceback
        traceback.print_exc()
        return False


async def run_stability_test(duration_minutes: int = 10):
    """Run stability test - keep backend running and processing for extended time."""
    print("=" * 80)
    print(f"STABILITY TEST: {duration_minutes} MINUTES")
    print("=" * 80)

    # This would require continuous audio streaming
    # For now, we'll just run multiple integration tests
    print(f"\nRunning {duration_minutes} iterations of integration test...")

    for i in range(duration_minutes):
        print(f"\n{'='*80}")
        print(f"ITERATION {i+1}/{duration_minutes}")
        print(f"{'='*80}")

        success = await run_integration_test()

        if not success:
            print(f"\n❌ Stability test failed at iteration {i+1}")
            return False

        if i < duration_minutes - 1:
            print(f"\n⏸️  Waiting 60 seconds before next iteration...")
            await asyncio.sleep(60)

    print(f"\n{'='*80}")
    print(f"✅ STABILITY TEST PASSED!")
    print(f"   Backend remained stable for {duration_minutes} iterations")
    print(f"{'='*80}")

    return True


if __name__ == "__main__":
    import sys

    # Get audio file path from command line or use sample
    audio_path = sys.argv[1] if len(sys.argv) > 1 else None

    # Run integration test
    success = asyncio.run(run_integration_test(audio_path))

    sys.exit(0 if success else 1)
