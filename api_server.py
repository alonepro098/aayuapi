import os
import time
import asyncio
from collections import defaultdict
from typing import Optional

from fastapi import FastAPI, Header, Query, HTTPException, Depends, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
import httpx
import telebot

import config
import database
import extractor
import saavn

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

def upload_and_cache_telegram(file_path: str, video_id: str, title: str, duration: int = 0):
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
                message_id=msg.message_id
            )
            print(f"[CACHE SUCCESS] Saved {video_id} permanently in MongoDB! File ID: {file_id[:15]}...")
    except Exception as e:
        print(f"[CACHE ERROR] Failed to upload to dump channel: {e}")
    finally:
        # Clean up temporary file
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception:
                pass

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
            "jiosaavn_320kbps": "Enabled",
            "rate_limit": f"{config.RATE_LIMIT_PER_MINUTE} req/min",
            "fsub_channel": config.FORCE_JOIN_CHANNEL,
            "dump_channel": config.AUDIO_DUMP_CHANNEL
        },
        "endpoints": {
            "download": "/download?url={video_id_or_url}&type={audio|video}&api_key={your_key}",
            "stream": "/stream?query={song_name_or_url}&api_key={your_key}",
            "saavn_stream": "/saavn/stream?query={song_name}&api_key={your_key}",
            "cache_check": "/cache/check?video_id={video_id}&api_key={your_key}",
            "stats": "/stats"
        }
    }

@app.get("/download")
async def download_media(
    url: str = Query(..., description="YouTube URL or Video ID"),
    type: str = Query("audio", description="Type: audio or video"),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    token_data: dict = Depends(verify_token)
):
    """Direct audio stream provider for Telegram Voice Chat & Downloads with Telegram Cache."""
    media_type = "video" if type.lower() == "video" else "audio"
    video_id = url.split("v=")[-1].split("&")[0] if "v=" in url else url

    # 1. CHECK TELEGRAM DUMP CACHE FIRST
    if media_type == "audio":
        cached = database.get_cached_telegram_audio(video_id)
        if cached and cached.get("file_id"):
            file_id = cached["file_id"]
            try:
                print(f"[CACHE HIT] Found Telegram cached audio for {video_id}! Streaming via Telegram CDN...")
                file_info = tg_bot.get_file(file_id)
                tg_url = f"https://api.telegram.org/file/bot{config.BOT_TOKEN}/{file_info.file_path}"
                
                async def telegram_stream_generator():
                    async with httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=15.0)) as client:
                        async with client.stream("GET", tg_url) as resp:
                            async for chunk in resp.aiter_bytes(chunk_size=131072):
                                yield chunk
                                
                return StreamingResponse(
                    telegram_stream_generator(),
                    media_type="audio/mpeg",
                    headers={
                        "Content-Disposition": f'attachment; filename="{video_id}.mp3"',
                        "Accept-Ranges": "bytes",
                        "X-Cache": "HIT"
                    }
                )
            except Exception as e:
                print(f"[CACHE MISS/ERROR] Failed to fetch Telegram file: {e}")

    # 2. CHECK JIOSAAVN 320KBPS CDN (SUPER SPEED & ZERO YT THROTTLING)
    stream_url = None
    headers = {}
    title = ""
    duration = 0

    # 2A. Direct Saavn Request (saavn_ prefix)
    if media_type == "audio" and (url.startswith("saavn_") or video_id.startswith("saavn_")):
        saavn_sid = video_id.replace("saavn_", "").strip()
        saavn_track = saavn.get_saavn_stream(saavn_sid)
        if saavn_track and saavn_track.get("stream_url"):
            print(f"[DIRECT SAAVN] Serving high-speed CDN stream for {saavn_sid}: {saavn_track.get('title')}")
            stream_url = saavn_track["stream_url"]
            headers = {"User-Agent": "Mozilla/5.0"}
            title = saavn_track.get("title", "")
            duration = saavn_track.get("duration", 0)

    if not stream_url and media_type == "audio":
        stream_info = extractor.extract_stream(url, media_type=media_type)
        if stream_info:
            raw_title = stream_info.get("title", "")
            title = raw_title
            duration = stream_info.get("duration", 0)
            
            # Clean title to search on JioSaavn
            import re
            clean_title = re.sub(r'\(.*?\)|\[.*?\]', '', raw_title)
            clean_title = clean_title.split('|')[0].strip()
            if len(clean_title) >= 3:
                try:
                    saavn_track = saavn.get_saavn_stream(clean_title)
                    if saavn_track and saavn_track.get("stream_url"):
                        saavn_title_lower = saavn_track.get("title", "").lower()
                        clean_lower = clean_title.lower()
                        COMMON_FILTER_WORDS = {'ost', 'soundtrack', 'official', 'video', 'song', 'full', 'audio', 'lyrics', 'hd', '4k', 'from', 'title', 'music', 'pakistani', 'drama'}
                        w1 = set(re.findall(r'[a-zA-Z]{3,}', clean_lower)) - COMMON_FILTER_WORDS
                        w2 = set(re.findall(r'[a-zA-Z]{3,}', saavn_title_lower)) - COMMON_FILTER_WORDS
                        if len(w1.intersection(w2)) >= 1:
                            print(f"[ACCELERATOR] Verified match '{clean_title}' <-> '{saavn_track.get('title')}' on JioSaavn! Using 320kbps CDN.")
                            stream_url = saavn_track["stream_url"]
                            headers = {"User-Agent": "Mozilla/5.0"}
                            title = saavn_track.get("title", title)
                            duration = saavn_track.get("duration", duration) or duration
                        else:
                            print(f"[ACCELERATOR] Title mismatch between YouTube ('{clean_title}') and Saavn ('{saavn_track.get('title')}'). Retaining authentic YouTube audio.")
                except Exception as e:
                    print(f"[ACCELERATOR] Saavn search skipped: {e}")

        if not stream_url and stream_info and stream_info.get("stream_url"):
            stream_url = stream_info["stream_url"]
            headers = stream_info.get("http_headers", {})
    else:
        stream_info = extractor.extract_stream(url, media_type=media_type)
        if stream_info:
            stream_url = stream_info.get("stream_url")
            headers = stream_info.get("http_headers", {})
            title = stream_info.get("title", "")
            duration = stream_info.get("duration", 0)

    if not stream_url:
        raise HTTPException(
            status_code=404,
            detail={"status": False, "message": f"Could not extract stream for '{url}'"}
        )

    mime_type = "audio/mpeg" if media_type == "audio" else "video/mp4"
    filename = f"{video_id}.{'mp3' if media_type == 'audio' else 'mp4'}"

    # Temporary directory for caching download in background
    os.makedirs("temp_cache", exist_ok=True)
    temp_file = os.path.join("temp_cache", f"{video_id}.mp3")

    async def stream_generator():
        # Stream chunks to client while saving to temp file for Telegram cache
        save_file = open(temp_file, "wb") if media_type == "audio" else None
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=15.0)) as client:
                async with client.stream("GET", stream_url, headers=headers) as resp:
                    async for chunk in resp.aiter_bytes(chunk_size=131072):
                        if save_file:
                            save_file.write(chunk)
                        yield chunk
        finally:
            if save_file and not save_file.closed:
                save_file.close()
            if os.path.exists(temp_file) and os.path.getsize(temp_file) > 10000:
                print(f"[CACHE TRIGGER] {video_id} ({os.path.getsize(temp_file)} bytes). Launching Telegram upload thread...")
                import threading
                threading.Thread(
                    target=upload_and_cache_telegram,
                    args=(temp_file, video_id, title, duration),
                    daemon=True
                ).start()
            else:
                print(f"[CACHE TRIGGER FAILED] {temp_file} was not saved or is too small.")

    return StreamingResponse(
        stream_generator(),
        media_type=mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Accept-Ranges": "bytes",
            "X-Cache": "MISS"
        }
    )

