"""Test Server-Sent Events (SSE) endpoint with multiple clients."""

import asyncio
import httpx
import json
import time
from typing import Optional


class SSEClient:
    """SSE client that connects to the /stream endpoint."""

    def __init__(self, client_id: str, meeting_id: str):
        self.client_id = client_id
        self.meeting_id = meeting_id
        self.events_received = []
        self.is_running = False

    async def connect(self, duration: Optional[float] = None):
        """
        Connect to SSE endpoint and listen for events.

        Args:
            duration: How long to listen (seconds), None for indefinite
        """
        url = f"http://localhost:8000/stream/{self.meeting_id}"
        print(f"[{self.client_id}] Connecting to {url}...")

        start_time = time.time()
        self.is_running = True

        try:
            async with httpx.AsyncClient() as client:
                async with client.stream("GET", url) as response:
                    print(f"[{self.client_id}] Connected! Status: {response.status_code}")

                    if response.status_code != 200:
                        print(f"[{self.client_id}] Error: {await response.aread()}")
                        return

                    # Read SSE events
                    async for line in response.aiter_lines():
                        # Check duration timeout
                        if duration and (time.time() - start_time) > duration:
                            print(f"[{self.client_id}] Duration expired, closing connection")
                            break

                        if not line:
                            continue

                        # Parse SSE format
                        if line.startswith("event:"):
                            event_type = line[6:].strip()
                        elif line.startswith("data:"):
                            data_str = line[5:].strip()
                            try:
                                data = json.loads(data_str)
                                event = {
                                    "type": event_type if 'event_type' in locals() else "unknown",
                                    "data": data,
                                    "timestamp": time.time()
                                }
                                self.events_received.append(event)
                                print(f"[{self.client_id}] Received '{event['type']}' event: {data}")
                            except json.JSONDecodeError:
                                print(f"[{self.client_id}] Could not parse data: {data_str}")
                        elif line.startswith(":"):
                            # Comment (keepalive)
                            print(f"[{self.client_id}] Keepalive")

        except Exception as e:
            print(f"[{self.client_id}] Error: {e}")
        finally:
            self.is_running = False
            print(f"[{self.client_id}] Disconnected. Received {len(self.events_received)} events")

    def get_events_by_type(self, event_type: str):
        """Get all events of a specific type."""
        return [e for e in self.events_received if e["type"] == event_type]


async def create_test_meeting():
    """Create a test meeting and return its ID."""
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://localhost:8000/meetings",
            json={
                "title": "SSE Test Meeting",
                "agenda": "Testing Server-Sent Events with multiple clients"
            }
        )

        if response.status_code != 201:
            raise Exception(f"Failed to create meeting: {response.status_code} - {response.text}")

        meeting = response.json()
        meeting_id = meeting["id"]
        print(f"Created test meeting: {meeting_id}")
        return meeting_id


async def check_sse_status(meeting_id: str):
    """Check SSE connection status for a meeting."""
    async with httpx.AsyncClient() as client:
        response = await client.get(f"http://localhost:8000/stream/{meeting_id}/status")

        if response.status_code == 200:
            status = response.json()
            print(f"SSE Status: {status}")
            return status
        else:
            print(f"Failed to get status: {response.status_code}")
            return None


async def list_active_streams():
    """List all active SSE streams."""
    async with httpx.AsyncClient() as client:
        response = await client.get("http://localhost:8000/stream/active")

        if response.status_code == 200:
            data = response.json()
            print(f"Active streams: {data}")
            return data
        else:
            print(f"Failed to list streams: {response.status_code}")
            return None


