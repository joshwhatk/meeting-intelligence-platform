# Local Prototype - Meeting Intelligence Platform

## Overview

This document outlines a **single-user local prototype** optimized for your M3 MacBook Pro. The goal is to validate core functionality with minimal infrastructure complexity while using the current directory for all systems.

**Key Decisions:**
- ✅ Microphone input (live speech)
- ✅ OpenAI Whisper API for transcription
- ✅ OpenAI API (GPT-4o-mini) for summarization/extraction
- ✅ Full web UI with real-time HUD
- ✅ Docker-compose for orchestration
- ✅ Single user (auth optional/skipped)

---

## Simplified Architecture

```
┌─────────────────────────────────────────────────────────┐
│  Frontend (Next.js)                                     │
│  - http://localhost:3000                                │
│  - Real-time HUD display                                │
│  - Microphone capture via Web Audio API                 │
└────────────────┬────────────────────────────────────────┘
                 │ WebSocket (audio) + SSE (updates)
                 ↓
┌─────────────────────────────────────────────────────────┐
│  Backend (FastAPI)                                      │
│  - http://localhost:8000                                │
│  - WebSocket audio receiver                             │
│  - VAD (Silero or webrtcvad)                           │
│  - Chunk assembly                                       │
│  - OpenAI Whisper API calls                             │
│  - OpenAI GPT-4o-mini for reasoning                     │
│  - SSE broadcaster for HUD updates                      │
└────────────────┬────────────────────────────────────────┘
                 │
┌────────────────▼────────────────────────────────────────┐
│  SQLite Database (./data/meeting.db)                    │
│  - Meetings, transcript segments, summaries, actions    │
└─────────────────────────────────────────────────────────┘
```

**Why This Simplification?**
- No Temporal (overkill for single user - use async tasks)
- No Redis (in-memory state sufficient for one meeting at a time)
- No PostgreSQL (SQLite is easier, file-based)
- No Go service (Python can handle single audio stream)
- No separate auth service (single user)

---

## Directory Structure

```
meeting-intelligence-platform/
├── docker-compose.yml           # Optional: if you want containerized backend
├── .env                         # API keys and config
├── .gitignore
│
├── backend/
│   ├── Dockerfile               # For containerized deployment
│   ├── pyproject.toml           # Poetry dependencies
│   ├── poetry.lock
│   ├── requirements.txt         # Or pip if you prefer
│   │
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py              # FastAPI app entrypoint
│   │   ├── config.py            # Settings (OpenAI keys, etc)
│   │   │
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   ├── audio.py         # WebSocket endpoint for audio
│   │   │   ├── meetings.py      # REST endpoints
│   │   │   └── sse.py           # Server-sent events for HUD
│   │   │
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   ├── vad.py           # Voice Activity Detection
│   │   │   ├── transcription.py # OpenAI Whisper API client
│   │   │   ├── summarization.py # GPT-4o-mini for summaries
│   │   │   └── extraction.py    # Extract actions/decisions
│   │   │
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── database.py      # SQLAlchemy setup
│   │   │   └── schemas.py       # Pydantic models + DB tables
│   │   │
│   │   └── utils/
│   │       ├── __init__.py
│   │       └── audio_processing.py # Chunk assembly, encoding
│   │
│   └── tests/
│       └── test_basic.py
│
├── frontend/
│   ├── package.json
│   ├── next.config.js
│   ├── tsconfig.json
│   ├── tailwind.config.js
│   │
│   ├── src/
│   │   ├── app/
│   │   │   ├── layout.tsx       # Root layout
│   │   │   ├── page.tsx         # Home page
│   │   │   └── meeting/
│   │   │       └── [id]/
│   │   │           └── page.tsx # Meeting HUD view
│   │   │
│   │   ├── components/
│   │   │   ├── AudioRecorder.tsx    # Mic capture
│   │   │   ├── TranscriptView.tsx   # Live transcript
│   │   │   ├── SummaryPanel.tsx     # Running summary
│   │   │   ├── ActionItems.tsx      # Decisions/actions
│   │   │   └── AgendaAlignment.tsx  # On-track indicator
│   │   │
│   │   ├── hooks/
│   │   │   ├── useAudioStream.ts    # WebSocket audio sender
│   │   │   ├── useMeetingSSE.ts     # SSE listener
│   │   │   └── useMeetingState.ts   # Zustand store
│   │   │
│   │   └── lib/
│   │       ├── api.ts           # Fetch wrappers
│   │       └── audio.ts         # Web Audio API helpers
│   │
│   └── public/
│       └── favicon.ico
│
└── data/
    ├── meeting.db               # SQLite database (gitignored)
    └── audio_chunks/            # Optional: save raw audio
```

