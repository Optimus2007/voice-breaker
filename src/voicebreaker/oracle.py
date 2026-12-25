"""Decides whether a clip passes, fails or needs a human.

The verdict is a pure function of stored signals, so thresholds can be changed
later without calling any API again.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Literal

from .normalize import compare, normalize

Verdict = Literal["pass", "fail", "uncertain"]

PRESERVED_QUESTION = {
    "type": "noul",
    "instructions": (
        "Does the transcript preserve the meaning and every number, name and amount"
        " of the reference?"
    ),
}

# Tag words as each script would write them, if a tag were read aloud.
_TAG_WORDS = {
    "laugh": "laugh laughs laughing laughter लाफ लाफिंग हंसी हंसना",
    "cough": "cough coughs coughing कफ कॉफ खांसी खांसना",
    "sigh": "sigh sighs sighing साई साइ साय",
    "cry": "cry cries crying क्राई क्राइ क्राय रोना",
    "whisper": "whisper whispers whispering व्हिस्पर विस्पर फुसफुसाहट",
    "shout": "shout shouts shouting शाउट चिल्लाना",
    "happy": "happy हैप्पी हैपी",
    "sad": "sad सैड",
    "angry": "angry एंग्री ऐंग्री",
    "fear": "fear फियर फीयर",
    "confused": "confused कन्फ्यूज्ड कंफ्यूज्ड कन्फ्यूज कंफ्यूज",
}
TAG_WORDS = {normalize(word): tag for tag, words in _TAG_WORDS.items() for word in words.split()}

# A real sigh is often transcribed as "आह", so this alone never proves a leak.
WEAK_TAG_WORDS = {normalize(word): "sigh" for word in ("आह", "आहें")}


@dataclass(frozen=True)
class Thresholds:
    cer_pass: float = 0.10  # at or below: this transcript agrees with the reference
    cer_fail: float = 0.15  # above: this transcript differs from the reference
    p_fail: float = 0.3
    p_pass: float = 0.8


DEFAULT_THRESHOLDS = Thresholds()


@dataclass(frozen=True)
class AsrSignals:
    cer: float
    wer: float
    numbers_match: bool
    leaks: tuple[str, ...] = ()
    weak_leaks: tuple[str, ...] = ()

    def agrees(self, limits: Thresholds) -> bool:
        clean = not self.leaks and not self.weak_leaks
        return clean and self.numbers_match and self.cer <= limits.cer_pass

    def differs(self, limits: Thresholds) -> bool:
        # One wrong digit barely moves the error rate, so numbers count separately.
        return self.cer > limits.cer_fail or not self.numbers_match


@dataclass(frozen=True)
class Signals:
    saaras: AsrSignals
    whisper: AsrSignals
    p_preserved: float


@dataclass(frozen=True)
class Judgement:
    verdict: Verdict
    reason: str


def _extra_words(reference: str, transcript: str, vocabulary: dict[str, str]) -> tuple[str, ...]:
    """Tags whose words are heard more often than the reference contains them."""

    def count(text: str) -> Counter[str]:
        return Counter(vocabulary[w] for w in normalize(text).split() if w in vocabulary)

    return tuple(sorted(count(transcript) - count(reference)))


def asr_signals(reference: str, transcript: str) -> AsrSignals:
    result = compare(reference, transcript)
    return AsrSignals(
        cer=result.cer,
        wer=result.wer,
        numbers_match=result.numbers_match,
        leaks=_extra_words(reference, transcript, TAG_WORDS),
        weak_leaks=_extra_words(reference, transcript, WEAK_TAG_WORDS),
    )


def measure(reference: str, saaras: str, whisper: str, p_preserved: float) -> Signals:
    return Signals(asr_signals(reference, saaras), asr_signals(reference, whisper), p_preserved)


def judge(signals: Signals, limits: Thresholds = DEFAULT_THRESHOLDS) -> Judgement:
    """A failure needs both speech recognisers to agree that something is wrong."""
    saaras, whisper = signals.saaras, signals.whisper
    if set(saaras.leaks) & set(whisper.leaks):
        return Judgement("fail", "tag spoken aloud")
    if saaras.differs(limits) and whisper.differs(limits) and signals.p_preserved < limits.p_fail:
        return Judgement("fail", "both transcripts differ and the meaning is lost")
    if saaras.agrees(limits) and whisper.agrees(limits) and signals.p_preserved > limits.p_pass:
        return Judgement("pass", "both transcripts agree with the reference")
    return Judgement("uncertain", "the signals disagree")


def signals_from_dict(data: dict[str, Any]) -> Signals:
    def asr(part: dict[str, Any]) -> AsrSignals:
        return AsrSignals(
            part["cer"],
            part["wer"],
            part["numbers_match"],
            tuple(part["leaks"]),
            tuple(part["weak_leaks"]),
        )

    return Signals(asr(data["saaras"]), asr(data["whisper"]), data["p_preserved"])
