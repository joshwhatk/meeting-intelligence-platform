# Meeting Intelligence Platform - Architecture Design

## Executive Summary

This document outlines the production-ready architecture for the Meeting HUD SaaS application, based on analysis of the technical proposal and industry best practices for real-time, human-in-the-loop meeting intelligence systems.

## Core Architectural Principles

1. **Transcript as Source of Truth** - All derived artifacts computed from canonical transcript
2. **Human Edits are Authoritative** - Model outputs are suggestions; human corrections override
3. **Correctness Over Speed** - Optimized for trust and accuracy, not lowest latency
4. **Incremental Processing** - Avoid reprocessing full transcripts; work with deltas
5. **Predictable Costs** - Bounded chunk sizes, local silence removal, disciplined API usage

---

## System Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                         Client Layer                        │
│  Next.js 14+ (App Router) + TanStack Query + Zustand       │
│  SSE for real-time updates, WebSocket for audio upload     │
└────────────────┬────────────────────────────────────────────┘
                 │
┌────────────────▼────────────────────────────────────────────┐
│                      API Gateway                            │
│  Nginx/Caddy + Rate Limiting + Authentication               │
└────────────────┬────────────────────────────────────────────┘
                 │
     ┌───────────┼───────────┐
     │           │           │
┌────▼────┐ ┌───▼────┐ ┌───▼────────────────┐
│ FastAPI │ │  Go    │ │   Temporal.io      │
│ (Python)│ │ Audio  │ │   Workflows        │
│ Business│ │ Service│ │                    │
│  Logic  │ │        │ │ - Transcription    │
│  & LLM  │ │        │ │ - Summarization    │
└────┬────┘ └───┬────┘ │ - Extraction       │
     │          │      └──────┬─────────────┘
     └──────┬───┘             │
            │                 │
    ┌───────▼─────────────────▼────────┐
    │     Message Bus (Redis/NATS)     │
    └───────┬──────────────────────────┘
            │
    ┌───────▼──────────────────────────┐
    │   Data Layer                     │
    │ - PostgreSQL 15+ (+ TimescaleDB) │
    │ - Redis (cache + sessions)       │
    │ - S3/R2 (audio blob storage)     │
    └──────────────────────────────────┘