---

## Technology Stack

### Backend

```yaml
Language: Python 3.11+
Framework: FastAPI 0.104+
ASGI Server: uvicorn
Database ORM: SQLAlchemy 2.0 (async)
Validation: Pydantic v2

Audio Processing:
  - VAD: silero-vad (ONNX) or py-webrtcvad
  - Encoding: pydub (FFmpeg wrapper)
  - Streaming: websockets library

APIs:
  - OpenAI Python SDK (whisper + gpt-4o-mini)

Key Libraries:
  - httpx (async HTTP client)
  - python-multipart (file uploads)
  - python-dotenv (environment variables)
  - sse-starlette (Server-Sent Events)
```

### Frontend

```yaml
Framework: Next.js 14 (App Router)
Language: TypeScript
Styling: Tailwind CSS
State: Zustand (simple global state)
UI Components: shadcn/ui (or headless UI)

Key Libraries:
  - @tanstack/react-query (server state)
  - EventSource (SSE client, browser native)
  - Web Audio API (microphone capture)
  - recharts (optional: visualizations)
```

---

## Setup Instructions

### Prerequisites

```bash
# Install system dependencies
brew install python@3.11 node ffmpeg

# Install Poetry (Python package manager)
curl -sSL https://install.python-poetry.org | python3 -

# Verify installations
python3 --version  # Should be 3.11+
node --version     # Should be 18+
ffmpeg -version
```

### Environment Variables

Create `.env` file in project root:

```bash
# OpenAI API
OPENAI_API_KEY=sk-proj-...

# Backend Config
BACKEND_HOST=localhost
BACKEND_PORT=8000
DATABASE_URL=sqlite:///./data/meeting.db

# Frontend Config
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000
```

**Security Note:** Add `.env` to `.gitignore` immediately.

---

## Running the Prototype

### Option A: Direct Execution (Recommended for Development)

**Terminal 1: Backend**
```bash
cd backend

# Install dependencies
poetry install
# OR with pip:
pip install -r requirements.txt

# Run migrations (create tables)
poetry run alembic upgrade head
# OR manually with SQLAlchemy (initial prototype)

# Start FastAPI server
poetry run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Terminal 2: Frontend**
```bash
cd frontend

# Install dependencies
npm install

# Start Next.js dev server
npm run dev
```

**Access:**
- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- API Docs: http://localhost:8000/docs

---

### Option B: Docker Compose (Closer to Production)

**docker-compose.yml**
```yaml
version: '3.9'

services:
  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile
    ports:
      - "8000:8000"
    volumes:
      - ./backend:/app
      - ./data:/app/data
    env_file:
      - .env
    environment:
      - DATABASE_URL=sqlite:////app/data/meeting.db
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile
    ports:
      - "3000:3000"
    volumes:
      - ./frontend:/app
      - /app/node_modules
      - /app/.next
    env_file:
      - .env
    environment:
      - NEXT_PUBLIC_API_URL=http://localhost:8000
      - NEXT_PUBLIC_WS_URL=ws://localhost:8000
    command: npm run dev
    depends_on:
      - backend
```

**Run with Docker:**
```bash
# Start all services
docker-compose up --build

# Stop
docker-compose down

# View logs
docker-compose logs -f backend
```

---

## Core Implementation Details

### 1. Audio Capture and Streaming (Frontend)

**`frontend/src/hooks/useAudioStream.ts`**
```typescript
import { useEffect, useRef, useState } from 'react';

