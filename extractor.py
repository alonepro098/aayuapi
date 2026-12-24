BLOCKED_CHANNELS = ["ary digital", "hum tv", "geo news", "geo entertainment", "har pal geo", "green tv", "express tv"]
import difflib
import re
import tempfile
import time
import yt_dlp
from typing import Dict, Any, List, Optional

# In-memory cache for ultra-fast repeated queries
# Structure: {query_hash: {"data": result, "expires_at": timestamp}}
CACHE: Dict[str, Dict[str, Any]] = {}
CACHE_TTL = 3600  # 1 hour cache

def get_cached(key: str) -> Optional[Any]:
    now = time.time()
    if key in CACHE:
        item = CACHE[key]
        if item["expires_at"] > now:
            return item["data"]
        else:
            del CACHE[key]
    return None

def set_cached(key: str, data: Any, ttl: int = CACHE_TTL):
    CACHE[key] = {
        "data": data,
        "expires_at": time.time() + ttl
    }

# Ultra-fast yt-dlp configurations
FAST_SEARCH_OPTS = {
    "extract_flat": True,
    "quiet": True,
    "no_warnings": True,
    "noplaylist": True,
    "skip_download": True,
}

AUDIO_EXTRACT_OPTS = {
    "format": "18/bestaudio/best",
    "quiet": True,
    "no_warnings": True,
    "noplaylist": True,
    "skip_download": True,
    "youtube_include_dash_manifest": False,
    "youtube_include_hls_manifest": False,
    "no_check_certificates": True,
}

VIDEO_EXTRACT_OPTS = {
    "format": "best[ext=mp4]/18/best",
    "quiet": True,
    "no_warnings": True,
    "noplaylist": True,
    "skip_download": True,
    "youtube_include_dash_manifest": False,
    "youtube_include_hls_manifest": False,
    "no_check_certificates": True,
}

FILLER_WORDS = {"song", "songs", "ost", "soundtrack", "sound", "track", "original", "by", "official", "audio", "video", "full", "music", "the"}
BAD_TERMS = ["slowed", "reverb", "remix", "cover", "karaoke", "8d", "nightcore", "sped up", "lofi", "lyrics", "lyrical", "shorts",
             "full movie", "episode", "teaser", "trailer", "promo", "jukebox", "reaction", "status", "mashup"]

def normalize_query(query: str) -> str:
    return " ".join(query.lower().split())

def _words(text: str) -> List[str]:
    text = (text or "").lower().replace("lo-fi", "lofi")
    return [w for w in re.split(r"[\s|:;\-_()\[\]{}.,!?'\"&/#]+", text) if w]

def _score(query: str, item: Dict[str, Any]):
    """Returns (score, matched_token_count, penalized)."""
    title = _words(item.get("title"))
    channel_name = item.get("channel") or item.get("uploader") or ""
    channel = _words(channel_name)
    asked = _words(query)
    tokens = [w for w in asked if w not in FILLER_WORDS] or asked
    found = title + channel

    def has(word, words):
        # Fuzzy only for longer words, so "azim" still matches "Asim"
        return word in words or (len(word) >= 4 and bool(difflib.get_close_matches(word, words, n=1, cutoff=0.75)))

    matches = sum(has(w, found) for w in tokens)
    score = 10 * matches
    if channel_name.lower().endswith("- topic"):
        score += 5
    if any(has(w, channel) for w in tokens):
        score += 3
    if {"official", "ost"} & set(found):
        score += 2

    padded_title, padded_query = f" {' '.join(title)} ", f" {' '.join(asked)} "
    penalties = sum(f" {t} " in padded_title and f" {t} " not in padded_query for t in BAD_TERMS)
    duration = item.get("duration") or 0
    if duration and (duration < 45 or duration > 600) and not {"full", "jukebox", "movie"} & set(asked):
        penalties += 1
    return score - 20 * penalties, matches, penalties > 0

def _flat_search(target: str) -> List[Dict[str, Any]]:
    with yt_dlp.YoutubeDL(FAST_SEARCH_OPTS) as ydl:
        data = ydl.extract_info(target, download=False)
    entries = data["entries"] if "entries" in data else [data]
    return [e for e in entries if e and e.get("id")]

def _ranked_search(query: str) -> List[Dict[str, Any]]:
    """All candidates, best first, each flagged "matched"."""
    is_url = query.startswith("http")
    query = query.strip() if is_url else normalize_query(query)
    cache_key = f"search:{query}"
    cached = get_cached(cache_key)
    if cached:
        return cached

    entries = []
    for target in ([query] if is_url else [f"ytsearch10:{query}", f"ytsearch1:{query}"]):
        try:
            entries = _flat_search(target)
        except Exception as e:
            print(f"[SEARCH] {target} failed: {e}")
        if entries:
            break

    scored = [((0, 1, False) if is_url else _score(query, e), e) for e in entries]
    # Views only break ties
    scored.sort(key=lambda pair: (pair[0][0], pair[1].get("view_count") or 0), reverse=True)
    for (score, _, _), e in scored[:5]:
        print(f"[SEARCH] '{query}' candidate id={e['id']} score={score} duration={e.get('duration')} "
              f"channel={e.get('channel') or e.get('uploader')!r} title={e.get('title')!r}")
    results = [{
        "id": e["id"],
        "title": e.get("title", ""),
        "duration": e.get("duration", 0),
        "duration_formatted": format_duration(int(e.get("duration") or 0)),
        "uploader": e.get("uploader") or e.get("channel"),
        "url": f"https://www.youtube.com/watch?v={e['id']}",
        "thumbnail": f"https://i.ytimg.com/vi/{e['id']}/hqdefault.jpg",
        "matched": matches > 0 and not penalized
    } for (_, matches, penalized), e in scored]

    if results:
        set_cached(cache_key, results, ttl=1800)
    return results

