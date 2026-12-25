"""Small WAV helpers."""

from __future__ import annotations

import io
import wave

import numpy as np

PAUSE_S = 0.2


def _write(params: wave._wave_params, frames: bytes) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as clip:
        clip.setparams(params)
        clip.writeframes(frames)
    return out.getvalue()


def _read(audio: bytes) -> tuple[wave._wave_params, bytes]:
    with wave.open(io.BytesIO(audio)) as clip:
        return clip.getparams(), clip.readframes(clip.getnframes())


def wav_seconds(audio: bytes) -> float:
    # Counts the real bytes: a streamed WAV header can hold a wrong length.
    params, frames = _read(audio)
    return len(frames) / (params.sampwidth * params.nchannels) / params.framerate


def join_wavs(chunks: list[bytes]) -> bytes:
    """Join WAV chunks of one response into a single file."""
    if len(chunks) == 1:
        return chunks[0]
    parts = [_read(chunk) for chunk in chunks]
    return _write(parts[0][0], b"".join(frames for _, frames in parts))


def samples(audio: bytes) -> tuple[np.ndarray, int]:
    """Mono 16-bit audio as floats from -1 to 1, and its sample rate."""
    params, frames = _read(audio)
    if params.sampwidth != 2 or params.nchannels != 1:
        raise ValueError("expected 16-bit mono audio")
    return np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768, params.framerate


def split_wav(audio: bytes, max_seconds: float) -> list[bytes]:
    """Cut a clip at its quietest moments, until every part is short enough."""
    if wav_seconds(audio) <= max_seconds:
        return [audio]
    signal, rate = samples(audio)
    window = int(PAUSE_S * rate)
    energy = np.convolve(signal**2, np.ones(window), mode="same")
    # Look in the middle, so that both halves get clearly shorter.
    low, high = int(len(signal) * 0.35), int(len(signal) * 0.65)
    cut = low + int(np.argmin(energy[low:high]))
    params, frames = _read(audio)
    halves = [_write(params, frames[: 2 * cut]), _write(params, frames[2 * cut :])]
    return [part for half in halves for part in split_wav(half, max_seconds)]
