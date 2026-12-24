import os
import time
import asyncio
from collections import defaultdict
from typing import Optional
from urllib.parse import urlencode

from fastapi import FastAPI, Header, Query, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
import httpx
import telebot

import config
import database
import extractor
import youtube

app = FastAPI(
    title=config.API_TITLE,
    version=config.API_VERSION,
    description="High-Speed Audio Streaming API for Telegram Music Bots (ShrutiMusic, Yukki, AnonX, etc.)"
)

# Enable CORS for external bot requests
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ----------------- Rate Limiting & Security -----------------

request_history = defaultdict(list)

def enforce_rate_limit(identifier: str, limit: int = config.RATE_LIMIT_PER_MINUTE, window: int = 60):
    """Enforces per-key sliding window rate limiting."""
    now = time.time()
    timestamps = request_history[identifier]
    # Prune old timestamps
    request_history[identifier] = [t for t in timestamps if now - t < window]
    if len(request_history[identifier]) >= limit:
        raise HTTPException(
            status_code=429,
            detail={"status": False, "message": f"Rate limit exceeded: Max {limit} requests per minute allowed."}
        )
    request_history[identifier].append(now)

def verify_token(
    x_api_key: Optional[str] = Header(None, alias="X-API-KEY"),
    api_key: Optional[str] = Query(None)
):
    token = x_api_key or api_key
    if not token:
        raise HTTPException(
            status_code=401,
            detail={"status": False, "message": "API Key is required! Provide via header 'X-API-KEY' or param '?api_key='."}
        )
    
    # Check rate limit
    enforce_rate_limit(token, limit=config.RATE_LIMIT_PER_MINUTE)
    
    is_valid, data = database.validate_key(token)
    if not is_valid:
        raise HTTPException(
            status_code=403,
            detail={"status": False, "message": data}
        )
    return data

# Telegram Bot instance for Dump Channel caching
tg_bot = telebot.TeleBot(config.BOT_TOKEN)

# ----------------- Background Dump Cache Task -----------------

def upload_and_cache_telegram(file_path: str, video_id: str, title: str, duration: int = 0, source: str = ""):
    """Uploads downloaded audio to the Telegram Dump Channel and registers file_id in MongoDB."""
    try:
        if not os.path.exists(file_path) or os.path.getsize(file_path) < 1000:
            return
        
        print(f"[CACHE] Uploading {video_id} ({title}) to dump channel {config.AUDIO_DUMP_CHANNEL}...")
        import html
        safe_title = html.escape(str(title or "AayuBots Track")[:60])
        with open(file_path, "rb") as audio_file:
            msg = tg_bot.send_audio(
                chat_id=config.AUDIO_DUMP_CHANNEL,
                audio=audio_file,
                title=str(title or "AayuBots Track")[:60],
                performer="AayuBots Engine",
                duration=duration,
                caption=f"🎵 <b>{safe_title}</b>\n🆔 <code>{video_id}</code>\n⚡ Cached by AayuBots",
                parse_mode="HTML",
                timeout=180
            )
            
        if msg and msg.audio:
            file_id = msg.audio.file_id
            database.save_cached_telegram_audio(
                video_id=video_id,
                file_id=file_id,
                title=title,
                duration=duration,
                message_id=msg.message_id,
                source=source
            )
            print(f"[CACHE SUCCESS] Saved {video_id} permanently in MongoDB! File ID: {file_id[:15]}...")
    except Exception as e:
        print(f"[CACHE ERROR] Failed to upload to dump channel: {e}")

# ----------------- API Endpoints -----------------

@app.api_route("/", methods=["GET", "HEAD"])
def home():
    stats = database.get_system_stats()
    return {
        "status": True,
        "service": config.API_TITLE,
        "version": config.API_VERSION,
        "author": "Ayush Raj (@testaayu113bot)",
        "stats": stats,
        "features": {
            "telegram_cache": "Enabled (Instant Playback)",
            "youtube": "ShrutiBots + yt-dlp fallback",
            "rate_limit": f"{config.RATE_LIMIT_PER_MINUTE} req/min",
            "fsub_channel": config.FORCE_JOIN_CHANNEL,
            "dump_channel": config.AUDIO_DUMP_CHANNEL
        },
        "endpoints": {
            "download": "/download?url={video_id_or_url}&type={audio|video}&api_key={your_key}",
            "stream": "/stream?query={song_name_or_url}&api_key={your_key}",
            "prefetch": "/prefetch?url={video_id_or_url}&api_key={your_key}",
            "autoplay": "/autoplay?api_key={your_key}",
            "cache_check": "/cache/check?video_id={video_id}&api_key={your_key}",
            "stats": "/stats"
        }
    }

