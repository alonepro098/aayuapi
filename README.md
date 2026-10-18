# AayuBots High-Speed Music Streaming API & Telegram Bot Engine ⚡

Production-grade Audio Streaming & Key Generation Engine for Telegram Music Bots (ShrutiMusic, Yukki, AnonX, etc.).

## 🔥 Key Features
- **Instant Playback via Telegram Cache:** Uploads played tracks to `@MYYYYMUSIIICCDATAAAAA` and caches permanent Telegram `file_id` in MongoDB for `< 0.5s` replays.
- **JioSaavn 320kbps Integration:** Direct high-speed CDN audio extraction (`/saavn/stream`) with zero YouTube 403 blocks.
- **YouTube Bypass (yt-dlp):** Android & Web player client fallback.
- **API Protection & Rate Limiting:** 40 req/min per API key sliding window filter.
- **Telegram Key Bot (@testaayu113bot):** Key generation, regeneration, statistics, and Force-Join channel verification.

## 🚀 One-Click Deploy on Render

1. Create a new **Web Service** on [Render](https://render.com).
2. Connect this repository (`alonepro098/aayuapi`).
3. Set **Runtime:** `Docker`
4. Environment Variables:
   - `PORT`: `8080`
   - `MONGO_URI`: `mongodb+srv://...`
   - `BOT_TOKEN`: `8773109156:AAEGjbbG8Li_pJS5lpfkCnytAJG3sBC5LLE`
   - `FORCE_JOIN`: `@ROZENTOOLS`
   - `AUDIO_DUMP`: `@MYYYYMUSIIICCDATAAAAA`
5. Click **Deploy Web Service**!

Render will automatically bind port 8080 and give you a permanent HTTPS URL (e.g. `https://aayuapi.onrender.com`).
