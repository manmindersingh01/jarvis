# JARIS — Personal AI Assistant Design Spec

## Context

Manminder wants a JARVIS-like personal assistant for Mac — voice-first, always-on via wake word, with persistent memory that learns over time. The assistant should use Claude Code (via the Agent SDK) as its brain, giving it the ability to control the Mac, run shell commands, browse the web, manage email, and more — all through natural voice conversation.

Phase 1 focuses on the core voice + memory experience. Integrations (Gmail, browser, social media) are designed now but built in later phases.

## Architecture

JARIS is a **voice interface layer** on top of the Claude Agent SDK. We do not build custom tool orchestration or AI reasoning — Claude Code handles all of that. We build:

1. Wake word detection (always-on)
2. Speech-to-text transcription
3. Text-to-speech with custom JARVIS voice
4. Persistent memory system
5. Async pipeline connecting it all

### Data Flow

```
[Mic Loop] ─→ [OpenWakeWord: "Hey JARIS"] ─→ [silero-vad: end-of-speech]
    ─→ [faster-whisper: transcribe] ─→ [Memory: inject context]
    ─→ [Claude Agent SDK: reason + execute] ─→ [Sentence splitter]
    ─→ [Chatterbox TTS: synthesize] ─→ [Speaker: play audio]
```

All stages are async. Claude streams tokens → we split at sentence boundaries → TTS synthesizes sentence-by-sentence → audio plays while the rest is still generating.

### Process Model

Single Python `asyncio` process. CPU-bound work (STT, TTS) runs via `asyncio.to_thread()` to avoid blocking the event loop. Stages communicate via `asyncio.Queue`.

## Components

### 1. Audio Capture (`src/jaris/audio/capture.py`)

- `sounddevice` library for mic input (16kHz mono)
- Continuous ring buffer feeding wake word detector
- On wake word detection → switches to active capture mode
- Produces audio chunks for STT

### 2. Wake Word (`src/jaris/audio/wake_word.py`)

- **OpenWakeWord** with custom "Hey JARIS" model
- Trained via OpenWakeWord Colab notebook (~1 hour setup)
- Runs on 80ms audio frames, ~1% CPU
- On detection → plays short activation sound, transitions to active listening

### 3. Voice Activity Detection (`src/jaris/audio/vad.py`)

- **silero-vad** detects speech start/end
- Triggers STT when silence >500ms after speech
- Enables barge-in: detects speech during TTS playback → stops playback, starts listening

### 4. Speech-to-Text (`src/jaris/stt/transcriber.py`)

- **faster-whisper** with `whisper-large-v3-turbo` model
- Runs in thread pool via `asyncio.to_thread()`
- ~500-800ms for typical 3-5 second utterance on Apple Silicon
- Returns transcribed text string

### 5. Claude Agent SDK Brain (`src/jaris/brain/agent.py`)

- `ClaudeSDKClient` for multi-turn conversations (preserves context within session)
- `include_partial_messages=True` for token streaming
- Model: `claude-sonnet-4-6` (fast enough for voice, smart enough for complex tasks)
- `permission_mode="acceptEdits"` for autonomous operation
- `max_turns=10` per request (prevent runaway tool loops)
- `max_budget_usd=1.00` per request (cost safety)

**MCP Servers (configured at startup):**
- Phase 1: None (Bash tool covers Mac control)
- Phase 2: Playwright (browser), Gmail
- Phase 3: Custom Instagram, LinkedIn MCPs

**Allowed Tools (Phase 1):**
- `Read`, `Write`, `Edit` — file operations
- `Bash` — shell commands, Mac control, AppleScript
- `Glob`, `Grep` — file search
- `WebSearch`, `WebFetch` — internet research

### 6. Prompt Builder (`src/jaris/brain/prompt_builder.py`)

Constructs the system prompt for each Claude turn:

```
[Base JARIS personality prompt]
+ [Relevant memory context (~2000 tokens)]
+ [Current conversation summary]
+ [User preferences and patterns]
```

The base personality prompt establishes JARIS's character: calm, capable, slightly formal, JARVIS-inspired — helpful without being sycophantic.

### 7. Text-to-Speech (`src/jaris/tts/synthesizer.py`)

- **Chatterbox TTS** (Resemble AI, MIT license) as primary engine
- Zero-shot voice cloning from ~5-10 seconds of reference audio
- Reference audio: Paul Bettany as JARVIS (from MCU clips) for the classic JARVIS voice
- Runs in thread pool via `asyncio.to_thread()`
- **Fallback**: ElevenLabs API with Professional Voice Clone if Chatterbox quality is insufficient

**Streaming strategy:**
- Accumulate Claude tokens until sentence boundary (`.` `?` `!`)
- Send each complete sentence to TTS immediately
- Play audio as soon as first sentence is synthesized
- Overlap: sentence N plays while sentence N+1 synthesizes

### 8. Audio Playback (`src/jaris/audio/playback.py`)

- `sounddevice` for audio output
- Queue-based: TTS audio chunks arrive, play in order
- Supports interruption (barge-in stops current playback)
- Activation sound on wake word detection

### 9. Memory System

#### 9a. Conversation Store (`src/jaris/memory/conversation.py`)

- **ChromaDB** (local persistent mode) stores conversation turns with embeddings
- Embeddings via `sentence-transformers/all-MiniLM-L6-v2` (local, fast)
- Recent conversations (last 24h) kept in full
- Older conversations summarized by Claude periodically (background task)
- Semantic search: retrieve relevant past discussions for current query

#### 9b. Knowledge Base (`src/jaris/memory/knowledge.py`)

