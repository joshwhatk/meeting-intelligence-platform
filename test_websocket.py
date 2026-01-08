#!/usr/bin/env python3
"""Test WebSocket audio streaming endpoint."""

import asyncio
import websockets
import json

MEETING_ID = "44b1b001-fd55-47bd-aa45-0ca9d4b8fa2b"
WEBSOCKET_URL = f"ws://localhost:8000/ws/audio/{MEETING_ID}"


async def test_websocket():
    """Test WebSocket connection and send fake audio data."""
    print(f"Connecting to {WEBSOCKET_URL}")

    try:
        async with websockets.connect(WEBSOCKET_URL) as websocket:
            print("✓ WebSocket connected successfully!")

            # Receive connection established message
            message = await websocket.recv()
            print(f"✓ Received: {message}")

            # Send 5 chunks of fake audio data
            for i in range(5):
                # Create fake audio data (1KB of zeros)
                fake_audio = b"\x00" * 1024
                await websocket.send(fake_audio)
                print(f"✓ Sent audio chunk {i+1} (1024 bytes)")

                # Wait for acknowledgment
                try:
                    response = await asyncio.wait_for(
                        websocket.recv(), timeout=2.0
                    )
                    print(f"  Received: {response}")
                except asyncio.TimeoutError:
                    pass

                await asyncio.sleep(0.5)

            print("\n✓ Test completed successfully!")

    except Exception as e:
        print(f"✗ Error: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(test_websocket())
