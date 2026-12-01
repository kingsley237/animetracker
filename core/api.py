"""
Miroku — AniList GraphQL API Client
Fetches full anime data: covers, banners, synopsis, studios, trailers, airing schedule.
"""
import requests
import time
import threading
from typing import Optional, List, Dict, Any, Union
from collections import OrderedDict
from datetime import datetime


ANILIST_URL = "https://graphql.anilist.co"
CACHE_MAX_SIZE = 200
_cache: OrderedDict[str, Any] = OrderedDict()
_cache_lock = threading.Lock()


# ─── Cache helpers ────────────────────────────────────────────────────────────

def _cache_put(key: str, value: Any):
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
        _cache[key] = value
        if len(_cache) > CACHE_MAX_SIZE:
            _cache.popitem(last=False)


def _cache_get(key: str) -> Optional[Any]:
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    return None


def _cache_clear():
    with _cache_lock:
        _cache.clear()


# ─── GraphQL fragments ────────────────────────────────────────────────────────

MEDIA_FIELDS = """
    id
    title { romaji english native }
    coverImage { extraLarge large medium color }
    bannerImage
    description(asHtml: false)
    status
    episodes
    season
    seasonYear
    averageScore
    popularity
    genres
    studios(isMain: true) { nodes { name } }
    startDate { year month day }
    endDate { year month day }
    nextAiringEpisode { airingAt episode timeUntilAiring }
    trailer { id site }
    format
    source
    hashtag
    siteUrl
    characters(sort: ROLE, perPage: 10) {
        nodes { name { first last } image { medium } }
    }
"""

MEDIA_FIELDS_SLIM = """
    id
    title { romaji english }
    coverImage { large medium color }
    bannerImage
    status
    episodes
    season
    seasonYear
    averageScore
    popularity
    genres
    studios(isMain: true) { nodes { name } }
    startDate { year month day }
    nextAiringEpisode { airingAt episode }
"""


_recent: Dict[str, tuple] = {}          # (query, variables) -> (time, data): identical asks within 2 min
_recent_lock = threading.Lock()
_RECENT_TTL = 120


def _post(query: str, variables: Dict, timeout: int = 10, retries: int = 3) -> Optional[Dict]:
    """Every AniList request goes through the shared traffic controller
    (core.anilist_gate): spaced out, interactive first, one shared back-off."""
    import json as _json
    from core import anilist_gate
    key = query + "|" + _json.dumps(variables, sort_keys=True, default=str)
    now = time.time()
    with _recent_lock:
        hit = _recent.get(key)
        if hit and now - hit[0] < _RECENT_TTL:
            import copy
            return copy.deepcopy(hit[1])
    backoff = 1.5
    limited = 0
    attempt = 0
    while attempt < retries:
        if not anilist_gate.acquire():
            return None                      # AniList asked us to wait longer than a click should
        try:
            resp = requests.post(
                ANILIST_URL,
                json={"query": query, "variables": variables},
                headers={"Content-Type": "application/json", "Accept": "application/json"},
                timeout=timeout,
            )
            anilist_gate.report(resp.status_code, resp.headers)
            if resp.status_code == 429:
                limited += 1                 # the controller now holds everyone back once
                if limited > 4:
                    return None
                continue                     # a 429 doesn't use up a retry
            resp.raise_for_status()
            data = resp.json()
            if data.get("data") is not None:
                import copy
                with _recent_lock:
                    _recent[key] = (time.time(), copy.deepcopy(data["data"]))
                    if len(_recent) > 300:
                        for k in sorted(_recent, key=lambda k: _recent[k][0])[:100]:
                            _recent.pop(k, None)
            # GraphQL allows partial success: a response can carry both
            # "data" (with nulls for the failed fields/aliases) and "errors"
            # at once. Treating any "errors" key as total failure discarded
            # perfectly good data for the OTHER ids in a batched query
            # (refresh_airing_data batches 5 at a time) - if one alias
            # errored, none of the 5 got refreshed, ever, silently. Only
            # bail out if there's no usable data at all.
            if data.get("data") is not None:
                return data["data"]
            if "errors" in data:
                return None
            return data.get("data")
        except requests.Timeout:
            if attempt < retries - 1:
                time.sleep(backoff * (2 ** attempt))
        except requests.HTTPError as e:
            if e.response.status_code >= 500 and attempt < retries - 1:
                time.sleep(backoff * (2 ** attempt))
            else:
                break
        except Exception:
            if attempt < retries - 1:
                time.sleep(backoff * (2 ** attempt))
        attempt += 1
    return None


