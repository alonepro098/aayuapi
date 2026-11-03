import urllib.request
import urllib.parse
import json
import base64
import warnings

try:
    from cryptography.hazmat.decrepit.ciphers.algorithms import TripleDES
except ImportError:
    from cryptography.hazmat.primitives.ciphers.algorithms import TripleDES
from cryptography.hazmat.primitives.ciphers import Cipher, modes

DES_KEY = b"38346591"

def decrypt_saavn_url(encrypted_url: str, quality: str = "320") -> str:
    """Decrypts JioSaavn encrypted_media_url to direct CDN streaming URL."""
    try:
        cipher = Cipher(TripleDES(DES_KEY * 3), modes.ECB())
        decryptor = cipher.decryptor()
        decrypted = decryptor.update(base64.b64decode(encrypted_url)) + decryptor.finalize()
        pad = decrypted[-1]
        media_url = decrypted[:-pad].decode("utf-8")
        
        # Upgrade quality: replace _96.mp4 or _160.mp4 with _320.mp4
        if quality == "320":
            media_url = media_url.replace("_96.mp4", "_320.mp4").replace("_160.mp4", "_320.mp4")
        elif quality == "160":
            media_url = media_url.replace("_96.mp4", "_160.mp4").replace("_320.mp4", "_160.mp4")
            
        return media_url
    except Exception as e:
        print(f"Saavn Decryption Error: {e}")
        return ""

def search_saavn(query: str, limit: int = 5) -> list:
    """Searches JioSaavn for songs."""
    try:
        clean_query = urllib.parse.quote(query)
        url = f"https://www.jiosaavn.com/api.php?__call=autocomplete.get&_marker=0&query={clean_query}&ctx=web6dot0"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as res:
            data = json.loads(res.read().decode("utf-8"))
            
        songs_data = data.get("songs", {}).get("data", [])
        results = []
        for s in songs_data[:limit]:
            results.append({
                "id": s.get("id"),
                "title": s.get("title", "").replace("&quot;", '"').replace("&#039;", "'"),
                "artist": s.get("more_info", {}).get("singers", s.get("description", "")),
                "album": s.get("more_info", {}).get("album", ""),
                "image": s.get("image", "").replace("50x50", "500x500"),
                "url": s.get("url", "")
            })
        return results
    except Exception as e:
        print(f"Saavn Search Error: {e}")
        return []

def get_saavn_stream(query_or_id: str) -> dict:
    """Gets direct high-speed 320kbps CDN stream from JioSaavn."""
    try:
        song_id = query_or_id.replace("saavn_", "").strip()
        song_info = None

        # 1. If query_or_id is already a JioSaavn ID (alphanumeric, <=12 chars, no spaces), fetch details directly
        if len(song_id) <= 12 and not " " in song_id:
            try:
                url = f"https://www.jiosaavn.com/api.php?__call=song.getDetails&cc=in&_marker=0%3F_marker%3D0&_format=json&pids={song_id}"
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=5) as res:
                    data = json.loads(res.read().decode("utf-8"))
                song_info = data.get(song_id)
            except Exception:
                pass

        # 2. If not found by direct ID, search autocomplete
        if not song_info or not song_info.get("encrypted_media_url"):
            results = search_saavn(query_or_id, limit=1)
            if results:
                song_id = results[0]["id"]
                url = f"https://www.jiosaavn.com/api.php?__call=song.getDetails&cc=in&_marker=0%3F_marker%3D0&_format=json&pids={song_id}"
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=5) as res:
                    data = json.loads(res.read().decode("utf-8"))
                song_info = data.get(song_id)

        if not song_info:
            return None
            
        enc_url = song_info.get("encrypted_media_url")
        if not enc_url:
            return None
            
        cdn_url = decrypt_saavn_url(enc_url, quality="320")
        
        # Calculate duration
        duration = 0
        try:
            duration = int(song_info.get("duration", 0))
        except Exception:
            pass
            
        return {
            "id": song_id,
            "title": song_info.get("song", "").replace("&quot;", '"').replace("&#039;", "'"),
            "artist": song_info.get("primary_artists", ""),
            "album": song_info.get("album", ""),
            "duration": duration,
            "stream_url": cdn_url,
            "thumbnail": song_info.get("image", "").replace("150x150", "500x500"),
            "source": "jiosaavn"
        }
    except Exception as e:
        print(f"Saavn Stream Error: {e}")
        return None
