"""Number words in Hindi, English and Hinglish, and a parser for spoken numbers.

"चार लाख पचास हज़ार", "4.5 लाख" and "4,50,000" all become "450000".
"""

from __future__ import annotations

from decimal import Decimal

# 0 to 99 in Hindi. Alternatives are separated by "/". Spelling is written the
# way normalize.fold_script leaves it: no nukta, and anusvara for chandrabindu.
_HINDI = """
शून्य/सिफर एक दो तीन चार पांच/पाच छह/छः/छ/छे/छै सात आठ नौ
दस ग्यारह बारह तेरह चौदह पंद्रह/पन्द्रह/पंदरह सोलह सत्रह/सतरह अठारह/अट्ठारह उन्नीस/उनीस
बीस इक्कीस/इक्किस बाईस/बाइस तेईस/तेइस चौबीस पच्चीस/पचीस छब्बीस सत्ताईस/सत्ताइस अट्ठाईस/अट्ठाइस/अठ्ठाईस/अठाईस उनतीस/उन्तीस
तीस इकतीस/इकत्तीस बत्तीस तैंतीस/तेंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस/उन्तालीस
चालीस इकतालीस बयालीस तैंतालीस/तेंतालीस चौवालीस/चवालीस पैंतालीस छियालीस/छयालीस सैंतालीस अड़तालीस उनचास/उन्चास
पचास इक्यावन बावन तिरपन/तिरेपन चौवन/चौअन पचपन छप्पन सत्तावन अट्ठावन/अठावन उनसठ
साठ इकसठ बासठ तिरसठ/तिरेसठ चौंसठ/चौसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर/उनहतर
सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर/पिचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी/उनासी
अस्सी इक्यासी बयासी तिरासी चौरासी पचासी/पिचासी छियासी सत्तासी/सतासी अट्ठासी/अठासी नवासी
नब्बे इक्यानवे/इक्यानबे बानवे/बानबे तिरानवे/तिरानबे चौरानवे/चौरानबे पचानवे/पंचानवे/पचानबे छियानवे/छियानबे सत्तानवे/सत्तानबे अट्ठानवे/अट्ठानबे/अठानवे निन्यानवे/निन्यानबे
"""

_ENGLISH = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen"
    " fourteen fifteen sixteen seventeen eighteen nineteen"
)
_ENGLISH_ORDINALS = (
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth"
    " thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth"
)
_ENGLISH_TENS = "twenty thirty forty fifty sixty seventy eighty ninety"
_ENGLISH_TENS_ORDINALS = (
    "twentieth thirtieth fortieth fiftieth sixtieth seventieth eightieth ninetieth"
)

# English number words as speech recognition writes them in Devanagari.
_LOAN = {
    "जीरो": 0,
    "वन": 1,
    "टू": 2,
    "थ्री": 3,
    "फोर": 4,
    "फाइव": 5,
    "सिक्स": 6,
    "सेवन": 7,
    "एट": 8,
    "नाइन": 9,
    "टेन": 10,
    "इलेवन": 11,
    "ट्वेल्व": 12,
    "फिफ्टीन": 15,
}
_LOAN_TENS = {
    "ट्वेंटी": 20,
    "थर्टी": 30,
    "फोर्टी": 40,
    "फिफ्टी": 50,
    "सिक्सटी": 60,
    "सेवेंटी": 70,
    "एटी": 80,
    "नाइंटी": 90,
}
# "पहला" and "दूसरा" are left out: they are also the everyday words for "earlier"
# and "other".
_HINDI_ORDINALS = {
    "तीसरा": 3,
    "तीसरी": 3,
    "तीसरे": 3,
    "चौथा": 4,
    "चौथी": 4,
    "चौथे": 4,
    "छठा": 6,
    "छठी": 6,
    "छठे": 6,
}

SMALL: dict[str, int] = {}
for _value, _group in enumerate(_HINDI.split()):
    for _word in _group.split("/"):
        SMALL[_word] = _value
        for _ending in ("वां", "वा", "वीं", "वी", "वें", "वे"):
            SMALL.setdefault(_word + _ending, _value)
SMALL.update({word: value for value, word in enumerate(_ENGLISH.split())})
SMALL.update({word: value for value, word in enumerate(_ENGLISH_ORDINALS.split(), start=1)})
SMALL.update(_LOAN | _HINDI_ORDINALS)

TENS: dict[str, int] = {}
for _names in (_ENGLISH_TENS.split(), _ENGLISH_TENS_ORDINALS.split()):
    TENS.update({word: 10 * value for value, word in enumerate(_names, start=2)})
TENS.update(_LOAN_TENS)

