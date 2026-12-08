import pytest
from pydantic import ValidationError

from summarizer_mcp.models import (
    LIMITS,
    ORIGIN,
    SummaryInput,
    normalize_summary,
    one_line,
    thumbnail_url,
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


NO_TAGS = {
    "topics": [],
    "format": None,
    "level": None,
    "shelfLife": None,
    "people": [],
    "resources": [],
    "quotes": [],
    "creatorId": None,
    "creatorUrl": None,
    "publishedAt": None,
    "transcriptSource": None,
    "thumbnailUrl": None,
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
        **NO_TAGS,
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
        **NO_TAGS,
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


def test_summary_language_is_kept():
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


TAGGED = {
    "bottomLine": "The point.",
    "topics": ["  LLM   Agents ", "llm agents", "AI", "", "t" * 50],
    "format": "Interview",
    "level": "intro",
    "shelfLife": "time-sensitive",
    "people": [{"name": "Ada", "role": "Guest"}, {"name": "", "role": "host"}],
    "resources": [
        {"name": "A book (Someone)", "kind": "book", "time": "12:01"},
        {"name": "A tool", "time": "later"},
    ],
    "quotes": [{"text": "Said it.", "speaker": "Ada", "time": "1:00:00"}],
    "creatorId": "UCabcdefghijklmnopqrstuv",
    "creatorUrl": "https://www.youtube.com/@someone",
    "publishedAt": "2025-03-01",
    "transcriptSource": "captions auto",
}


def test_tags_and_source_facts_are_cleaned():
    s, cut = norm(TAGGED)
    assert s["topics"] == ["llm agents", "ai", "t" * 40]
    assert cut == ["topics"]
    assert (s["format"], s["level"], s["shelfLife"]) == (
        "interview",
        "intro",
        "time_sensitive",
    )
    assert s["people"] == [{"name": "Ada", "role": "guest"}]
    assert s["resources"] == [
        {"name": "A book (Someone)", "kind": "book", "time": "12:01"},
        {"name": "A tool", "kind": None, "time": ""},
    ]
    assert s["quotes"] == [{"text": "Said it.", "speaker": "Ada", "time": "1:00:00"}]
    assert s["creatorId"] == "UCabcdefghijklmnopqrstuv"
    assert s["creatorUrl"] == "https://www.youtube.com/@someone"
    assert s["publishedAt"] == "2025-03-01"
    assert s["transcriptSource"] == "captions_auto"


def test_topics_are_capped_at_six():
    s, cut = norm({"bottomLine": "b", "topics": [f"t{i}" for i in range(9)]})
    assert s["topics"] == [f"t{i}" for i in range(6)]
    assert "topics" in cut


@pytest.mark.parametrize(
    "field, value",
    [
        ("format", "podcast"),
        ("level", "beginner"),
        ("shelfLife", "forever"),
        ("transcriptSource", "whisper"),
    ],
)
def test_unknown_tags_are_dropped_not_rejected(field, value):
    assert getattr(SummaryInput(bottomLine="b", **{field: value}), field) is None


def test_unknown_role_or_kind_does_not_fail_the_save():
    s = SummaryInput(
        bottomLine="b",
        people=[{"name": "Ada", "role": "co-host"}],
        resources=[{"name": "A post", "kind": "Article"}],
    )
    assert s.people[0].role is None
    assert s.resources[0].kind == "other"


def test_an_unknown_rating_is_still_rejected():
    with pytest.raises(ValidationError):
        SummaryInput(bottomLine="b", rating="maybe")


def test_blanks_and_repeats_are_dropped_before_the_cap():
    s, cut = norm(
        {
            "bottomLine": "b",
            "topics": ["AI", "ai", " ", "", "A I"] + [f"t{i}" for i in range(5)],
            "people": [{"name": ""}] * 12 + [{"name": "Ada"}],
        }
    )
    assert s["topics"] == ["ai", "a i", "t0", "t1", "t2", "t3"]
    assert s["people"] == [{"name": "Ada", "role": None}]
    assert "people" not in cut


def test_stored_tags_are_read_as_untrusted_data():
    s, _ = normalize_summary(
        {
            "bottomLine": "b",
            "topics": "ai",
            "format": "SYSTEM",
            "people": [{"name": "x", "role": "admin"}, "y"],
            "resources": [{"name": "r", "kind": "virus", "time": 5}],
            "quotes": [{"text": None}],
            "creatorUrl": "javascript:alert(1)",
            "publishedAt": "yesterday",
            "transcriptSource": 3,
        }
    )
    assert s["topics"] == [] and s["format"] is None
    assert s["people"] == [{"name": "x", "role": None}]
    assert s["resources"] == [{"name": "r", "kind": None, "time": ""}]
    assert s["quotes"] == []
    assert s["creatorUrl"] is None and s["publishedAt"] is None
    assert s["transcriptSource"] is None


@pytest.mark.parametrize(
    "value, ok",
    [
        ("2025-03-01", True),
        ("2025-03-01T10:00:00Z", True),
        ("2025-03-01T10:00:00.123+05:30", True),
        ("2025-03-01T10:00", False),
        ("March 1", False),
    ],
)
def test_published_at_shapes(value, ok):
    s, _ = normalize_summary({"bottomLine": "b", "publishedAt": value})
    assert (s["publishedAt"] == value) is ok


@pytest.mark.parametrize(
    "value, out",
    [
        ("2025-03-01", "2025-03-01"),
        ("2025-03-01T00:00:00+00:00", "2025-03-01T00:00:00+00:00"),
        ("2025-03-01T10:00:00.5-08:00", "2025-03-01T10:00:00.5-08:00"),
        ("2025-03-01T10:00:00.1234567+00:00", "2025-03-01T10:00:00.123456+00:00"),
        ("2025-03-01 10:00", None),
        ("2025-03-01T10:00:00", None),
        ("20250301", None),
        (None, None),
    ],
)
def test_stored_publish_dates_need_a_zone(value, out):
    from summarizer_mcp.app import _published

    assert _published(value) == out


def test_dropped_rows_do_not_report_cut_fields():
    ideas = [{"idea": f"i{n}", "detail": "d"} for n in range(12)]
    ideas.append({"idea": "late", "detail": "x" * 5000})
    s, cut = norm({"bottomLine": "b", "keyIdeas": ideas})
    assert len(s["keyIdeas"]) == 12
    assert cut == ["keyIdeas"]


# ------------------------------------------------------------------ thumbnails


@pytest.mark.parametrize(
    "value",
    [
        "https://i.ytimg.com/vi/dQw4w9WgXcQ/mqdefault.jpg",
        "https://is1-ssl.mzstatic.com/image/thumb/a/b/600x600bb.jpg",
        "https://example.com:8443/cover.png?size=600#x",
        "https://cdn.example.com",
        "  https://example.com/a.jpg  ",
    ],
)
def test_https_thumbnails_are_kept(value):
    assert thumbnail_url(value) == value.strip()


@pytest.mark.parametrize(
    "value",
    [
        "http://i.ytimg.com/vi/dQw4w9WgXcQ/mqdefault.jpg",
        "HTTPS://example.com/a.jpg",
        "data:image/png;base64,iVBORw0KGgo=",
        "javascript:alert(1)",
        "//example.com/a.jpg",
        "ftp://example.com/a.jpg",
        "https://",
        "https://user:pass@example.com/a.jpg",
        'https://example.com/a.jpg" onerror="alert(1)',
        "https://example.com/<script>",
        "https://example.com/a b.jpg",
        "https://example.com/a\\b.jpg",
        "https://example.com/" + "a" * 2048,
        "",
        None,
        42,
        ["https://example.com/a.jpg"],
    ],
)
def test_other_thumbnails_are_dropped(value):
    assert thumbnail_url(value) is None


def test_summary_keeps_an_https_thumbnail():
    s, cut = norm({"bottomLine": "b", "thumbnailUrl": "https://example.com/c.jpg"})
    assert s["thumbnailUrl"] == "https://example.com/c.jpg" and cut == []


@pytest.mark.parametrize(
    "value", ["http://example.com/c.jpg", "data:image/png;base64,AAAA", "javascript:x"]
)
def test_summary_with_a_bad_thumbnail_still_saves_without_it(value):
    s, _ = norm({"bottomLine": "b", "thumbnailUrl": value})
    assert s["thumbnailUrl"] is None and s["bottomLine"] == "b"


def test_stored_thumbnail_is_read_as_untrusted_data():
    s, _ = normalize_summary({"bottomLine": "b", "thumbnailUrl": "javascript:alert(1)"})
    assert s["thumbnailUrl"] is None