```

---

## Component Analysis and Decisions

### 1. Audio Ingestion Pipeline

**Decision: Hybrid Go + Python Architecture**

#### Go Audio Service (Recommended)
- **Responsibilities:**
  - WebSocket/WebRTC audio stream handling
  - Voice Activity Detection (VAD)
  - Speech chunk assembly with pre-roll buffer
  - Silence removal and audio normalization
  - Publishing chunks to processing queue

- **Rationale:**
  - Go's goroutines handle concurrent audio streams efficiently
  - No GIL limitations (unlike Python)
  - Single binary deployment
  - Excellent WebSocket libraries (gorilla/websocket)
  - Low memory footprint per connection

- **Technology Stack:**
  - Gorilla WebSocket for transport
  - Silero VAD (via ONNX Runtime Go) or PortAudio bindings
  - FFmpeg via exec or CGO bindings for encoding

#### Python Alternative (Acceptable for MVP)
- **If team lacks Go expertise:**
  - Use FastAPI with asyncio for WebSocket handling
  - WebRTC VAD (py-webrtcvad) for speech detection
  - FFmpeg subprocess for encoding
  - Limited to ~50-100 concurrent sessions per instance

**VAD Technology Choice:**

| Technology | Accuracy | Latency | License | M1/M2/M3 Support |
|------------|----------|---------|---------|------------------|
| **Silero VAD** | ⭐⭐⭐⭐⭐ | ~10ms | MIT | ✅ Excellent |
| WebRTC VAD | ⭐⭐⭐ | ~10ms | BSD | ✅ Good |
| Pyannote VAD | ⭐⭐⭐⭐⭐ | ~30ms | MIT | ✅ Good |

**Recommendation:** Silero VAD - best accuracy-to-complexity ratio.

**Chunk Assembly Strategy:**
```python
# Pseudo-logic for chunk assembly
- Max chunk duration: 45 seconds
- Silence gap threshold: 800ms (merge if gap < threshold)
- Pre-roll buffer: 1 second
- Min chunk duration: 3 seconds (avoid tiny fragments)
```

---

### 2. Backend API and Business Logic

**Decision: FastAPI (Python)**

#### Rationale
- Rapid development with automatic OpenAPI docs
- Excellent async/await support for I/O-bound operations
- Strong ecosystem for ML/LLM orchestration
- Type hints improve maintainability
- WebSocket support for real-time features

#### Responsibilities
- Meeting session management
- User authentication and authorization
- Transcript CRUD operations with provenance tracking
- Human-in-the-loop edit handling
- API gateway to Temporal workflows
- Real-time HUD state broadcasting (SSE)

#### Technology Stack
```yaml
Framework: FastAPI 0.104+
ORM: SQLAlchemy 2.0 (async)
Validation: Pydantic v2
Auth: Supabase Auth SDK or Auth0
Testing: pytest + pytest-asyncio
API Docs: Auto-generated OpenAPI/Swagger
```

---

### 3. Workflow Orchestration

**Decision: Temporal.io**

#### Rationale
- **Durable Execution:** Workflows survive process crashes
- **Automatic Retries:** Exponential backoff with configurable policies
- **Versioning:** Deploy new workflow versions without breaking in-flight meetings
- **Observability:** Built-in tracing and audit logs
- **State Management:** Complex coordination logic becomes simple code

#### Key Workflows

**1. Transcription Workflow**
```
Input: Audio chunk + meeting_id + chunk_index
Steps:
  1. Call transcription API (Deepgram/Whisper)
  2. Retry on transient failures (3 attempts)
  3. Store transcript segment in database
  4. Emit event to trigger downstream processing
  5. Update meeting state
```

**2. Summarization Workflow**
```
Input: New transcript segments + meeting context
Steps:
  1. Fetch current summary state (compact representation)
  2. Call LLM with incremental prompt
  3. Update summary bullets
  4. Broadcast to active HUD sessions
  5. Store with segment provenance
```

**3. Detail Extraction Workflow**
```
Input: Transcript segments
Steps:
  1. Extract decisions, action items, risks
  2. Deduplicate with existing items
  3. Assign confidence scores
  4. Emit to HUD
  5. Store with references to source segments
```

**4. Agenda Alignment Workflow**
```
Input: Transcript + meeting agenda/goals
Steps:
  1. Semantic comparison against stated objectives
  2. Generate "on track" or "drifting" signal
  3. Provide explanation and suggestions
  4. Update every 5 minutes or on request