HUNDRED = {"सौ", "hundred", "hundredth", "हंड्रेड"}
MULTIPLIERS = {
    "हजार": 10**3,
    "thousand": 10**3,
    "थाउजेंड": 10**3,
    "लाख": 10**5,
    "lakh": 10**5,
    "lakhs": 10**5,
    "lac": 10**5,
    "million": 10**6,
    "मिलियन": 10**6,
    "करोड़": 10**7,
    "crore": 10**7,
    "crores": 10**7,
    "अरब": 10**9,
    "billion": 10**9,
}
FIXED_FRACTIONS = {"डेढ़": Decimal("1.5"), "ढाई": Decimal("2.5")}
OFFSETS = {
    "साढ़े": Decimal("0.5"),
    "सवा": Decimal("0.25"),
    "पौने": Decimal("-0.25"),
}
POINT = {"point", "दशमलव", "पॉइंट", "पॉइन्ट", "प्वाइंट"}
REPEAT = {"double": 2, "डबल": 2, "triple": 3, "ट्रिपल": 3}


def is_literal(token: str) -> bool:
    return token.replace(".", "", 1).isdigit()


def _text(value: Decimal) -> str:
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _starts_number(token: str) -> bool:
    return (
        is_literal(token)
        or token in SMALL
        or token in TENS
        or token in HUNDRED
        or token in MULTIPLIERS
        or token in FIXED_FRACTIONS
    )


def _small(token: str) -> int | None:
    return SMALL.get(token, TENS.get(token))


def _is_digit(token: str) -> bool:
    """A single spoken or written digit, 0 to 9."""
    return (token.isdigit() and len(token) == 1) or SMALL.get(token, 10) < 10


def _read_number(tokens: list[str], start: int) -> tuple[str, int]:
    """Read one number at `start`. Returns its digits and the next position."""
    total = Decimal(0)
    group: Decimal | None = None  # the part not yet multiplied
    last = ""  # kind of the previous word in this number
    limit: int | None = None  # the last multiplier; later ones must be smaller
    i = start

    while i < len(tokens):
        token = tokens[i]
        after = tokens[i + 1] if i + 1 < len(tokens) else ""

        if token in MULTIPLIERS:
            size = MULTIPLIERS[token]
            if limit is not None and size >= limit:
                if group is not None:
                    break
                total *= size  # "एक लाख करोड़"
            else:
                total += (1 if group is None else group) * size
            limit, group, last = size, None, "multiplier"
        elif token in HUNDRED:
            if last == "hundred":
                break
            group = (1 if group is None else group) * 100
            last = "hundred"
        elif token in ("and", "एंड") and last in ("hundred", "multiplier"):
            if _small(after) is None:
                break
        elif token in POINT and last in ("small", "tens", "hundred", "multiplier"):
            digits, j = "", i + 1
            while j < len(tokens) and (tokens[j].isdigit() or SMALL.get(tokens[j], 10) < 10):
                digits += tokens[j] if tokens[j].isdigit() else str(SMALL[tokens[j]])
                j += 1
            if not digits:
                break
            group = (group or 0) + Decimal(f"0.{digits}")
            last, i = "fraction", j
            continue
        elif token in FIXED_FRACTIONS and last in ("", "multiplier"):
            group, last = FIXED_FRACTIONS[token], "fraction"
        elif token in OFFSETS and last in ("", "multiplier"):
            value = Decimal(after) if is_literal(after) else _small(after)
            if value is not None:
                group = value + OFFSETS[token]
                i += 1
            elif after in HUNDRED or after in MULTIPLIERS:
                group = 1 + OFFSETS[token]  # "सवा लाख"
            else:
                break
            last = "fraction"
        elif is_literal(token):
            if last not in ("", "hundred", "multiplier"):
                break
            follows = after in HUNDRED or after in MULTIPLIERS or after in POINT
            if last == "" and not follows:
                return token, i + 1  # keeps leading zeros
            value = Decimal(token)
            if last == "hundred" and value >= 100:
                break
            group = (group or 0) + value
            last = "small"
        else:
            value = _small(token)
            if value is None:
                break
            if (
                last == "tens"
                and token in SMALL
                and 1 <= value <= 9
                or last == "hundred"
                and value > 0
            ):
                group = (group or 0) + value
            elif last in ("", "multiplier"):
                group = Decimal(value)
            else:
                break
            last = "tens" if token in TENS else "small"
        i += 1

    return _text(total + (group or 0)), i


def convert_numbers(tokens: list[str]) -> list[str]:
    """Replace every spoken or written number with digits.

    Numbers that follow each other directly are joined, so a phone number reads
    the same whether it was written as one block or spoken digit by digit.
    """
    out: list[str] = []
    joinable = False
    i = 0
    while i < len(tokens):
        token = tokens[i]
        after = tokens[i + 1] if i + 1 < len(tokens) else ""
        times = 1
        if token in REPEAT and _is_digit(after):
            times = REPEAT[token]
            i += 1
        elif token in OFFSETS:
            if not _starts_number(after):
                out.append(token)
                joinable = False
                i += 1
                continue
        elif token in ("oh", "ओ") and joinable and _starts_number(after):
            out[-1] += "0"
            i += 1
            continue
        elif not _starts_number(token):
            out.append(token)
            joinable = False
            i += 1
            continue

        number, i = _read_number(tokens, i)
        number *= times
        whole = "." not in number
        if joinable and whole:
            out[-1] += number
        else:
            out.append(number)
        joinable = whole
    return out