async def test_multiple_clients():
    """Test SSE with multiple clients connecting to the same meeting."""
    print("=" * 70)
    print("SSE Test: Multiple Clients")
    print("=" * 70)

    # Create a test meeting
    meeting_id = await create_test_meeting()

    # Create two SSE clients
    client1 = SSEClient("Client-1", meeting_id)
    client2 = SSEClient("Client-2", meeting_id)

    # Start both clients listening
    print("\nStarting SSE clients...")
    listen_duration = 10.0  # Listen for 10 seconds

    # Run clients concurrently
    client_tasks = [
        asyncio.create_task(client1.connect(duration=listen_duration)),
        asyncio.create_task(client2.connect(duration=listen_duration))
    ]

    # Give clients time to connect
    await asyncio.sleep(1)

    # Check status
    print("\n" + "=" * 70)
    print("Checking SSE connection status...")
    print("=" * 70)
    await check_sse_status(meeting_id)
    await list_active_streams()

    # Wait for clients to finish or timeout
    print("\n" + "=" * 70)
    print(f"Listening for {listen_duration} seconds...")
    print("=" * 70)
    await asyncio.gather(*client_tasks)

    # Summary
    print("\n" + "=" * 70)
    print("Test Results")
    print("=" * 70)
    print(f"Client 1 received {len(client1.events_received)} events")
    print(f"Client 2 received {len(client2.events_received)} events")

    # Event breakdown
    for client in [client1, client2]:
        print(f"\n{client.client_id} events by type:")
        event_types = set(e["type"] for e in client.events_received)
        for event_type in event_types:
            count = len(client.get_events_by_type(event_type))
            print(f"  - {event_type}: {count}")

    # Check status after disconnect
    print("\n" + "=" * 70)
    print("Checking status after disconnect...")
    print("=" * 70)
    await asyncio.sleep(1)  # Give time for cleanup
    await check_sse_status(meeting_id)
    await list_active_streams()

    return client1, client2, meeting_id


async def test_single_client_with_events():
    """Test SSE client receiving actual events from the pipeline."""
    print("\n" + "=" * 70)
    print("SSE Test: Single Client with Mock Events")
    print("=" * 70)

    # Create a test meeting
    meeting_id = await create_test_meeting()

    # Create SSE client
    client = SSEClient("Test-Client", meeting_id)

    # Start client in background
    client_task = asyncio.create_task(client.connect(duration=15.0))

    # Wait for connection
    await asyncio.sleep(1)

    # Now we can manually trigger events by calling the event_broadcaster
    # But since we're outside the FastAPI app, we can't directly access it
    # Instead, we'll just verify the client can connect and receive the initial "connected" event

    print("\nClient should have received 'connected' event...")
    print("To test full pipeline events, we would need to:")
    print("  1. Upload audio via WebSocket")
    print("  2. Which triggers transcription -> summary -> extraction")
    print("  3. Which broadcasts events to all connected SSE clients")

    # Wait for client to finish
    await client_task

    # Show results
    print("\n" + "=" * 70)
    print("Test Results")
    print("=" * 70)
    print(f"Received {len(client.events_received)} events")

    for event in client.events_received:
        print(f"  - {event['type']}: {event['data']}")

    return client, meeting_id


async def main():
    """Run all SSE tests."""
    print("\n" + "=" * 70)
    print("Server-Sent Events (SSE) Testing")
    print("=" * 70)

    # Test 1: Multiple clients
    try:
        client1, client2, meeting_id = await test_multiple_clients()

        # Both clients should have received the "connected" event
        assert len(client1.events_received) > 0, "Client 1 received no events"
        assert len(client2.events_received) > 0, "Client 2 received no events"

        # Both should have "connected" event
        connected_events_1 = client1.get_events_by_type("connected")
        connected_events_2 = client2.get_events_by_type("connected")

        assert len(connected_events_1) > 0, "Client 1 didn't receive 'connected' event"
        assert len(connected_events_2) > 0, "Client 2 didn't receive 'connected' event"

        print("\n✅ Multiple client test PASSED")
        print(f"   - Both clients connected successfully")
        print(f"   - Both received initial 'connected' event")

    except AssertionError as e:
        print(f"\n❌ Multiple client test FAILED: {e}")
    except Exception as e:
        print(f"\n❌ Multiple client test ERROR: {e}")

    # Test 2: Single client
    try:
        client, meeting_id = await test_single_client_with_events()

        assert len(client.events_received) > 0, "Client received no events"

        print("\n✅ Single client test PASSED")
        print(f"   - Client connected successfully")
        print(f"   - Received {len(client.events_received)} event(s)")

    except AssertionError as e:
        print(f"\n❌ Single client test FAILED: {e}")
    except Exception as e:
        print(f"\n❌ Single client test ERROR: {e}")

    print("\n" + "=" * 70)
    print("SSE Testing Complete")
    print("=" * 70)
    print("\nNext Steps:")
    print("  1. To test full pipeline events, send audio via WebSocket:")
    print("     - Connect to ws://localhost:8000/audio/{meeting_id}")
    print("     - Send audio chunks")
    print("     - SSE clients will receive transcript/summary/action_item/decision events")
    print("  2. Frontend integration (Step 12-15) will do this automatically")


if __name__ == "__main__":
    asyncio.run(main())
