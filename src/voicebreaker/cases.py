"""Test cases, the tag list and the voice list."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

MAX_CHARS = 500

EMOTION_TAGS = ("happy", "sad", "angry", "fear", "confused", "whisper", "shout")
SOUND_TAGS = ("LAUGH", "CRY", "SIGH", "COUGH")
# The model also accepts one adult-themed emotion tag. This project never sends it.
BLOCKED_TAGS = ("lust",)

CATEGORIES = ("numbers", "names", "codemix", "tag_leak", "dropped_words", "emotion")

# Search language -> (language_code sent to the API, voices to start with).
VOICES: dict[str, tuple[str, tuple[str, ...]]] = {
    "hindi": (
        "hi-IN",
        (
            "roopa_hi_conversational",
            "simran_hi_news",
            "ratan_hi_sports",
            "chhavi_hi_kids",
            "simran_hi_latenight",
            "mukul_hi_suspense",
        ),
    ),
    "english": (
        "en-IN",
        (
            "aparna_en_companion",
            "dev_en_conversational",
            "neha_en_latenight",
            "rustom_en_suspense",
        ),
    ),
    "hinglish": ("hi-IN", ("ishita_enhi_customer_expressive", "shubh_enhi_companion")),
    "tamil": ("ta-IN", ("gokul_ta_narration",)),
    "telugu": ("te-IN", ("kavitha_te_narration",)),
    "marathi": ("mr-IN", ("mrunal_mr_narration",)),
    "kannada": ("kn-IN", ("suchitra_kn_narration",)),
}

_TAG = re.compile(r"</?[A-Za-z][^<>]*>|\[/?[A-Za-z][^\[\]]*\]")
_VALID = (
    {f"<{t}>" for t in EMOTION_TAGS}
    | {f"</{t}>" for t in EMOTION_TAGS}
    | {f"[{t}]" for t in SOUND_TAGS}
)


@dataclass(frozen=True)
class TestCase:
    __test__ = False  # stops pytest from collecting this class

    id: str
    language: str
    voice: str
    category: str
    text_with_tags: str
    reference_text: str
    expected_tags: tuple[str, ...] = ()
    meta: dict[str, Any] = field(default_factory=dict)


def find_tags(text: str) -> list[str]:
    """Every tag-like token in the text, valid or not, in order."""
    return _TAG.findall(text)


def strip_tags(text: str) -> str:
    """The words that should be heard: tags removed, spacing tidied."""
    text = re.sub(r"\s+", " ", _TAG.sub(" ", text))
    return re.sub(r"\s+([,.!?।])", r"\1", text).strip()


def text_problems(text: str) -> list[str]:
    """Reasons this text must not be sent to the TTS model. Empty means it is fine."""
    problems = []
    if len(text) > MAX_CHARS:
        problems.append(f"{len(text)} characters, over the limit of {MAX_CHARS}")
    tags = find_tags(text)
    if any(re.sub(r"[^a-z]", "", tag.lower()) in BLOCKED_TAGS for tag in tags):
        problems.append("contains a blocked tag")
    invalid = [tag for tag in tags if tag not in _VALID]
    if invalid:
        problems.append(f"invalid tags: {invalid}")
    if not strip_tags(text):
        problems.append("no words, only tags")
    return problems
