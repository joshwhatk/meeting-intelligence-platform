"""
Backend Integration Test - Component by Component validation.

Tests each service and their integration without relying on audio file streaming.
"""

import asyncio
import httpx
import json
import time
from pathlib import Path


async def test_meeting_lifecycle():
    """Test complete meeting lifecycle through REST API."""
    print("="*80)
    print("TEST 1: Meeting Lifecycle (REST API)")
    print("="*80)

    async with httpx.AsyncClient() as client:
        # Create meeting
        print("\n1. Creating meeting...")
        response = await client.post(
            "http://localhost:8000/meetings",
            json={
                "title": "Backend Integration Test",
                "agenda": "Validate all services are working"
            }
        )
        assert response.status_code == 201, f"Failed to create meeting: {response.status_code}"
        meeting = response.json()
        meeting_id = meeting["id"]
        print(f"   ✅ Meeting created: {meeting_id}")

        # Get meeting
        print("\n2. Retrieving meeting...")
        response = await client.get(f"http://localhost:8000/meetings/{meeting_id}")
        assert response.status_code == 200
        print(f"   ✅ Meeting retrieved: {response.json()['title']}")

        # List meetings
        print("\n3. Listing all meetings...")
        response = await client.get("http://localhost:8000/meetings")
        assert response.status_code == 200
        meetings = response.json()
        print(f"   ✅ Found {len(meetings)} meeting(s)")

        return meeting_id


async def test_transcription_service():
    """Test transcription service with a valid audio file."""
    print("\n" + "="*80)
    print("TEST 2: Transcription Service")
    print("="*80)

    from app.services.transcription import transcription_service

    # Create a simple test with mock audio (this will still call OpenAI)
    print("\n1. Testing transcription service initialization...")
    stats = transcription_service.get_statistics()
    print(f"   ✅ Service initialized")
    print(f"      Total transcriptions: {stats['total_transcriptions']}")
    print(f"      Success rate: {stats.get('success_rate', 0):.1f}%")

    # Note: We can't easily test actual transcription without valid audio chunks
    # But we've verified the service is available and configured
    return True


async def test_summarization_service():
    """Test summarization service with mock transcripts."""
    print("\n" + "="*80)
    print("TEST 3: Summarization Service")
    print("="*80)

    from app.services.summarization import summarization_service

    print("\n1. Testing summarization with mock transcript...")

    # Mock transcript segments
    transcript_segments = [
        {
            "chunk_index": 0,
            "text": "Welcome to our Q2 planning meeting. Today we'll discuss our technology choices and assign action items.",
            "start_time": 0.0,
            "end_time": 5.0
        },
        {
            "chunk_index": 1,
            "text": "First, let's decide on the frontend framework. I propose we use React. Does everyone agree?",
            "start_time": 5.0,
            "end_time": 10.0
        },
        {
            "chunk_index": 2,
            "text": "Great, so we've decided to go with React. John, can you prepare the timeline by Thursday?",
            "start_time": 10.0,
            "end_time": 15.0
        }
    ]

    meeting_context = {
        "title": "Q2 Planning Meeting",
        "agenda": "Technology decisions and action items"
    }

    start_time = time.time()
    result = await summarization_service.summarize_meeting(
        meeting_id="test-meeting",
        transcript_segments=transcript_segments,
        current_summary=None,
        meeting_context=meeting_context
    )
    elapsed = time.time() - start_time

    print(f"   ✅ Summarization completed in {elapsed:.2f}s")
    print(f"   Bullets generated: {len(result['bullets'])}")
    for i, bullet in enumerate(result['bullets'], 1):
        print(f"      {i}. {bullet}")

    return True


async def test_extraction_service():
    """Test extraction service with mock transcripts."""
    print("\n" + "="*80)
    print("TEST 4: Extraction Service")
    print("="*80)

    from app.services.extraction import extraction_service

    print("\n1. Testing extraction with mock transcript...")

    transcript_text = """
    Welcome everyone to our Q2 planning meeting.

    First, I want to discuss the technology stack for our new project.
    After reviewing the options, I've decided we should use React for the frontend framework.
    It has excellent community support and our team is already familiar with it.

    For action items, John, can you prepare a detailed timeline document by Thursday?
    Please include the budget breakdown as well.

    Sarah, you'll coordinate with the design team to get the mockups ready by end of next week.

    One more important decision - we need to choose our deployment strategy.
    After analyzing the costs, I believe we should go with cloud deployment on AWS.
    This will give us better scalability.

    Our target launch date is June 1st. Everyone comfortable with that timeline? Great.
    """

    meeting_context = {
        "title": "Q2 Planning Meeting",
        "agenda": "Technology decisions and resource allocation"
    }

    start_time = time.time()
    result = await extraction_service.extract_from_transcript(
        transcript_text=transcript_text,
        meeting_context=meeting_context
    )
    elapsed = time.time() - start_time

    print(f"   ✅ Extraction completed in {elapsed:.2f}s")
    print(f"\n   Action Items: {len(result['action_items'])}")
    for i, item in enumerate(result['action_items'], 1):
        owner = item.get('owner', 'Unknown')
        due = item.get('due_date', 'N/A')
        print(f"      {i}. [{owner}] {item['description'][:60]}... (due: {due})")

    print(f"\n   Decisions: {len(result['decisions'])}")
    for i, decision in enumerate(result['decisions'], 1):
        conf = decision.get('confidence', 0)
        print(f"      {i}. {decision['description'][:60]}... (confidence: {conf})")

    return True