def search_tracks(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Matching results only, best first."""
    return [r for r in _ranked_search(query) if r["matched"]][:limit]

def resolve_track(query: str):
    """Returns (track, []) or (None, top 3 choices). Matches are cached per query for 24h."""
    key = f"meta:{normalize_query(query)}"
    track = get_cached(key)
    if track:
        print(f"[SEARCH] '{query}' cached -> {track['id']} {track['title']!r}")
        return track, []
    results = _ranked_search(query)
    track = next((r for r in results if r["matched"]), None)
    if not track:
        return None, results[:3]
    print(f"[SEARCH] '{query}' picked {track['id']} {track['title']!r}")
    set_cached(key, track, ttl=86400)
    set_cached(f"meta:{track['id']}", track, ttl=86400)
    return track, []

def extract_stream(query_or_url: str, media_type: str = "audio") -> Optional[Dict[str, Any]]:
    """Extracts direct audio or video stream URL with automatic geo-bypass fallback."""
    clean_query = query_or_url.strip()
    cache_key = f"stream:{media_type}:{clean_query}"
    cached = get_cached(cache_key)
    if cached:
        return cached

    opts = VIDEO_EXTRACT_OPTS if media_type == "video" else AUDIO_EXTRACT_OPTS

    # Detect target query type
    if clean_query.startswith("http"):
        target = clean_query
    elif len(clean_query) == 11 and not " " in clean_query:
        target = f"https://www.youtube.com/watch?v={clean_query}"
    else:
        target = f"ytsearch5:{clean_query}"

    entry = None
    try:
        from youtube import cookie_opts
        with tempfile.TemporaryDirectory() as workdir, yt_dlp.YoutubeDL({**opts, **cookie_opts(workdir)}) as ydl:
            try:
                info = ydl.extract_info(target, download=False)
                if "entries" in info and info["entries"]:
                    for e in info["entries"]:
                        if not e:
                            continue
                        vid = e.get("id")
                        try:
                            sub_info = ydl.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)
                            if sub_info.get("url") or sub_info.get("formats"):
                                entry = sub_info
                                break
                        except Exception:
                            continue
                else:
                    entry = info
            except Exception as direct_err:
                err_str = str(direct_err).lower()
                # If target is geo-blocked (e.g. Pakistani TV channels in India) or unavailable, find unblocked mirror
                if "unavailable" in err_str or "blocked" in err_str or "not available" in err_str or "order from the government" in err_str:
                    print(f"[GEO-FALLBACK] Target '{clean_query}' is geo-blocked. Searching unblocked uploads...")
                    fallback_query = f"ytsearch5:{clean_query}"
                    res = ydl.extract_info(fallback_query, download=False)
                    for e in res.get("entries", []):
                        eid = e.get("id")
                        if not eid or eid == clean_query:
                            continue
                        try:
                            sub_info = ydl.extract_info(f"https://www.youtube.com/watch?v={eid}", download=False)
                            if sub_info.get("url") or sub_info.get("formats"):
                                entry = sub_info
                                print(f"[GEO-FALLBACK SUCCESS] Found playable alternative {eid} for '{clean_query}'")
                                break
                        except Exception:
                            continue
                else:
                    raise direct_err

            if not entry:
                return None

            video_id = entry.get("id")
            stream_url = entry.get("url")

            # Fallback if stream URL is nested in formats (picks Format 18 or direct stream)
            if not stream_url and "formats" in entry:
                if media_type == "audio":
                    with_audio = [f for f in entry["formats"] if f.get("acodec") != "none" and f.get("url")]
                    if with_audio:
                        f18 = [f for f in with_audio if str(f.get("format_id")) == "18"]
                        stream_url = f18[0].get("url") if f18 else with_audio[0].get("url")
                else:
                    formats = [f for f in entry["formats"] if f.get("vcodec") != "none" and f.get("url")]
                    if formats:
                        stream_url = formats[-1].get("url")

            result = {
                "id": video_id,
                "title": entry.get("title", ""),
                "duration": entry.get("duration", 0),
                "duration_formatted": format_duration(entry.get("duration")),
                "uploader": entry.get("uploader"),
                "thumbnail": entry.get("thumbnail") or (f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg" if video_id else None),
                "webpage_url": entry.get("webpage_url") or f"https://www.youtube.com/watch?v={video_id}",
                "stream_url": stream_url,
                "http_headers": entry.get("http_headers", {}),
                "format": entry.get("format"),
                "ext": entry.get("ext", "mp3" if media_type == "audio" else "mp4")
            }

            # Cache the extracted stream for 30 minutes
            if stream_url:
                set_cached(cache_key, result, ttl=1800)
            return result
    except Exception as e:
        print(f"Error extracting stream ({media_type}): {e}")
        return None

def format_duration(seconds: Optional[int]) -> str:
    if not seconds:
        return "Live / Unknown"
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"
