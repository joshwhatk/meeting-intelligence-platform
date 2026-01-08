# **Meeting HUD System: Technical Overview and Design Intent**

## **Purpose and Vision**

This system provides a **real-time Meeting HUD** that captures spoken conversation, maintains shared context during a meeting, and continuously surfaces:

- a running summary in bullet form,
- decisions, action items, and key details,
- an indication of whether the meeting is staying aligned with its stated goals or agenda.

The system is designed to elevate meetings by:

- reducing cognitive load,
- keeping all participants aligned on current context,
- enabling administrative assistants or facilitators to correct inaccuracies in real time,
- preserving a trustworthy, editable source of truth.

This is not optimized for fastest possible delivery. It is optimized for **correctness, trust, extensibility, and long-term scalability**.

---

## **High-Level System Concept**

The system operates as a **near-real-time audio to insight pipeline** with human-in-the-loop editing.

At a conceptual level:

1. Audio is captured continuously during a meeting.
2. Voice Activity Detection (VAD) determines when meaningful speech occurs.
3. Speech is chunked into bounded segments and transcribed incrementally.
4. Text-based models update derived meeting artifacts.
5. A live HUD displays current state and allows human corrections.
6. Human edits feed back into the system as authoritative updates.

The transcript is treated as the **primary source of truth**. All summaries and structured outputs are derived from it.

---

## **Core Architectural Decisions**

### **1. Near-Real-Time, Not Continuous Streaming**

We explicitly chose **VAD-based chunking** over continuous audio streaming.

- Audio is processed in speech-aligned chunks rather than fixed time windows.
- Chunk duration is capped at approximately **30 to 60 seconds** to balance latency and cost.
- Short gaps between speech segments are merged to avoid sentence fragmentation.
- A **1 second pre-roll ring buffer** is used so initial words are not clipped.

This provides sufficient responsiveness for a live HUD while dramatically reducing cost and complexity.

---

### **2. Local Speech Gating and Silence Removal**

Speech detection and silence removal occur **before** any API calls.

Chosen tools:

- **WebRTC VAD** for speech detection and gating.
- **FFmpeg** for audio encoding and optional silence trimming.

Rationale:

- Silence is free to discard locally and expensive to transcribe remotely.
- Local VAD reduces transcription cost and improves transcript quality.
- These tools are free, mature, fast, and widely supported.

---

### **3. Chunked Transcription Model**

Each finalized speech chunk is sent to a transcription API.

Key properties:

- Chunks are independent but ordered.
- Transcripts are timestamped and stored as discrete segments.
- Chunking strategy prioritizes semantic boundaries over rigid timing.

This enables:

- predictable cost,
- simpler retry and recovery behavior,
- stable transcripts suitable for human editing.

---

### **4. Transcript as the Source of Truth**

The transcript is the canonical record.

All other outputs are **derived state**, including:

- running summaries,
- decisions,
- action items,
- risks,
- agenda progress,
- on-track or off-track indicators.

Each derived artifact references transcript segment IDs and timestamps for provenance.

If a human edits a transcript segment:

- that edit overrides model output,
- only affected downstream artifacts are recomputed.

---

### **5. Incremental Reasoning Pipelines**

The system uses multiple concurrent reasoning loops operating only on **new transcript text plus compact state**, never the full transcript.

Primary reasoning loops:

1. **Running Summary Updater**
    - Maintains concise bullet points representing current context.
2. **Meeting Detail Extractor**
    - Extracts decisions, action items, owners, dates, risks, and parking-lot items.
3. **Agenda and Alignment Evaluator**
    - Compares conversation against stated goals or agenda.
    - Produces a soft “on track” or “drifting” signal with explanation.

These loops run on independent schedules and can be tuned separately.

---

### **6. Human-in-the-Loop Editing Is First-Class**

Administrative assistants or facilitators can:

- correct transcript text,
- adjust summaries,
- edit action items and decisions.

Design principles:

- Human edits are authoritative.
- Models may suggest updates but do not overwrite human changes.
- All changes retain provenance and timestamps.

This is critical for trust, adoption, and enterprise usability.

---

## **Technology Choices and Rationale**

### **Backend**

- **Python** is a first-class choice.
    - Strong ecosystem for audio tooling, async services, and ML orchestration.
    - Well-suited for chunk-based processing and task queues.
- Web framework: FastAPI or equivalent async framework.
- Task execution: background workers and queues for transcription and analysis.

Python is considered sufficient for scalability at this stage. Performance-sensitive streaming edges can be replaced later if needed.

---

### **Audio Processing**

- VAD: WebRTC VAD.
- Encoding and silence handling: FFmpeg.
- Chunk assembly logic includes:
    - max duration cap,
    - gap merging threshold,
    - pre-roll buffer.

Audio processing is intentionally simple and robust.

---

### **Frontend (Meeting HUD)**

- Real-time web UI.
- Displays:
    - live transcript,
    - current summary bullets,
    - decisions and action items,
    - agenda alignment indicator.
- Receives updates via WebSockets or equivalent push mechanism.
- Supports collaborative viewing and controlled editing.

The HUD is designed to feel like a shared cockpit, not a passive transcript viewer.

---

## **Scalability and Cost Controls**

The system is designed to scale primarily through **discipline**, not brute force.

Key controls:

- No transcription of silence.
- Bounded chunk sizes.
- Incremental reasoning instead of full-context reprocessing.
- Independent update cadences per pipeline.
- Stateless workers with explicit session state stored centrally.

For a typical one-hour meeting, transcription cost is expected to be low and predictable. Text reasoning costs remain minimal if state is kept compact.

---

## **Explicit Non-Goals (For Now)**

The following are intentionally deferred:

- Full speaker diarization and identity resolution.
- Deep real-time audio streaming with partial hypothesis revisions.
- Meeting platform specific bot implementations.
- Advanced collaboration algorithms such as CRDTs.

These can be layered in later without invalidating the core architecture.

---

## **Summary**

This system is a **speech-aware, human-centered meeting intelligence platform**.

Key principles:

- speech-aware chunking instead of naive time slicing,
- local silence removal to control cost,
- transcript-first data model,
- incremental reasoning,
- human edits over model output,
- predictable latency and cost.

The architecture is intentionally modular so that capture methods, models, and UI can evolve independently while preserving trust and correctness.

This document defines the intent and constraints. Detailed implementation choices will be decided incrementally as the system matures.
