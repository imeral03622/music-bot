import asyncio
import re
import time
from urllib.parse import urlparse

import aiohttp

from config import SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET, SPOTIFY_MARKET

SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"

SPOTIFY_API_URL = "https://api.spotify.com/v1"

SPOTIFY_TRACK_URL_PATTERN = re.compile(
    r"^[A-Za-z0-9]{22}$"
)

SPOTIFY_PLAYLIST_URL_PATTERN = re.compile(
    r"^[A-Za-z0-9]{22}$"
)

HTTP_TIMEOUT = aiohttp.ClientTimeout(
    total=15
)


class SpotifyServiceError(Exception):
    """Base exception for Spotify service errors."""


class SpotifyAuthenticationError(SpotifyServiceError):
    """Raised when Spotify authentication fails."""


class SpotifyTrackNotFoundError(SpotifyServiceError):
    """Raised when the requested Spotify track cannot be found."""


class SpotifyAPIError(SpotifyServiceError):
    """Raised when Spotify API returns an unexpected response."""


class SpotifyPlaylistNotFoundError(SpotifyServiceError):
    """Raised when the requested Spotify playlist cannot be found."""


class SpotifyPlaylistAccessError(SpotifyAPIError):
    """Raised when Spotify denies access to playlist contents."""


_access_token = None
_token_expires_at = 0

_token_lock = asyncio.Lock()


def is_spotify_track_url(url: str) -> bool:
    """
    Check whether the supplied URL points to a single Spotify track.

    Supported examples:

    https://open.spotify.com/track/xxxxxxxxxxxxxxxxxxxxxx

    https://open.spotify.com/track/xxxxxxxxxxxxxxxxxxxxxx?si=...

    Spotify playlist, album, artist and other URLs are not supported.
    """

    try:
        parsed_url = urlparse(url)

        hostname = (
            parsed_url.hostname or ""
        ).lower()

        if hostname not in (
            "open.spotify.com",
            "www.open.spotify.com"
        ):
            return False

        path_parts = [
            part
            for part in parsed_url.path.split("/")
            if part
        ]

        if len(path_parts) != 2:
            return False

        content_type, spotify_id = path_parts

        if content_type != "track":
            return False

        return bool(
            SPOTIFY_TRACK_URL_PATTERN.fullmatch(
                spotify_id
            )
        )

    except (TypeError, ValueError):
        return False


async def _get_access_token() -> str:
    """
    Obtain Spotify API access token.

    The token is cached until shortly before expiration.
    """

    global _access_token
    global _token_expires_at

    if not SPOTIFY_CLIENT_ID or not SPOTIFY_CLIENT_SECRET:
        raise SpotifyAuthenticationError(
            "Spotify API credentials are not configured"
        )

    if (
        _access_token
        and time.monotonic() < _token_expires_at
    ):
        return _access_token

    async with _token_lock:

        if (
            _access_token
            and time.monotonic() < _token_expires_at
        ):
            return _access_token

        try:

            async with aiohttp.ClientSession(
                timeout=HTTP_TIMEOUT
            ) as session, session.post(
                SPOTIFY_TOKEN_URL,
                auth=aiohttp.BasicAuth(
                    SPOTIFY_CLIENT_ID,
                    SPOTIFY_CLIENT_SECRET
                ),
                data={
                    "grant_type": "client_credentials"
                }
            ) as response:

                if response.status != 200:

                    response_text = await response.text()

                    raise SpotifyAuthenticationError(
                        f"Spotify authentication failed: "
                        f"{response.status} - {response_text}"
                    )

                data = await response.json()

                access_token = data.get(
                    "access_token"
                )

                expires_in = data.get(
                    "expires_in",
                    3600
                )

                if not access_token:
                    raise SpotifyAuthenticationError(
                        "Spotify did not return an access token"
                    )

                _access_token = access_token

                _token_expires_at = (
                    time.monotonic()
                    + int(expires_in)
                    - 60
                )

                return _access_token

        except SpotifyServiceError:
            raise

        except Exception as error:
            raise SpotifyAuthenticationError(
                f"Unable to authenticate with Spotify: {error}"
            ) from error