# ----------------- JioSaavn High-Speed Endpoints -----------------

@app.get("/saavn/search")
def search_jiosaavn(
    query: str = Query(..., description="Song name or artist"),
    limit: int = Query(5, ge=1, le=10),
    token_data: dict = Depends(verify_token)
):
    """Fast JioSaavn song search."""
    results = saavn.search_saavn(query, limit=limit)
    return {
        "status": True,
        "source": "jiosaavn",
        "query": query,
        "count": len(results),
        "results": results
    }

@app.get("/saavn/stream")
def get_jiosaavn_stream(
    query: str = Query(..., description="Song name or JioSaavn Song ID"),
    token_data: dict = Depends(verify_token)
):
    """Extracts direct 320kbps CDN stream URL from JioSaavn."""
    track = saavn.get_saavn_stream(query)
    if not track:
        raise HTTPException(
            status_code=404,
            detail={"status": False, "message": f"Could not find track on JioSaavn for: '{query}'"}
        )
    return {
        "status": True,
        "source": "jiosaavn",
        "data": track
    }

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
def get_audio_stream(
    query: str = Query(..., description="Song name or direct YouTube/Audio URL"),
    token_data: dict = Depends(verify_token)
):
    """Fetches high-quality direct audio stream URL with JioSaavn fallback."""
    # If query is text (not a URL), try JioSaavn first for instant response
    if not query.startswith("http") and not query.startswith("www"):
        saavn_track = saavn.get_saavn_stream(query)
        if saavn_track and saavn_track.get("stream_url"):
            return {
                "status": True,
                "requested_by": token_data.get("username") or token_data.get("user_id"),
                "source": "jiosaavn_320kbps",
                "data": saavn_track
            }
            
    stream_info = extractor.extract_stream(query)
    if not stream_info:
        raise HTTPException(
            status_code=404,
            detail={"status": False, "message": f"Could not find or extract stream for query: '{query}'"}
        )
    
    return {
        "status": True,
        "requested_by": token_data.get("username") or token_data.get("user_id"),
        "source": "youtube",
        "data": stream_info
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
        "results": results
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