# ─── Public API ───────────────────────────────────────────────────────────────

def search_anime(query: str, page: int = 1, per_page: int = 10) -> List[Dict]:
    """Full-text search against AniList."""
    cache_key = f"search:{query}:{page}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    gql = f"""
    query ($search: String, $page: Int, $perPage: Int) {{
        Page(page: $page, perPage: $perPage) {{
            media(search: $search, type: ANIME, isAdult: false) {{
                {MEDIA_FIELDS_SLIM}
            }}
        }}
    }}
    """
    data = _post(gql, {"search": query, "page": page, "perPage": per_page})
    result = data["Page"]["media"] if data else []
    _cache_put(cache_key, result)
    return result


def get_anime_by_id(anilist_id: int) -> Optional[Dict]:
    """Fetch full anime details by AniList ID."""
    cache_key = f"id:{anilist_id}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    gql = f"""
    query ($id: Int) {{
        Media(id: $id, type: ANIME) {{
            {MEDIA_FIELDS}
        }}
    }}
    """
    data = _post(gql, {"id": anilist_id})
    result = data.get("Media") if data else None
    if result:
        _cache_put(cache_key, result)
    return result


def get_anime_by_name(name: str, fuzzy: bool = True) -> Optional[Dict]:
    """Search by name and return best match with full data."""
    cache_key = f"name:{name.lower()}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    gql = f"""
    query ($search: String) {{
        Page(page: 1, perPage: 5) {{
            media(search: $search, type: ANIME, isAdult: false) {{
                {MEDIA_FIELDS}
            }}
        }}
    }}
    """
    data = _post(gql, {"search": name})
    if not data:
        return None
    media_list = data.get("Page", {}).get("media", [])
    if not media_list:
        return None

    # Pick best match: exact title match preferred
    best = media_list[0]
    name_lower = name.lower()
    for m in media_list:
        romaji = (m["title"].get("romaji") or "").lower()
        english = (m["title"].get("english") or "").lower()
        if romaji == name_lower or english == name_lower:
            best = m
            break

    _cache_put(cache_key, best)
    _cache_put(f"id:{best['id']}", best)
    return best


def get_seasonal_anime(
    season: str,
    year: int,
    sort: str = "SCORE_DESC",
    genre: Optional[str] = None,
    page: int = 1,
    per_page: int = 30,
) -> List[Dict]:
    """Fetch seasonal chart with optional genre filter."""
    cache_key = f"season:{season}:{year}:{sort}:{genre}:{page}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    genre_filter = f'genre: "{genre}",' if genre else ""
    gql = f"""
    query ($season: MediaSeason, $year: Int, $page: Int, $perPage: Int, $sort: [MediaSort]) {{
        Page(page: $page, perPage: $perPage) {{
            media(
                season: $season,
                seasonYear: $year,
                {genre_filter}
                type: ANIME,
                isAdult: false,
                format_in: [TV, TV_SHORT, ONA, MOVIE],
                sort: $sort
            ) {{
                {MEDIA_FIELDS_SLIM}
            }}
        }}
    }}
    """
    data = _post(gql, {
        "season": season.upper(),
        "year": year,
        "page": page,
        "perPage": per_page,
        "sort": sort.upper().split(","),
    })
    result = data["Page"]["media"] if data else []
    # Filter junk
    result = [
        m for m in result
        if m.get("popularity", 0) >= 200
        and "Hentai" not in m.get("genres", [])
    ]
    _cache_put(cache_key, result)
    return result


def get_current_season() -> tuple[str, int]:
    now = datetime.now()
    month = now.month
    year = now.year
    if month in (12, 1, 2):
        return "WINTER", year if month != 12 else year + 1
    elif month in (3, 4, 5):
        return "SPRING", year
    elif month in (6, 7, 8):
        return "SUMMER", year
    else:
        return "FALL", year


def get_next_season() -> tuple[str, int]:
    season, year = get_current_season()
    order = ["WINTER", "SPRING", "SUMMER", "FALL"]
    idx = order.index(season)
    next_idx = (idx + 1) % 4
    next_year = year + 1 if next_idx == 0 else year
    return order[next_idx], next_year


def get_trending_anime(page: int = 1, per_page: int = 20) -> List[Dict]:
    cache_key = f"trending:{page}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    gql = f"""
    query ($page: Int, $perPage: Int) {{
        Page(page: $page, perPage: $perPage) {{
            media(
                type: ANIME, isAdult: false, sort: TRENDING_DESC,
                format_in: [TV, TV_SHORT, ONA, MOVIE]
            ) {{
                {MEDIA_FIELDS_SLIM}
            }}
        }}
    }}
    """
    data = _post(gql, {"page": page, "perPage": per_page})
    result = data["Page"]["media"] if data else []
    _cache_put(cache_key, result)
    return result


def get_upcoming_anime(page: int = 1, per_page: int = 20) -> List[Dict]:
    cache_key = f"upcoming:{page}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    gql = f"""
    query ($page: Int, $perPage: Int) {{
        Page(page: $page, perPage: $perPage) {{
            media(
                type: ANIME, isAdult: false, status: NOT_YET_RELEASED,
                sort: POPULARITY_DESC,
                format_in: [TV, TV_SHORT, ONA, MOVIE]
            ) {{
                {MEDIA_FIELDS_SLIM}
            }}
        }}
    }}
    """
    data = _post(gql, {"page": page, "perPage": per_page})
    result = data["Page"]["media"] if data else []
    _cache_put(cache_key, result)
    return result


def refresh_airing_data(anilist_ids: List[int]) -> Dict[int, Optional[Dict]]:
    from core import anilist_gate
    with anilist_gate.background():
        return _refresh_airing_data(anilist_ids)


def _refresh_airing_data(anilist_ids: List[int]) -> Dict[int, Optional[Dict]]:
    """Batch-refresh airing data for a list of AniList IDs."""
    if not anilist_ids:
        return {}

    BATCH = 5
    results: Dict[int, Optional[Dict]] = {}

    for i in range(0, len(anilist_ids), BATCH):
        batch = anilist_ids[i:i + BATCH]
        parts = []
        variables: Dict[str, Any] = {}
        for j, aid in enumerate(batch):
            parts.append(f"""
                a{j}: Media(id: $id{j}, type: ANIME) {{
                    id
                    status
                    episodes
                    nextAiringEpisode {{ airingAt episode timeUntilAiring }}
                    averageScore
                }}
            """)
            variables[f"id{j}"] = aid

        var_decls = ", ".join(f"$id{j}: Int" for j in range(len(batch)))
        gql = f"query ({var_decls}) {{ {''.join(parts)} }}"
        data = _post(gql, variables, timeout=15)
        if data:
            for j, aid in enumerate(batch):
                media = data.get(f"a{j}")
                results[aid] = media
                if media:
                    _cache_put(f"id:{aid}", {**(_cache_get(f"id:{aid}") or {}), **media})
        else:
            for aid in batch:
                results[aid] = None

    return results


SEQUEL_FORMATS = {"TV", "TV_SHORT", "ONA", "MOVIE"}

_SEQUEL_NODE_FIELDS = """
    id
    title { romaji english }
    format
    status
    episodes
    season
    seasonYear
    startDate { year month day }
    endDate { year month day }
    nextAiringEpisode { airingAt episode timeUntilAiring }
    coverImage { large medium color }
    bannerImage
    trailer { id site }
    averageScore
    popularity
    genres
    studios(isMain: true) { nodes { name } }
    description(asHtml: false)
