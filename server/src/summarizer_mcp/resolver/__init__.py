from .base import (
    ItemMetadata,
    ItemNotFound,
    LinkMatch,
    Provider,
    Registry,
    ResolveError,
    parse_link,
)
from .planned import (
    ApplePodcastsProvider,
    BilibiliProvider,
    SpotifyProvider,
    XiaoyuzhouProvider,
)
from .youtube import YouTubeProvider


def default_registry() -> Registry:
    return Registry(
        [
            YouTubeProvider(),
            ApplePodcastsProvider(),
            XiaoyuzhouProvider(),
            BilibiliProvider(),
            SpotifyProvider(),
        ]
    )


__all__ = [
    "ItemMetadata",
    "ItemNotFound",
    "LinkMatch",
    "Provider",
    "Registry",
    "ResolveError",
    "default_registry",
    "parse_link",
    "YouTubeProvider",
]
