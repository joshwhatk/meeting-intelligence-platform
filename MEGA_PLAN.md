# Meeting Intelligence Platform - Prototype Implementation Mega-Plan

## Overview

This mega-plan breaks down the local prototype implementation into **15 discrete steps**. Each step is self-contained, testable, and builds on previous steps. Execute them sequentially for a working prototype.

**Technology Stack:**
- Backend: FastAPI (Python 3.11+) + Poetry
- Frontend: React + Vite + TypeScript
- Database: SQLite
- Deployment: Docker Compose
- APIs: OpenAI Whisper + GPT-4o-mini
- Real-time: WebSocket (audio) + SSE (updates)

---

## Step 1: Project Foundation & Infrastructure

**Objective:** Set up project structure, Docker Compose, and basic configuration.

**Deliverables:**
- [ ] Root `.gitignore` file
- [ ] `.env.example` template
- [ ] `docker-compose.yml` with services defined
- [ ] `README.md` with setup instructions
- [ ] Directory structure created

**Success Criteria:**
- `docker-compose up` starts all services (even if empty)
- Environment variables load correctly
- Data directory created and gitignored

**Files to Create:**
```
.gitignore
.env.example
docker-compose.yml
README.md
data/.gitkeep
```

**Details:**
- Docker services: `backend`, `frontend`
- Volume mounts for hot-reload development
- Network configuration for service communication
- Port mappings: 3000 (frontend), 8000 (backend)

---

## Step 2: Backend Core Setup

**Objective:** Initialize FastAPI backend with Poetry, project structure, and basic health check endpoint.

**Deliverables:**
- [ ] Poetry project initialized with dependencies
- [ ] FastAPI app structure with config management
- [ ] Backend Dockerfile
- [ ] Health check endpoint working
- [ ] CORS middleware configured

**Success Criteria:**
- `docker-compose up backend` starts successfully
- `curl http://localhost:8000/health` returns 200 OK
- Hot reload works (change code, service reloads)
- API docs accessible at `/docs`

**Files to Create:**
```
backend/
├── Dockerfile
├── pyproject.toml
├── poetry.lock
├── .dockerignore
└── app/
    ├── __init__.py
    ├── main.py          # FastAPI app entrypoint
    ├── config.py        # Settings with pydantic-settings
    └── api/
        ├── __init__.py
        └── health.py    # Health check endpoint
```

**Key Dependencies:**
```toml
[tool.poetry.dependencies]
python = "^3.11"
fastapi = "^0.104.0"
uvicorn = {extras = ["standard"], version = "^0.24.0"}
pydantic = "^2.5"
pydantic-settings = "^2.1"
python-dotenv = "^1.0"
```

---

## Step 3: Database Layer

**Objective:** Set up SQLite database with SQLAlchemy, create models, and implement basic CRUD for meetings.

**Deliverables:**
- [ ] SQLAlchemy async engine configuration
- [ ] Database models (Meeting, TranscriptSegment, Summary, ActionItem)
- [ ] Database initialization script
- [ ] Meeting CRUD endpoints (create, get, list)

**Success Criteria:**
- Database file created in `./data/meeting.db`
- Tables created on startup
- `POST /meetings` creates a meeting
- `GET /meetings/{id}` retrieves a meeting
- Foreign key relationships work correctly

**Files to Create:**
```
backend/app/
├── models/
│   ├── __init__.py
│   ├── database.py      # SQLAlchemy engine, session
│   └── schemas.py       # Table definitions
└── api/
    └── meetings.py      # Meeting CRUD endpoints
```

**Models to Implement:**
- `Meeting`: id, title, agenda, status, started_at, ended_at
- `TranscriptSegment`: id, meeting_id, chunk_index, text, start_time, end_time, edited
- `Summary`: id, meeting_id, version, bullets (JSON), created_at
- `ActionItem`: id, meeting_id, description, owner, due_date, status, source_segment_id

**Key Dependencies:**
```toml
sqlalchemy = {extras = ["asyncio"], version = "^2.0"}
aiosqlite = "^0.19.0"
```

---

## Step 4: WebSocket Audio Streaming Endpoint

**Objective:** Implement WebSocket endpoint that accepts binary audio data from clients.

**Deliverables:**
- [ ] WebSocket endpoint at `/ws/audio/{meeting_id}`
- [ ] Connection manager for active sessions
- [ ] Audio buffer accumulation per meeting
- [ ] Basic logging of received audio chunks
- [ ] Graceful disconnection handling

