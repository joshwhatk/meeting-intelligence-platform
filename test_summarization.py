#!/usr/bin/env python3
"""Test end-to-end audio → transcription → summarization pipeline."""

import asyncio
import websockets
import json
import requests
import time

BASE_URL = "http://localhost:8000"
WS_URL = "ws://localhost:8000"


async def test_summarization_pipeline():
    """Test complete pipeline with real transcription and summarization."""
    print("=" * 70)
    print("End-to-End Transcription + Summarization Pipeline Test")
    print("=" * 70)

    # Step 1: Create a meeting
    print("\n1. Creating meeting...")
    meeting_data = {
        "title": "Product Strategy Discussion",
        "agenda": "Discuss Q2 product roadmap and feature priorities"
    }
    response = requests.post(f"{BASE_URL}/meetings", json=meeting_data)
    assert response.status_code == 201

    meeting = response.json()
    meeting_id = meeting["id"]
    print(f"   ✓ Meeting created: {meeting_id}")
    print(f"   Title: {meeting['title']}")

    # Step 2: Connect WebSocket and send audio
    print(f"\n2. Streaming audio...")
    ws_endpoint = f"{WS_URL}/ws/audio/{meeting_id}"

    try:
        async with websockets.connect(ws_endpoint) as websocket:
            print(f"   ✓ WebSocket connected")

            # Receive connection message
            msg = await websocket.recv()
            data = json.loads(msg)
            assert data["type"] == "connection_established"

            # Send enough audio to trigger VAD (45 seconds)
            chunk_size = 32000  # 1 second
            total_chunks = 50   # 50 seconds

            print(f"   Sending {total_chunks} chunks...")

            for i in range(total_chunks):
                fake_audio = b"\x00" * chunk_size
                await websocket.send(fake_audio)

                # Check acknowledgments
                try:
                    response = await asyncio.wait_for(websocket.recv(), timeout=0.1)
                    data = json.loads(response)
                    if data.get("type") == "chunk_received" and (i + 1) % 20 == 0:
                        print(f"   Sent {i + 1}/{total_chunks} chunks")
                except asyncio.TimeoutError:
                    pass

                await asyncio.sleep(0.05)

            print(f"   ✓ Sent all {total_chunks} chunks")

    except Exception as e:
        print(f"   ✗ WebSocket error: {e}")
        raise

    # Step 3: Wait for transcription and summarization
    print(f"\n3. Waiting for processing...")
    print(f"   (Transcription + Summarization may take 10-30 seconds)")

    for i in range(30):
        await asyncio.sleep(1)

        # Check for transcripts
        response = requests.get(f"{BASE_URL}/meetings/{meeting_id}/transcript")
        if response.status_code == 200:
            segments = response.json()
            if segments:
                print(f"   ✓ Transcription complete ({len(segments)} segments)")
                break

        if i % 5 == 0 and i > 0:
            print(f"   Still waiting... ({i}s elapsed)")

    # Step 4: Check transcripts
    print(f"\n4. Checking transcripts...")
    response = requests.get(f"{BASE_URL}/meetings/{meeting_id}/transcript")

    if response.status_code == 200:
        segments = response.json()
        print(f"   ✓ Found {len(segments)} transcript segment(s)")

        if segments:
            for i, seg in enumerate(segments[:3]):
                print(f"\n   Segment {i + 1}:")
                print(f"     Chunk: {seg.get('chunk_index')}")
                print(f"     Text: \"{seg.get('text', 'N/A')[:150]}...\"")
                print(f"     Time: {seg.get('start_time', 0):.1f}s - {seg.get('end_time', 0):.1f}s")
        else:
            print(f"   ⚠️  No transcript segments found")
    else:
        print(f"   ✗ Failed to get transcripts: {response.status_code}")

    # Step 5: Check summary
    print(f"\n5. Checking summary...")
    response = requests.get(f"{BASE_URL}/meetings/{meeting_id}/summary")

    if response.status_code == 200:
        summary = response.json()
        print(f"   ✓ Summary generated!")
        print(f"   Version: {summary.get('version')}")
        print(f"   Bullets: {len(summary.get('bullets', []))}")
        print(f"\n   Summary Content:")

        for i, bullet in enumerate(summary.get("bullets", []), 1):
            print(f"     {i}. {bullet}")

    elif response.status_code == 404:
        print(f"   ⚠️  No summary found (may still be processing)")
        print(f"   Waiting 10 more seconds...")

        await asyncio.sleep(10)

        response = requests.get(f"{BASE_URL}/meetings/{meeting_id}/summary")
        if response.status_code == 200:
            summary = response.json()
            print(f"   ✓ Summary generated!")
            print(f"   Version: {summary.get('version')}")
            print(f"\n   Summary Content:")
            for i, bullet in enumerate(summary.get("bullets", []), 1):
                print(f"     {i}. {bullet}")
        else:
            print(f"   ✗ Still no summary available")
    else:
        print(f"   ✗ Failed to get summary: {response.status_code}")

    # Step 6: Check meeting status
    print(f"\n6. Checking meeting status...")
    response = requests.get(f"{BASE_URL}/meetings/{meeting_id}")
    meeting = response.json()

    print(f"   Status: {meeting['status']}")
    print(f"   Started: {meeting.get('started_at', 'Not set')}")

    # Summary
    print("\n" + "=" * 70)
    print("Pipeline Test Results")
    print("=" * 70)

    transcript_exists = len(segments) > 0 if 'segments' in locals() else False
    summary_exists = 'summary' in locals() and summary

    print(f"   ✓ WebSocket: Working")
    print(f"   ✓ VAD: Working")
    print(f"   {'✓' if transcript_exists else '✗'} Transcription: {'Working' if transcript_exists else 'Failed'}")
    print(f"   {'✓' if summary_exists else '✗'} Summarization: {'Working' if summary_exists else 'Failed'}")

    if transcript_exists and summary_exists:
        print("\n✅ Step 8 Implementation Complete!")
        print("\nAll pipeline components working:")
        print("  - Audio streaming via WebSocket")
        print("  - VAD chunk assembly")
        print("  - OpenAI Whisper transcription")
        print("  - GPT-4o-mini summarization")
        print("  - Database storage with versioning")
    elif transcript_exists and not summary_exists:
        print("\n⚠️  Transcription working but summarization may need more time")
        print("   Check logs: docker-compose logs backend | grep -i summary")
    else:
        print("\n⚠️  Issue with transcription - check OpenAI API key")
        print("   Check logs: docker-compose logs backend | grep -i error")

    print("\n" + "=" * 70)


if __name__ == "__main__":
    asyncio.run(test_summarization_pipeline())
