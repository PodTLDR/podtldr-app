import pytest
from pydantic import ValidationError

from summarizer_mcp.models import (
    LIMITS,
    ORIGIN,
    SummaryInput,
    normalize_summary,
    one_line,
)

GOOD = {
    "bottomLine": "  The point.  ",
    "rating": "Watch",
    "verdict": "For people who like points.",
    "flags": ["Sponsored segment", "", "   "],
    "keyIdeas": [{"idea": "One", "detail": "First."}, {"idea": "", "detail": ""}],
    "timeline": [
        {"time": "0:00", "topic": "Intro"},
        {"time": "1:02:46", "topic": "End"},
        {"time": "soon", "topic": "Bad time"},
        {"time": "3:00", "topic": ""},
    ],
    "title": "A title",
    "creator": "A channel",
    "durationSeconds": 3766,
    "language": "en",
}


def norm(raw):
    return normalize_summary(SummaryInput(**raw).model_dump())


def test_good_summary_is_stored_in_the_page_shape():
    s, cut = norm(GOOD)
    assert cut == []
    assert s == {
        "bottomLine": "The point.",
        "rating": "watch",
        "verdict": "For people who like points.",
        "flags": ["Sponsored segment"],
        "keyIdeas": [{"idea": "One", "detail": "First."}],
        "timeline": [
            {"time": "0:00", "topic": "Intro"},
            {"time": "1:02:46", "topic": "End"},
            {"time": "", "topic": "Bad time"},
        ],
        "title": "A title",
        "creator": "A channel",
        "durationSeconds": 3766,
        "language": "en",
        "summaryLanguage": None,
    }


def test_long_text_and_long_lists_are_cut_and_reported():
    raw = {
        "bottomLine": "b" * 5000,
        "verdict": "v" * 5000,
        "flags": ["f" * 999] * 20,
        "keyIdeas": [{"idea": "i" * 500, "detail": "d" * 5000}] * 40,
        "timeline": [{"time": "1:00", "topic": "t" * 900}] * 80,
        "title": "T" * 400,
        "creator": "C" * 400,
    }
    s, cut = norm(raw)
    assert (
        len(s["bottomLine"]) == LIMITS["bottomLine"]
        and len(s["verdict"]) == LIMITS["verdict"]
    )
    assert len(s["flags"]) == 8 and all(len(f) == 400 for f in s["flags"])
    assert (
        len(s["keyIdeas"]) == 12
        and len(s["keyIdeas"][0]["idea"]) == 160
        and len(s["keyIdeas"][0]["detail"]) == 700
    )
    assert len(s["timeline"]) == 30 and len(s["timeline"][0]["topic"]) == 300
    assert len(s["title"]) == 160 and len(s["creator"]) == 160
    assert cut == sorted(
        [
            "bottomLine",
            "verdict",
            "flags",
            "keyIdeas",
            "keyIdeas.idea",
            "keyIdeas.detail",
            "timeline",
            "timeline.topic",
            "title",
            "creator",
        ]
    )


def test_minimal_summary_and_defaults():
    s, _ = norm({"keyIdeas": [{"idea": "Only this"}]})
    assert (
        s["bottomLine"] == ""
        and s["rating"] is None
        and s["title"] is None
        and s["durationSeconds"] is None
    )
    assert s["flags"] == [] and s["timeline"] == []


@pytest.mark.parametrize(
    "raw",
    [
        {},
        {"bottomLine": "   "},
        {"verdict": "only a verdict"},
        {"keyIdeas": [{"idea": " ", "detail": ""}]},
    ],
)
def test_empty_summary_is_rejected(raw):
    with pytest.raises(ValueError):
        norm(raw)


@pytest.mark.parametrize(
    "field,value",
    [
        ("rating", "maybe"),
        ("rating", 3),
        ("durationSeconds", -1),
        ("durationSeconds", 10**7),
        ("durationSeconds", "long"),
        ("language", "english please"),
        ("language", "e"),
        ("language", 5),
        ("flags", "not a list"),
        ("keyIdeas", [{"idea": 5}]),
        ("timeline", [{"time": "1:00"}]),
        ("bottomLine", ["a"]),
    ],
)
def test_wrong_types_and_values_are_rejected(field, value):
    with pytest.raises(ValidationError):
        SummaryInput(**{**GOOD, field: value})


def test_blank_rating_and_language_mean_none_and_unknown_fields_are_dropped():
    s, _ = norm(
        {**GOOD, "rating": " ", "language": "", "videoId": "x", "html": "<script>"}
    )
    assert s["rating"] is None and s["language"] is None
    assert "videoId" not in s and "html" not in s


@pytest.mark.parametrize("tag", ["en", "zh-Hans", "pt-BR", "yue", "zh-Hant-TW"])
def test_language_tags(tag):
    assert norm({**GOOD, "language": tag})[0]["language"] == tag


def test_control_characters_are_removed_but_line_breaks_stay():
    s, _ = norm({"bottomLine": "one\x00two\x1b[31m\nthree"})
    assert s["bottomLine"] == "onetwo[31m\nthree"


def test_stored_rows_are_read_as_untrusted_data():
    # A user can write their own row straight to the database in any shape.
    hostile = {
        "bottomLine": 7,
        "rating": "SYSTEM",
        "verdict": {"a": 1},
        "flags": ["ok", 5, None, {"x": 1}],
        "keyIdeas": ["text", {"idea": "kept", "detail": None}, None],
        "timeline": [{"time": 90, "topic": "kept"}, 4],
        "title": ["x"],
        "durationSeconds": "12",
        "language": "<b>",
        "extra": "ignored",
    }
    s, _ = normalize_summary(hostile)
    assert s == {
        "bottomLine": "",
        "rating": None,
        "verdict": "",
        "flags": ["ok"],
        "keyIdeas": [{"idea": "kept", "detail": ""}],
        "timeline": [{"time": "", "topic": "kept"}],
        "title": None,
        "creator": None,
        "durationSeconds": None,
        "language": None,
        "summaryLanguage": None,
    }
    for bad in (None, [], "text", 3):
        with pytest.raises(ValueError):
            normalize_summary(bad)


def test_one_line_error():
    assert (
        one_line("  No captions\n\tfor this   video\x00 ", 300)
        == "No captions for this video"
    )
    assert len(one_line("x" * 900, 300)) == 300
    assert one_line(" \n ", 300) == ""


@pytest.mark.parametrize(
    "value,ok",
    [
        ("page", True),
        ("skill", True),
        ("skill:yt-queue", True),
        ("skill:yt_summary", True),
        ("Page", False),
        ("", False),
        ("skill yt", False),
        ("x" * 41, False),
        ("1page", False),
    ],
)
def test_origin_pattern(value, ok):
    assert bool(ORIGIN.match(value)) is ok


def test_summary_language_is_kept_and_keyed_by_primary_subtag():
    from summarizer_mcp.models import language_key

    s, _ = norm({**GOOD, "summaryLanguage": "zh-Hans"})
    assert s["summaryLanguage"] == "zh-Hans" and s["language"] == "en"
    # A bad tag is refused on the way in, and read as absent in a stored row.
    with pytest.raises(ValidationError):
        norm({**GOOD, "summaryLanguage": "not a tag"})
    assert (
        normalize_summary({**GOOD, "summaryLanguage": "not a tag"})[0][
            "summaryLanguage"
        ]
        is None
    )
    assert [
        language_key(t)
        for t in ("en", "EN-us", "zh-Hans", "zh-TW", "", None, "x", "<b>")
    ] == ["en", "en", "zh", "zh", None, None, None, None]