async def get_spotify_track_query(url: str) -> str:
    """
    Extract Spotify track metadata and build a text search query.

    Returns:

    Artist 1, Artist 2 - Track title
    """

    if not is_spotify_track_url(url):
        raise SpotifyTrackNotFoundError(
            "Invalid Spotify track URL"
        )

    parsed_url = urlparse(url)

    spotify_id = parsed_url.path.rstrip("/").split("/")[-1]

    access_token = await _get_access_token()

    request_url = (
        f"{SPOTIFY_API_URL}/tracks/{spotify_id}"
    )

    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    params = {
        "market": SPOTIFY_MARKET
    }

    try:

        async with aiohttp.ClientSession(
            timeout=HTTP_TIMEOUT
        ) as session, session.get(
            request_url,
            headers=headers,
            params=params
        ) as response:

            if response.status == 404:
                raise SpotifyTrackNotFoundError(
                    "Spotify track was not found"
                )

            if response.status == 401:

                global _access_token
                global _token_expires_at

                _access_token = None
                _token_expires_at = 0

                raise SpotifyAuthenticationError(
                    "Spotify access token was rejected"
                )

            if response.status == 429:

                retry_after = response.headers.get(
                    "Retry-After",
                    "unknown"
                )

                raise SpotifyAPIError(
                    f"Spotify rate limit exceeded. "
                    f"Retry after: {retry_after}"
                )

            if response.status != 200:

                response_text = await response.text()

                raise SpotifyAPIError(
                    f"Spotify API error: "
                    f"{response.status} - {response_text}"
                )

            data = await response.json()

    except SpotifyServiceError:
        raise

    except Exception as error:
        raise SpotifyAPIError(
            f"Unable to retrieve Spotify track: {error}"
        ) from error

    title = data.get("name")

    artists = data.get(
        "artists",
        []
    )

    artist_names = [
        artist.get("name")
        for artist in artists
        if artist.get("name")
    ]

    if not title or not artist_names:
        raise SpotifyTrackNotFoundError(
            "Spotify track metadata is incomplete"
        )

    artist_string = ", ".join(
        artist_names
    )

    search_query = (
        f"{artist_string} - {title}"
    )

    print(
        f"Spotify track resolved: {search_query}"
    )

    return search_query


def is_spotify_playlist_url(url: str) -> bool:
    """
    Check whether the supplied URL points to a Spotify playlist.

    Supported examples:

    https://open.spotify.com/playlist/xxxxxxxxxxxxxxxxxxxxxx

    https://open.spotify.com/playlist/xxxxxxxxxxxxxxxxxxxxxx?si=...

    https://open.spotify.com/intl-ru/playlist/xxxxxxxxxxxxxxxxxxxxxx
    """

    try:
        parsed_url = urlparse(url)

        hostname = (
            parsed_url.hostname or ""
        ).lower()

        if hostname not in (
            "open.spotify.com",
            "www.open.spotify.com"
        ):
            return False

        path_parts = [
            part
            for part in parsed_url.path.split("/")
            if part
        ]

        if (
            path_parts
            and path_parts[0].startswith("intl-")
        ):
            path_parts.pop(0)

        if len(path_parts) != 2:
            return False

        content_type, spotify_id = path_parts

        if content_type != "playlist":
            return False

        return bool(
            SPOTIFY_PLAYLIST_URL_PATTERN.fullmatch(
                spotify_id
            )
        )

    except (AttributeError, TypeError, ValueError):
        return False


def get_spotify_playlist_id(url: str) -> str:
    """
    Extract Spotify playlist ID from its URL.
    """

    if not is_spotify_playlist_url(url):
        raise SpotifyPlaylistNotFoundError(
            "Invalid Spotify playlist URL"
        )

    parsed_url = urlparse(url)

    path_parts = [
        part
        for part in parsed_url.path.split("/")
        if part
    ]

    if (
        path_parts
        and path_parts[0].startswith("intl-")
    ):
        path_parts.pop(0)

    return path_parts[1]