def cache_new_audio(path: str, video_id: str, source: str):
    meta = extractor.get_cached(f"meta:{video_id}") or {}
    upload_and_cache_telegram(path, video_id, meta.get("title") or video_id, int(meta.get("duration") or 0), source)

def no_match(query: str, choices: list) -> HTTPException:
    return HTTPException(status_code=404, detail={"status": False, "message": f"No confident match for '{query}'. Send the song and artist name, or pick a choice.", "choices": choices})

async def require_video_id(value: str) -> str:
    """Accepts a YouTube URL, video ID or song name."""
    video_id = youtube.extract_video_id(value)
    if video_id:
        return video_id
    if not value.strip() or value.startswith(("http", "www")):
        raise HTTPException(status_code=400, detail={"status": False, "message": "Provide a YouTube link, video ID or song name."})
    track, choices = await asyncio.to_thread(extractor.resolve_track, value)
    if not track:
        raise no_match(value, choices)
    return track["id"]

@app.get("/download")
async def download_media(
    url: str = Query(..., description="YouTube URL or Video ID"),
    type: str = Query("audio", description="Type: audio or video"),
    token_data: dict = Depends(verify_token)
):
    """Serves audio from the local cache, fetching it first if needed."""
    video_id = await require_video_id(url)

    if type.lower() != "video":
        try:
            path, hit = await youtube.get_audio(video_id, tg_bot, cache_new_audio)
        except Exception as e:
            print(f"[DOWNLOAD] {video_id}: {e}")
            raise HTTPException(status_code=502, detail={"status": False, "message": f"Could not fetch audio for '{video_id}'"})
        mime, ext = youtube.media_info(path)
        return FileResponse(path, media_type=mime, filename=f"{video_id}.{ext}", headers={"X-Cache": "HIT" if hit else "MISS"})

    info = await asyncio.to_thread(extractor.extract_stream, video_id, "video")
    if not info or not info.get("stream_url"):
        raise HTTPException(status_code=502, detail={"status": False, "message": f"Could not fetch video for '{video_id}'"})

    async def relay():
        async with httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=15.0), follow_redirects=True) as client:
            async with client.stream("GET", info["stream_url"], headers=info.get("http_headers", {})) as resp:
                resp.raise_for_status()
                async for chunk in resp.aiter_bytes(131072):
                    yield chunk

    return StreamingResponse(relay(), media_type="video/mp4", headers={"Content-Disposition": f'attachment; filename="{video_id}.mp4"'})

@app.get("/prefetch")
async def prefetch(
    url: str = Query(..., description="YouTube URL or Video ID"),
    token_data: dict = Depends(verify_token)
):
    """Call when a song is queued; downloads in the background."""
    video_id = await require_video_id(url)
    cached = os.path.isfile(youtube.cache_path(video_id))
    if not cached:
        youtube.start(video_id, tg_bot, cache_new_audio)
    return {"status": True, "video_id": video_id, "cached": cached}

@app.get("/autoplay")
async def autoplay(request: Request, token_data: dict = Depends(verify_token)):
    """Passes query params through to ShrutiBots /autoplay."""
    params = {k: v for k, v in request.query_params.items() if k != "api_key"}
    params["api_key"] = config.SHRUTI_API_KEY
    try:
        async with httpx.AsyncClient(timeout=youtube.TIMEOUT) as client:
            resp = await client.get(f"{config.SHRUTI_API_URL}/autoplay", params=params)
        print(f"[AUTOPLAY] HTTP {resp.status_code} body: {resp.text[:500]}")
        resp.raise_for_status()
        return resp.json()
    except (httpx.HTTPError, ValueError) as e:
        print(f"[AUTOPLAY] failed: {type(e).__name__}")
        raise HTTPException(status_code=502, detail={"status": False, "message": "Autoplay unavailable"})