```

#### Alternative: AWS Step Functions
- **Pros:** Fully managed, no server maintenance
- **Cons:** Vendor lock-in, limited expressiveness, higher cost at scale
- **Use Case:** If already committed to AWS ecosystem

#### Simple Alternative for MVP: Celery + Redis
- **Pros:** Familiar to Python developers
- **Cons:** No durable execution, manual retry logic, limited workflow composition
- **Recommendation:** Only if Temporal is too heavy for team

---

### 4. Data Layer Architecture

**Decision: Polyglot Persistence**

#### Primary Database: PostgreSQL 15+

**Rationale:**
- ACID guarantees for critical data (billing, users)
- JSONB for flexible transcript metadata
- Full-text search with tsvector
- Row-Level Security (RLS) for multi-tenancy
- Proven at scale (Notion, Instagram, etc.)

**Optional Extension: TimescaleDB**
- If time-series analytics become important
- Automatic partitioning for transcript segments
- Efficient queries over time ranges

**Schema Design (Simplified):**
```sql
-- Core entities
CREATE TABLE organizations (
  id UUID PRIMARY KEY,
  name TEXT NOT NULL,
  tier TEXT NOT NULL, -- free, pro, enterprise
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE users (
  id UUID PRIMARY KEY,
  organization_id UUID REFERENCES organizations(id),
  email TEXT UNIQUE NOT NULL,
  role TEXT NOT NULL, -- admin, facilitator, participant
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE meetings (
  id UUID PRIMARY KEY,
  organization_id UUID REFERENCES organizations(id),
  title TEXT NOT NULL,
  agenda TEXT,
  status TEXT NOT NULL, -- scheduled, in_progress, completed
  started_at TIMESTAMPTZ,
  ended_at TIMESTAMPTZ,
  metadata JSONB DEFAULT '{}'::jsonb
);

CREATE TABLE transcript_segments (
  id UUID PRIMARY KEY,
  meeting_id UUID REFERENCES meetings(id),
  chunk_index INTEGER NOT NULL,
  text TEXT NOT NULL,
  start_time FLOAT NOT NULL,
  end_time FLOAT NOT NULL,
  speaker_id TEXT, -- future: diarization
  edited BOOLEAN DEFAULT FALSE,
  edited_by UUID REFERENCES users(id),
  edited_at TIMESTAMPTZ,
  metadata JSONB DEFAULT '{}'::jsonb,
  UNIQUE(meeting_id, chunk_index)
);

CREATE INDEX idx_segments_meeting ON transcript_segments(meeting_id, chunk_index);
CREATE INDEX idx_segments_fts ON transcript_segments USING gin(to_tsvector('english', text));

-- Derived artifacts
CREATE TABLE summaries (
  id UUID PRIMARY KEY,
  meeting_id UUID REFERENCES meetings(id),
  version INTEGER NOT NULL,
  bullets JSONB NOT NULL, -- array of summary points
  source_segment_ids UUID[] NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE(meeting_id, version)
);

CREATE TABLE action_items (
  id UUID PRIMARY KEY,
  meeting_id UUID REFERENCES meetings(id),
  description TEXT NOT NULL,
  owner TEXT,
  due_date DATE,
  status TEXT DEFAULT 'pending', -- pending, in_progress, done
  source_segment_id UUID REFERENCES transcript_segments(id),
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE decisions (
  id UUID PRIMARY KEY,
  meeting_id UUID REFERENCES meetings(id),
  description TEXT NOT NULL,
  confidence FLOAT,
  source_segment_id UUID REFERENCES transcript_segments(id),
  created_at TIMESTAMPTZ DEFAULT NOW()
);
```

#### Cache Layer: Redis

**Use Cases:**
- Session management and presence tracking
- Real-time HUD state (ephemeral)
- Pub/Sub for broadcasting updates
- Rate limiting counters
- Job queue backing for Celery (if used)

**Data Structures:**
```
# Meeting session state
meeting:{meeting_id}:state -> HASH {
  status, participant_count, current_chunk, last_update
}

# Active HUD connections
meeting:{meeting_id}:viewers -> SET {user_id1, user_id2, ...}

# Real-time pub/sub
channel:meeting:{meeting_id}:updates -> PUBSUB
```

#### Blob Storage: S3 / Cloudflare R2 / MinIO

**Purpose:** Raw audio archive storage

**Strategy:**
- Store original audio chunks for audit/replay
- Use presigned URLs for secure playback
- Lifecycle policies: delete after 90 days (configurable)
- Optional: Archive to Glacier for long-term storage

**Cost Optimization:**
- Only store if customer tier includes recording
- Use compression (Opus codec, ~64kbps)
- Stream directly to storage without buffering in app

---

### 5. Frontend Architecture

**Decision: Next.js 14+ with App Router**

#### Rationale
- **Server Components:** Reduce client bundle size, improve initial load
- **Streaming SSR:** Progressive rendering for large transcripts
- **API Routes:** Unified deployment (no separate backend needed for simple endpoints)
- **SEO-Friendly:** Important for marketing pages
- **TypeScript:** Type safety across full stack

#### State Management

**Server State: TanStack Query (React Query)**
- Automatic caching and invalidation
- Optimistic updates for edits
- Background refetching
- Prefetching for better UX

**Client State: Zustand**
- Simple, un-opinionated
- No boilerplate compared to Redux
- Good TypeScript support
- Middleware for persistence

#### Real-Time Updates

**Server-Sent Events (SSE) for HUD Updates:**
```typescript
// One-way data flow from server to client
const eventSource = new EventSource('/api/meetings/{id}/stream');

eventSource.addEventListener('transcript', (event) => {
  const segment = JSON.parse(event.data);
  appendTranscriptSegment(segment);
});

eventSource.addEventListener('summary', (event) => {
  const summary = JSON.parse(event.data);
  updateSummary(summary);
});
```

**WebSocket for Audio Upload:**
```typescript
// Bidirectional for audio streaming
const ws = new WebSocket('wss://api.example.com/audio');
ws.binaryType = 'arraybuffer';

// Stream microphone audio
const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
const mediaRecorder = new MediaRecorder(stream);
mediaRecorder.ondataavailable = (event) => {
  ws.send(event.data);
};
```

#### UI Component Library

**Recommendation: shadcn/ui**
- Accessible (ARIA compliant)
- Customizable (copy components, not import)
- Tailwind-based
- No runtime overhead

**Alternative: Radix UI** (lower-level primitives)

#### Frontend Technology Stack
```yaml
Framework: Next.js 14+ (App Router)
Language: TypeScript 5+
Styling: Tailwind CSS 3.4+
Components: shadcn/ui
State: TanStack Query + Zustand
Forms: React Hook Form + Zod
Real-time: SSE + WebSocket
Audio: Web Audio API + MediaRecorder API
Charts: Recharts or Chart.js (for analytics)
Testing: Vitest + Testing Library
```

---

### 6. Authentication and Authorization

**Decision: OAuth 2.0 + JWT with Managed Provider**

#### Recommended Provider: Supabase Auth

**Rationale:**
- Free tier generous for MVP
- PostgreSQL-native (integrates with RLS)
- Email + Social OAuth out of the box
- Magic links and passwordless
- Admin API for user management
- Open source (self-hostable later)

**Alternative: Auth0**
- More enterprise features
- Better for complex B2B scenarios
- Higher cost

#### Authorization Model: RBAC

**Roles:**
```yaml
Workspace/Organization Level:
  - Owner: Full admin rights, billing
  - Admin: Manage users, meetings
  - Member: Create meetings, view own meetings

Meeting Level:
  - Host: Full edit rights during meeting
  - Facilitator: Can edit transcript and artifacts
  - Participant: Read-only HUD access
  - Observer: Post-meeting transcript view only
```

**Implementation:**
```sql
-- PostgreSQL Row-Level Security
ALTER TABLE meetings ENABLE ROW LEVEL SECURITY;

CREATE POLICY meeting_access ON meetings
  FOR SELECT
  USING (
    organization_id IN (
      SELECT organization_id FROM users WHERE id = auth.uid()
    )
  );

CREATE POLICY meeting_edit ON meetings
  FOR UPDATE
  USING (
    id IN (
      SELECT meeting_id FROM meeting_participants
      WHERE user_id = auth.uid() AND role IN ('host', 'facilitator')
    )
  );
```

---

### 7. Transcription Service

**Decision: Deepgram API (Primary) with Fallback Option**

#### Comparison Matrix

| Provider | Latency | Accuracy | Cost/hr | Diarization | Streaming |
|----------|---------|----------|---------|-------------|-----------|
| **Deepgram** | 1-2s | ⭐⭐⭐⭐⭐ | $0.0043/min | ✅ Free | ✅ |
| AssemblyAI | 3-5s | ⭐⭐⭐⭐⭐ | $0.0100/min | ✅ Paid | ❌ |
| OpenAI Whisper | 5-10s | ⭐⭐⭐⭐⭐ | $0.0060/min | ❌ | ❌ |
| Rev.ai | 5s | ⭐⭐⭐⭐ | $0.0250/min | ✅ | ✅ |

#### Why Deepgram:
- Best latency-to-accuracy ratio
- Included speaker diarization (no extra cost)
- Streaming support (future enhancement)
- Transparent pricing
- Excellent API reliability (99.9% SLA)

#### Architecture Pattern: Provider Abstraction

```python
# Abstract transcription interface
class TranscriptionProvider(Protocol):
    async def transcribe(self, audio: bytes) -> TranscriptSegment:
        ...

# Implementations
class DeepgramProvider(TranscriptionProvider):
    async def transcribe(self, audio: bytes) -> TranscriptSegment:
        # Deepgram API call
        ...

class WhisperProvider(TranscriptionProvider):
    async def transcribe(self, audio: bytes) -> TranscriptSegment:
        # OpenAI Whisper API call
        ...

# Factory with fallback
class TranscriptionService:
    def __init__(self):
        self.primary = DeepgramProvider()
        self.fallback = WhisperProvider()

    async def transcribe(self, audio: bytes) -> TranscriptSegment:
        try:
            return await self.primary.transcribe(audio)
        except Exception as e:
            logger.warning(f"Primary failed: {e}, using fallback")
            return await self.fallback.transcribe(audio)
```

**Cost Estimate (1,000 meeting hours/month):**
- Deepgram: $258/month
- Storage (S3): ~$10/month
- **Total Transcription:** ~$270/month

---

### 8. LLM Reasoning Pipelines

**Decision: GPT-4 (Turbo) for Summarization and Extraction**

#### Rationale
- Strong instruction following
- Consistent structured output (JSON mode)
- Good context window (128k tokens)
- Reasonable latency (~2-4s for summaries)

#### Pipeline Architecture

**Incremental Reasoning Pattern:**
```python
# Never reprocess full transcript
async def update_summary(
    meeting_id: UUID,
    new_segments: List[TranscriptSegment]
) -> Summary:
    # Fetch compact current state
    current_summary = await get_current_summary(meeting_id)

    # Prompt with delta + compact context
    prompt = f"""
    Current summary (5 bullets):
    {current_summary.bullets}

    New conversation:
    {format_segments(new_segments)}

    Update the summary to incorporate new information.
    Output 5 concise bullets.
    """

    response = await openai.chat.completions.create(
        model="gpt-4-turbo-preview",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"}
    )

    # Store with provenance
    return await store_summary(
        meeting_id=meeting_id,
        bullets=response.bullets,
        source_segment_ids=[s.id for s in new_segments]
    )
```

**Cost Optimization:**
- Use GPT-3.5-Turbo for simpler extraction tasks
- Batch multiple segments before processing
- Cache embeddings for semantic search (future)

**Cost Estimate (1,000 meeting hours):**
- Assume 10 summary updates per hour-long meeting
- ~500 tokens input, ~200 tokens output per update
- GPT-4-Turbo: $0.01/1K input, $0.03/1K output
- **Rough cost:** ~$150-300/month

---

### 9. Multi-Tenancy Strategy

**Decision: Single Database with Row-Level Security (RLS)**

#### Implementation: Database-per-Tenant Isolation

**Rationale:**
- Simplest operational model
- Single connection pool
- Easy to backup and maintain
- PostgreSQL RLS provides security guarantees
- Sufficient for 10,000+ organizations

**Key Mechanisms:**
```sql
-- Every table has organization_id
ALTER TABLE meetings ADD COLUMN organization_id UUID NOT NULL;

-- RLS policies enforce isolation
CREATE POLICY org_isolation ON meetings
  FOR ALL
  USING (organization_id = current_setting('app.current_org_id')::UUID);

-- Application sets context per request
SET LOCAL app.current_org_id = '123e4567-e89b-12d3-a456-426614174000';
```

**When to Shard:**
- Single-digit number of customers requiring dedicated infrastructure
- Regulatory requirements (HIPAA, FedRAMP)
- Enterprise tier with contractual SLAs

---

### 10. Observability and Monitoring

**Recommended Stack:**

#### Metrics: Prometheus + Grafana
```yaml
Key Metrics:
  - Audio chunk processing latency (p50, p95, p99)
  - Transcription API success rate
  - LLM reasoning pipeline duration
  - WebSocket connection count
  - Database query performance
  - Active meetings gauge
```

#### Logs: Loki or ELK Stack
- Structured JSON logging
- Correlation IDs across services
- Searchable by meeting_id, user_id, organization_id

#### Tracing: Jaeger or Tempo
- Distributed traces across audio → transcription → LLM → HUD
- Identify bottlenecks

#### Errors: Sentry
- Automatic error grouping
- User context (meeting, organization)
- Source maps for frontend errors

#### Alerting:
```yaml
Critical Alerts:
  - Transcription API 5xx errors > 1% for 5 minutes
  - P95 latency > 10 seconds
  - Database connection pool exhausted
  - Disk space < 10%

Warning Alerts:
  - WebSocket reconnection rate > 5%
  - LLM reasoning failures > 2%
```

---

## Deployment Architecture

### MVP: Fly.io (Recommended)

**Rationale:**
- Global edge deployment (automatic region routing)
- Built-in SSL certificates
- Simple scaling (horizontal and vertical)
- PostgreSQL included (managed Postgres)
- Competitive pricing
- Dockerfile-based deployment (no vendor lock-in)

**Architecture:**
```
fly.toml:
  - FastAPI app (multiple regions)
  - Go audio service (if used)
  - Redis (Upstash or Fly Redis)
  - PostgreSQL (Fly Postgres)
  - Temporal Cloud (managed service)
```

### Scale: Kubernetes on AWS/GCP

**When to Migrate:**
- > 100,000 concurrent meetings
- Regulatory requirements (HIPAA BAA, SOC2)
- Enterprise customers requiring dedicated infrastructure

**Infrastructure:**
```yaml
Compute:
  - EKS (AWS) or GKE (GCP)
  - Karpenter for autoscaling
  - Spot instances for workers

Databases:
  - RDS PostgreSQL or Cloud SQL
  - ElastiCache Redis or MemoryStore

Storage:
  - S3 or GCS for audio blobs
  - CloudFront/Cloud CDN for static assets

Orchestration:
  - Temporal self-hosted on k8s
  - Horizontal Pod Autoscaler
```

---

## Cost Model (Reference)

### Small Scale (10,000 meeting hours/month)

```
Transcription (Deepgram):    $2,580  (60,000 min @ $0.043/min)
LLM Processing (GPT-4):      $  300  (summarization + extraction)
Hosting (Fly.io):            $  500  (3x app instances, Postgres, Redis)
Storage (S3):                $   20  (audio archives)
Temporal Cloud:              $  200  (managed service)
Monitoring (Sentry):         $   50  (error tracking)
─────────────────────────────────────
Total:                       $3,650/month
```

**Revenue Target:** 500 users @ $15/user = $7,500/month → **52% gross margin**

### Medium Scale (100,000 meeting hours/month)

```
Transcription:               $25,800
LLM Processing:              $ 2,500
Hosting (k8s):               $ 3,000
Storage:                     $   150
Temporal:                    $   800
Monitoring/Infra:            $   500
─────────────────────────────────────
Total:                       $32,750/month
```

**Revenue Target:** 5,000 users @ $15/user = $75,000/month → **56% gross margin**

---

## Technology Stack Summary

### Backend
| Component | Technology | Rationale |
|-----------|------------|-----------|
| Audio Pipeline | Go service | Concurrency, performance, single binary |
| API Layer | FastAPI (Python) | Rapid dev, async, LLM ecosystem |
| Workflows | Temporal.io | Durable execution, reliability |
| Database | PostgreSQL 15+ | ACID, JSONB, RLS, full-text search |
| Cache | Redis | Real-time state, pub/sub, sessions |
| Blob Storage | S3/R2/MinIO | Audio archive, scalable, cheap |

### Frontend
| Component | Technology | Rationale |
|-----------|------------|-----------|
| Framework | Next.js 14 (App Router) | SSR, SEO, unified deployment |
| Language | TypeScript 5+ | Type safety, maintainability |
| State | TanStack Query + Zustand | Server state + client state |
| UI | Tailwind + shadcn/ui | Rapid dev, accessible, customizable |
| Real-time | SSE + WebSocket | HUD updates + audio streaming |

### Infrastructure
| Component | Technology | Rationale |
|-----------|------------|-----------|
| Hosting | Fly.io → Kubernetes | MVP simplicity → Enterprise scale |
| Auth | Supabase Auth | Free tier, PostgreSQL-native |
| Transcription | Deepgram | Best latency/accuracy/cost ratio |
| LLM | GPT-4 Turbo | Strong reasoning, JSON mode |
| Monitoring | Prometheus + Grafana | Metrics, dashboards, alerting |
| Errors | Sentry | Automatic grouping, user context |

---

## Migration Path

### Phase 1: MVP (Month 1-3)
- Single-region deployment on Fly.io
- Python for all backend services (acceptable)
- OpenAI Whisper API (simplicity)
- No speaker diarization
- Basic RBAC (workspace owner + member)

### Phase 2: Scaling (Month 4-6)
- Add Go audio service for performance
- Switch to Deepgram (diarization + speed)
- Multi-region deployment
- Temporal for workflow reliability
- Advanced permissions (facilitator roles)

### Phase 3: Enterprise (Month 7-12)
- Kubernetes migration
- HIPAA compliance (BAA with providers)
- SSO (SAML, OIDC)
- Dedicated instances for large customers
- Advanced analytics and exports

---

## Security Considerations

### Data at Rest
- PostgreSQL encryption (default on managed services)
- S3 encryption (AES-256)
- Encrypt sensitive fields (PII) with application-level keys

### Data in Transit
- TLS 1.3 everywhere
- Certificate pinning for mobile apps (future)
- WSS (WebSocket Secure) for audio

### Access Control
- Row-Level Security in PostgreSQL
- OAuth 2.0 + JWT with short expiration
- Rate limiting per user and organization
- API key rotation for service accounts

### Compliance
- GDPR: Right to deletion, data portability
- CCPA: Privacy policy, opt-out mechanisms
- SOC 2 Type II (required for enterprise sales)

---

## Open Questions for Product Roadmap

1. **Meeting Sources:** Web app only? Or Zoom/Teams/Meet bots?
2. **Offline Support:** Handle internet dropouts gracefully?
3. **Export Formats:** PDF, DOCX, Markdown, Notion, Confluence?
4. **Collaboration:** Real-time multi-user editing with conflict resolution?
5. **Analytics:** Aggregate meeting insights across organization?
6. **Mobile:** iOS/Android apps or mobile-responsive web?
7. **Speaker Profiles:** Known speaker identification and management?

---

## Conclusion

This architecture prioritizes:

✅ **Correctness** - Event sourcing, provenance tracking, durable workflows
✅ **Trust** - Human edits override model outputs, full audit trail
✅ **Scalability** - Horizontal scaling, bounded costs, stateless services
✅ **Extensibility** - Abstract interfaces for transcription, LLM providers
✅ **Operability** - Observability built-in, simple deployment (Fly.io → k8s)

The proposed stack balances **pragmatism** (use managed services, avoid over-engineering) with **long-term viability** (no architectural dead-ends, clear migration path).

**Next Steps:**
1. Validate cost model with target pricing
2. Build spike: WebSocket audio → Whisper → GPT-4 summary
3. Design database schema in detail
4. Set up CI/CD pipeline
5. Implement core HUD UI components