export function useAudioStream(meetingId: string) {
  const [isRecording, setIsRecording] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);

  const startRecording = async () => {
    try {
      // Request microphone access
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          sampleRate: 16000, // Whisper prefers 16kHz
          echoCancellation: true,
          noiseSuppression: true,
        },
      });

      // Connect WebSocket
      const ws = new WebSocket(
        `${process.env.NEXT_PUBLIC_WS_URL}/ws/audio/${meetingId}`
      );
      wsRef.current = ws;

      ws.onopen = () => {
        console.log('WebSocket connected');

        // Create MediaRecorder to capture audio
        const mediaRecorder = new MediaRecorder(stream, {
          mimeType: 'audio/webm;codecs=opus',
        });
        mediaRecorderRef.current = mediaRecorder;

        // Send audio chunks every 1 second
        mediaRecorder.ondataavailable = (event) => {
          if (event.data.size > 0 && ws.readyState === WebSocket.OPEN) {
            ws.send(event.data);
          }
        };

        // Start recording with 1-second chunks
        mediaRecorder.start(1000);
        setIsRecording(true);
      };

      ws.onerror = (error) => {
        console.error('WebSocket error:', error);
        stopRecording();
      };

    } catch (error) {
      console.error('Error accessing microphone:', error);
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current) {
      mediaRecorderRef.current.stop();
      mediaRecorderRef.current.stream.getTracks().forEach(track => track.stop());
    }
    if (wsRef.current) {
      wsRef.current.close();
    }
    setIsRecording(false);
  };

  useEffect(() => {
    return () => {
      stopRecording();
    };
  }, []);

  return { isRecording, startRecording, stopRecording };
}
```

---

### 2. Audio Processing Backend (Python)

**`backend/app/api/audio.py`**
```python
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.services.vad import VADProcessor
from app.services.transcription import TranscriptionService
from app.models.database import get_db
import asyncio
import logging

router = APIRouter()
logger = logging.getLogger(__name__)

# Connection manager for active sessions
class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, WebSocket] = {}
        self.audio_buffers: dict[str, bytes] = {}

    async def connect(self, meeting_id: str, websocket: WebSocket):
        await websocket.accept()
        self.active_connections[meeting_id] = websocket
        self.audio_buffers[meeting_id] = b""

    def disconnect(self, meeting_id: str):
        if meeting_id in self.active_connections:
            del self.active_connections[meeting_id]
        if meeting_id in self.audio_buffers:
            del self.audio_buffers[meeting_id]

manager = ConnectionManager()
vad_processor = VADProcessor()
transcription_service = TranscriptionService()

@router.websocket("/ws/audio/{meeting_id}")
async def audio_websocket(meeting_id: str, websocket: WebSocket):
    await manager.connect(meeting_id, websocket)
    logger.info(f"Client connected for meeting {meeting_id}")

    try:
        while True:
            # Receive audio chunk (binary WebM/Opus data)
            audio_data = await websocket.receive_bytes()

            # Add to buffer
            manager.audio_buffers[meeting_id] += audio_data

            # Process with VAD to detect speech segments
            # (This is simplified - real implementation would use ring buffer)
            speech_chunks = await vad_processor.process_chunk(
                meeting_id,
                audio_data
            )

            # For each complete speech chunk, transcribe
            for chunk in speech_chunks:
                asyncio.create_task(
                    transcribe_and_broadcast(meeting_id, chunk)
                )

    except WebSocketDisconnect:
        logger.info(f"Client disconnected from meeting {meeting_id}")
        manager.disconnect(meeting_id)
    except Exception as e:
        logger.error(f"Error in audio websocket: {e}")
        manager.disconnect(meeting_id)

async def transcribe_and_broadcast(meeting_id: str, audio_chunk: bytes):
    """Transcribe audio chunk and broadcast to SSE clients"""
    try:
        # Call OpenAI Whisper API
        transcript = await transcription_service.transcribe(audio_chunk)

        # Save to database
        async with get_db() as db:
            from app.models.schemas import TranscriptSegment
            segment = TranscriptSegment(
                meeting_id=meeting_id,
                text=transcript.text,
                start_time=transcript.start_time,
                end_time=transcript.end_time,
            )
            db.add(segment)
            await db.commit()

        # Broadcast to SSE clients
        from app.api.sse import broadcast_event
        await broadcast_event(meeting_id, "transcript", {
            "text": transcript.text,
            "timestamp": transcript.start_time,
        })

        # Trigger summarization (async)
        asyncio.create_task(update_summary(meeting_id, transcript.text))

    except Exception as e:
        logger.error(f"Transcription error: {e}")
