#!/usr/bin/env python3
"""Test WebSocket with enough audio to trigger VAD chunk completion."""

import asyncio
import websockets
import json
import uuid

MEETING_ID = str(uuid.uuid4())
WEBSOCKET_URL = f"ws://localhost:8000/ws/audio/{MEETING_ID}"


async def test_vad_chunk():
    """Send enough audio data to trigger a complete VAD chunk."""
    print(f"Testing VAD chunk completion for meeting {MEETING_ID}")
    print(f"Connecting to {WEBSOCKET_URL}\n")

    try:
        async with websockets.connect(WEBSOCKET_URL) as websocket:
            print("✓ WebSocket connected successfully!")

            # Receive connection established message
            message = await websocket.recv()
            print(f"✓ Received: {message}\n")

            # VAD max chunk size is 45 seconds at 32KB/second = 1,440,000 bytes
            # Send chunks that will exceed this threshold
            chunk_size = 32000  # 1 second of audio at 16kHz mono 16-bit
            total_chunks = 50   # Send 50 seconds worth of audio

            print(f"Sending {total_chunks} chunks of {chunk_size} bytes each ({total_chunks * chunk_size:,} bytes total)")
            print("Expected: 1 complete VAD chunk after ~45 seconds of audio\n")

            for i in range(total_chunks):
                fake_audio = b"\x00" * chunk_size
                await websocket.send(fake_audio)

                if (i + 1) % 10 == 0:
                    print(f"  Sent {i + 1}/{total_chunks} chunks ({(i + 1) * chunk_size:,} bytes)")

                # Check for acknowledgments and complete chunks
                try:
                    response = await asyncio.wait_for(websocket.recv(), timeout=0.1)
                    data = json.loads(response)
                    if data.get("type") == "chunk_received":
                        vad_ready = data.get("vad_chunks_ready", 0)
                        vad_duration = data.get("vad_buffer_duration", 0)
                        print(f"    VAD Status: {vad_ready} chunks ready, {vad_duration}s buffered")
                except asyncio.TimeoutError:
                    pass

                await asyncio.sleep(0.05)  # Small delay

            print(f"\n✓ Sent all {total_chunks} chunks ({total_chunks * chunk_size:,} bytes)")

            # Get final stats
            print("\nWaiting for final acknowledgment...")
            try:
                response = await asyncio.wait_for(websocket.recv(), timeout=2.0)
                data = json.loads(response)
                print(f"Final stats: {json.dumps(data, indent=2)}")
            except asyncio.TimeoutError:
                pass

            print("\n✓ Test completed successfully!")

    except Exception as e:
        print(f"✗ Error: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(test_vad_chunk())