async def get_spotify_playlist_tracks(
    url: str,
    sort_order: str = "default"
) -> dict:
    """
    Retrieve all available tracks from a Spotify playlist.

    Supported sorting:

    default:
        Preserve original Spotify playlist order.

    added_desc:
        Sort from newest added tracks to oldest.

    added_asc:
        Sort from oldest added tracks to newest.

    Returns:

    {
        "playlist_id": str,
        "total": int,
        "tracks": [
            {
                "id": str,
                "name": str,
                "artists": list[str],
                "added_at": str | None,
                "spotify_url": str
            }
        ]
    }
    """

    if sort_order not in (
        "default",
        "added_desc",
        "added_asc"
    ):
        raise ValueError(
            f"Unsupported playlist sort order: {sort_order}"
        )

    playlist_id = get_spotify_playlist_id(url)

    access_token = await _get_access_token()

    request_url = (
        f"{SPOTIFY_API_URL}/playlists/"
        f"{playlist_id}/items"
    )

    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    params = {
        "limit": 50,
        "offset": 0
    }

    tracks = []
    total = 0

    try:

        async with aiohttp.ClientSession(
            timeout=HTTP_TIMEOUT
        ) as session:

            while True:

                async with session.get(
                    request_url,
                    headers=headers,
                    params=params
                ) as response:

                    if response.status == 401:

                        global _access_token
                        global _token_expires_at

                        _access_token = None
                        _token_expires_at = 0

                        raise SpotifyAuthenticationError(
                            "Spotify access token was rejected"
                        )

                    if response.status == 403:

                        response_text = await response.text()

                        raise SpotifyPlaylistAccessError(
                            "Spotify denied access to playlist contents. "
                            "The API may restrict access to playlists "
                            "that are not owned by the authenticated user "
                            "or shared with them. "
                            f"Spotify response: {response_text}"
                        )

                    if response.status == 404:

                        raise SpotifyPlaylistNotFoundError(
                            "Spotify playlist was not found"
                        )

                    if response.status == 429:

                        retry_after = response.headers.get(
                            "Retry-After",
                            "unknown"
                        )

                        raise SpotifyAPIError(
                            "Spotify rate limit exceeded. "
                            f"Retry after: {retry_after}"
                        )

                    if response.status != 200:

                        response_text = await response.text()

                        raise SpotifyAPIError(
                            f"Spotify API error: "
                            f"{response.status} - {response_text}"
                        )

                    data = await response.json()

                page_items = data.get(
                    "items",
                    []
                )

                total = data.get(
                    "total",
                    total
                )

                if not isinstance(page_items, list):
                    raise SpotifyAPIError(
                        "Spotify returned an invalid playlist response"
                    )

                for playlist_item in page_items:

                    if not isinstance(playlist_item, dict):
                        continue

                    item = playlist_item.get("item")

                    if not isinstance(item, dict):
                        continue

                    if item.get("type") != "track":
                        continue

                    if item.get("is_local", False):
                        continue

                    track_id = item.get("id")
                    track_name = item.get("name")

                    artists = item.get(
                        "artists",
                        []
                    )

                    artist_names = [
                        artist.get("name")
                        for artist in artists
                        if isinstance(artist, dict)
                        and artist.get("name")
                    ]

                    if (
                        not track_id
                        or not track_name
                        or not artist_names
                    ):
                        continue

                    external_urls = item.get(
                        "external_urls",
                        {}
                    )

                    spotify_url = external_urls.get(
                        "spotify"
                    )

                    if not spotify_url:
                        spotify_url = (
                            f"https://open.spotify.com/track/{track_id}"
                        )

                    tracks.append({
                        "id": track_id,
                        "name": track_name,
                        "artists": artist_names,
                        "added_at": playlist_item.get("added_at"),
                        "spotify_url": spotify_url
                    })

                if not page_items:
                    break

                params["offset"] += len(page_items)

                if params["offset"] >= total:
                    break

        if sort_order in (
            "added_desc",
            "added_asc"
        ):

            dated_tracks = [
                track
                for track in tracks
                if track["added_at"]
            ]

            undated_tracks = [
                track
                for track in tracks
                if not track["added_at"]
            ]

            dated_tracks.sort(
                key=lambda track: track["added_at"],
                reverse=(sort_order == "added_desc")
            )

            tracks = (
                dated_tracks
                + undated_tracks
            )

        print(
            f"Spotify playlist resolved: "
            f"{playlist_id}, "
            f"{len(tracks)} tracks"
        )

        return {
            "playlist_id": playlist_id,
            "total": total,
            "tracks": tracks
        }

    except SpotifyServiceError:
        raise

    except Exception as error:

        raise SpotifyAPIError(
            f"Unable to retrieve Spotify playlist: {error}"
        ) from error