```

**`backend/app/services/transcription.py`**
```python
import openai
from app.config import settings
from pydantic import BaseModel
import io
import logging

logger = logging.getLogger(__name__)

class TranscriptResult(BaseModel):
    text: str
    start_time: float
    end_time: float

class TranscriptionService:
    def __init__(self):
        self.client = openai.AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

    async def transcribe(self, audio_data: bytes) -> TranscriptResult:
        """
        Transcribe audio using OpenAI Whisper API
        """
        try:
            # Convert WebM to format Whisper accepts (if needed)
            # For prototype, Whisper API accepts many formats directly

            # Create file-like object
            audio_file = io.BytesIO(audio_data)
            audio_file.name = "audio.webm"  # Whisper uses filename for format detection

            # Call Whisper API
            transcript = await self.client.audio.transcriptions.create(
                model="whisper-1",
                file=audio_file,
                response_format="verbose_json",  # Get timestamps
            )

            return TranscriptResult(
                text=transcript.text,
                start_time=transcript.segments[0].start if transcript.segments else 0,
                end_time=transcript.segments[-1].end if transcript.segments else 0,
            )

        except Exception as e:
            logger.error(f"Transcription failed: {e}")
            raise
```

**`backend/app/services/vad.py`**
```python
import torch
from typing import List
import numpy as np
import logging

logger = logging.getLogger(__name__)

class VADProcessor:
    """
    Voice Activity Detection using Silero VAD
    """
    def __init__(self):
        # Load Silero VAD model
        self.model, utils = torch.hub.load(
            repo_or_dir='snakers4/silero-vad',
            model='silero_vad',
            force_reload=False
        )
        self.get_speech_timestamps = utils[0]

        # Buffer for accumulating audio
        self.buffers: dict[str, bytearray] = {}
        self.min_chunk_size = 16000 * 3  # 3 seconds minimum
        self.max_chunk_size = 16000 * 45  # 45 seconds maximum

    async def process_chunk(
        self,
        meeting_id: str,
        audio_data: bytes
    ) -> List[bytes]:
        """
        Process incoming audio and return complete speech chunks when ready
        """
        # Initialize buffer for this meeting if needed
        if meeting_id not in self.buffers:
            self.buffers[meeting_id] = bytearray()

        # Append to buffer
        self.buffers[meeting_id].extend(audio_data)

        # Check if we have enough audio to process
        complete_chunks = []

        if len(self.buffers[meeting_id]) >= self.min_chunk_size:
            # Simple strategy for prototype: return chunk when it reaches max size
            # or when silence is detected
            # For MVP, we'll use time-based chunking

            if len(self.buffers[meeting_id]) >= self.max_chunk_size:
                chunk = bytes(self.buffers[meeting_id])
                self.buffers[meeting_id] = bytearray()
                complete_chunks.append(chunk)

        return complete_chunks
```

**Note:** For the prototype, VAD can be simplified to time-based chunking. Full VAD implementation with Silero would require audio format conversion (WebM → PCM).

---

### 3. Summarization with GPT-4o-mini

**`backend/app/services/summarization.py`**
```python
import openai
from app.config import settings
from app.models.database import get_db
from app.models.schemas import Summary
from sqlalchemy import select
import logging

logger = logging.getLogger(__name__)

