import os

# MongoDB Configuration
MONGO_URI = os.getenv("MONGO_URI", "mongodb+srv://ayushop:ayushop210@cluster0.gklnc.mongodb.net/?retryWrites=true&w=majority")
DB_NAME = "MusicApiSystem"

# Telegram Bot Configuration
BOT_TOKEN = os.getenv("BOT_TOKEN", "8773109156:AAEGjbbG8Li_pJS5lpfkCnytAJG3sBC5LLE")
BOT_USERNAME = "testaayu113bot"

# Admin Telegram IDs (Put your own numeric Telegram user ID here)
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "0").split(",") if x.isdigit()]

# Telegram Channels
FORCE_JOIN_CHANNEL = os.getenv("FORCE_JOIN", "@ROZENTOOLS")
AUDIO_DUMP_CHANNEL = os.getenv("AUDIO_DUMP", "@MYYYYMUSIIICCDATAAAAA")

# Security & Rate Limiting
RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", 40))

# API Server Configuration
API_HOST = "0.0.0.0"
API_PORT = int(os.getenv("PORT", 8080))
API_TITLE = "AayuBots Streaming Engine"
API_VERSION = "2.1.0"

# YouTube sources
SHRUTI_API_URL = os.getenv("SHRUTI_API_URL", "https://api.shrutibots.in").rstrip("/")
SHRUTI_API_KEY = os.getenv("SHRUTI_API_KEY") or "ShrutiBotsjKntdKDX4TsyoIphy1Pp"
YTDLP_COOKIES_FILE = os.getenv("YTDLP_COOKIES_FILE", "")
CACHE_DIR = os.getenv("CACHE_DIR", "temp_cache")
CACHE_MAX_MB = int(os.getenv("CACHE_MAX_MB", 500))
