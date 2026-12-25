import pytest

from voicebreaker.normalize import compare, match_scripts, normalize, skeleton
from voicebreaker.numerals import _HINDI


def test_hindi_table_has_one_entry_per_number() -> None:
    assert len(_HINDI.split()) == 100


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # Indian number formats
        ("₹4,50,000", "450000 rupees"),
        ("चार लाख पचास हज़ार रुपये", "450000 rupees"),
        ("four lakh fifty thousand rupees", "450000 rupees"),
        ("Rs. 4.5 लाख", "450000 rupees"),
        ("साढ़े चार लाख रुपए", "450000 rupees"),
        ("₹1,25,00,000", "12500000 rupees"),
        ("सवा करोड़ रुपये", "12500000 rupees"),
        ("1.25 crore rupees", "12500000 rupees"),
        ("एक लाख करोड़", "1000000000000"),
        ("डेढ़ सौ", "150"),
        ("ढाई हज़ार", "2500"),
        ("पौने दो लाख", "175000"),
        ("साढ़े तीन सौ", "350"),
        ("दो हज़ार छब्बीस", "2026"),
        ("one hundred and five", "105"),
        ("twelve thousand three hundred forty five", "12345"),
        ("12 हज़ार 345", "12345"),
        # Devanagari digits
        ("४,५०,००० रुपये", "450000 rupees"),
        ("९८४०९ ५०९५०", "9840950950"),
        # Digit strings
        ("नौ आठ चार zero नौ पांच zero नौ पांच zero", "9840950950"),
        ("98409-50950", "9840950950"),
        ("nine eight four double zero", "98400"),
        ("080 2345", "0802345"),
        ("twenty twenty six", "2026"),
        ("nineteen ninety nine", "1999"),
        ("ट्वेंटी फाइव", "25"),
        # Decimals and percentages
        ("4.5%", "4.5 percent"),
        ("चार दशमलव पाँच प्रतिशत", "4.5 percent"),
        ("four point five per cent", "4.5 percent"),
        # Ordinals and dates
        ("21st March", "21 march"),
        ("twenty first March", "21 march"),
        ("21वीं सदी", "21 सदी"),
        ("इक्कीसवीं सदी", "21 सदी"),
        # Times
        ("5:30 बजे", "530 बजे"),
        ("साढ़े पाँच बजे", "530 बजे"),
        ("पाँच बजकर तीस मिनट", "530 बजे"),
        ("पौने छह बजे", "545 बजे"),
        ("5:00 p.m.", "5 pm"),
        ("five thirty PM", "530 pm"),
        # Mixed Hindi and English
        ("आपका Order #45 confirm हो गया!", "आपका order 45 confirm हो गया"),
        ("फ़ोन, ज़रूर कीजिए।", "फोन जरूर कीजिए"),
        ("हमें  फोन   करें", "हमें फोन करें"),
        ("सड़क पर भीड़", "सड़क पर भीड़"),
    ],
)
def test_normalize(text: str, expected: str) -> None:
    assert normalize(text) == expected


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("₹4,50,000", "₹45,000"),
        ("चार लाख पचास हज़ार", "चार लाख पंद्रह हज़ार"),
        ("5:30 बजे", "5:13 बजे"),
        ("98409 50950", "98409 50905"),
    ],
)
def test_different_numbers_stay_different(a: str, b: str) -> None:
    assert normalize(a) != normalize(b)
    assert not compare(a, b).numbers_match


@pytest.mark.parametrize(
    ("latin", "indic"),
    [
        ("order", "ऑर्डर"),
        ("confirm", "कन्फर्म"),
        ("confirm", "कंफर्म"),
        ("delivery", "डिलीवरी"),
        ("phone", "फोन"),
        ("payment", "पेमेंट"),
        ("cashback", "कैशबैक"),
        ("rajesh", "राजेश"),
        ("chennai", "சென்னை"),
        ("whatsapp", "व्हाट्सऐप"),
    ],
)
def test_same_word_in_two_scripts(latin: str, indic: str) -> None:
    assert match_scripts(latin, indic) == latin, (skeleton(latin), skeleton(indic))


def test_other_words_are_not_matched_across_scripts() -> None:
    assert match_scripts("order", "डिलीवरी") == "डिलीवरी"
    assert match_scripts("राजेश", "ramesh") == "ramesh"


def test_compare_ignores_script_but_not_missing_words() -> None:
    reference = "आपका order confirm हो गया है"
    assert compare(reference, "आपका ऑर्डर कन्फर्म हो गया है।").cer == 0
    dropped = compare(reference, "आपका ऑर्डर हो गया है")
    assert dropped.wer == pytest.approx(1 / 6) and dropped.cer > 0.1


def test_no_hindi_number_word_has_two_values() -> None:
    words = [word for group in _HINDI.split() for word in group.split("/")]
    assert len(words) == len(set(words))
