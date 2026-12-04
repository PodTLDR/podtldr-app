"""Shapes that cross the tool boundary, and the summary normaliser.

The stored summary follows the library page: bottomLine, rating, verdict,
flags[], keyIdeas[{idea, detail}], timeline[{time, topic}], plus title,
creator, durationSeconds, language (of the item) and summaryLanguage (of the
summary text). Limits are the page's own.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

State = Literal["queued", "processing", "done", "failed"]
Rating = Literal["watch", "skim", "skip"]
RATINGS = ("watch", "skim", "skip")

TIMESTAMP = re.compile(r"^(?:\d{1,2}:)?\d{1,2}:\d{2}$")
LANGUAGE = re.compile(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$")
ORIGIN = re.compile(r"^[a-z][a-z0-9_:-]{0,39}$")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

LIMITS = {
    "title": 160,
    "creator": 160,
    "bottomLine": 1800,
    "verdict": 1200,
    "flag": 400,
    "flags": 8,
    "idea": 160,
    "detail": 700,
    "keyIdeas": 12,
    "topic": 300,
    "timeline": 30,
    "error": 300,
}
MAX_DURATION_SECONDS = 864000


# ------------------------------------------------------------------ input


class KeyIdea(BaseModel):
    model_config = ConfigDict(extra="ignore")
    idea: str = Field("", description="The idea in a few words (up to 160 characters).")
    detail: str = Field(
        "", description="One or two sentences on it (up to 700 characters)."
    )


class TimelineEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")
    time: str = Field(
        "",
        description='Position as "M:SS" or "H:MM:SS", for example "9:14". Empty if unknown.',
    )
    topic: str = Field(description="What happens at that point (up to 300 characters).")


class SummaryInput(BaseModel):
    """A finished summary. Text longer than the stated limits is cut, not rejected."""

    model_config = ConfigDict(extra="ignore")

    bottomLine: str = Field(
        "",
        description="The takeaway in two or three sentences (up to 1800 characters).",
    )
    rating: Rating | None = Field(
        None, description="Is it worth the time: watch, skim or skip."
    )
    verdict: str = Field(
        "",
        description="Who it is for, in one to three sentences (up to 1200 characters).",
    )
    flags: list[str] = Field(
        default_factory=list,
        description="Cautions for the reader. Up to 8, each up to 400 characters.",
    )
    keyIdeas: list[KeyIdea] = Field(
        default_factory=list, description="Up to 12 key ideas."
    )
    timeline: list[TimelineEntry] = Field(
        default_factory=list, description="Up to 30 timestamped topics, in order."
    )
    title: str | None = Field(
        None,
        description="The item's title as the transcript source gave it (up to 160 characters).",
    )
    creator: str | None = Field(
        None, description="The channel or show (up to 160 characters)."
    )
    durationSeconds: int | None = Field(
        None, ge=0, le=MAX_DURATION_SECONDS, description="Length in whole seconds."
    )
    language: str | None = Field(
        None, description='Language of the item as a tag such as "en" or "zh-Hans".'
    )
    summaryLanguage: str | None = Field(
        None,
        description='Language this summary is written in, as a tag such as "en". '
        "Leave out to use your summary_language setting.",
    )

    @field_validator("rating", mode="before")
    @classmethod
    def _rating(cls, v: Any) -> Any:
        if isinstance(v, str):
            v = v.strip().lower()
            return v or None
        return v

    @field_validator("language", "summaryLanguage", mode="before")
    @classmethod
    def _language(cls, v: Any) -> Any:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("a language must be text")
        v = v.strip()
        if not v:
            return None
        if not LANGUAGE.match(v) or len(v) > 35:
            raise ValueError('a language must be a tag such as "en" or "zh-Hans"')
        return v


def language_tag(value: Any) -> str | None:
    """The value if it is a usable language tag, else None."""
    return (
        value
        if isinstance(value, str) and LANGUAGE.match(value) and len(value) <= 35
        else None
    )


def language_key(tag: Any) -> str | None:
    """What shared summaries are keyed by: the primary subtag in lower case. "zh-Hans" -> "zh"."""
    tag = language_tag(tag)
    return tag.split("-", 1)[0].lower() if tag else None


def _text(value: Any, limit: int, cut: list[str], name: str) -> str:
    """Trim, drop control characters, cap. Anything that is not text becomes empty."""
    if not isinstance(value, str):
        return ""
    s = _CONTROL.sub("", value).strip()
    if len(s) > limit:
        cut.append(name)
        s = s[:limit].rstrip()
    return s


def normalize_summary(raw: Any) -> tuple[dict[str, Any], list[str]]:
    """Bring any summary-shaped value to the stored shape.

    Used on the way in (after SummaryInput has checked types) and on the way
    out (a row may have been written straight to the database by its owner, so
    it is read as untrusted data). Returns the summary and the names of fields
    that were cut. Raises ValueError when there is nothing worth storing.
    """
    if not isinstance(raw, dict):
        raise ValueError("summary must be an object")
    cut: list[str] = []

    def many(key: str) -> list[Any]:
        value = raw.get(key)
        if not isinstance(value, list):
            return []
        if len(value) > LIMITS[key]:
            cut.append(key)
        return value[: LIMITS[key]]

    timeline = []
    for row in many("timeline"):
        row = row if isinstance(row, dict) else {}
        raw_time = row.get("time")
        time = raw_time.strip() if isinstance(raw_time, str) else ""
        topic = _text(row.get("topic"), LIMITS["topic"], cut, "timeline.topic")
        if topic:
            timeline.append(
                {"time": time if TIMESTAMP.match(time) else "", "topic": topic}
            )

    key_ideas = []
    for row in many("keyIdeas"):
        row = row if isinstance(row, dict) else {}
        idea = _text(row.get("idea"), LIMITS["idea"], cut, "keyIdeas.idea")
        detail = _text(row.get("detail"), LIMITS["detail"], cut, "keyIdeas.detail")
        if idea or detail:
            key_ideas.append({"idea": idea, "detail": detail})

    flags = [
        f for f in (_text(v, LIMITS["flag"], cut, "flags") for v in many("flags")) if f
    ]
    bottom_line = _text(raw.get("bottomLine"), LIMITS["bottomLine"], cut, "bottomLine")
    if not bottom_line and not key_ideas:
        raise ValueError("summary needs a bottomLine or at least one key idea")

    rating = raw.get("rating")
    rating = rating.strip().lower() if isinstance(rating, str) else None
    duration = raw.get("durationSeconds")
    if (
        isinstance(duration, bool)
        or not isinstance(duration, int)
        or not 0 <= duration <= MAX_DURATION_SECONDS
    ):
        duration = None
    language = language_tag(raw.get("language"))

    summary = {
        "bottomLine": bottom_line,
        "rating": rating if rating in RATINGS else None,
        "verdict": _text(raw.get("verdict"), LIMITS["verdict"], cut, "verdict"),
        "flags": flags,
        "keyIdeas": key_ideas,
        "timeline": timeline,
        "title": _text(raw.get("title"), LIMITS["title"], cut, "title") or None,
        "creator": _text(raw.get("creator"), LIMITS["creator"], cut, "creator") or None,
        "durationSeconds": duration,
        "language": language,
        "summaryLanguage": language_tag(raw.get("summaryLanguage")),
    }
    return summary, sorted(set(cut))


def one_line(text: str, limit: int) -> str:
    """Collapse to a single line and cap. For the stored failure reason."""
    return re.sub(r"\s+", " ", _CONTROL.sub(" ", text)).strip()[:limit].strip()


# ------------------------------------------------------------------ output


class ItemOut(BaseModel):
    item_id: str | None = Field(
        description="Server id of the item. Null if the server has not stored it yet."
    )
    platform: str
    platform_id: str
    url: str = Field(description="Canonical link to the item.")
    media_type: Literal["video", "audio"]
    title: str | None = None
    creator: str | None = Field(None, description="Channel or show.")
    duration_seconds: int | None = None
    language: str | None = None


class EntryOut(BaseModel):
    item: ItemOut
    state: State
    origin: str = Field(description="Where the item was added: page, or skill:<name>.")
    error: str | None = Field(None, description="One-line reason when state is failed.")
    attempts: int = Field(description="How many times the entry has been claimed.")
    has_summary: bool
    summary_source: Literal["own", "shared"] | None = Field(
        None,
        description="own: written by one of your runs. shared: a copy of "
        "the summary another user's run saved for the same item.",
    )
    requested_at: str | None = None
    claimed_at: str | None = None
    lease_expires_at: str | None = None
    lease_expired: bool = Field(
        False,
        description="True when a claimed entry ran out of time; claim_next will hand it out again.",
    )
    summarized_at: str | None = None
    failed_at: str | None = None


class SummaryOut(BaseModel):
    bottomLine: str
    rating: Rating | None = None
    verdict: str = ""
    flags: list[str] = Field(default_factory=list)
    keyIdeas: list[KeyIdea] = Field(default_factory=list)
    timeline: list[TimelineEntry] = Field(default_factory=list)
    title: str | None = None
    creator: str | None = None
    durationSeconds: int | None = None
    language: str | None = Field(None, description="Language of the item.")
    summaryLanguage: str | None = Field(
        None, description="Language the summary is written in."
    )


class ResolveResult(BaseModel):
    item: ItemOut
    supported: bool = Field(
        description="False for a platform the server recognises but cannot queue yet."
    )
    exists: bool | None = Field(
        description="False if the platform says there is no such item. Null if it could not be asked."
    )
    metadata_from: Literal["stored", "platform", "none"] = Field(
        description="Where title and creator came from."
    )
    library_state: State | None = Field(
        description="State of this item in your own library, or null if it is not there."
    )
    shared_summary_available: bool = Field(
        False,
        description="True when another user's run already summarized this item in "
        "your summary language and you use shared summaries; enqueue will copy it "
        "instead of queueing.",
    )


class EnqueueResult(BaseModel):
    outcome: Literal[
        "queued",
        "requeued",
        "reused",
        "already_queued",
        "already_processing",
        "already_done",
    ] = Field(
        description="reused: the item was already summarized by another user's run; a copy is now in your library and nothing was queued."
    )
    entry: EntryOut


class QueueResult(BaseModel):
    entries: list[EntryOut]
    has_more: bool


class ClaimResult(BaseModel):
    entry: EntryOut | None = Field(
        description="The claimed entry, or null when nothing is waiting."
    )
    reused: list[EntryOut] = Field(
        default_factory=list,
        description="Waiting entries that were completed just now from a summary "
        "another user's run had saved. They need no work.",
    )


class SaveResult(BaseModel):
    entry: EntryOut
    truncated: list[str] = Field(
        description="Fields that were longer than the limit and were cut."
    )
    shared: bool = Field(
        False,
        description="True when this summary was also stored as a shared version of the item.",
    )
    shared_default: bool = Field(
        False,
        description="True when your version is the one other users receive. The first version "
        "in a language is; later ones are kept and only handed out after a review picks them.",
    )


class FailResult(BaseModel):
    entry: EntryOut


class LibraryRow(BaseModel):
    item: ItemOut
    state: State
    origin: str
    rating: Rating | None = None
    bottom_line: str = ""
    summary_source: Literal["own", "shared"] | None = None
    summarized_at: str | None = None


class LibraryResult(BaseModel):
    entries: list[LibraryRow]
    total: int = Field(description="Number of matching entries across all pages.")
    next_cursor: str | None = Field(
        description="Pass as cursor to get the next page. Null on the last page."
    )


class SummaryResult(BaseModel):
    entry: EntryOut
    summary: SummaryOut


class DeleteResult(BaseModel):
    deleted: bool = Field(description="False if the item was not in your library.")
    item_id: str | None
    withdrawn: int = Field(
        0,
        description="How many shared versions you had contributed for this item were removed.",
    )


class SettingsOut(BaseModel):
    summary_language: str = Field(
        description="Language your summaries are written in. Shared summaries are only reused in this language."
    )
    share_summaries: bool = Field(
        description="Whether summaries you save are shared with other users by default."
    )
    use_shared_summaries: bool = Field(
        description="Whether adding an item reuses a summary another user's run already saved."
    )
    page_url: str | None = Field(description="Address of your library page, if set.")
