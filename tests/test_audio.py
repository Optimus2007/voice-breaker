import io
import wave

import numpy as np
import pytest

from voicebreaker.audio import join_wavs, samples, split_wav, wav_seconds

RATE = 16000


def make_wav(signal: np.ndarray) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(RATE)
        clip.writeframes((signal * 32767).astype("<i2").tobytes())
    return out.getvalue()


def tone(seconds: float) -> np.ndarray:
    return 0.5 * np.sin(np.arange(int(RATE * seconds)) * 0.1)


def test_join() -> None:
    assert wav_seconds(join_wavs([make_wav(tone(1)), make_wav(tone(0.5))])) == pytest.approx(1.5)


def test_short_clip_is_not_split() -> None:
    clip = make_wav(tone(2))
    assert split_wav(clip, 3) == [clip]


def test_long_clip_is_cut_in_the_pause_and_loses_nothing() -> None:
    clip = make_wav(np.concatenate([tone(4), np.zeros(RATE // 2), tone(6)]))
    parts = split_wav(clip, 7)
    assert len(parts) == 2
    assert 4.0 < wav_seconds(parts[0]) < 4.5
    assert np.array_equal(samples(join_wavs(parts))[0], samples(clip)[0])


def test_very_long_clip_is_cut_until_every_part_fits() -> None:
    parts = split_wav(make_wav(tone(20)), 6)
    assert max(map(wav_seconds, parts)) <= 6
