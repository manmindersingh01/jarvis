# JARIS — Personal AI Assistant

## What Is JARIS

A voice-first personal assistant for Mac, modeled after JARVIS from the MCU. You say "Hey JARIS", speak naturally, and it responds in a JARVIS-like voice. It can control your Mac, remember everything about you, search the web, and eventually manage your email, browser, and social media.

**Key insight**: JARIS is a voice interface layer on top of Claude Code. We don't build AI — Claude Code (via the Agent SDK) handles all reasoning and tool execution. We build the voice pipeline and memory around it.

**No API keys needed.** Uses your existing Claude Max plan through the Claude Code CLI.

---

## Architecture

```
[Mac Mic 48kHz] → [soxr resample → 16kHz]
    → [OpenWakeWord: "Hey JARIS"]
    → [silero-vad: detect end of speech]
    → [faster-whisper: transcribe to text]
    → [Memory: inject relevant context]
    → [Claude Agent SDK + Memory MCP tools: reason + execute + remember]
    → [Sentence splitter: stream by sentence]
    → [Chatterbox TTS: synthesize JARVIS voice]
    → [Speaker: play audio]
```

Single Python asyncio process. CPU-bound work (STT, TTS) runs in thread pools. All local except Claude API calls (covered by Max plan).

---

## What's Built (Phase 1) ✅

### Audio System
| Component | File | Status | Notes |
|---|---|---|---|
| Mic capture | `audio/capture.py` | ✅ Done | Opens at native 48kHz, resamples to 16kHz via soxr |
| Wake word | `audio/wake_word.py` | ✅ Done | OpenWakeWord "hey_jarvis" model, ONNX runtime |
| VAD | `audio/vad.py` | ✅ Done | silero-vad, 500ms silence timeout triggers STT |
| Playback | `audio/playback.py` | ✅ Done | sounddevice output, barge-in interruption support |

### Speech
| Component | File | Status | Notes |
|---|---|---|---|
| STT | `stt/transcriber.py` | ✅ Done | faster-whisper large-v3-turbo, runs in thread pool |
| TTS | `tts/synthesizer.py` | ✅ Done | Chatterbox TTS on MPS (Apple Silicon GPU), DummyWatermarker patch for macOS |
| Voice manager | `tts/voice_manager.py` | ✅ Done | Voice clone reference file management |

### Brain
| Component | File | Status | Notes |
|---|---|---|---|
| Claude client | `brain/agent.py` | ✅ Done | ClaudeSDKClient, streaming responses, sentence splitting for TTS |
| Prompt builder | `brain/prompt_builder.py` | ✅ Done | JARVIS personality + memory context injection |

### Memory
| Component | File | Status | Notes |
|---|---|---|---|
| Vector store | `memory/store.py` | ✅ Done | ChromaDB local persistent, cosine similarity search |
| Knowledge base | `memory/knowledge.py` | ✅ Done | SQLite: facts, contacts, preferences tables |
| Conversations | `memory/conversation.py` | ✅ Done | Stores turns with embeddings, builds context per query |
| Pattern tracker | `memory/patterns.py` | ✅ Done | In-memory usage tracking (basic, not persisted yet) |
| Memory MCP tools | `memory/tools.py` | ✅ Done | 4 tools Claude can call: remember_fact, remember_contact, recall_memories, list_all_facts |

### Infrastructure
| Component | File | Status | Notes |
|---|---|---|---|
| Pipeline | `pipeline.py` | ✅ Done | Async orchestrator: wake→listen→think→speak loop |
| Config | `config.py` | ✅ Done | YAML + env var config, no API keys needed |
| Entry point | `main.py` | ✅ Done | Banner, prerequisite checks, graceful shutdown |

### Bugs Fixed During Build
- Chatterbox `PerthImplicitWatermarker` crash on macOS ARM → patched with DummyWatermarker
- PortAudio error opening mic at 16kHz → capture at native 48kHz + soxr resampling
- `QueueFull` spam from audio callback → wrapped enqueue in error-silencing function
- `ClaudeSDKClient.disconnect()` is async → added `await`
- OpenWakeWord tflite models don't work on Python 3.12 → switched to ONNX runtime

---

## What's Not Built Yet

### Phase 1 Remaining
| Item | Priority | Notes |
|---|---|---|
| Voice reference file | High | Need a JARVIS-style WAV clip in `data/voices/jarvis_reference.wav` for voice cloning |
| Conversation summarization | Medium | Old conversations (>24h) should be summarized to save tokens |
| Pattern persistence | Low | PatternTracker is in-memory only, lost on restart |
| Activation sound | Low | Short beep when wake word detected |