class SummarizationService:
    def __init__(self):
        self.client = openai.AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

    async def update_summary(self, meeting_id: str, new_text: str):
        """
        Incrementally update meeting summary with new transcript text
        """
        try:
            async with get_db() as db:
                # Get current summary
                result = await db.execute(
                    select(Summary)
                    .where(Summary.meeting_id == meeting_id)
                    .order_by(Summary.version.desc())
                    .limit(1)
                )
                current_summary = result.scalar_one_or_none()

                current_bullets = (
                    current_summary.bullets if current_summary else []
                )

                # Build incremental prompt
                prompt = self._build_summary_prompt(current_bullets, new_text)

                # Call GPT-4o-mini
                response = await self.client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[
                        {"role": "system", "content": "You are a meeting assistant that maintains concise, accurate summaries."},
                        {"role": "user", "content": prompt}
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.3,
                )

                # Parse response
                import json
                summary_data = json.loads(response.choices[0].message.content)
                new_bullets = summary_data.get("bullets", [])

                # Save new summary version
                new_version = (current_summary.version + 1) if current_summary else 1
                summary = Summary(
                    meeting_id=meeting_id,
                    version=new_version,
                    bullets=new_bullets,
                )
                db.add(summary)
                await db.commit()

                # Broadcast to SSE clients
                from app.api.sse import broadcast_event
                await broadcast_event(meeting_id, "summary", {
                    "bullets": new_bullets,
                    "version": new_version,
                })

        except Exception as e:
            logger.error(f"Summarization failed: {e}")

    def _build_summary_prompt(self, current_bullets: list, new_text: str) -> str:
        """Build incremental summarization prompt"""
        if not current_bullets:
            return f"""
New meeting conversation:
{new_text}

Create a concise summary with 3-5 bullet points capturing the key information.
Return JSON: {{"bullets": ["point 1", "point 2", ...]}}
"""
        else:
            bullets_text = "\n".join(f"- {b}" for b in current_bullets)
            return f"""
Current meeting summary:
{bullets_text}

New conversation:
{new_text}

Update the summary to incorporate the new information. Keep it concise (3-5 bullets).
Return JSON: {{"bullets": ["point 1", "point 2", ...]}}
"""
```

---

### 4. Server-Sent Events for Real-Time Updates

**`backend/app/api/sse.py`**
```python
from fastapi import APIRouter, Request
from sse_starlette.sse import EventSourceResponse
from asyncio import Queue
import asyncio
import logging

router = APIRouter()
logger = logging.getLogger(__name__)

# Event queues for each meeting
event_queues: dict[str, list[Queue]] = {}

@router.get("/stream/{meeting_id}")
async def stream_meeting_updates(meeting_id: str, request: Request):
    """
    Server-Sent Events endpoint for real-time HUD updates
    """
    queue: Queue = Queue()

    # Register this client's queue
    if meeting_id not in event_queues:
        event_queues[meeting_id] = []
    event_queues[meeting_id].append(queue)

    async def event_generator():
        try:
            while True:
                # Check if client disconnected
                if await request.is_disconnected():
                    break

                # Wait for event
                event = await queue.get()

                yield {
                    "event": event["type"],
                    "data": event["data"],
                }

        except asyncio.CancelledError:
            pass
        finally:
            # Cleanup
            event_queues[meeting_id].remove(queue)
            if not event_queues[meeting_id]:
                del event_queues[meeting_id]

    return EventSourceResponse(event_generator())

async def broadcast_event(meeting_id: str, event_type: str, data: dict):
    """
    Broadcast event to all connected SSE clients for this meeting
    """
    if meeting_id in event_queues:
        for queue in event_queues[meeting_id]:
            await queue.put({
                "type": event_type,
                "data": data,
            })
```

---

### 5. Database Models

**`backend/app/models/schemas.py`**
```python
from sqlalchemy import Column, String, Integer, Float, Boolean, Text, JSON, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import declarative_base, relationship
import uuid

Base = declarative_base()

class Meeting(Base):
    __tablename__ = "meetings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(255), nullable=False)
    agenda = Column(Text, nullable=True)
    status = Column(String(50), default="in_progress")  # in_progress, completed
    started_at = Column(Float, nullable=True)  # Unix timestamp
    ended_at = Column(Float, nullable=True)

    # Relationships
    segments = relationship("TranscriptSegment", back_populates="meeting")
    summaries = relationship("Summary", back_populates="meeting")
    action_items = relationship("ActionItem", back_populates="meeting")

class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meeting_id = Column(UUID(as_uuid=True), ForeignKey("meetings.id"), nullable=False)
    chunk_index = Column(Integer, nullable=False)
    text = Column(Text, nullable=False)
    start_time = Column(Float, nullable=False)
    end_time = Column(Float, nullable=False)
    edited = Column(Boolean, default=False)
    edited_at = Column(Float, nullable=True)

    # Relationships
    meeting = relationship("Meeting", back_populates="segments")

class Summary(Base):
    __tablename__ = "summaries"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meeting_id = Column(UUID(as_uuid=True), ForeignKey("meetings.id"), nullable=False)
    version = Column(Integer, nullable=False)
    bullets = Column(JSON, nullable=False)  # List[str]
    created_at = Column(Float, nullable=False)

    # Relationships
    meeting = relationship("Meeting", back_populates="summaries")

