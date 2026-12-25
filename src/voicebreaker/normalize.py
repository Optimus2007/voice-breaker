"""Text normalisation, so transcripts and references can be compared.

Two texts that would be read aloud the same way should normalise to the same
string, whether numbers are written as digits or words, and whichever script an
English or Indian word is written in.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from .numerals import convert_numbers, is_literal

_SYNONYMS = {
    word: name
    for name, words in {
        "rupees": "₹ rs inr rupee rupees रुपये रुपए रुपया रुपयों रूपये रूपए रुपे",
        "percent": "% percent percentage प्रतिशत फीसदी परसेंट",
        "बजे": "oclock",
        "am": "एएम",
        "pm": "पीएम",
    }.items()
    for word in words.split()
}
_CURRENCY_BEFORE = re.compile(
    r"(?:₹|\brs\.?|\binr\b)\s*(\d[\d,]*(?:\.\d+)?(?:\s*(?:लाख|करोड़|हजार|lakhs?|crores?|thousand|million)\b)*)"
)
_GROUP_COMMA = re.compile(r"(?<=\d),(?=\d)")
_CLOCK = re.compile(r"\b(\d{1,2}):(\d{2})\b")
_ORDINAL = re.compile(r"\b(\d+)\s?(?:st|nd|rd|th|वां|वीं|वें|वा|वी|वे)(?!\w)")
_QUARTERS = {"25": "15", "5": "30", "75": "45"}


def fold_script(text: str) -> str:
    """NFC, lower case, ASCII digits, and one spelling for optional marks."""
    text = unicodedata.normalize("NFC", text).lower()
    out = []
    for char in text:
        if unicodedata.category(char) == "Nd":
            out.append(str(unicodedata.digit(char)))
        elif char == "\u0901":  # chandrabindu
            out.append("\u0902")  # anusvara
        elif char in "\u200b\u200c\u200d\ufeff":
            continue
        else:
            out.append(char)
    text = "".join(out)
    # NFC writes ज़ as ज + nukta. The nukta is optional in everyday spelling,
    # except in ड़ and ढ़, which are different letters.
    return re.sub("(?<![\u0921\u0922])\u093c", "", text)


def _clean_punctuation(text: str) -> str:
    out = []
    for i, char in enumerate(text):
        inside = 0 < i < len(text) - 1 and text[i - 1].isdigit() and text[i + 1].isdigit()
        if (char == "." and inside) or char == "%":
            out.append(char if char == "." else " % ")
        elif char in "'’":
            continue
        elif unicodedata.category(char)[0] in "LMN":
            out.append(char)
        else:
            out.append(" ")
    return "".join(out)


def _clock_times(tokens: list[str]) -> list[str]:
    """ "साढ़े पांच बजे" and "5 बजकर 30 मिनट" both become "530 बजे"."""
    out: list[str] = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        after = tokens[i + 1 : i + 4]
        if is_literal(token) and after[:1] == ["बजे"] and "." in token:
            hour, part = token.split(".")
            if part in _QUARTERS:
                token = hour + _QUARTERS[part]
        elif (
            is_literal(token)
            and len(after) == 3
            and after[0] == "बजकर"
            and is_literal(after[1])
            and after[2] == "मिनट"
        ):
            out += [token + after[1].zfill(2), "बजे"]
            i += 4
            continue
        out.append(token)
        i += 1
    return out


def normalize(text: str) -> str:
    """One canonical form for a reference or a transcript."""
    text = fold_script(text)
    text = _GROUP_COMMA.sub("", text)
    text = _CURRENCY_BEFORE.sub(r"\1 rupees ", text)
    text = _CLOCK.sub(lambda m: m[1] if m[2] == "00" else f"{m[1]} {m[2]}", text)
    text = re.sub(r"\b([ap])\.?\s?m\b\.?", r"\1m", text)
    text = text.replace("o'clock", "oclock").replace("o’clock", "oclock")
    text = text.replace("per cent", "percent")
    text = _ORDINAL.sub(r"\1", text)
    tokens = _clean_punctuation(text).split()
    tokens = [_SYNONYMS.get(token, token) for token in convert_numbers(tokens)]
    return " ".join(_clock_times(tokens))


def numbers_in(normalized: str) -> Counter[str]:
    return Counter(token for token in normalized.split() if is_literal(token))


# --- comparing words written in different scripts -------------------------------

# Devanagari consonants grouped by rough Latin sound. Other Indic scripts use the
# same layout in their own Unicode blocks, so they are shifted onto this one first.
_SOUNDS = {
    "k": "कख",
    "g": "गघ",
    "c": "चछ",
    "j": "जझ",
    "t": "टठतथ",
    "d": "डढदध",
    "n": "ङञणन\u0929म",
    "p": "प",
    "f": "फ",
    "b": "बभ",
    "y": "य",
    "r": "र\u0931",
    "l": "लळ\u0934",
    "v": "व",
    "s": "शषस",
    "h": "ह",
}
_CONSONANTS = {char: sound for sound, chars in _SOUNDS.items() for char in chars}
_LATIN = [
    ("tion", "sn"),
    ("sion", "sn"),
    ("ph", "f"),
    ("ck", "k"),
    ("ch", "\u0001"),
    ("sh", "s"),
    ("th", "t"),
    ("x", "ks"),
    ("qu", "kv"),
    ("q", "k"),
    ("w", "v"),
    ("z", "j"),
]


def _latin_skeleton(word: str) -> str:
    for old, new in _LATIN:
        word = word.replace(old, new)
    word = re.sub("c(?=[eiy])", "s", word).replace("c", "k").replace("\u0001", "c")
    return re.sub("[^bcdfgjklmnprstv0-9]", "", word)


def skeleton(word: str) -> str:
    """The consonant sounds of a word, for matching it across scripts."""
    if _is_indic(word):
        shifted = (chr(0x0900 + ord(char) % 0x80) for char in word if _is_indic(char))
        sounds = "".join("n" if c == "\u0902" else _CONSONANTS.get(c, "") for c in shifted)
        sounds = re.sub("[yh]", "", sounds)
    else:
        sounds = _latin_skeleton(word).replace("m", "n")
    return re.sub(r"(.)\1+", r"\1", sounds)


def _is_indic(word: str) -> bool:
    return any(0x0900 <= ord(char) <= 0x0D7F for char in word)


def _same_word(a: str, b: str) -> bool:
    if a == b:
        return True
    if _is_indic(a) == _is_indic(b) or is_literal(a) or is_literal(b):
        return False
    x, y = skeleton(a), skeleton(b)
    return bool(x) and (x == y or (min(len(x), len(y)) >= 4 and edit_distance(x, y) <= 1))


def edit_distance(a: str | list[str], b: str | list[str]) -> int:
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, start=1):
        current = [i]
        for j, y in enumerate(b, start=1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def match_scripts(reference: str, transcript: str) -> str:
    """Rewrite transcript words that are the reference word in another script."""
    ref, hyp = reference.split(), transcript.split()
    rows, cols = len(ref) + 1, len(hyp) + 1
    cost = [[i + j if i * j == 0 else 0 for j in range(cols)] for i in range(rows)]
    same = [[_same_word(r, h) for h in hyp] for r in ref]
    for i in range(1, rows):
        for j in range(1, cols):
            cost[i][j] = min(
                cost[i - 1][j] + 1,
                cost[i][j - 1] + 1,
                cost[i - 1][j - 1] + (not same[i - 1][j - 1]),
            )
    out = list(hyp)
    i, j = rows - 1, cols - 1
    while i and j:
        if cost[i][j] == cost[i - 1][j - 1] + (not same[i - 1][j - 1]):
            if same[i - 1][j - 1]:
                out[j - 1] = ref[i - 1]
            i, j = i - 1, j - 1
        elif cost[i][j] == cost[i - 1][j] + 1:
            i -= 1
        else:
            j -= 1
    return " ".join(out)


@dataclass(frozen=True)
class Comparison:
    cer: float
    wer: float
    numbers_match: bool


def compare(reference: str, transcript: str) -> Comparison:
    """Error rates of a transcript against a reference, after normalising both."""
    ref = normalize(reference)
    hyp = match_scripts(ref, normalize(transcript))
    ref_chars, hyp_chars = ref.replace(" ", ""), hyp.replace(" ", "")
    return Comparison(
        cer=edit_distance(ref_chars, hyp_chars) / max(len(ref_chars), 1),
        wer=edit_distance(ref.split(), hyp.split()) / max(len(ref.split()), 1),
        numbers_match=numbers_in(ref) == numbers_in(hyp),
    )
