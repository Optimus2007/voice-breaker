from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
from test_audio import make_wav, tone

from voicebreaker.cases import TestCase
from voicebreaker.pipeline import Pipeline
from voicebreaker.store import Store

CASE = TestCase(
    id="c1",
    language="hinglish",
    voice="v",
    category="tag_leak",
    text_with_tags="[LAUGH] आपका order confirm हो गया",
    reference_text="आपका order confirm हो गया",
    expected_tags=("[LAUGH]",),
    meta={"seed": 1},
)


class FakeGateway:
    def __init__(self, folder: Path, transcripts: list[str], p: float) -> None:
        self.path = folder / "a.wav"
        self.path.write_bytes(make_wav(np.concatenate([tone(1)])))
        self.transcripts, self.p = transcripts, p

    def tts(self, text: str, language_code: str, voice: str, take: int) -> Any:
        return SimpleNamespace(audio_path=self.path, request_id=f"r{take}", warnings=["w"])

    def transcribe(self, path: Path, language_code: str, mode: str) -> Any:
        assert (language_code, mode) == ("hi-IN", "codemix")
        return [SimpleNamespace(payload={"transcript": text}) for text in self.transcripts]

    def decide(self, state: Any, questions: Any) -> Any:
        assert state["transcript"] == " ".join(self.transcripts)
        return SimpleNamespace(payload={"answers": {"preserved": {"noul": self.p}}})


def run(tmp_path: Path, transcripts: list[str], whisper: str, p: float, take: int = 0) -> Any:
    store = Store(tmp_path / "results.sqlite")
    asr = SimpleNamespace(transcribe=lambda audio, language: whisper)
    gateway: Any = FakeGateway(tmp_path, transcripts, p)
    return Pipeline(gateway, asr, store).run(CASE, take), store


def test_split_transcripts_are_joined_and_everything_is_stored(tmp_path: Path) -> None:
    (clip, result), store = run(
        tmp_path, ["आपका order", "confirm हो गया"], "आपका ऑर्डर कन्फर्म हो गया", 0.97
    )
    assert result.verdict == "pass"
    assert list(store.clips()) == [clip]
    assert clip.case == CASE and clip.seconds == 1.0


def test_leak_is_caught_and_takes_are_kept_apart(tmp_path: Path) -> None:
    run(tmp_path, ["आपका order confirm हो गया"], "आपका ऑर्डर कन्फर्म हो गया", 0.9)
    (_, result), store = run(
        tmp_path, ["laugh आपका order confirm हो गया"], "लाफ आपका ऑर्डर कन्फर्म हो गया", 0.9, 1
    )
    assert result.verdict == "fail" and result.reason == "tag spoken aloud"
    assert [clip.take for clip in store.clips()] == [0, 1]