- **SQLite** database for structured personal facts
- Categories: preferences, contacts, schedule, facts, goals
- Explicit storage: "Remember that X" → parsed and stored
- Implicit extraction: Claude identifies facts worth remembering from conversations
- Schema:
  ```sql
  facts(id, category, key, value, source, created_at, updated_at)
  contacts(id, name, relationship, details, created_at)
  preferences(id, domain, preference, created_at)
  ```

#### 9c. Pattern Learning (`src/jaris/memory/patterns.py`)

- Tracks usage patterns over time (when you interact, what you ask about)
- Learns communication preferences (brief vs detailed, formal vs casual)
- Eventually enables proactive suggestions ("You usually check email now")
- Phase 1: basic tracking only. Proactive features in Phase 2+.

### 10. Pipeline Orchestrator (`src/jaris/pipeline.py`)

The central coordinator that wires everything together:

```python
async def run():
    audio_queue = asyncio.Queue()      # mic → wake word
    text_queue = asyncio.Queue()       # STT → brain
    speech_queue = asyncio.Queue()     # brain → TTS
    playback_queue = asyncio.Queue()   # TTS → speaker

    await asyncio.gather(
        mic_loop(audio_queue),
        wake_word_loop(audio_queue, text_queue),
        brain_loop(text_queue, speech_queue),
        tts_loop(speech_queue, playback_queue),
        playback_loop(playback_queue),
    )
```

Each loop runs forever, processing items from its input queue and producing items for its output queue.

## Configuration (`src/jaris/config.py`)

```python
@dataclass
class JarisConfig:
    # Claude
    anthropic_api_key: str
    claude_model: str = "claude-sonnet-4-6"
    max_turns_per_request: int = 10
    max_budget_per_request: float = 1.00

    # Audio
    sample_rate: int = 16000
    wake_word_threshold: float = 0.5
    silence_timeout_ms: int = 500

    # STT
    whisper_model: str = "large-v3-turbo"

    # TTS
    tts_engine: str = "chatterbox"  # or "elevenlabs"
    voice_reference_path: str = "data/voices/jarvis_reference.wav"
    elevenlabs_api_key: str | None = None
    elevenlabs_voice_id: str | None = None

    # Memory
    memory_context_tokens: int = 2000
    conversation_retention_hours: int = 24
    chroma_persist_dir: str = "data/chroma"
    sqlite_path: str = "data/jaris.db"
```

Loaded from environment variables and/or a `config.yaml` file.

## Project Structure

```
jaris/
  pyproject.toml
  config.yaml
  src/jaris/
    __init__.py
    main.py
    config.py
    pipeline.py
    audio/
      __init__.py
      capture.py
      playback.py
      wake_word.py
      vad.py
    stt/
      __init__.py
      transcriber.py
    tts/
      __init__.py
      synthesizer.py
      voice_manager.py
    brain/
      __init__.py
      agent.py
      prompt_builder.py
    memory/
      __init__.py
      store.py
      knowledge.py
      conversation.py
      patterns.py
  data/
    models/           # gitignored
    voices/           # JARVIS reference audio
    jaris.db
    chroma/
  tests/
    test_pipeline.py
    test_memory.py
    test_stt.py
    test_tts.py
```

## Dependencies

```toml
[project]
requires-python = ">=3.11"
dependencies = [
    "claude-agent-sdk",
    "sounddevice",
    "numpy",
    "openwakeword",
    "faster-whisper",
    "chatterbox-tts",
    "silero-vad-lite",  # or torch + silero model download
    "chromadb",
    "sentence-transformers",
    "pyyaml",
]

[project.optional-dependencies]
elevenlabs = ["elevenlabs"]
```

## Implementation Phases

### Phase 1: Core Voice + Memory (~3-4 weeks)

1. Project setup (pyproject.toml, config, entry point)
2. Audio capture + wake word detection
3. VAD + STT transcription
4. Claude Agent SDK integration (single-turn first)
5. TTS with Chatterbox + JARVIS voice clone
6. Async pipeline wiring
7. Memory system (ChromaDB + SQLite)
8. Multi-turn conversation via ClaudeSDKClient
9. Memory injection into Claude prompts
10. Barge-in support

### Phase 2: Integrations (~2-3 weeks)

11. Gmail MCP server setup
12. Playwright browser MCP server
13. Google Calendar integration
14. Proactive suggestions from pattern learning

### Phase 3: Social + Polish (~2-3 weeks)

15. Instagram MCP (custom, via API or browser automation)
16. LinkedIn MCP (custom, via API or browser automation)
17. Mac notification center integration
18. Scheduled routines (morning briefing, evening summary)

## Error Handling

- **Wake word false positive**: STT returns empty/noise → silently return to listening
- **STT failure**: Log error, play "I didn't catch that" audio, return to listening
- **Claude API error**: Retry once with exponential backoff, then speak error to user
- **TTS failure**: Fall back to terminal text output, log error
- **Memory write failure**: Log error, continue without memory (non-blocking)
- **MCP server crash**: Log error, disable that integration, notify user

## Verification Plan

1. **Wake word**: Say "Hey JARIS" from different distances/volumes → verify activation
2. **STT accuracy**: Transcribe 20 test utterances → verify >95% accuracy
3. **Round-trip latency**: Measure time from end-of-speech to first audio output → target <2.5s
4. **Voice quality**: Listen to 10 TTS samples → subjective quality check vs reference
5. **Memory persistence**: Tell JARIS facts → restart → verify facts are recalled
6. **Barge-in**: Speak while JARIS is responding → verify it stops and listens
7. **Long conversation**: 20+ turn conversation → verify memory context stays relevant
8. **Mac control**: "Open Safari", "What time is it", "Create a file on Desktop" → verify execution
