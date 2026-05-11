# JARIS

A voice-activated AI assistant that runs locally on macOS. Say "Hey JARIS", talk, and it talks back. Claude does the reasoning, Whisper handles the speech recognition, an Electron app with a particle orb renders the state.

## What it does

The wake word ("hey jarvis") is detected locally with OpenWakeWord. Speech-to-text runs locally on a `faster-whisper` base.en model. Voice activity detection (Silero VAD) tells it when you've stopped talking. The Claude Agent SDK does the thinking with MCP tools for memory and Spotify control. Text-to-speech can be Azure OpenAI, Edge TTS, macOS `say`, or Chatterbox voice cloning. An Electron desktop window shows a 200-particle orb whose physics react to the pipeline state (idle / listening / processing / speaking) and a live transcript.

Memory is persistent across sessions. Facts and contacts go into a SQLite table that Claude can read and write through MCP tools. Conversations go into a ChromaDB vector store for semantic recall.

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        JARIS Pipeline                               │
│                                                                     │
│  ┌──────────┐    ┌───────────┐    ┌──────────┐    ┌─────────────┐  │
│  │   Mic    │───>│ Wake Word │───>│   VAD    │───>│    STT      │  │
│  │ Capture  │    │ Detector  │    │ (Silero) │    │  (Whisper)  │  │
│  │ (48kHz)  │    │hey_jarvis │    │          │    │  base.en    │  │
│  └──────────┘    └───────────┘    └──────────┘    └──────┬──────┘  │
│                                                          │         │
│       ┌─────────── 48k → 16k resample (soxr) ────────────┘         │
│                                                                     │
│                          ┌────────────────────────────────────┐    │
│                          │           Claude Brain             │    │
│                          │   Haiku  │  Sonnet  │    Opus      │    │
│                          │   chat   │ research │  codegen     │    │
│                          │ + memory │ + search │ + analysis   │    │
│                          └───┬─────────────────────────┬──────┘    │
│                              │                         │           │
│                              ▼                         ▼           │
│                       MCP: jaris-memory          MCP: Spotify      │
│                       remember_fact              play / pause      │
│                       recall_memories            search / queue    │
│                                                                     │
│                              ▼                                      │
│             ┌────────────────────────────────────────┐              │
│             │  TTS (Azure / Edge / macOS / Chatterbox)│             │
│             └────────────┬───────────────────────────┘              │
│                          ▼                                          │
│             Playback (fade in/out)  ──→  mute mic during playback   │
│                          │                                          │
│                          ▼                                          │
│             WebSocket :8765  ──→  Electron particle-orb UI          │
└─────────────────────────────────────────────────────────────────────┘
```

### Three-tier model routing

JARIS routes each query to one of three Claude models based on phrase heuristics:

| Tier | Model | Use case |
|---|---|---|
| 1 | Haiku | Chat, weather, music, quick tasks |
| 2 | Sonnet | Deep research, web search, multi-source comparison |
| 3 | Opus | Code generation, complex analysis, review |

"Play some music" hits Haiku. "Research the best..." hits Sonnet. "Write a script to..." hits Opus.

### Memory

```
┌──────────────┐    ┌─────────────────────┐
│  SQLite       │    │  ChromaDB Vectors   │
│  facts        │    │  conversation turns │
│  contacts     │    │  cosine retrieval   │
│  preferences  │    │  recent context     │
└──────┬───────┘    └──────────┬──────────┘
       │                       │
       │      MCP Tools        │
       ├─ remember_fact        │
       ├─ remember_contact     │
       ├─ recall_memories ─────┘
       └─ list_all_facts
```

The MCP server (`src/jaris/memory/tools.py`) exposes both stores as tools Claude can call mid-conversation. So "remember that my birthday is March 5" lands in SQLite without prompt engineering. Claude decides to call `remember_fact` because the tool description tells it to.

## Voice pipeline details

1. **Mic capture.** Opens at the device's native rate (48kHz on most Macs), resamples to 16kHz with `soxr` for the downstream models.
2. **Wake word.** OpenWakeWord's `hey_jarvis` model runs on every audio frame. Cheap enough to leave running.
3. **VAD.** Silero VAD marks speech start and end. A 1.2-second silence window closes the utterance.
4. **STT.** `faster-whisper` (base.en, CPU) transcribes the captured audio.
5. **Brain.** Claude Agent SDK with the three-tier router, MCP tools attached.
6. **TTS.** Response synthesized to audio; the mic is muted during playback so the orb doesn't hear itself.
7. **Playback.** Fade in/out at the buffer edges to prevent clicks. Barge-in supported (start talking and the playback stops).

After a response, JARIS stays in conversation mode for 30 seconds. You can ask follow-ups without saying "Hey JARIS" again.

## Setup

Requires macOS (Apple Silicon recommended), Python 3.11+, Node 18+ for the desktop UI, and the Claude CLI authenticated (`claude` on PATH).

```bash
git clone https://github.com/manmindersingh01/jarvis.git
cd jarvis

python -m venv .venv
source .venv/bin/activate
pip install -e .

cp .env.example .env       # fill in keys (see below)

jaris                       # or: python -m jaris
```

Desktop UI (optional):

```bash
cd desktop
npm install
npm start
```

### Required environment

```
AZURE_OPENAI_ENDPOINT=...        # only if tts.engine = "azure"
AZURE_OPENAI_API_KEY=...
SPOTIFY_CLIENT_ID=...            # optional, enables Spotify MCP tools
SPOTIFY_CLIENT_SECRET=...
```

For free TTS, set `tts.engine: "edge"` in `config.yaml` and skip the Azure keys.

### TTS engines

| Engine | Quality | Latency | Cost | Setup |
|---|---|---|---|---|
| `azure` | Best | ~500ms | Paid | Azure OpenAI resource |
| `edge` | Great | ~500ms | Free | None |
| `macos` | Basic | Instant | Free | None |
| `chatterbox` | Voice cloning | ~15s | Free | 5-10s reference WAV |

For Chatterbox voice cloning, place a reference clip at `data/voices/jarvis_reference.wav` and set `engine: "chatterbox"`.

## Tech stack

| Component | Tool |
|---|---|
| Brain | Claude Agent SDK (Haiku / Sonnet / Opus) |
| Wake word | OpenWakeWord (`hey_jarvis`) |
| STT | `faster-whisper` (CTranslate2 backend) |
| VAD | Silero VAD |
| TTS | Azure OpenAI / Edge TTS / macOS `say` / Chatterbox |
| Memory | ChromaDB (vectors) + SQLite (facts) |
| Audio I/O | `sounddevice` + `soxr` |
| Desktop UI | Electron + Next.js + Tailwind |
| IPC | WebSocket on port 8765 |

## Why I built this

I wanted to know what falls out when you wire the Claude Agent SDK to a real-time audio pipeline. The interesting problems weren't the model. They were the seams: keeping the mic muted during TTS playback so the orb doesn't transcribe itself, choosing where to draw the line between routing logic and Claude's own judgment, deciding whether memory is a side-effect of conversation or a thing Claude has to explicitly choose to write. The result is an assistant you can actually have a follow-up conversation with, which is more than I expected from a weekend's worth of glue code.