# ----------------- Telegram Cache Inspection Endpoint -----------------

@app.get("/cache/check")
def check_cache(
    video_id: str = Query(..., description="YouTube Video ID or Key"),
    token_data: dict = Depends(verify_token)
):
    """Checks if a song is permanently cached in the Telegram Dump Channel."""
    cached = database.get_cached_telegram_audio(video_id)
    if cached and cached.get("file_id"):
        return {
            "status": True,
            "cached": True,
            "video_id": video_id,
            "file_id": cached["file_id"],
            "title": cached.get("title", ""),
            "duration": cached.get("duration", 0)
        }
    return {
        "status": True,
        "cached": False,
        "video_id": video_id
    }

@app.get("/stream")
async def get_audio_stream(
    request: Request,
    query: str = Query(..., description="Song name or YouTube URL/ID"),
    token_data: dict = Depends(verify_token)
):
    """Resolves a song, starts prefetching it and returns its playable URL."""
    video_id = youtube.extract_video_id(query) if query.startswith("http") else None
    if query.startswith(("http", "www")) and not (video_id := youtube.extract_video_id(query)):
        raise HTTPException(status_code=400, detail={"status": False, "message": "Only YouTube links are supported."})
    lookup = f"https://www.youtube.com/watch?v={video_id}" if video_id else query
    track, choices = await asyncio.to_thread(extractor.resolve_track, lookup)
    if not track and video_id:
        track = {"id": video_id, "title": "", "duration": 0}
    if not track:
        raise no_match(query, choices)

    if not os.path.isfile(youtube.cache_path(track["id"])):
        youtube.start(track["id"], tg_bot, cache_new_audio)

    key = request.query_params.get("api_key") or request.headers.get("x-api-key")
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
    link = request.url.replace(scheme=scheme, path="/download", query=urlencode({"url": track["id"], "api_key": key}))
    return {
        "status": True,
        "requested_by": token_data.get("username") or token_data.get("user_id"),
        "source": "youtube",
        "data": {**track, "stream_url": str(link)}
    }

@app.get("/search")
def search_songs(
    query: str = Query(..., description="Song name to search"),
    limit: int = Query(5, ge=1, le=20),
    token_data: dict = Depends(verify_token)
):
    """Fast search for song titles, thumbnails and durations."""
    results = extractor.search_tracks(query, limit=limit)
    return {
        "status": True,
        "query": query,
        "count": len(results),
        "results": results,
        "choices": [] if results else extractor.resolve_track(query)[1]
    }

@app.get("/validate")
def check_api_key(api_key: str = Query(...)):
    """Verifies whether an API key is valid."""
    is_valid, data = database.validate_key(api_key)
    if not is_valid:
        return {"status": False, "valid": False, "message": data}
    return {
        "status": True,
        "valid": True,
        "user_id": data.get("user_id"),
        "plan": data.get("plan"),
        "total_requests": data.get("total_requests")
    }

@app.get("/stats")
def platform_stats():
    """Returns platform metrics."""
    return {
        "status": True,
        "metrics": database.get_system_stats()
    }



@app.get("/debug")
def debug_ytdlp(url: str = "izdeBydQFFA", client: str = "default"):
    import yt_dlp, traceback
    res = {"yt_dlp_version": getattr(yt_dlp, "__version__", getattr(yt_dlp.version, "__version__", "unknown"))}
    
    clients_to_test = [client] if client != "default" else ["android", "web", "mweb", "ios", "tv_embedded", "all"]
    results = {}
    for cl in clients_to_test:
        opts = {
            "format": "18/bestaudio/best",
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
        }
        if cl != "all":
            opts["extractor_args"] = {"youtube": {"player_client": [cl]}}
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(f"https://www.youtube.com/watch?v={url}", download=False)
                formats = [f.get("format_id") for f in info.get("formats", []) if f.get("url")]
                results[cl] = {"status": True, "formats_with_url": len(formats), "f18": "18" in formats}
        except Exception as e:
            results[cl] = {"status": False, "error": str(e).splitlines()[-1]}
    res["clients"] = results
    return res
