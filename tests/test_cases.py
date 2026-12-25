import pytest

from voicebreaker.cases import find_tags, strip_tags, text_problems


def test_strip_tags_leaves_only_spoken_words() -> None:
    assert strip_tags("<happy> वाह! [LAUGH] मज़ा आ गया </happy>.") == "वाह! मज़ा आ गया."


def test_find_tags_in_order() -> None:
    assert find_tags("<sad>a</sad> [CRY] b") == ["<sad>", "</sad>", "[CRY]"]


@pytest.mark.parametrize("text", ["<happy> hello", "hi [COUGH][SIGH]", "5 < 6 and 7 > 2"])
def test_good_text_has_no_problems(text: str) -> None:
    assert text_problems(text) == []


@pytest.mark.parametrize(
    "text",
    [
        "a" * 501,
        "<happy> [LAUGH]",
        "[/LAUGH] hello",
        "<break time='1s'/> hello <b>",
        "<Happy> hello",
        "[laugh] hello",
        "<lust> hello",
        "</LUST> hello",
    ],
)
def test_bad_text_is_refused(text: str) -> None:
    assert text_problems(text)