### Phase 2: Integrations
| Item | Notes |
|---|---|
| Gmail MCP server | Read, search, compose, reply to emails via MCP |
| Playwright browser MCP | Navigate, click, fill forms, screenshot via MCP |
| Google Calendar | View schedule, create events, set reminders |
| Proactive suggestions | "You usually check email now" from pattern learning |

### Phase 3: Social + Polish
| Item | Notes |
|---|---|
| Instagram MCP | Check DMs, post content, view feed |
| LinkedIn MCP | Check messages, view connections, post updates |
| Mac notification center | Native macOS notifications |
| Scheduled routines | Morning briefing, evening summary |

---

## How Memory Works

Three layers, all local (no cloud):

**1. ChromaDB (Vector Database)** — `data/chroma/`
- Stores every conversation turn as a vector embedding
- Semantic search: "what did we discuss about my project?" finds relevant past talks
- Embeddings via `all-MiniLM-L6-v2` model (runs locally)
- No API keys, no cloud, no cost

**2. SQLite (Knowledge Base)** — `data/jaris.db`
- Structured facts: name, preferences, contacts, dates, goals
- Claude saves facts proactively via `remember_fact` MCP tool
- Seeded with user's name and role on first run
- Schema: facts, contacts, preferences tables

**3. Pattern Tracker** — in-memory (Phase 1)
- Tracks interaction times and topic frequency
- Will enable proactive suggestions in Phase 2

**How it flows each turn:**
1. User speaks → text transcribed
2. Pipeline queries ChromaDB for relevant past conversations
3. Pipeline queries SQLite for matching facts
4. Both injected into Claude's system prompt (~2000 tokens)
5. Claude responds (may call memory tools to save new facts)
6. User turn + assistant response stored in ChromaDB

---

## Project Structure

```
jaris/
  pyproject.toml              # Python 3.12, all dependencies
  config.yaml                 # Settings (no API keys needed)
  .gitignore
  src/jaris/
    __init__.py               # v0.1.0
    __main__.py               # python -m jaris
    main.py                   # Entry point, banner, prerequisites
    config.py                 # Dataclass config from YAML + env
    pipeline.py               # Async orchestrator
    audio/
      capture.py              # Mic at 48kHz → resample to 16kHz
      playback.py             # Speaker output with interruption
      wake_word.py            # OpenWakeWord ONNX "hey_jarvis"
      vad.py                  # silero-vad end-of-speech
    stt/
      transcriber.py          # faster-whisper large-v3-turbo
    tts/
      synthesizer.py          # Chatterbox TTS + watermarker patch
      voice_manager.py        # Voice clone reference files
    brain/
      agent.py                # Claude Agent SDK streaming client
      prompt_builder.py       # JARVIS personality + memory prompt
    memory/
      store.py                # ChromaDB vector store
      knowledge.py            # SQLite personal facts
      conversation.py         # Conversation history + context builder
      patterns.py             # Usage pattern tracking
      tools.py                # MCP tools: remember_fact, recall, etc.
  data/
    voices/                   # JARVIS reference audio (add your own)
    chroma/                   # ChromaDB storage (auto-created)
    jaris.db                  # SQLite database (auto-created)
  docs/
    superpowers/specs/        # This file
  tests/
```

---

## Dependencies

All installed in `.venv/`. Total ~3.5GB including models.

| Package | Purpose | Local/Cloud |
|---|---|---|
| `claude-agent-sdk` | AI brain (spawns Claude CLI) | Cloud (Max plan) |
| `sounddevice` + `soxr` | Audio I/O + resampling | Local |
| `openwakeword` | Wake word detection | Local |
| `faster-whisper` | Speech-to-text | Local |
| `chatterbox-tts` | Text-to-speech + voice clone | Local |
| `silero-vad` | Voice activity detection | Local |
| `chromadb` | Vector database for memory | Local |
| `torch` + `torchaudio` | ML runtime | Local |
| `pyyaml` | Config file parsing | Local |

---

## How to Run

```bash
cd ~/Desktop/jaris
source .venv/bin/activate
python -m jaris
```

Prerequisites:
- Claude Code CLI installed and logged in (Max plan)
- Python 3.12 (via Homebrew)
- Microphone access granted to Terminal
- Optional: `data/voices/jarvis_reference.wav` for JARVIS voice clone
