"""YouTube audio resolver: disk -> Telegram -> ShrutiBots -> yt-dlp."""
import asyncio
import json
import os
import re
import shutil
import tempfile
import threading
import uuid
from urllib.parse import urljoin

import httpx
import yt_dlp

import config
import database

ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
URL_RE = re.compile(
    r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:[^#\s]*&)?v=|shorts/|live/|embed/))([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])"
)
MIN_BYTES = 10_000
TIMEOUT = httpx.Timeout(60.0, connect=10.0)
_inflight: dict = {}


def extract_video_id(value: str):
    value = (value or "").strip()
    if ID_RE.match(value):
        return value
    match = URL_RE.search(value)
    return match.group(1) if match else None


def cache_path(video_id: str) -> str:
    return os.path.join(config.CACHE_DIR, f"{video_id}.audio")


def media_info(path: str):
    """Returns (mime, extension) from the file header."""
    with open(path, "rb") as f:
        head = f.read(12)
    if head[4:8] == b"ftyp":
        return "audio/mp4", "m4a"
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "audio/webm", "webm"
    if head[:4] == b"OggS":
        return "audio/ogg", "ogg"
    return "audio/mpeg", "mp3"


def cookie_opts(workdir: str) -> dict:
    """yt-dlp rewrites the cookie file, so give it a private copy."""
    source = config.YTDLP_COOKIES_FILE
    if not source:
        return {}
    if not os.path.isfile(source):
        print(f"[YTDLP] Cookies file not found: {source}")
        return {}
    target = os.path.join(workdir, "cookies.txt")
    shutil.copyfile(source, target)
    return {"cookiefile": target}


async def _save(resp: httpx.Response, dest: str, log: str = ""):
    with open(dest, "wb") as f:
        async for chunk in resp.aiter_bytes(131072):
            if log and f.tell() == 0:
                print(f"{log} body: {chunk[:200]!r}")
            f.write(chunk)
    size = os.path.getsize(dest)
    if size < MIN_BYTES:
        raise ValueError(f"file too small ({size} bytes)")


def _find_link(data):
    if isinstance(data, dict):
        for key in ("url", "link", "download_url", "stream_url", "audio_url", "file", "data", "result"):
            found = _find_link(data.get(key))
            if found:
                return found
    if isinstance(data, str) and data.startswith(("http://", "https://", "/")):
        return data
    return None


async def _from_shruti(video_id: str, dest: str):
    endpoint = f"{config.SHRUTI_API_URL}/download"
    params = {"url": video_id, "type": "audio", "api_key": config.SHRUTI_API_KEY}
    print(f"[SHRUTI] GET {endpoint}?url={video_id}&type=audio&api_key=***")
    async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True) as client:
        async with client.stream("GET", endpoint, params=params) as resp:
            ctype = resp.headers.get("content-type", "").lower()
            print(f"[SHRUTI] {video_id} HTTP {resp.status_code} {ctype}")
            textual = "json" in ctype or ctype.startswith("text/")
            if resp.status_code == 200 and not textual:
                await _save(resp, dest, f"[SHRUTI] {video_id}")
                return
            body = (await resp.aread()).decode("utf-8", "replace")
            print(f"[SHRUTI] {video_id} body: {body[:200]}")
            if resp.status_code != 200:
                raise ValueError(f"HTTP {resp.status_code}")

        try:
            link = _find_link(json.loads(body))
        except json.JSONDecodeError:
            link = body.strip() if body.strip().startswith("http") else None
        if not link:
            raise ValueError("no audio link in response")

        async with client.stream("GET", urljoin(endpoint, link)) as resp:
            ctype = resp.headers.get("content-type", "").lower()
            if resp.status_code != 200 or "json" in ctype or ctype.startswith("text/"):
                raise ValueError(f"audio link gave HTTP {resp.status_code} {ctype}")
            await _save(resp, dest)


def _from_ytdlp(video_id: str, dest: str):
    with tempfile.TemporaryDirectory(dir=config.CACHE_DIR) as workdir:
        opts = {
            "format": "bestaudio[ext=m4a]/bestaudio/18/best",
            "outtmpl": os.path.join(workdir, "audio.%(ext)s"),
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "socket_timeout": 20,
            "retries": 2,
            **cookie_opts(workdir),
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=True)
            path = ydl.prepare_filename(info)
        if not os.path.isfile(path) or os.path.getsize(path) < MIN_BYTES:
            raise ValueError("yt-dlp produced no audio")
        os.replace(path, dest)


async def _from_telegram(video_id: str, dest: str, bot):
    cached = await asyncio.to_thread(database.get_cached_telegram_audio, video_id)
    # Entries without "source" are from the old pipeline and are not trusted
    if not cached or not cached.get("file_id") or not cached.get("source"):
        raise LookupError("not in Telegram cache")
    info = await asyncio.to_thread(bot.get_file, cached["file_id"])
    url = f"https://api.telegram.org/file/bot{config.BOT_TOKEN}/{info.file_path}"
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        async with client.stream("GET", url) as resp:
            if resp.status_code != 200:
                raise ValueError(f"Telegram HTTP {resp.status_code}")
            await _save(resp, dest)


def _prune():
    files = [e for e in os.scandir(config.CACHE_DIR) if e.name.endswith(".audio")]
    files.sort(key=lambda e: e.stat().st_mtime, reverse=True)
    total = 0
    for entry in files:
        total += entry.stat().st_size
        if total > config.CACHE_MAX_MB * 1024 * 1024 and entry is not files[0]:
            os.remove(entry.path)


async def _fetch(video_id: str, bot, on_new) -> str:
    os.makedirs(config.CACHE_DIR, exist_ok=True)
    final = cache_path(video_id)
    part = f"{final}.{uuid.uuid4().hex}.part"
    sources = (
        ("telegram", lambda: _from_telegram(video_id, part, bot)),
        ("shruti", lambda: asyncio.wait_for(_from_shruti(video_id, part), 120)),
        ("yt-dlp", lambda: asyncio.to_thread(_from_ytdlp, video_id, part)),
    )
    try:
        for name, run in sources:
            try:
                await run()
            except Exception as e:
                detail = str(e).replace(config.BOT_TOKEN, "***").replace(config.SHRUTI_API_KEY, "***")
                print(f"[{name.upper()}] {video_id} failed: {type(e).__name__}: {detail[:300]}")
                continue
            os.replace(part, final)
            _prune()
            if name != "telegram":
                threading.Thread(target=on_new, args=(final, video_id, name), daemon=True).start()
            return final
        raise RuntimeError(f"All sources failed for {video_id}")
    finally:
        if os.path.exists(part):
            os.remove(part)


def start(video_id: str, bot, on_new) -> asyncio.Task:
    """One shared download per video ID."""
    task = _inflight.get(video_id)
    if task is None:
        task = asyncio.create_task(_fetch(video_id, bot, on_new))
        _inflight[video_id] = task

        def done(t):
            _inflight.pop(video_id, None)
            if not t.cancelled() and t.exception():
                print(f"[FETCH] {t.exception()}")

        task.add_done_callback(done)
    return task


async def get_audio(video_id: str, bot, on_new):
    """Returns (path, cache_hit)."""
    path = cache_path(video_id)
    if os.path.isfile(path):
        os.utime(path)
        print(f"[CACHE] {video_id} served from disk, no ShrutiBots request")
        return path, True
    return await asyncio.shield(start(video_id, bot, on_new)), False
