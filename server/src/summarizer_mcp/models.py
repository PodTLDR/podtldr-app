"""Shapes that cross the tool boundary, and the summary normaliser.

The stored summary follows the library page: bottomLine, rating, verdict,
flags[], keyIdeas[{idea, detail}], timeline[{time, topic}], plus title,
creator, durationSeconds, language (of the item) and summaryLanguage (of the
summary text). Limits are the page's own.

Tags written from the transcript, the same on every platform: topics[],
format, level, shelfLife, people[{name, role}], resources[{name, kind, time}],
quotes[{text, speaker, time}]. Facts the run saw at the source: creatorId,
creatorUrl, publishedAt, transcriptSource, thumbnailUrl (https only).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, field_validator

State = Literal["queued", "processing", "done", "failed"]
Rating = Literal["watch", "skim", "skip"]
RATINGS = ("watch", "skim", "skip")
Format = Literal[
    "interview",
    "conversation",
    "lecture",
    "tutorial",
    "news",
    "review",
    "commentary",
    "debate",
    "panel",
    "documentary",
    "story",
    "other",
]
Level = Literal["intro", "intermediate", "expert"]
ShelfLife = Literal["evergreen", "time_sensitive"]
PersonRole = Literal["host", "guest", "speaker", "mentioned"]
ResourceKind = Literal["book", "paper", "tool", "product", "website", "other"]
TranscriptSource = Literal[
    "captions_manual", "captions_auto", "publisher", "speech_to_text"
]
FORMATS: tuple[str, ...] = get_args(Format)
LEVELS: tuple[str, ...] = get_args(Level)
SHELF_LIVES: tuple[str, ...] = get_args(ShelfLife)
PERSON_ROLES: tuple[str, ...] = get_args(PersonRole)
RESOURCE_KINDS: tuple[str, ...] = get_args(ResourceKind)
TRANSCRIPT_SOURCES: tuple[str, ...] = get_args(TranscriptSource)

TIMESTAMP = re.compile(r"^(?:\d{1,2}:)?\d{1,2}:\d{2}$")
# A date, or a date and time in UTC or with an offset.
PUBLISHED = re.compile(
    r"^\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2}))?$"
)
HTTPS_URL = re.compile(r"^https://[^\s\x00-\x1f\x7f]+$")
# A thumbnail goes into <img src> on the library page: https only, a host, no
# user info, no quotes, angle brackets or backslashes.
THUMBNAIL_URL = re.compile(
    r"^https://[A-Za-z0-9.-]+(?::\d{1,5})?(?:[/?#][^\s\"'<>\\\x00-\x1f\x7f]*)?$"
)
MAX_THUMBNAIL_URL = 2048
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
    "topic_tag": 40,
    "topics": 6,
    "person": 100,
    "people": 12,
    "resource": 200,
    "resources": 20,
    "quote": 300,
    "quotes": 3,
    "creatorId": 200,
    "creatorUrl": 500,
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


def _lower_choice(v: Any) -> Any:
    """Accept "Guest", "time-sensitive" or "captions auto" for a fixed choice."""
    if isinstance(v, str):
        v = v.strip().lower().replace("-", "_").replace(" ", "_")
        return v or None
    return v


def _lenient(choices: tuple[str, ...], fallback: str | None = None) -> Any:
    """A before-validator for a nice-to-have choice: a value outside the list becomes
    the fallback instead of failing the whole save."""

    def check(v: Any) -> Any:
        v = _lower_choice(v)
        if v is None or (isinstance(v, str) and v in choices):
            return v
        return fallback

    return check


class Person(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str = Field(description="The person's name (up to 100 characters).")
    role: PersonRole | None = Field(
        None,
        description="host, guest, speaker (a talk or panel), or mentioned (talked about, not present).",
    )

    _role = field_validator("role", mode="before")(_lenient(PERSON_ROLES))


class Resource(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str = Field(
        description='What was recommended or cited, with its author if given, for example "Thinking, Fast and Slow (Daniel Kahneman)" (up to 200 characters).'
    )
    kind: ResourceKind | None = Field(
        None, description="book, paper, tool, product, website or other."
    )

    time: str = Field(
        "", description='Where it comes up, as "M:SS" or "H:MM:SS". Empty if unknown.'
    )

    _kind = field_validator("kind", mode="before")(_lenient(RESOURCE_KINDS, "other"))


class Quote(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str = Field(description="The words as said (up to 300 characters).")
    speaker: str = Field("", description="Who said it (up to 100 characters).")
    time: str = Field(
        "", description='Where it is said, as "M:SS" or "H:MM:SS". Empty if unknown.'
    )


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
    topics: list[str] = Field(
        default_factory=list,
        description="3 to 6 subject tags, lowercase, a few words each (up to 40 characters), "
        'such as "llm agents" or "interest rates". Prefer tags already in the library where they fit.',
    )
    format: Format | None = Field(None, description="What kind of piece it is.")
    level: Level | None = Field(
        None, description="How much the audience is expected to know already."
    )
    shelfLife: ShelfLife | None = Field(
        None,
        description="evergreen, or time_sensitive if it is about news, prices, releases or other things that date quickly.",
    )
    people: list[Person] = Field(
        default_factory=list,
        description="Up to 12 people who speak or are discussed at length. Not the channel or show unless a person.",
    )
    resources: list[Resource] = Field(
        default_factory=list,
        description="Up to 20 books, papers, tools, products or sites recommended or cited.",
    )
    quotes: list[Quote] = Field(
        default_factory=list, description="Up to 3 notable lines, said word for word."
    )
    creatorId: str | None = Field(
        None,
        description="The creator's id on the platform as the source gave it: a YouTube channel id "
        "(UC...), a podcast show id, or a feed URL (up to 200 characters).",
    )
    creatorUrl: str | None = Field(
        None, description="An https link to the channel or show."
    )
    publishedAt: str | None = Field(
        None,
        description='When the item came out, as "YYYY-MM-DD" or a full ISO 8601 date and time.',
    )
    transcriptSource: TranscriptSource | None = Field(
        None,
        description="Where the transcript came from: captions_manual, captions_auto, publisher "
        "(a transcript the publisher put out), or speech_to_text.",
    )
    thumbnailUrl: str | None = Field(
        None,
        description="An https link to the item's cover image or thumbnail, as the source gave it. "
        "Only https:// is kept; any other address is dropped and the summary saves without it.",
    )

    @field_validator("rating", mode="before")
    @classmethod
    def _rating(cls, v: Any) -> Any:
        return _lower_choice(v)

    # Tags are extras: one the list does not know is dropped, and the summary still saves.
    _format = field_validator("format", mode="before")(_lenient(FORMATS))
    _level = field_validator("level", mode="before")(_lenient(LEVELS))
    _shelf_life = field_validator("shelfLife", mode="before")(_lenient(SHELF_LIVES))
    _transcript_source = field_validator("transcriptSource", mode="before")(
        _lenient(TRANSCRIPT_SOURCES)
    )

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


def thumbnail_url(value: Any) -> str | None:
    """The value if it is a usable https thumbnail address, else None.

    The one check for every thumbnail, whoever supplies it: a provider's lookup,
    save_summary, or a summary its owner wrote straight to the database. Any
    other scheme (http:, data:, javascript:, ...) means no thumbnail at all.
    """
    if not isinstance(value, str):
        return None
    v = value.strip()
    return v if len(v) <= MAX_THUMBNAIL_URL and THUMBNAIL_URL.match(v) else None


def _choice(value: Any, choices: tuple[str, ...]) -> str | None:
    v = _lower_choice(value)
    return v if isinstance(v, str) and v in choices else None


def _time(value: Any) -> str:
    t = value.strip() if isinstance(value, str) else ""
    return t if TIMESTAMP.match(t) else ""


def language_tag(value: Any) -> str | None:
    """The value if it is a usable language tag, else None."""
    return (
        value
        if isinstance(value, str) and LANGUAGE.match(value) and len(value) <= 35
        else None
    )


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

    def collect(
        key: str, build: Callable[[Any, list[str]], Any], unique: bool = False
    ) -> list[Any]:
        """Build up to LIMITS[key] items from the list at raw[key], skipping blanks
        (build returns None), and repeats when unique. Only kept items report cut fields."""
        value = raw.get(key)
        if not isinstance(value, list):
            return []
        items: list[Any] = []
        for row in value[: LIMITS[key] * 4]:  # bounds the work on a huge list
            row_cut: list[str] = []
            item = build(row, row_cut)
            if item is None or (unique and item in items):
                continue
            if len(items) == LIMITS[key]:
                cut.append(key)
                break
            items.append(item)
            cut.extend(c for c in row_cut if c not in cut)
        else:
            if len(value) > LIMITS[key] * 4:  # rows left unread
                cut.append(key)
        return items

    def obj(row: Any) -> dict[str, Any]:
        return row if isinstance(row, dict) else {}

    def timeline_row(row: Any, c: list[str]) -> dict[str, str] | None:
        row = obj(row)
        topic = _text(row.get("topic"), LIMITS["topic"], c, "timeline.topic")
        return {"time": _time(row.get("time")), "topic": topic} if topic else None

    def key_idea(row: Any, c: list[str]) -> dict[str, str] | None:
        row = obj(row)
        idea = _text(row.get("idea"), LIMITS["idea"], c, "keyIdeas.idea")
        detail = _text(row.get("detail"), LIMITS["detail"], c, "keyIdeas.detail")
        return {"idea": idea, "detail": detail} if idea or detail else None

    def flag(v: Any, c: list[str]) -> str | None:
        return _text(v, LIMITS["flag"], c, "flags") or None

    def topic_tag(v: Any, c: list[str]) -> str | None:
        return (
            " ".join(_text(v, LIMITS["topic_tag"], c, "topics").lower().split()) or None
        )

    def person(row: Any, c: list[str]) -> dict[str, Any] | None:
        row = obj(row)
        name = _text(row.get("name"), LIMITS["person"], c, "people.name")
        if not name:
            return None
        return {"name": name, "role": _choice(row.get("role"), PERSON_ROLES)}

    def resource(row: Any, c: list[str]) -> dict[str, Any] | None:
        row = obj(row)
        name = _text(row.get("name"), LIMITS["resource"], c, "resources.name")
        if not name:
            return None
        return {
            "name": name,
            "kind": _choice(row.get("kind"), RESOURCE_KINDS),
            "time": _time(row.get("time")),
        }

    def quote(row: Any, c: list[str]) -> dict[str, str] | None:
        row = obj(row)
        text = _text(row.get("text"), LIMITS["quote"], c, "quotes.text")
        if not text:
            return None
        return {
            "text": text,
            "speaker": _text(row.get("speaker"), LIMITS["person"], c, "quotes.speaker"),
            "time": _time(row.get("time")),
        }

    timeline = collect("timeline", timeline_row)
    key_ideas = collect("keyIdeas", key_idea)
    flags = collect("flags", flag)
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

    topics = collect("topics", topic_tag, unique=True)
    people = collect("people", person)
    resources = collect("resources", resource)
    quotes = collect("quotes", quote)

    published = raw.get("publishedAt")
    published = published.strip() if isinstance(published, str) else ""
    creator_url = raw.get("creatorUrl")
    creator_url = creator_url.strip() if isinstance(creator_url, str) else ""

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
        "topics": topics,
        "format": _choice(raw.get("format"), FORMATS),
        "level": _choice(raw.get("level"), LEVELS),
        "shelfLife": _choice(raw.get("shelfLife"), SHELF_LIVES),
        "people": people,
        "resources": resources,
        "quotes": quotes,
        "creatorId": _text(raw.get("creatorId"), LIMITS["creatorId"], cut, "creatorId")
        or None,
        "creatorUrl": creator_url
        if HTTPS_URL.match(creator_url) and len(creator_url) <= LIMITS["creatorUrl"]
        else None,
        "publishedAt": published if PUBLISHED.match(published) else None,
        "transcriptSource": _choice(raw.get("transcriptSource"), TRANSCRIPT_SOURCES),
        "thumbnailUrl": thumbnail_url(raw.get("thumbnailUrl")),
    }
    return summary, sorted(set(cut))


def one_line(text: str, limit: int) -> str:
    """Collapse to a single line and cap. For the stored failure reason."""
    return re.sub(r"\s+", " ", _CONTROL.sub(" ", text)).strip()[:limit].strip()


# ------------------------------------------------------------------ output


class ItemOut(BaseModel):
    item_id: str | None = Field(
        description="Server id of the item. Null if the item is not in your library or queue yet."
    )
    platform: str
    platform_id: str
    url: str = Field(description="Canonical link to the item.")
    media_type: Literal["video", "audio"]
    title: str | None = None
    creator: str | None = Field(None, description="Channel or show.")
    duration_seconds: int | None = None
    language: str | None = None
    creator_id: str | None = Field(
        None,
        description="The creator's id on this platform: a channel id, a show id, or a feed URL.",
    )
    creator_url: str | None = Field(None, description="Link to the channel or show.")
    published_at: str | None = Field(
        None, description="When the item came out (ISO 8601)."
    )
    source_category: str | None = Field(
        None, description="The platform's own category or genre."
    )
    thumbnail_url: str | None = Field(
        None, description="An https link to the item's thumbnail or cover image."
    )


class EntryOut(BaseModel):
    item: ItemOut
    state: State
    origin: str = Field(description="Where the item was added: page, or skill:<name>.")
    error: str | None = Field(None, description="One-line reason when state is failed.")
    attempts: int = Field(description="How many times the entry has been claimed.")
    has_summary: bool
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
    topics: list[str] = Field(default_factory=list)
    format: Format | None = None
    level: Level | None = None
    shelfLife: ShelfLife | None = None
    people: list[Person] = Field(default_factory=list)
    resources: list[Resource] = Field(default_factory=list)
    quotes: list[Quote] = Field(default_factory=list)
    creatorId: str | None = None
    creatorUrl: str | None = None
    publishedAt: str | None = None
    transcriptSource: TranscriptSource | None = None
    thumbnailUrl: str | None = None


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


class EnqueueResult(BaseModel):
    outcome: Literal[
        "queued",
        "requeued",
        "already_queued",
        "already_processing",
        "already_done",
    ]
    entry: EntryOut


class FeedEpisodeOut(BaseModel):
    link: str = Field(
        description="The episode's link (<feed URL>#guid=<guid>): pass it to enqueue or resolve_link."
    )
    guid: str
    title: str | None = None
    published_at: str | None = Field(None, description="ISO 8601.")
    duration_seconds: int | None = None
    audio_url: str | None = Field(None, description="The episode's audio file.")
    has_transcript: bool = Field(
        description="True when the feed publishes a transcript for this episode."
    )


class FeedEpisodesResult(BaseModel):
    feed_url: str = Field(description="The feed URL, normalised.")
    title: str | None = Field(None, description="The show's name.")
    author: str | None = None
    language: str | None = None
    show_url: str | None = Field(None, description="The show's own web page.")
    total: int = Field(description="Number of episodes in the feed.")
    episodes: list[FeedEpisodeOut] = Field(
        description="Newest first, at most limit of them."
    )


class QueueResult(BaseModel):
    entries: list[EntryOut]
    has_more: bool


class ClaimResult(BaseModel):
    entry: EntryOut | None = Field(
        description="The claimed entry, or null when nothing is waiting."
    )


class SaveResult(BaseModel):
    entry: EntryOut
    truncated: list[str] = Field(
        description="Fields that were longer than the limit and were cut."
    )


class FailResult(BaseModel):
    entry: EntryOut


class LibraryRow(BaseModel):
    item: ItemOut
    state: State
    origin: str
    rating: Rating | None = None
    bottom_line: str = ""
    format: Format | None = None
    topics: list[str] = Field(default_factory=list)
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
    item_id: str | None = Field(
        description="Id of the deleted item. Null when nothing was deleted."
    )


class SettingsOut(BaseModel):
    summary_language: str = Field(description="Language your summaries are written in.")
    page_url: str | None = Field(description="Address of your library page, if set.")


# ------------------------------------------------------------------ device tokens

DEVICE_TOKEN = re.compile(r"^ptd_[A-Za-z0-9_-]{43}$")


class DeviceTokenOut(BaseModel):
    token_id: str
    name: str
    created_at: str
    last_used_at: str | None = Field(
        description="When the watcher last checked in with it. Null if never."
    )
    revoked_at: str | None = Field(description="When it was revoked. Null if live.")


class DeviceTokenCreated(BaseModel):
    token: str = Field(
        description="The secret, shown only this once. It can read only how many of your "
        "items are waiting. Store it on the device; never show it in chat."
    )
    device_token: DeviceTokenOut


class DeviceTokenList(BaseModel):
    tokens: list[DeviceTokenOut]


class DeviceTokenRevoked(BaseModel):
    revoked: bool = Field(description="False if no token of yours has that id.")
    device_token: DeviceTokenOut | None = None


# ------------------------------------------------------------------ the library view


class WatcherOut(BaseModel):
    name: str = Field(description="The computer's name, as given to its device token.")
    last_seen_at: str = Field(
        description="When that computer's queue watcher last asked the server."
    )


class LibraryView(BaseModel):
    library: LibraryResult = Field(description="The first page of your library.")
    queue: QueueResult = Field(
        description="Your entries that are queued, processing or failed."
    )
    watcher: WatcherOut | None = Field(
        description="The queue watcher that asked most recently, or null if none has."
    )
