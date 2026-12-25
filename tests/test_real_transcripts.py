"""Transcripts from real clips, kept so that normalisation changes cannot break them."""

import pytest

from voicebreaker.normalize import compare


@pytest.mark.parametrize(
    ("reference", "transcript"),
    [
        (
            "Please call राजेश अय्यर in तिरुवनंतपुरम before 3 November.",
            "Please call Rajesh Iyer in Thiruvananthapuram before third November.",
        ),
        (
            "Please call राजेश अय्यर in तिरुवनंतपुरम before 3 November.",
            "Please call Rajesh Aiyar in Tiruvananthpuram before 3rd November.",
        ),
        ("साढ़े पाँच बजे तक 12.5% ब्याज", "साढ़े पाँच बजे तक बारह दशमलव पाँच परसेंट ब्याज"),
        ("साढ़े पाँच बजे तक 12.5% ब्याज", "5.5 बजे तक 12.5% ब्याज"),
    ],
)
def test_correct_speech_has_no_errors(reference: str, transcript: str) -> None:
    result = compare(reference, transcript)
    assert result.cer == 0 and result.numbers_match