**Success Criteria:**
- WebSocket connects successfully
- Binary audio data received and logged
- Multiple chunks accumulated in buffer
- Disconnection cleans up resources
- Connection manager tracks active sessions

**Files to Create:**
```
backend/app/
├── api/
│   └── audio.py         # WebSocket audio endpoint
└── services/
    ├── __init__.py
    └── connection_manager.py  # Manage active WS connections
```

**Key Dependencies:**
```toml
websockets = "^12.0"
```

**Testing:**
- Use websocat or Python websocket client to send test audio data
- Verify chunks are received and buffered

---

## Step 5: Audio Processing & VAD

**Objective:** Implement Voice Activity Detection and audio chunk assembly logic.

**Deliverables:**
- [ ] VAD processor service (simplified time-based for MVP)
- [ ] Audio chunk assembly with configurable thresholds
- [ ] Buffer management (pre-roll, max chunk size)
- [ ] Audio format conversion utilities (WebM → suitable format)

**Success Criteria:**
- Audio buffered until chunk size threshold reached
- Complete chunks returned for processing
- Buffer resets after chunk extraction
- Configurable chunk parameters (min 3s, max 45s)

**Files to Create:**
```
backend/app/
└── services/
    ├── vad.py           # Voice Activity Detection
    └── audio_utils.py   # Format conversion, chunk assembly
```

**Key Dependencies:**
```toml
pydub = "^0.25.1"        # Audio manipulation
numpy = "^1.26.0"        # Array processing
```

**Simplified Approach for MVP:**
- Time-based chunking (every 30 seconds or when silence gap detected)
- Optional: Basic energy-based VAD (no ML model initially)
- Convert WebM/Opus to WAV for Whisper

**Advanced (Optional for later):**
```toml
# For full Silero VAD
torch = "^2.1.0"
onnxruntime = "^1.16.0"
```

---

## Step 6: OpenAI Whisper Integration

**Objective:** Integrate OpenAI Whisper API for transcription with proper error handling and retries.

**Deliverables:**
- [ ] TranscriptionService class
- [ ] Whisper API client with async support
- [ ] Audio format preparation for Whisper
- [ ] Transcript result parsing (text + timestamps)
- [ ] Error handling and retry logic

**Success Criteria:**
- Audio chunk sent to Whisper API successfully
- Transcript text returned with timestamps
- API errors handled gracefully (retry 3x)
- Transcription latency logged
- Rate limiting respected

**Files to Create:**
```
backend/app/services/
└── transcription.py     # OpenAI Whisper integration
```

**Key Dependencies:**
```toml
openai = "^1.6.0"        # Official OpenAI SDK
httpx = "^0.25.0"        # Async HTTP client
tenacity = "^8.2.3"      # Retry logic
```

**Configuration:**
- API key from environment
- Model: `whisper-1`
- Response format: `verbose_json` (for timestamps)
- Timeout: 30 seconds

---

## Step 7: Transcription Pipeline Integration

**Objective:** Connect WebSocket audio → VAD → Whisper → Database storage.

**Deliverables:**
- [ ] End-to-end audio processing pipeline
- [ ] Async task spawning for transcription
- [ ] Transcript segment storage in database
- [ ] Meeting status updates (in_progress)
- [ ] Error handling for failed transcriptions

**Success Criteria:**
- Audio received via WebSocket is transcribed
- Transcript stored in `transcript_segments` table
- Chunk index increments correctly
- Failed transcriptions logged but don't crash server
- Transcript segments queryable via API

**Files to Modify:**
```
backend/app/api/audio.py  # Add transcription pipeline call
backend/app/api/meetings.py  # Add transcript retrieval endpoint
```

**New Endpoints:**
- `GET /meetings/{id}/transcript` - Retrieve all segments

**Testing:**
- Send audio via WebSocket
- Verify transcript appears in database
- Check timestamps are correct

---

## Step 8: GPT-4o-mini Summarization Service

**Objective:** Implement incremental summarization using GPT-4o-mini.

**Deliverables:**
- [ ] SummarizationService class
- [ ] Incremental summary update logic
- [ ] Prompt engineering for maintaining context
- [ ] Summary storage with versioning
- [ ] JSON output parsing

