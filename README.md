# Meeting Intelligence Platform - Local Prototype

A real-time meeting HUD system that captures spoken conversation, maintains shared context, and continuously surfaces summaries, decisions, action items, and agenda alignment.

## Features

- 🎤 **Real-time Audio Capture** - Microphone input via Web Audio API
- 📝 **Live Transcription** - OpenAI Whisper API for accurate speech-to-text
- 📊 **Intelligent Summarization** - GPT-4o-mini for incremental meeting summaries
- ✅ **Action Item Extraction** - Automatic detection of tasks and decisions
- 🔄 **Real-time Updates** - Server-Sent Events for live HUD updates
- 💾 **Persistent Storage** - SQLite database for meeting history

## Architecture

```
Frontend (React + Vite)          Backend (FastAPI)
    Port 3000          ←→          Port 8000
         │                             │
         │    WebSocket (Audio)       │
         ├────────────────────────────►│
         │                             │
         │    SSE (Live Updates)       │
         │◄────────────────────────────┤
         │                             │
         │                        SQLite DB
         │                        (./data/)
```

## Technology Stack

### Backend
- **Framework:** FastAPI (Python 3.11+)
- **Package Manager:** Poetry
- **Database:** SQLite with SQLAlchemy (async)
- **APIs:** OpenAI Whisper + GPT-4o-mini
- **Real-time:** WebSockets + Server-Sent Events

### Frontend
- **Framework:** React 18 with TypeScript
- **Build Tool:** Vite
- **Styling:** Tailwind CSS
- **State Management:** Zustand
- **Audio:** Web Audio API + MediaRecorder

### Infrastructure
- **Orchestration:** Docker Compose
- **Development:** Hot-reload for both services

## Prerequisites

- **Docker Desktop** (or Docker Engine + Docker Compose)
- **OpenAI API Key** with access to Whisper and GPT models
- **macOS/Linux/Windows** with Docker support
- **Microphone** for audio input

## Quick Start

### 1. Clone and Setup

```bash
# Clone the repository
git clone <repository-url>
cd meeting-intelligence-platform

# Copy environment template
cp .env.example .env

# Edit .env and add your OpenAI API key
nano .env  # or use your preferred editor
```

### 2. Configure Environment

Edit `.env` and set your OpenAI API key:

```bash
OPENAI_API_KEY=sk-proj-YOUR-ACTUAL-KEY-HERE
```

### 3. Start Services

```bash
# Build and start all services
docker-compose up --build

# Or run in detached mode
docker-compose up -d --build
```

### 4. Access Application

- **Frontend:** http://localhost:3000
- **Backend API:** http://localhost:8000
- **API Documentation:** http://localhost:8000/docs
- **Health Check:** http://localhost:8000/health

## Development Workflow

### Starting Services

```bash
# Start all services
docker-compose up

# Start specific service
docker-compose up backend
docker-compose up frontend

# Rebuild after dependency changes
docker-compose up --build
```

### Viewing Logs

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f backend
docker-compose logs -f frontend

# Last 100 lines
docker-compose logs --tail=100 backend
```

### Stopping Services

```bash
# Stop all services (keeps containers)
docker-compose stop

# Stop and remove containers
docker-compose down

# Stop and remove containers + volumes
docker-compose down -v
```

### Accessing Service Shells

```bash
# Backend shell
docker-compose exec backend /bin/bash

# Frontend shell
docker-compose exec frontend /bin/sh

# Run backend commands
docker-compose exec backend poetry run python -m pytest
```

## Project Structure

```
meeting-intelligence-platform/
├── backend/                 # FastAPI backend service
│   ├── app/
│   │   ├── api/            # API endpoints
│   │   ├── models/         # Database models
│   │   ├── services/       # Business logic
│   │   └── main.py         # FastAPI app
│   ├── Dockerfile
│   └── pyproject.toml      # Poetry dependencies
│
├── frontend/               # React + Vite frontend
│   ├── src/
│   │   ├── components/    # React components
│   │   ├── hooks/         # Custom hooks
│   │   ├── pages/         # Page components
│   │   └── lib/           # Utilities
│   ├── Dockerfile
│   └── package.json
│
├── data/                   # SQLite database & audio storage
│   ├── meeting.db         # Database file (created on first run)
│   └── audio_chunks/      # Optional audio archive
│
├── docker-compose.yml     # Service orchestration
├── .env                   # Environment variables (create from .env.example)
├── .env.example           # Environment template
└── README.md             # This file
```

## Usage

### Creating a Meeting

1. Navigate to http://localhost:3000
2. Click "Create New Meeting"
3. Enter meeting title and optional agenda
4. Click "Start Meeting"

### Recording Audio

1. In the meeting view, click "Start Recording"
2. Allow microphone permissions in your browser
3. Speak naturally - the system will:
   - Transcribe your speech in real-time
   - Update the summary every 30-60 seconds
   - Extract action items and decisions automatically

### Viewing Results

- **Transcript:** Live transcript appears on the left (2/3 width)
- **Summary:** Running summary bullets on the right (top panel)
- **Action Items:** Extracted tasks below summary (bottom panel)

## API Endpoints

### Meetings

```bash
# Create meeting
POST /meetings
{
  "title": "Team Standup",
  "agenda": "Sprint planning discussion"
}

