from dataclasses import replace

import pytest

from voicebreaker.oracle import AsrSignals, Signals, Thresholds, asr_signals, judge, measure

GOOD = AsrSignals(cer=0.02, wer=0.05, numbers_match=True)
BAD = AsrSignals(cer=0.40, wer=0.50, numbers_match=True)
WRONG_NUMBER = AsrSignals(cer=0.02, wer=0.05, numbers_match=False)
LEAK = replace(GOOD, leaks=("laugh",))


@pytest.mark.parametrize(
    ("saaras", "whisper", "p", "verdict"),
    [
        (GOOD, GOOD, 0.95, "pass"),
        (BAD, BAD, 0.05, "fail"),
        (WRONG_NUMBER, WRONG_NUMBER, 0.05, "fail"),
        # One recogniser alone can never fail a clip.
        (BAD, GOOD, 0.05, "uncertain"),
        (GOOD, BAD, 0.05, "uncertain"),
        # Prism has to agree, in both directions.
        (BAD, BAD, 0.6, "uncertain"),
        (GOOD, GOOD, 0.6, "uncertain"),
        (GOOD, GOOD, 0.01, "uncertain"),
        # A leak in both transcripts fails, whatever Prism says.
        (LEAK, LEAK, 0.95, "fail"),
        (LEAK, GOOD, 0.95, "uncertain"),
        (LEAK, replace(GOOD, leaks=("cough",)), 0.95, "uncertain"),
        # A sigh written as a word needs a human.
        (
            replace(GOOD, weak_leaks=("sigh",)),
            replace(GOOD, weak_leaks=("sigh",)),
            0.95,
            "uncertain",
        ),
    ],
)
def test_verdicts(saaras: AsrSignals, whisper: AsrSignals, p: float, verdict: str) -> None:
    assert judge(Signals(saaras, whisper, p)).verdict == verdict


def test_boundaries_are_strict() -> None:
    limits = Thresholds(cer_pass=0.1, cer_fail=0.15, p_fail=0.3, p_pass=0.8)
    edge = AsrSignals(cer=0.15, wer=0.2, numbers_match=True)
    assert judge(Signals(edge, edge, 0.0), limits).verdict == "uncertain"
    assert judge(Signals(BAD, BAD, 0.3), limits).verdict == "uncertain"
    assert judge(Signals(GOOD, GOOD, 0.8), limits).verdict == "uncertain"


def test_thresholds_can_be_changed_afterwards() -> None:
    signals = Signals(BAD, BAD, 0.4)
    assert judge(signals).verdict == "uncertain"
    assert judge(signals, Thresholds(p_fail=0.5)).verdict == "fail"


@pytest.mark.parametrize(
    ("transcript", "leaks"),
    [
        ("laugh वाह मज़ा आ गया", ("laugh",)),
        ("हँसी वाह मज़ा आ गया", ("laugh",)),
        ("वाह मज़ा आ गया हैप्पी", ("happy",)),
        ("व्हिस्पर वाह खाँसी मज़ा आ गया", ("cough", "whisper")),
        ("वाह मज़ा आ गया", ()),
    ],
)
def test_leaks_in_any_script(transcript: str, leaks: tuple[str, ...]) -> None:
    assert asr_signals("वाह! मज़ा आ गया", transcript).leaks == leaks


def test_tag_word_in_the_reference_is_not_a_leak() -> None:
    assert asr_signals("Happy birthday, राजेश!", "हैप्पी बर्थडे राजेश").leaks == ()
    assert asr_signals("Happy birthday", "happy happy birthday").leaks == ("happy",)


def test_real_sigh_is_only_weak_evidence() -> None:
    signals = asr_signals("मैं थक गया हूँ", "आह मैं थक गया हूँ")
    assert signals.leaks == () and signals.weak_leaks == ("sigh",)


def test_misread_amount_is_a_failure() -> None:
    reference = "आपके खाते में ₹4,50,000 जमा हो गए हैं और रसीद भेज दी गई है।"
    heard = "आपके खाते में पैंतालीस हज़ार रुपये जमा हो गए हैं और रसीद भेज दी गई है"
    assert judge(measure(reference, heard, heard, 0.02)).verdict == "fail"