class ActionItem(Base):
    __tablename__ = "action_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meeting_id = Column(UUID(as_uuid=True), ForeignKey("meetings.id"), nullable=False)
    description = Column(Text, nullable=False)
    owner = Column(String(255), nullable=True)
    due_date = Column(String(50), nullable=True)
    status = Column(String(50), default="pending")
    source_segment_id = Column(UUID(as_uuid=True), nullable=True)
    created_at = Column(Float, nullable=False)

    # Relationships
    meeting = relationship("Meeting", back_populates="action_items")
```

---

### 6. Frontend Meeting HUD Component

**`frontend/src/app/meeting/[id]/page.tsx`**
```typescript
'use client';

import { useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import { useAudioStream } from '@/hooks/useAudioStream';
import { useMeetingSSE } from '@/hooks/useMeetingSSE';

interface TranscriptSegment {
  text: string;
  timestamp: number;
}

interface Summary {
  bullets: string[];
  version: number;
}

export default function MeetingPage() {
  const params = useParams();
  const meetingId = params.id as string;

  const [transcript, setTranscript] = useState<TranscriptSegment[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [actionItems, setActionItems] = useState<string[]>([]);

  const { isRecording, startRecording, stopRecording } = useAudioStream(meetingId);

  // Listen for SSE updates
  useMeetingSSE(meetingId, (event, data) => {
    if (event === 'transcript') {
      setTranscript(prev => [...prev, data]);
    } else if (event === 'summary') {
      setSummary(data);
    } else if (event === 'action_item') {
      setActionItems(prev => [...prev, data.description]);
    }
  });

  return (
    <div className="min-h-screen bg-gray-900 text-white p-8">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="flex justify-between items-center mb-8">
          <h1 className="text-3xl font-bold">Meeting HUD</h1>
          <button
            onClick={isRecording ? stopRecording : startRecording}
            className={`px-6 py-3 rounded-lg font-semibold ${
              isRecording
                ? 'bg-red-600 hover:bg-red-700'
                : 'bg-green-600 hover:bg-green-700'
            }`}
          >
            {isRecording ? '⏹ Stop Recording' : '⏺ Start Recording'}
          </button>
        </div>

        {/* Main Grid */}
        <div className="grid grid-cols-3 gap-6">
          {/* Transcript Column */}
          <div className="col-span-2 bg-gray-800 rounded-lg p-6">
            <h2 className="text-xl font-semibold mb-4">Live Transcript</h2>
            <div className="space-y-2 max-h-[600px] overflow-y-auto">
              {transcript.map((seg, idx) => (
                <div key={idx} className="text-gray-300">
                  <span className="text-gray-500 text-sm mr-2">
                    {new Date(seg.timestamp * 1000).toLocaleTimeString()}
                  </span>
                  {seg.text}
                </div>
              ))}
              {transcript.length === 0 && (
                <p className="text-gray-500 italic">
                  {isRecording ? 'Listening...' : 'Start recording to see transcript'}
                </p>
              )}
            </div>
          </div>

          {/* Sidebar */}
          <div className="space-y-6">
            {/* Summary Panel */}
            <div className="bg-gray-800 rounded-lg p-6">
              <h2 className="text-xl font-semibold mb-4">Summary</h2>
              {summary ? (
                <ul className="space-y-2">
                  {summary.bullets.map((bullet, idx) => (
                    <li key={idx} className="text-gray-300 flex">
                      <span className="mr-2">•</span>
                      <span>{bullet}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-gray-500 italic">
                  Summary will appear as conversation progresses
                </p>
              )}
            </div>

            {/* Action Items Panel */}
            <div className="bg-gray-800 rounded-lg p-6">
              <h2 className="text-xl font-semibold mb-4">Action Items</h2>
              {actionItems.length > 0 ? (
                <ul className="space-y-2">
                  {actionItems.map((item, idx) => (
                    <li key={idx} className="flex items-start">
                      <input
                        type="checkbox"
                        className="mt-1 mr-3"
                      />
                      <span className="text-gray-300">{item}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-gray-500 italic">
                  No action items yet
                </p>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
```

**`frontend/src/hooks/useMeetingSSE.ts`**
```typescript
import { useEffect } from 'react';

export function useMeetingSSE(
  meetingId: string,
  onEvent: (eventType: string, data: any) => void
) {
  useEffect(() => {
    const eventSource = new EventSource(
      `${process.env.NEXT_PUBLIC_API_URL}/stream/${meetingId}`
    );

    eventSource.addEventListener('transcript', (event) => {
      const data = JSON.parse(event.data);
      onEvent('transcript', data);
    });

    eventSource.addEventListener('summary', (event) => {
      const data = JSON.parse(event.data);
      onEvent('summary', data);
    });

    eventSource.addEventListener('action_item', (event) => {
      const data = JSON.parse(event.data);
      onEvent('action_item', data);
    });

    eventSource.onerror = (error) => {
      console.error('SSE error:', error);
    };

    return () => {
      eventSource.close();
    };
  }, [meetingId, onEvent]);
}
```

---

## Expected Costs

**For 10 hours of testing meetings:**

```
OpenAI Whisper API:
  - 600 minutes @ $0.006/min = $3.60

OpenAI GPT-4o-mini (Summarization):
  - ~50 summary updates @ ~1000 tokens each
  - Input: 50K tokens @ $0.15/1M = $0.0075
  - Output: 10K tokens @ $0.60/1M = $0.006
  - Total: ~$0.02

Total: ~$3.62 for 10 hours of testing
```

**Very affordable for rapid prototyping!**

---

## Testing the Prototype

### 1. Create a Meeting

```bash
curl -X POST http://localhost:8000/meetings \
  -H "Content-Type: application/json" \
  -d '{"title": "Test Meeting", "agenda": "Discuss prototype validation"}'
```

Response:
```json
{
  "id": "123e4567-e89b-12d3-a456-426614174000",
  "title": "Test Meeting",
  "status": "in_progress"
}
```

### 2. Open Frontend

```
http://localhost:3000/meeting/123e4567-e89b-12d3-a456-426614174000
```

### 3. Start Recording

- Click "Start Recording" button
- Allow microphone access
- Start speaking
- Watch transcript appear in real-time
- Observe summary updating every ~30 seconds

### 4. Test Transcript Editing (Future Enhancement)

- Click on transcript segment to edit
- Modified text gets stored with `edited=true` flag
- Downstream summaries recompute from edited transcript

---

## Known Limitations (Prototype)

1. **No persistent user sessions** - refresh loses state
2. **Single meeting at a time** - no meeting list/history UI
3. **No speaker diarization** - all text attributed to single speaker
4. **Simplified VAD** - may not handle noisy environments well
5. **No auth** - anyone with URL can access meeting
6. **In-memory SSE queues** - won't survive backend restart
7. **No audio playback** - raw audio not saved
8. **Basic UI** - minimal styling, no accessibility features

---

## Next Steps After Prototype Validation

### If Core Concept Validated:

1. **Add Speaker Diarization**
   - Switch to Deepgram API (includes diarization)
   - OR use Pyannote.audio locally

2. **Improve VAD**
   - Full Silero VAD with proper audio format handling
   - Adaptive chunk boundaries based on silence

3. **Add Redis**
   - Move from in-memory SSE queues to Redis pub/sub
   - Enables multi-instance backend scaling

4. **Implement Auth**
   - Supabase Auth integration
   - Workspace/meeting permissions

5. **Polish UI**
   - Transcript editing UI
   - Action item management (assign, due dates)
   - Export functionality (PDF, Markdown)
   - Agenda alignment indicator

6. **Add PostgreSQL**
   - Migrate from SQLite to PostgreSQL
   - Add full-text search on transcripts

7. **Implement Temporal**
   - Replace async tasks with durable workflows
   - Better error handling and retry logic

---

## Questions for You

Before I scaffold the initial code, a few clarifications:

1. **Python package manager preference:** Poetry or pip/requirements.txt?
2. **Frontend library preference:** Keep Next.js or prefer simpler Vite + React?
3. **Should I generate the initial code scaffolding now?** (FastAPI backend + Next.js frontend)
4. **Do you want Docker Compose or just local Python/Node execution for now?**
5. **Any specific meeting scenarios you want to test?** (1-on-1, team standup, interview, etc.)

Let me know and I'll generate the full codebase structure!