# Get meeting
GET /meetings/{meeting_id}

# List meetings
GET /meetings

# Get transcript
GET /meetings/{meeting_id}/transcript

# Get action items
GET /meetings/{meeting_id}/actions
```

### Real-time

```bash
# WebSocket audio streaming
WS /ws/audio/{meeting_id}

# Server-Sent Events for updates
GET /stream/{meeting_id}
```

### Health

```bash
# Health check
GET /health
```

## Configuration

### Environment Variables

Key variables in `.env`:

| Variable | Description | Default |
|----------|-------------|---------|
| `OPENAI_API_KEY` | OpenAI API key (required) | - |
| `BACKEND_PORT` | Backend server port | 8000 |
| `DATABASE_URL` | SQLite database path | `sqlite:///./data/meeting.db` |
| `VITE_API_URL` | Backend API URL for frontend | `http://localhost:8000` |
| `VITE_WS_URL` | WebSocket URL for frontend | `ws://localhost:8000` |
| `LOG_LEVEL` | Logging verbosity | INFO |
| `GPT_MODEL` | LLM model for summarization | gpt-4o-mini |
| `WHISPER_MODEL` | Transcription model | whisper-1 |

### Audio Processing

| Variable | Description | Default |
|----------|-------------|---------|
| `MAX_CHUNK_DURATION_SECONDS` | Max audio chunk size | 45 |
| `MIN_CHUNK_DURATION_SECONDS` | Min audio chunk size | 3 |
| `AUDIO_SAMPLE_RATE` | Microphone sample rate | 16000 |

## Troubleshooting

### Services won't start

```bash
# Check if ports are already in use
lsof -i :3000
lsof -i :8000

# Kill processes using ports
kill -9 <PID>

# Clean Docker state
docker-compose down -v
docker-compose up --build
```

### Database errors

```bash
# Remove database and restart
rm data/meeting.db
docker-compose restart backend
```

### OpenAI API errors

- Verify API key is correct in `.env`
- Check API key has credits: https://platform.openai.com/usage
- Ensure API key has access to Whisper and GPT models

### Microphone not working

- Check browser permissions (Chrome: Settings > Privacy > Microphone)
- Use HTTPS or localhost (required for microphone access)
- Try a different browser (Chrome/Edge recommended)

### Hot reload not working

```bash
# Restart with rebuild
docker-compose down
docker-compose up --build
```

## Development

### Running Tests

```bash
# Backend tests
docker-compose exec backend poetry run pytest

# Frontend tests (when added)
docker-compose exec frontend npm test
```

### Installing Dependencies

```bash
# Backend
docker-compose exec backend poetry add <package>

# Frontend
docker-compose exec frontend npm install <package>

# Rebuild after changes
docker-compose up --build
```

### Database Migrations

```bash
# Create migration (when using Alembic)
docker-compose exec backend poetry run alembic revision --autogenerate -m "description"

# Run migrations
docker-compose exec backend poetry run alembic upgrade head
```

## Cost Estimates

For testing and development:

| Service | Usage | Cost per Hour |
|---------|-------|---------------|
| OpenAI Whisper | 60 min @ $0.006/min | $0.36 |
| GPT-4o-mini | ~50 API calls | $0.02 |
| **Total** | | **~$0.38/hour** |

Very affordable for rapid prototyping and development!

## Roadmap

### Current (MVP)
- ✅ Real-time audio capture
- ✅ OpenAI Whisper transcription
- ✅ GPT-4o-mini summarization
- ✅ Action item extraction
- ✅ Live HUD updates

### Planned Enhancements
- [ ] Speaker diarization (who said what)
- [ ] Transcript editing UI
- [ ] Agenda alignment tracking
- [ ] Export to PDF/Markdown
- [ ] Meeting history and search
- [ ] Multi-user support with auth
- [ ] Deploy to cloud (Fly.io)

## Contributing

This is a prototype for validation. Once the core concept is proven, we'll add:
- Full test coverage
- CI/CD pipeline
- Production deployment
- Documentation site

## License

Proprietary - All rights reserved

## Support

For issues or questions:
1. Check this README
2. Review logs: `docker-compose logs -f`
3. Check API docs: http://localhost:8000/docs

---

**Built with ❤️ for better meetings**
