from .apple import ApplePodcastsProvider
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
    BilibiliProvider,
    SpotifyProvider,
    XiaoyuzhouProvider,
)
from .youtube import YouTubeProvider


def default_registry(resolve_host: Resolver = system_resolve) -> Registry:
    """resolve_host looks up host names for feed fetches; tests swap it for a stub."""
    feeds = PodcastFeedProvider(resolve_host)
    return Registry(
        [
            YouTubeProvider(),
            # Reads the feed through the same provider, so an Apple link becomes the feed's item.
            ApplePodcastsProvider(feeds),
            XiaoyuzhouProvider(),
            BilibiliProvider(),
            SpotifyProvider(),
            # Last: it matches any audio file link and any link with #guid=.
            feeds,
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
    "ApplePodcastsProvider",
    "PodcastFeedProvider",
    "YouTubeProvider",
]