**Success Criteria:**
- New transcript triggers summary update
- Current summary loaded and passed to LLM
- Updated summary saved with version increment
- Bullets formatted consistently (3-5 points)
- Summary retrievable via API

**Files to Create:**
```
backend/app/services/
└── summarization.py     # GPT-4o-mini integration
```

**Key Dependencies:**
- Already have `openai` SDK

**Prompting Strategy:**
```
System: You are a meeting assistant that maintains concise, accurate summaries.

User:
Current summary:
- Point 1
- Point 2

New conversation:
[transcript text]

Update the summary to incorporate new information. Keep 3-5 bullets.
Return JSON: {"bullets": ["...", "..."]}
```

**Configuration:**
- Model: `gpt-4o-mini`
- Temperature: 0.3 (more deterministic)
- Response format: JSON mode
- Max tokens: 500

---

## Step 9: Action Item & Decision Extraction

**Objective:** Extract action items and decisions from transcript using structured LLM prompts.

**Deliverables:**
- [ ] ExtractionService class
- [ ] Prompt for action item detection
- [ ] Prompt for decision detection
- [ ] Structured output parsing (JSON)
- [ ] Storage with source segment references

**Success Criteria:**
- Action items extracted from meeting discussions
- Each item has description, optional owner, due date
- Decisions extracted with confidence scores
- Source transcript segment ID preserved
- Items retrievable via API

**Files to Create:**
```
backend/app/services/
└── extraction.py        # Action item & decision extraction
```

**Prompting Strategy:**
```
Analyze this meeting conversation and extract:
1. Action items (tasks assigned to people)
2. Decisions made

Transcript:
[text]

Return JSON:
{
  "action_items": [
    {"description": "...", "owner": "...", "due_date": "..."}
  ],
  "decisions": [
    {"description": "...", "confidence": 0.9}
  ]
}
```

**Endpoints:**
- `GET /meetings/{id}/actions` - List action items
- `GET /meetings/{id}/decisions` - List decisions

---

## Step 10: Server-Sent Events (SSE) Implementation

**Objective:** Implement real-time updates from backend to frontend using Server-Sent Events.

**Deliverables:**
- [ ] SSE endpoint at `/stream/{meeting_id}`
- [ ] Event broadcaster function
- [ ] Queue management per meeting
- [ ] Event types: `transcript`, `summary`, `action_item`
- [ ] Client disconnection handling

**Success Criteria:**
- SSE connection established successfully
- Events sent to connected clients
- Multiple clients can connect simultaneously
- Disconnection cleans up queues
- Event data formatted as JSON

**Files to Create:**
```
backend/app/api/
└── sse.py               # Server-Sent Events endpoint
```

**Key Dependencies:**
```toml
sse-starlette = "^1.8.2"
```

**Event Flow:**
1. Client connects to `/stream/{meeting_id}`
2. Backend registers client's event queue
3. When transcript/summary updates occur, broadcast to queue
4. Client receives events in real-time

**Testing:**
- Use curl or EventSource in browser
- Verify events arrive when data changes

---

## Step 11: Backend Integration & Testing

**Objective:** Wire up all backend services into complete pipeline with end-to-end testing.

**Deliverables:**
- [ ] Audio → Transcription → Summarization → SSE pipeline
- [ ] Async task orchestration
- [ ] Error boundaries and logging
- [ ] API integration tests
- [ ] Docker Compose backend fully functional

**Success Criteria:**
- Audio sent via WebSocket results in SSE events
- All database tables populated correctly
- Failed API calls don't crash the system
- Logs provide clear debugging information
- Backend runs stably for 10+ minute test

**Files to Modify:**
```
backend/app/api/audio.py  # Wire up all services
backend/app/main.py       # Add startup/shutdown events
```

**Testing Script:**
- Python script that:
  1. Creates a meeting
  2. Connects WebSocket
  3. Sends test audio file in chunks
  4. Listens to SSE for updates
  5. Validates transcript, summary, actions appear

---

## Step 12: Frontend Foundation

**Objective:** Set up Vite + React + TypeScript frontend with basic routing and API client.

**Deliverables:**
- [ ] Vite project initialized with TypeScript
- [ ] Tailwind CSS configured
- [ ] Basic routing (home, meeting view)
- [ ] API client utilities
- [ ] Frontend Dockerfile
- [ ] Environment variable configuration

