from .base import (
    ItemMetadata,
    ItemNotFound,
    LinkMatch,
    Provider,
    Registry,
    ResolveError,
    parse_link,
)
from .feed import PodcastFeedProvider
from .netguard import Resolver, system_resolve
from .planned import (
    ApplePodcastsProvider,
    BilibiliProvider,
    SpotifyProvider,
    XiaoyuzhouProvider,
)
from .youtube import YouTubeProvider


def default_registry(resolve_host: Resolver = system_resolve) -> Registry:
    """resolve_host looks up host names for feed fetches; tests swap it for a stub."""
    return Registry(
        [
            YouTubeProvider(),
            ApplePodcastsProvider(),
            XiaoyuzhouProvider(),
            BilibiliProvider(),
            SpotifyProvider(),
            # Last: it matches any audio file link and any link with #guid=.
            PodcastFeedProvider(resolve_host),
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
    "PodcastFeedProvider",
    "YouTubeProvider",
]
