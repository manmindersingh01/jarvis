<p align="center">
  <img src="https://img.shields.io/badge/python-3.11+-blue?logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Claude_Agent_SDK-powered-blueviolet?logo=anthropic&logoColor=white" alt="Claude Agent SDK">
  <img src="https://img.shields.io/badge/Electron-desktop_UI-47848F?logo=electron&logoColor=white" alt="Electron">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License">
</p>

<h1 align="center">
<pre>
     ██╗ █████╗ ██████╗ ██╗███████╗
     ██║██╔══██╗██╔══██╗██║██╔════╝
     ██║███████║██████╔╝██║███████╗
██   ██║██╔══██║██╔══██╗██║╚════██║
╚█████╔╝██║  ██║██║  ██║██║███████║
 ╚════╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝╚══════╝
</pre>
</h1>

<p align="center">
  <strong>Voice-first personal AI assistant for macOS</strong><br>
  <em>Say "Hey JARIS" and talk naturally. Powered by Claude's brain, local STT/TTS, and persistent memory.</em>
</p>

---

## What is JARIS?

JARIS is an always-listening, voice-activated AI assistant that runs locally on your Mac. Think Iron Man's JARVIS — you speak, it listens, thinks, and responds out loud.

It combines:
- **Local wake word detection** ("Hey JARIS") via OpenWakeWord
- **Local speech-to-text** via Whisper (faster-whisper)
- **Claude as the brain** via the Claude Agent SDK (three-tier model routing)
- **Neural TTS** via Azure OpenAI, Edge TTS, macOS native, or Chatterbox voice cloning
- **Persistent memory** — remembers facts, contacts, and preferences across sessions
- **Electron desktop UI** with a real-time particle orb that reacts to state

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        JARIS Pipeline                               │
│                                                                     │
│  ┌──────────┐    ┌───────────┐    ┌──────────┐    ┌─────────────┐  │
│  │   Mic    │───>│ Wake Word │───>│   VAD    │───>│    STT      │  │
│  │ Capture  │    │ Detector  │    │ (Silero) │    │  (Whisper)  │  │
│  │ (48kHz)  │    │(hey_jarvis│    │          │    │  base.en    │  │
│  └──────────┘    └───────────┘    └──────────┘    └──────┬──────┘  │
│       │               │                                   │         │
│       │          ┌────┴─────┐                             │         │
│       │          │ Resampler│                             │         │
│       │          │48k→16kHz │                             │         │
│       │          └──────────┘                             │         │
│       │                                                   ▼         │
│       │          ┌────────────────────────────────────────────┐     │
│       │          │              Claude Brain                  │     │
│       │          │  ┌─────────┬──────────┬─────────────┐     │     │
│       │          │  │  Haiku  │  Sonnet  │    Opus     │     │     │
│       │          │  │  (fast) │(research)│  (complex)  │     │     │
│       │          │  │ chat,   │ deep web │ code, build │     │     │
│       │          │  │ weather │ search,  │ analysis,   │     │     │
│       │          │  │ music   │ compare  │ review      │     │     │
│       │          │  └─────────┴──────────┴─────────────┘     │     │
│       │          │         ▲                  │               │     │
│       │          │    MCP Tools               │               │     │
│       │          │  ┌──────────────┐   ┌───────────┐         │     │
│       │          │  │jaris-memory  │   │  Spotify  │         │     │
│       │          │  │ remember_fact│   │  Control  │         │     │
│       │          │  │ recall_      │   │  (MCP)    │         │     │
│       │          │  │  memories   │   └───────────┘         │     │
│       │          │  └──────────────┘                         │     │
│       │          └────────────────────────────┬───────────────┘     │
│       │                                       │                     │
│       │                                       ▼                     │
│       │     ┌──────────────────────────────────────────┐            │
│       │     │            TTS Engine                     │            │
│       │     │  Azure OpenAI │ Edge TTS │ macOS │ Chatterbox │       │
│       │     └───────────────────────┬──────────────────┘            │
│       │                             │                               │
│       │                             ▼                               │
│  ┌────┴─────┐               ┌────────────┐     ┌────────────────┐  │
│  │  Mute/   │<──────────────│  Playback  │     │  WebSocket UI  │  │
│  │  Unmute  │               │ (fade i/o) │     │  (port 8765)   │  │
│  └──────────┘               └────────────┘     └───────┬────────┘  │
│                                                         │           │
└─────────────────────────────────────────────────────────┼───────────┘
                                                          │
                        ┌─────────────────────────────────┘
                        ▼
          ┌──────────────────────────────┐
          │     Electron Desktop App     │
          │  ┌────────────────────────┐  │
          │  │   Particle Orb (Canvas)│  │
          │  │   200 particles with   │  │
          │  │   state-driven physics │  │
          │  │   idle → listening →   │  │
          │  │   processing→speaking  │  │
          │  ├────────────────────────┤  │
          │  │   Live Transcript      │  │
          │  ├────────────────────────┤  │
          │  │   Status Bar           │  │
          │  └────────────────────────┘  │
          └──────────────────────────────┘
```

### Memory System

```
┌───────────────────────────────────────────────┐
│                Memory Layer                    │
│                                                │
│  ┌──────────────┐    ┌─────────────────────┐  │
│  │  SQLite DB    │    │  ChromaDB Vectors   │  │
│  │  (knowledge)  │    │  (conversations)    │  │
│  │               │    │                     │  │
│  │  facts        │    │  semantic search    │  │
│  │  contacts     │    │  cosine similarity  │  │
│  │  preferences  │    │  recent context     │  │
│  └──────────────┘    └─────────────────────┘  │
│         ▲                     ▲                │
│         │    MCP Tools        │                │
│         ├─ remember_fact      │                │
│         ├─ remember_contact   │                │
│         ├─ recall_memories ───┘                │
│         └─ list_all_facts                      │
└───────────────────────────────────────────────┘
```

### Three-Tier Model Routing

JARIS automatically routes queries to the right model based on complexity:

| Tier | Model | Use Case | Budget |
|------|-------|----------|--------|
| **1** | Haiku | Chat, weather, music, quick tasks | $0.15/req |
| **2** | Sonnet | Deep research, web search, investigation | $0.50/req |
| **3** | Opus | Code generation, complex analysis, review | $0.50/req |

Routing is phrase-based — "play some music" hits Haiku, "research the best..." hits Sonnet, "write a script to..." hits Opus.

---

## Project Structure

```
jaris/
├── src/jaris/
│   ├── main.py              # Entry point, banner, prerequisites
│   ├── pipeline.py           # Orchestrates the full voice pipeline
│   ├── config.py             # YAML + env var config loading
│   ├── audio/
│   │   ├── capture.py        # Mic input with ring buffer + resampling
│   │   ├── vad.py            # Voice activity detection (Silero VAD)
│   │   ├── wake_word.py      # "Hey JARIS" detection (OpenWakeWord)
│   │   └── playback.py       # Audio output with fade-in/out
│   ├── brain/
│   │   ├── agent.py          # Three-tier Claude brain (Haiku/Sonnet/Opus)
│   │   └── prompt_builder.py # System prompt with personality + time awareness
│   ├── stt/
│   │   └── transcriber.py    # Speech-to-text (faster-whisper)
│   ├── tts/
│   │   ├── synthesizer.py    # Multi-engine TTS (Azure/Edge/macOS/Chatterbox)
│   │   └── voice_manager.py  # Voice reference file management
│   ├── memory/
│   │   ├── store.py          # ChromaDB vector store
│   │   ├── knowledge.py      # SQLite fact/contact/preference DB
│   │   ├── conversation.py   # Conversation history with semantic recall
│   │   ├── patterns.py       # Usage pattern tracking
│   │   └── tools.py          # MCP tools for Claude to read/write memory
│   └── ui/
│       └── websocket_server.py  # WebSocket server for desktop UI
├── desktop/                  # Electron + Next.js desktop app
│   ├── main.js               # Electron window (frameless, transparent)
│   ├── pages/index.tsx        # Main page layout
│   └── renderer/
│       ├── components/
│       │   ├── VoicePoweredOrb.tsx  # Canvas particle system
│       │   ├── Transcript.tsx       # Live conversation display
│       │   ├── StatusBar.tsx        # Connection + state indicator
│       │   └── AiLoader.tsx         # Processing animation
│       └── hooks/
│           └── useJarisSocket.ts    # WebSocket connection hook
├── config.yaml               # Main configuration (no secrets)
├── .env.example              # Template for environment variables
└── pyproject.toml            # Python project metadata + dependencies
```

---

## Quick Start

### Prerequisites

- **macOS** (Apple Silicon recommended)
- **Python 3.11+**
- **Node.js 18+** (for the desktop UI)
- **Claude Code CLI** installed and authenticated (`claude` command available)

### 1. Clone and install

```bash
git clone https://github.com/manmindersingh01/jarvis.git
cd jarvis
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your API keys
```

Required keys:
- `AZURE_OPENAI_ENDPOINT` + `AZURE_OPENAI_API_KEY` — for Azure TTS (or set `engine: "edge"` in config.yaml for free TTS)
- `SPOTIFY_CLIENT_ID` + `SPOTIFY_CLIENT_SECRET` — optional, for Spotify voice control

### 3. Run JARIS

```bash
jaris
```

Or directly:
```bash
python -m jaris
```

### 4. Launch the desktop UI (optional)

```bash
cd desktop
npm install
npm start
```

This opens a frameless Electron window with the particle orb and live transcript.

### 5. Talk to it

Say **"Hey JARIS"** and then speak naturally. JARIS will:
1. Detect your wake word
2. Listen until you stop talking
3. Transcribe your speech
4. Route to the right Claude model
5. Speak the response
6. Keep listening for follow-ups (30s window)

---

## Configuration

All configuration lives in `config.yaml`. Environment variables override empty fields.

### TTS Engines

| Engine | Quality | Speed | Cost | Setup |
|--------|---------|-------|------|-------|
| `azure` | Best | ~500ms | Paid | Azure OpenAI resource |
| `edge` | Great | ~500ms | Free | None |
| `macos` | Basic | Instant | Free | None |
| `chatterbox` | Voice clone | ~15s | Free | Voice reference WAV |

To switch engines, set `tts.engine` in config.yaml or `JARIS_TTS_ENGINE` env var.

### Voice Cloning (Chatterbox)

Place a 5-10 second WAV recording at `data/voices/jarvis_reference.wav` and set `engine: "chatterbox"`. JARIS will clone the voice for all responses.

---

## How It Works

### Voice Pipeline Flow

1. **Mic Capture** — Opens at native rate (48kHz on Mac), resamples to 16kHz via soxr
2. **Wake Word** — OpenWakeWord's `hey_jarvis` model runs on every frame
3. **Voice Activity Detection** — Silero VAD detects speech start/end with 1.2s silence timeout
4. **Speech-to-Text** — faster-whisper (base.en model) transcribes the captured audio
5. **Brain** — Claude Agent SDK with three-tier routing, MCP tools for memory + Spotify
6. **Text-to-Speech** — Response synthesized to audio, muting the mic during playback
7. **Playback** — Audio played with fade-in/out to prevent clicks, with barge-in support

### Conversation Mode

After wake word detection, JARIS enters a conversation loop:
- **First turn**: 15s timeout to start speaking
- **Follow-ups**: 30s window after each response — no need to say "Hey JARIS" again
- **Barge-in**: Start talking while JARIS is speaking to interrupt it

### Memory

JARIS remembers things across sessions through two systems:
- **SQLite** — Structured facts, contacts, and preferences (e.g., "birthday is March 5th")
- **ChromaDB** — Vector embeddings of all conversations for semantic recall

Claude can proactively save facts using MCP tools during conversations, and retrieves relevant memories before responding.

---

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Brain | Claude Agent SDK (Haiku / Sonnet / Opus) |
| Wake Word | OpenWakeWord (`hey_jarvis`) |
| STT | faster-whisper (CTranslate2) |
| VAD | Silero VAD (PyTorch) |
| TTS | Azure OpenAI / Edge TTS / macOS `say` / Chatterbox |
| Memory | ChromaDB (vectors) + SQLite (facts) |
| Audio I/O | sounddevice + soxr resampling |
| Desktop UI | Electron + Next.js + Tailwind CSS |
| IPC | WebSocket (port 8765) |

---

## License

MIT