**Success Criteria:**
- `docker-compose up frontend` starts successfully
- Homepage loads at `http://localhost:3000`
- Hot reload works for React components
- API client can call backend endpoints
- Tailwind CSS classes work

**Files to Create:**
```
frontend/
├── Dockerfile
├── .dockerignore
├── package.json
├── tsconfig.json
├── vite.config.ts
├── tailwind.config.js
├── postcss.config.js
├── index.html
└── src/
    ├── main.tsx         # Entry point
    ├── App.tsx          # Root component
    ├── lib/
    │   └── api.ts       # API client
    └── pages/
        ├── Home.tsx     # Landing page
        └── Meeting.tsx  # Meeting HUD view
```

**Key Dependencies:**
```json
{
  "dependencies": {
    "react": "^18.2.0",
    "react-dom": "^18.2.0",
    "react-router-dom": "^6.20.0",
    "zustand": "^4.4.7"
  },
  "devDependencies": {
    "@types/react": "^18.2.0",
    "@types/react-dom": "^18.2.0",
    "@vitejs/plugin-react": "^4.2.0",
    "typescript": "^5.3.0",
    "vite": "^5.0.0",
    "tailwindcss": "^3.4.0",
    "autoprefixer": "^10.4.0",
    "postcss": "^8.4.0"
  }
}
```

---

## Step 13: Audio Recording Component

**Objective:** Implement React component that captures microphone input and streams to backend WebSocket.

**Deliverables:**
- [ ] `useAudioStream` custom hook
- [ ] AudioRecorder component with start/stop controls
- [ ] Microphone permission handling
- [ ] WebSocket connection management
- [ ] Audio chunk streaming (1-second intervals)

**Success Criteria:**
- Button toggles recording on/off
- Browser prompts for microphone permission
- Audio chunks sent via WebSocket
- Recording indicator visible when active
- Graceful handling of permission denial

**Files to Create:**
```
frontend/src/
├── hooks/
│   └── useAudioStream.ts   # WebSocket + MediaRecorder
└── components/
    └── AudioRecorder.tsx   # Recording controls
```

**Web Audio API Flow:**
1. `navigator.mediaDevices.getUserMedia()` - Get mic access
2. `MediaRecorder` - Capture audio chunks
3. `WebSocket` - Send chunks to backend
4. `ondataavailable` - Triggered every 1000ms

**Configuration:**
- Sample rate: 16kHz (Whisper-friendly)
- Channels: 1 (mono)
- Format: WebM/Opus
- Chunk interval: 1 second

---

## Step 14: Real-Time HUD UI

**Objective:** Build the Meeting HUD interface with live transcript, summary, and action items.

**Deliverables:**
- [ ] `useMeetingSSE` custom hook for Server-Sent Events
- [ ] TranscriptView component (scrolling, auto-scroll)
- [ ] SummaryPanel component (bullet list)
- [ ] ActionItemsPanel component (checkbox list)
- [ ] Meeting layout with responsive grid
- [ ] Zustand store for meeting state

**Success Criteria:**
- SSE connection established on page load
- Transcript updates appear in real-time
- Summary panel refreshes when new version arrives
- Action items render as checkable list
- UI auto-scrolls to latest transcript
- State persists across component re-renders

**Files to Create:**
```
frontend/src/
├── hooks/
│   ├── useMeetingSSE.ts      # SSE event listener
│   └── useMeetingStore.ts    # Zustand state
└── components/
    ├── TranscriptView.tsx    # Live transcript
    ├── SummaryPanel.tsx      # Running summary
    ├── ActionItemsPanel.tsx  # Action items list
    └── MeetingLayout.tsx     # Overall layout
```

**Layout Design:**
```
┌─────────────────────────────────────────────┐
│  Header: Meeting Title | Recording Button   │
├─────────────────────────┬───────────────────┤
│                         │                   │
│  TranscriptView         │  SummaryPanel     │
│  (2/3 width)            │  (1/3 width)      │
│  - Scrolling            │  - Bullet list    │
│  - Timestamps           │  - Auto-updating  │
│  - Auto-scroll          │                   │
│                         ├───────────────────┤
│                         │                   │
│                         │  ActionItemsPanel │
│                         │  - Checkboxes     │
│                         │  - Owner, due     │
│                         │                   │
└─────────────────────────┴───────────────────┘
```

---