"""


def get_sequels(anilist_ids: List[int], batch: int = 8) -> Dict[int, List[Dict]]:
    from core import anilist_gate
    with anilist_gate.background():
        return _get_sequels(anilist_ids, batch)


def _get_sequels(anilist_ids: List[int], batch: int = 8) -> Dict[int, List[Dict]]:
    """Return {prequel_anilist_id: [sequel media, ...]} for the given ids.

    Only direct SEQUEL relations in watchable formats (TV / TV short / ONA /
    movie) are returned - specials, music videos and side stories are noise
    for a "new season is here" alert. Ids whose request failed are omitted,
    so callers can tell "no sequel" ([]) apart from "unknown" (missing key).
    """
    results: Dict[int, List[Dict]] = {}
    ids = [int(a) for a in anilist_ids if a]
    for i in range(0, len(ids), batch):
        chunk = ids[i:i + batch]
        parts = []
        variables: Dict[str, Any] = {}
        for j, aid in enumerate(chunk):
            parts.append(f"""
                a{j}: Media(id: $id{j}, type: ANIME) {{
                    id
                    relations {{
                        edges {{
                            relationType
                            node {{ type {_SEQUEL_NODE_FIELDS} }}
                        }}
                    }}
                }}
            """)
            variables[f"id{j}"] = aid
        var_decls = ", ".join(f"$id{j}: Int" for j in range(len(chunk)))
        gql = f"query ({var_decls}) {{ {''.join(parts)} }}"
        data = _post(gql, variables, timeout=15)
        if not data:
            continue
        for j, aid in enumerate(chunk):
            media = data.get(f"a{j}")
            if media is None:
                continue
            sequels = []
            for edge in ((media.get("relations") or {}).get("edges") or []):
                node = edge.get("node") or {}
                if edge.get("relationType") != "SEQUEL":
                    continue
                if node.get("type") not in (None, "ANIME"):
                    continue
                if (node.get("format") or "") not in SEQUEL_FORMATS:
                    continue
                sequels.append(node)
            results[aid] = sequels
    return results


_METADATA_FIELDS = """
    id
    idMal
    title { romaji english native }
    coverImage { extraLarge large medium color }
    bannerImage
    description(asHtml: false)
    status
    format
    source
    episodes
    duration
    season
    seasonYear
    startDate { year month day }
    endDate { year month day }
    nextAiringEpisode { airingAt episode }
    trailer { id site thumbnail }
    averageScore
    popularity
    genres
    siteUrl
    studios(isMain: true) { nodes { name } }
    characters(sort: [ROLE, RELEVANCE], perPage: 8) {
        edges { role node { name { full } image { medium } } }
    }
