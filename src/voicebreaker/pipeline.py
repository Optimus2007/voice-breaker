"""Runs one case end to end: speak, transcribe twice, ask Prism, store, judge."""

from __future__ import annotations

from typing import Protocol

from .audio import wav_seconds
from .cases import VOICES, TestCase
from .clients import SarvamGateway
from .oracle import DEFAULT_THRESHOLDS, PRESERVED_QUESTION, Judgement, Thresholds, judge, measure
from .store import Clip, Store

# Hinglish uses codemix, so that English words come back in Latin script.
SAARAS_MODES = {"hinglish": "codemix"}


class LocalAsr(Protocol):
    def transcribe(self, audio: bytes, language: str) -> str: ...


class Pipeline:
    def __init__(
        self,
        gateway: SarvamGateway,
        local_asr: LocalAsr,
        store: Store,
        thresholds: Thresholds = DEFAULT_THRESHOLDS,
    ) -> None:
        self.gateway = gateway
        self.local_asr = local_asr
        self.store = store
        self.thresholds = thresholds

    def run(self, case: TestCase, take: int = 0) -> tuple[Clip, Judgement]:
        language_code = VOICES[case.language][0]
        spoken = self.gateway.tts(case.text_with_tags, language_code, case.voice, take)
        assert spoken.audio_path is not None
        audio = spoken.audio_path.read_bytes()

        mode = SAARAS_MODES.get(case.language, "verbatim")
        parts = self.gateway.transcribe(spoken.audio_path, language_code, mode)
        saaras_text = " ".join(part.payload["transcript"] for part in parts)
        whisper_text = self.local_asr.transcribe(audio, language_code.split("-")[0])

        answer = self.gateway.decide(
            {"reference": case.reference_text, "transcript": saaras_text},
            {"preserved": PRESERVED_QUESTION},
        )
        p_preserved = float(answer.payload["answers"]["preserved"]["noul"])
        clip = Clip(
            case=case,
            take=take,
            audio=spoken.audio_path.name,
            seconds=wav_seconds(audio),
            request_id=spoken.request_id,
            warnings=spoken.warnings,
            saaras_text=saaras_text,
            whisper_text=whisper_text,
            signals=measure(case.reference_text, saaras_text, whisper_text, p_preserved),
        )
        self.store.save(clip)
        return clip, judge(clip.signals, self.thresholds)
