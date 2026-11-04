BLOCKED_CHANNELS = ["ary digital", "hum tv", "geo news", "geo entertainment", "har pal geo", "green tv", "express tv"]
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
    "extractor_args": {"youtube": {"player_client": ["android", "ios"]}},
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
    "extractor_args": {"youtube": {"player_client": ["android", "ios"]}},
}

def search_tracks(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Fast search for songs on YouTube, returning only valid playable tracks."""
    cache_key = f"search:{query}:{limit}"
    cached = get_cached(cache_key)
    if cached:
        return cached

    search_query = f"ytsearch{limit + 3}:{query}" if not query.startswith("http") else query
    results = []

    try:
        with yt_dlp.YoutubeDL(FAST_SEARCH_OPTS) as ydl:
            data = ydl.extract_info(search_query, download=False)
            entries = data.get("entries", [data]) if "entries" in data else [data]
            
            for item in entries:
                if not item:
                    continue
                video_id = item.get("id")
                if not video_id:
                    continue
                results.append({
                    "id": video_id,
                    "title": item.get("title", ""),
                    "duration": item.get("duration", 0),
                    "duration_formatted": format_duration(item.get("duration")),
                    "uploader": item.get("uploader") or item.get("channel"),
                    "url": f"https://www.youtube.com/watch?v={video_id}",
                    "thumbnail": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
                })
                if len(results) >= limit:
                    break
        
        set_cached(cache_key, results, ttl=1800)
        return results
    except Exception as e:
        print(f"Error in search_tracks: {e}")
        return []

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
        with yt_dlp.YoutubeDL(opts) as ydl:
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