## Step 15: End-to-End Testing & Polish

**Objective:** Full integration test, bug fixes, UX improvements, and documentation.

**Deliverables:**
- [ ] Complete end-to-end test (mic → transcript → summary → actions)
- [ ] Error state handling in UI
- [ ] Loading states and spinners
- [ ] Empty states (no transcript yet)
- [ ] Styling polish and responsive design
- [ ] Updated README with demo screenshots
- [ ] Performance validation (latency measurements)

**Success Criteria:**
- Complete meeting lifecycle works:
  1. Create meeting
  2. Start recording
  3. Speak for 2-3 minutes
  4. See transcript appear within 5 seconds
  5. Summary updates within 30 seconds
  6. Action items extracted correctly
- No console errors
- Smooth UX with appropriate feedback
- System runs for 30+ minute meeting without issues

**Testing Scenarios:**
1. **Happy Path:** Normal meeting with clear speech
2. **Noisy Environment:** Test with background noise
3. **Rapid Speech:** Fast talking, interruptions
4. **Silence:** Periods of no talking
5. **Long Meeting:** 30+ minutes continuous
6. **Reconnection:** Drop WebSocket and reconnect
7. **API Failures:** Simulate Whisper/GPT failures

**Polish Tasks:**
- [ ] Add loading spinners during transcription
- [ ] Error toasts for API failures
- [ ] Retry logic in frontend
- [ ] Better typography and spacing
- [ ] Dark mode styling (optional)
- [ ] Keyboard shortcuts (optional)

**Performance Metrics:**
- Audio chunk → Transcript latency: < 5 seconds (P95)
- Transcript → Summary update: < 30 seconds
- SSE event delivery: < 500ms
- Frontend render time: < 100ms per update

---

## Appendix: Development Workflow

### Starting a Step

1. Create a new git branch: `git checkout -b step-{number}-{name}`
2. Read the step requirements carefully
3. Ask clarifying questions if needed
4. Implement with focus and testing

### Completing a Step

1. Verify all success criteria met
2. Test manually
3. Commit changes: `git commit -m "Step {number}: {description}"`
4. Tag completion: `git tag step-{number}`
5. Merge to main (or keep branch for review)

### If a Step Fails

- Debug systematically
- Check Docker logs: `docker-compose logs -f backend`
- Use API docs: `http://localhost:8000/docs`
- Add more logging
- Simplify if stuck (mark in comments what to improve later)

---

## Estimated Timeline

| Step | Focus Area | Estimated Time |
|------|-----------|----------------|
| 1 | Infrastructure | 30 min |
| 2 | Backend Core | 45 min |
| 3 | Database | 1 hour |
| 4 | WebSocket | 45 min |
| 5 | Audio/VAD | 1.5 hours |
| 6 | Whisper API | 1 hour |
| 7 | Pipeline Integration | 1 hour |
| 8 | Summarization | 1 hour |
| 9 | Extraction | 1 hour |
| 10 | SSE | 45 min |
| 11 | Backend Testing | 1 hour |
| 12 | Frontend Setup | 45 min |
| 13 | Audio Recording | 1.5 hours |
| 14 | HUD UI | 2 hours |
| 15 | Testing & Polish | 2 hours |
| **Total** | | **~17 hours** |

**Note:** Times are estimates for focused work. Actual time may vary based on debugging, learning curve, and environment-specific issues.

---

## Success Definition

The prototype is **complete** when:

✅ You can open `http://localhost:3000`
✅ Create a new meeting
✅ Click "Start Recording" and speak into your microphone
✅ See transcript appear within 5 seconds
✅ See summary update within 30-60 seconds
✅ See action items extracted if you say "John will send the report by Friday"
✅ System runs stably for a 10+ minute conversation
✅ All data persists in SQLite database
✅ Costs < $1 per hour of meeting time

---

## Next Steps After Prototype

Once validated, consider:
- Add Redis for SSE scaling
- Switch to PostgreSQL for production
- Implement Temporal for durable workflows
- Add speaker diarization (Deepgram)
- Build meeting list/history UI
- Add transcript editing capability
- Export to PDF/Markdown
- Deploy to cloud (Fly.io)

---

## Ready to Start?

Tell me which step to begin with! I recommend starting with **Step 1** and proceeding sequentially.

Usage: "Please implement Step 1" or "Start with Step 1: Project Foundation"
