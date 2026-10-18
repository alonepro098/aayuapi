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
