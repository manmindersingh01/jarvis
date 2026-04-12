#!/usr/bin/env python3
"""
Debug script for Azure OpenAI TTS audio playback issues.

Diagnoses:
  1. Audio playing too fast — sample rate mismatch, byte order, or wrong dtype
  2. "Beep" at the end — DC offset, click from abrupt cutoff, or garbage bytes

Run from /Users/manmindersingh/Desktop/jaris with venv activated:
    .venv/bin/python tests/test_tts_audio.py
"""

from __future__ import annotations

import asyncio
import struct
import sys
import time
import wave
from pathlib import Path

import numpy as np
import sounddevice as sd

# Add project to path so we can import config
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from jaris.config import load_config

# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #
EXPECTED_TTS_SR = 24000  # Azure OpenAI TTS PCM is documented as 24kHz
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TEST_TONE_PATH = DATA_DIR / "test_tone_440hz.wav"
TTS_OUTPUT_PATH = DATA_DIR / "test_tts_output.wav"

TEXT = "Hello Manminder, how are you doing today? I hope everything is going well."


# --------------------------------------------------------------------------- #
# Step 1: Generate a reference 440 Hz test tone
# --------------------------------------------------------------------------- #
def generate_test_tone(
    freq: float = 440.0,
    duration: float = 3.0,
    sample_rate: int = 24000,
    path: Path = TEST_TONE_PATH,
) -> np.ndarray:
    """Generate a pure sine tone, save as WAV, and return samples."""
    t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False, dtype=np.float32)
    samples = (0.5 * np.sin(2 * np.pi * freq * t)).astype(np.float32)

    # Apply 10ms fade in/out to avoid click
    fade_n = int(sample_rate * 0.01)
    samples[:fade_n] *= np.linspace(0, 1, fade_n, dtype=np.float32)
    samples[-fade_n:] *= np.linspace(1, 0, fade_n, dtype=np.float32)

    # Save as 16-bit WAV
    int16_data = (samples * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(int16_data.tobytes())

    print(f"[TONE] Saved {path}")
    print(f"       Duration: {duration}s, Sample rate: {sample_rate} Hz, Samples: {len(samples)}")
    return samples


# --------------------------------------------------------------------------- #
# Step 2: Call Azure OpenAI TTS and get raw PCM
# --------------------------------------------------------------------------- #
async def fetch_tts_pcm(config) -> bytes:
    """Call Azure OpenAI TTS endpoint, return raw PCM bytes."""
    import aiohttp

    base = config.tts.azure_endpoint.rstrip("/")
    url = (
        f"{base}/openai/deployments/{config.tts.azure_deployment}"
        f"/audio/speech?api-version={config.tts.azure_api_version}"
    )

    headers = {
        "api-key": config.tts.azure_api_key,
        "Content-Type": "application/json",
    }
    payload = {
        "model": "tts-1",
        "input": TEXT,
        "voice": "echo",
        "response_format": "pcm",
        "speed": 0.75,
    }

    print(f"\n[TTS] Calling Azure OpenAI TTS...")
    print(f"      URL: {url}")
    print(f"      Voice: {payload['voice']}, Speed: {payload['speed']}, Format: {payload['response_format']}")

    t0 = time.monotonic()
    async with aiohttp.ClientSession() as session:
        async with session.post(url, headers=headers, json=payload) as resp:
            if resp.status != 200:
                error_text = await resp.text()
                raise RuntimeError(f"Azure TTS HTTP {resp.status}: {error_text[:500]}")
            pcm_bytes = await resp.read()
    elapsed = time.monotonic() - t0

    print(f"      Response: {len(pcm_bytes)} bytes in {elapsed:.2f}s")
    return pcm_bytes


# --------------------------------------------------------------------------- #
# Step 3: Analyze raw PCM bytes
# --------------------------------------------------------------------------- #
def analyze_pcm(pcm_bytes: bytes) -> dict:
    """Deep analysis of the raw PCM data to diagnose playback issues."""
    info = {}
    n_bytes = len(pcm_bytes)
    info["raw_bytes"] = n_bytes

    # Interpret as 16-bit signed little-endian (the documented format)
    pcm_le = np.frombuffer(pcm_bytes, dtype="<i2")  # explicit little-endian
    info["samples_le"] = len(pcm_le)
    info["duration_at_24k"] = len(pcm_le) / 24000
    info["duration_at_16k"] = len(pcm_le) / 16000
    info["duration_at_22050"] = len(pcm_le) / 22050
    info["duration_at_44100"] = len(pcm_le) / 44100
    info["duration_at_48000"] = len(pcm_le) / 48000

    # Also try big-endian to check byte order
    pcm_be = np.frombuffer(pcm_bytes, dtype=">i2")

    # Stats for LE
    info["le_min"] = int(pcm_le.min())
    info["le_max"] = int(pcm_le.max())
    info["le_mean"] = float(pcm_le.mean())
    info["le_rms"] = float(np.sqrt(np.mean(pcm_le.astype(np.float64) ** 2)))

    # Stats for BE (if byte order is wrong, these would look abnormal)
    info["be_min"] = int(pcm_be.min())
    info["be_max"] = int(pcm_be.max())
    info["be_mean"] = float(pcm_be.mean())
    info["be_rms"] = float(np.sqrt(np.mean(pcm_be.astype(np.float64) ** 2)))

    # Check if the data might actually be 8-bit or 32-bit float
    if n_bytes % 4 == 0:
        pcm_f32 = np.frombuffer(pcm_bytes, dtype=np.float32)
        f32_max = float(np.abs(pcm_f32).max())
        info["as_float32_max"] = f32_max
        info["looks_like_float32"] = 0.0 < f32_max <= 1.5
    else:
        info["looks_like_float32"] = False

    # Last 100 samples — check for click/beep
    tail = pcm_le[-100:]
    info["tail_100_min"] = int(tail.min())
    info["tail_100_max"] = int(tail.max())
    info["tail_100_rms"] = float(np.sqrt(np.mean(tail.astype(np.float64) ** 2)))
    info["tail_100_near_zero"] = bool(np.all(np.abs(tail) < 500))  # ~1.5% of full scale

    # Last 1000 samples — wider look for trailing artifact
    tail_1k = pcm_le[-1000:]
    info["tail_1000_rms"] = float(np.sqrt(np.mean(tail_1k.astype(np.float64) ** 2)))

    # First 100 samples — check for leading click
    head = pcm_le[:100]
    info["head_100_rms"] = float(np.sqrt(np.mean(head.astype(np.float64) ** 2)))

    return info


# --------------------------------------------------------------------------- #
# Step 4: Save PCM as WAV
# --------------------------------------------------------------------------- #
def save_pcm_as_wav(pcm_bytes: bytes, path: Path, sample_rate: int = 24000) -> None:
    """Save raw PCM bytes as a proper WAV file for inspection."""
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    print(f"\n[WAV] Saved TTS output to {path}")
    print(f"      Sample rate: {sample_rate} Hz")

    # Verify by reading back
    with wave.open(str(path), "rb") as wf:
        print(f"      Channels: {wf.getnchannels()}")
        print(f"      Sample width: {wf.getsampwidth()} bytes")
        print(f"      Frame rate: {wf.getframerate()} Hz")
        print(f"      Frames: {wf.getnframes()}")
        print(f"      Duration: {wf.getnframes() / wf.getframerate():.2f}s")


# --------------------------------------------------------------------------- #
# Step 5: Play audio with sounddevice
# --------------------------------------------------------------------------- #
def play_audio(pcm_bytes: bytes, sample_rate: int = 24000, label: str = "") -> None:
    """Play raw PCM through sounddevice and measure actual playback duration."""
    pcm_int16 = np.frombuffer(pcm_bytes, dtype=np.int16)
    audio_f32 = pcm_int16.astype(np.float32) / 32768.0

    # Apply fade to prevent clicks
    fade_n = min(240, len(audio_f32) // 4)  # 10ms at 24kHz
    if fade_n > 1:
        audio_f32[:fade_n] *= np.linspace(0.0, 1.0, fade_n, dtype=np.float32)
        audio_f32[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)

    expected_duration = len(audio_f32) / sample_rate
    print(f"\n[PLAY] {label}")
    print(f"       Samples: {len(audio_f32)}, Rate: {sample_rate} Hz")
    print(f"       Expected duration: {expected_duration:.2f}s")

    t0 = time.monotonic()
    sd.play(audio_f32, samplerate=sample_rate, blocking=True)
    actual = time.monotonic() - t0
    print(f"       Actual playback time: {actual:.2f}s")
    print(f"       Drift: {actual - expected_duration:+.3f}s")


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
async def main() -> None:
    print("=" * 70)
    print("  JARIS TTS Audio Debug Script")
    print("=" * 70)

    # ---- Load config ----
    config = load_config()
    print(f"\n[CONFIG] TTS engine: {config.tts.engine}")
    print(f"         Azure endpoint: {config.tts.azure_endpoint}")
    print(f"         Azure voice: {config.tts.azure_voice}")
    print(f"         Azure speed: {config.tts.azure_speed}")
    print(f"         Audio sample_rate (capture config): {config.audio.sample_rate}")

    # ---- Default audio device info ----
    print(f"\n[DEVICE] Default output: {sd.query_devices(kind='output')}")
    print(f"         Default SR: {sd.query_devices(kind='output')['default_samplerate']}")

    # ---- Step 1: Test tone ----
    print("\n" + "-" * 70)
    print("  STEP 1: Generate & play 440 Hz test tone at 24 kHz")
    print("-" * 70)
    tone_samples = generate_test_tone(freq=440, duration=3.0, sample_rate=24000)
    tone_pcm = (tone_samples * 32767).astype(np.int16).tobytes()
    play_audio(tone_pcm, sample_rate=24000, label="440 Hz tone @ 24kHz")

    # ---- Step 2: Fetch TTS ----
    print("\n" + "-" * 70)
    print("  STEP 2: Fetch Azure TTS PCM")
    print("-" * 70)
    pcm_bytes = await fetch_tts_pcm(config)

    # ---- Step 3: Analyze ----
    print("\n" + "-" * 70)
    print("  STEP 3: Analyze PCM data")
    print("-" * 70)
    info = analyze_pcm(pcm_bytes)

    print(f"\n  Raw bytes:          {info['raw_bytes']}")
    print(f"  Samples (int16 LE): {info['samples_le']}")
    print()
    print(f"  Duration if 16kHz:  {info['duration_at_16k']:.2f}s")
    print(f"  Duration if 22050:  {info['duration_at_22050']:.2f}s")
    print(f"  Duration if 24kHz:  {info['duration_at_24k']:.2f}s  <-- expected")
    print(f"  Duration if 44.1k:  {info['duration_at_44100']:.2f}s")
    print(f"  Duration if 48kHz:  {info['duration_at_48000']:.2f}s")
    print()
    print(f"  --- Little-endian int16 stats ---")
    print(f"  Min: {info['le_min']:>7d}  Max: {info['le_max']:>7d}  Mean: {info['le_mean']:>8.1f}  RMS: {info['le_rms']:>8.1f}")
    print(f"  --- Big-endian int16 stats (should look wrong if data is LE) ---")
    print(f"  Min: {info['be_min']:>7d}  Max: {info['be_max']:>7d}  Mean: {info['be_mean']:>8.1f}  RMS: {info['be_rms']:>8.1f}")
    print()
    print(f"  Looks like float32? {info.get('looks_like_float32', 'N/A')}")
    if info.get('looks_like_float32'):
        print(f"    float32 max abs:  {info.get('as_float32_max', 'N/A')}")
    print()
    print(f"  --- Tail analysis (click/beep check) ---")
    print(f"  Last 100 samples: min={info['tail_100_min']}, max={info['tail_100_max']}, "
          f"RMS={info['tail_100_rms']:.1f}")
    print(f"  Last 100 near zero (<500)? {info['tail_100_near_zero']}")
    print(f"  Last 1000 samples RMS: {info['tail_1000_rms']:.1f}")
    print(f"  First 100 samples RMS: {info['head_100_rms']:.1f}")

    # ---- Diagnosis ----
    print("\n" + "-" * 70)
    print("  DIAGNOSIS")
    print("-" * 70)

    # Check byte order
    le_rms = info["le_rms"]
    be_rms = info["be_rms"]
    if be_rms > le_rms * 0.8:
        print("  [!] BE and LE RMS are similar — byte order might not matter OR data")
        print("      could be corrupted. Check the waveform visually.")
    else:
        print("  [OK] Data looks like little-endian int16 (LE RMS >> BE RMS)")

    # Check if float32
    if info.get("looks_like_float32"):
        print("  [!] Data might actually be float32! Max abs value is in [0, 1.5].")
        print("      If so, sample count = raw_bytes / 4, not raw_bytes / 2.")

    # Speed diagnosis
    expected_duration = info["duration_at_24k"]
    # A typical sentence at 0.75 speed should be ~4-8 seconds
    if expected_duration < 2.0:
        print(f"  [!] Duration at 24kHz is only {expected_duration:.2f}s — suspiciously short.")
        print("      The PCM might be at a HIGHER sample rate, or data is truncated.")
    elif expected_duration > 15.0:
        print(f"  [!] Duration at 24kHz is {expected_duration:.2f}s — quite long.")
        print("      Might indicate the actual sample rate is LOWER than 24kHz.")
    else:
        print(f"  [OK] Duration at 24kHz ({expected_duration:.2f}s) seems reasonable for the text.")

    # Click/beep diagnosis
    if not info["tail_100_near_zero"]:
        print(f"  [!] Last 100 samples are NOT near zero (RMS={info['tail_100_rms']:.1f}).")
        print("      This could cause an audible click or 'beep' at the end.")
        print("      The existing fade-out in playback.py should handle this,")
        print("      but check if the raw PCM itself ends abruptly.")
    else:
        print("  [OK] Last 100 samples are near zero — no trailing click expected.")

    if info["head_100_rms"] > 2000:
        print(f"  [!] First 100 samples have high energy (RMS={info['head_100_rms']:.1f}).")
        print("      Could cause a leading click if no fade-in is applied.")

    # ---- Step 4: Save WAV ----
    print("\n" + "-" * 70)
    print("  STEP 4: Save TTS output as WAV")
    print("-" * 70)
    save_pcm_as_wav(pcm_bytes, TTS_OUTPUT_PATH, sample_rate=24000)

    # ---- Step 5: Playback at different rates ----
    print("\n" + "-" * 70)
    print("  STEP 5: Play TTS audio — compare sample rates")
    print("-" * 70)

    print("\n  >>> Playing at 24000 Hz (expected rate)...")
    play_audio(pcm_bytes, sample_rate=24000, label="TTS @ 24000 Hz (documented)")

    time.sleep(0.5)

    print("\n  >>> Playing at 16000 Hz (your capture config sample rate)...")
    print("      If this sounds correct, the PCM is actually 16kHz!")
    play_audio(pcm_bytes, sample_rate=16000, label="TTS @ 16000 Hz (capture rate)")

    time.sleep(0.5)

    print("\n  >>> Playing at 22050 Hz...")
    play_audio(pcm_bytes, sample_rate=22050, label="TTS @ 22050 Hz")

    # ---- Summary ----
    print("\n" + "=" * 70)
    print("  SUMMARY")
    print("=" * 70)
    print(f"  Config audio.sample_rate (capture): {config.audio.sample_rate}")
    print(f"  TTS PCM expected rate:              {EXPECTED_TTS_SR}")
    print(f"  Synthesizer hardcoded rate:          24000 (AZURE_TTS_SR)")
    print(f"  AudioPlayer default rate:            24000")
    print()
    print("  If the 24kHz playback sounds correct, the issue is elsewhere.")
    print("  If the 16kHz playback sounds correct, Azure may be sending 16kHz PCM.")
    print()
    print("  POTENTIAL BUG: config.audio.sample_rate = 16000, but TTS produces 24kHz.")
    print("  If anything in the pipeline uses config.audio.sample_rate for playback")
    print("  instead of synthesizer.sample_rate, the audio would play at 16kHz")
    print("  -> it would play SLOWER and at a LOWER pitch, not faster.")
    print()
    print("  If audio sounds FAST, check if something is playing 24kHz data at 48kHz")
    print("  (the system default sample rate shown above).")
    print()
    print(f"  WAV file saved to: {TTS_OUTPUT_PATH}")
    print(f"  Open in Audacity or: afplay {TTS_OUTPUT_PATH}")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