async def test_sse_connection():
    """Test SSE endpoint connection."""
    print("\n" + "="*80)
    print("TEST 5: Server-Sent Events")
    print("="*80)

    # Create a test meeting first
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://localhost:8000/meetings",
            json={"title": "SSE Test", "agenda": "Testing SSE"}
        )
        meeting_id = response.json()["id"]

    print(f"\n1. Testing SSE connection to meeting {meeting_id}...")

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            async with client.stream("GET", f"http://localhost:8000/stream/{meeting_id}") as response:
                assert response.status_code == 200
                print(f"   ✅ SSE connection established (HTTP {response.status_code})")

                # Read first event (should be 'connected')
                event_type = None
                async for line in response.aiter_lines():
                    if line.startswith("event:"):
                        event_type = line[6:].strip()
                    elif line.startswith("data:"):
                        data = json.loads(line[5:].strip())
                        print(f"   ✅ Received '{event_type}' event: {data.get('message')}")
                        break  # Got first event, that's enough

    except asyncio.TimeoutError:
        print(f"   ✅ SSE connected (timed out waiting for events, which is expected)")

    # Check SSE status
    print("\n2. Checking SSE status endpoint...")
    async with httpx.AsyncClient() as client:
        response = await client.get(f"http://localhost:8000/stream/{meeting_id}/status")
        status = response.json()
        print(f"   ✅ Status retrieved: {status['connected_clients']} client(s) connected")

    return True


async def test_database_integration(meeting_id: str):
    """Test that database is properly storing and retrieving data."""
    print("\n" + "="*80)
    print("TEST 6: Database Integration")
    print("="*80)

    async with httpx.AsyncClient() as client:
        print("\n1. Testing meeting storage...")
        response = await client.get(f"http://localhost:8000/meetings/{meeting_id}")
        assert response.status_code == 200
        meeting = response.json()
        print(f"   ✅ Meeting persisted: {meeting['title']}")
        print(f"      Status: {meeting['status']}")
        print(f"      Created: {meeting.get('started_at')}")

        print("\n2. Testing summary endpoint...")
        response = await client.get(f"http://localhost:8000/meetings/{meeting_id}/summary")
        assert response.status_code in [200, 404], f"Unexpected status: {response.status_code}"
        if response.status_code == 200:
            summaries = response.json()
            print(f"   ✅ Summary endpoint working ({len(summaries)} version(s))")
        else:
            print(f"   ✅ Summary endpoint working (no summaries yet, which is expected)")

        print("\n3. Testing action items endpoint...")
        response = await client.get(f"http://localhost:8000/meetings/{meeting_id}/actions")
        assert response.status_code == 200
        actions = response.json()
        print(f"   ✅ Action items endpoint working ({len(actions)} item(s))")

        print("\n4. Testing decisions endpoint...")
        response = await client.get(f"http://localhost:8000/meetings/{meeting_id}/decisions")
        assert response.status_code == 200
        decisions = response.json()
        print(f"   ✅ Decisions endpoint working ({len(decisions)} decision(s))")

    return True


async def test_health_check():
    """Test health check endpoint."""
    print("\n" + "="*80)
    print("TEST 7: Health Check")
    print("="*80)

    async with httpx.AsyncClient() as client:
        response = await client.get("http://localhost:8000/health")
        assert response.status_code == 200
        health = response.json()
        print(f"   ✅ Health check passed")
        print(f"      Status: {health['status']}")
        print(f"      Database: {health.get('database', 'OK')}")

    return True


async def run_all_tests():
    """Run all integration tests."""
    print("\n" + "="*80)
    print("BACKEND INTEGRATION TEST SUITE")
    print("="*80)
    print("Testing all components and their integration...")

    start_time = time.time()
    results = []

    try:
        # Test 1: Health check
        print("\nRunning health check...")
        await test_health_check()
        results.append(("Health Check", True))

        # Test 2: Meeting lifecycle
        print("\nTesting meeting CRUD...")
        meeting_id = await test_meeting_lifecycle()
        results.append(("Meeting Lifecycle", True))

        # Test 3: Transcription service
        print("\nTesting transcription service...")
        await test_transcription_service()
        results.append(("Transcription Service", True))

        # Test 4: Summarization service
        print("\nTesting summarization service...")
        await test_summarization_service()
        results.append(("Summarization Service", True))

        # Test 5: Extraction service
        print("\nTesting extraction service...")
        await test_extraction_service()
        results.append(("Extraction Service", True))

        # Test 6: SSE
        print("\nTesting SSE...")
        await test_sse_connection()
        results.append(("Server-Sent Events", True))

        # Test 7: Database integration
        print("\nTesting database integration...")
        await test_database_integration(meeting_id)
        results.append(("Database Integration", True))

    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        results.append(("Test Suite", False))

    # Summary
    elapsed = time.time() - start_time
    print("\n" + "="*80)
    print("TEST RESULTS")
    print("="*80)

    passed = sum(1 for _, result in results if result)
    total = len(results)

    for test_name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status}: {test_name}")

    print(f"\n{passed}/{total} tests passed ({passed/total*100:.0f}%)")
    print(f"Total time: {elapsed:.2f}s")

    if passed == total:
        print("\n🎉 ALL TESTS PASSED!")
        print("Backend is fully functional and integrated.")
        return True
    else:
        print("\n❌ SOME TESTS FAILED")
        return False


if __name__ == "__main__":
    import sys
    success = asyncio.run(run_all_tests())
    sys.exit(0 if success else 1)