"""


def get_metadata_batch(anilist_ids: List[int], batch: int = 5) -> Dict[int, Optional[Dict]]:
    """Full metadata (art, synopsis, trailer, dates, characters...) for many
    ids at once. Missing keys mean the request failed - callers must not
    treat that as "the data was removed"."""
    results: Dict[int, Optional[Dict]] = {}
    ids = [int(a) for a in anilist_ids if a]
    for i in range(0, len(ids), batch):
        chunk = ids[i:i + batch]
        parts, variables = [], {}
        for j, aid in enumerate(chunk):
            parts.append(f"a{j}: Media(id: $id{j}, type: ANIME) {{ {_METADATA_FIELDS} }}")
            variables[f"id{j}"] = aid
        var_decls = ", ".join(f"$id{j}: Int" for j in range(len(chunk)))
        data = _post(f"query ({var_decls}) {{ {' '.join(parts)} }}", variables, timeout=20)
        if data:
            for j, aid in enumerate(chunk):
                media = data.get(f"a{j}")
                if media:
                    results[aid] = media
                    _cache_put(f"id:{aid}", {**(_cache_get(f"id:{aid}") or {}), **media})
    return results


def check_connection() -> tuple[bool, str, float]:
    """Check AniList connectivity and measure latency."""
    import socket
    hosts = [("graphql.anilist.co", 443), ("8.8.8.8", 53), ("1.1.1.1", 53)]
    times = []
    successes = 0
    for host, port in hosts:
        try:
            t0 = time.time()
            socket.create_connection((host, port), timeout=3)
            times.append((time.time() - t0) * 1000)
            successes += 1
        except Exception:
            pass

    if successes == 0:
        return False, "none", 0.0
    avg = sum(times) / len(times)
    if successes == len(hosts) and avg < 150:
        quality = "excellent"
    elif successes >= 2 and avg < 300:
        quality = "good"
    else:
        quality = "poor"
    return True, quality, avg


def format_air_date(start_date: Optional[Dict]) -> str:
    if not start_date:
        return "TBA"
    y, m, d = start_date.get("year"), start_date.get("month"), start_date.get("day")
    if y and m and d:
        try:
            return datetime(y, m, d).strftime("%b %d, %Y")
        except ValueError:
            pass
    if y and m:
        return datetime(y, m, 1).strftime("%b %Y")
    if y:
        return str(y)
    return "TBA"


def get_genres_list() -> List[str]:
    return [
        "Action", "Adventure", "Comedy", "Drama", "Ecchi", "Fantasy",
        "Horror", "Mahou Shoujo", "Mecha", "Music", "Mystery", "Psychological",
        "Romance", "Sci-Fi", "Slice of Life", "Sports", "Supernatural", "Thriller",
    ]