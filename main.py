import threading
import sys
import io
import uvicorn
import config

if sys.platform == "win32":
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    except Exception:
        pass
from api_server import app
import bot

def start_api():
    print(f"🚀 [API SERVER] Starting on http://{config.API_HOST}:{config.API_PORT} ...")
    uvicorn.run(app, host=config.API_HOST, port=config.API_PORT, log_level="info")

def start_bot():
    print(f"🤖 [TELEGRAM BOT] Starting @{config.BOT_USERNAME} ...")
    try:
        bot.bot.infinity_polling(skip_pending=True)
    except Exception as e:
        print(f"❌ [TELEGRAM BOT ERROR]: {e}")

if __name__ == "__main__":
    print("=" * 60)
    print("🔥 Starting AayuBots Complete Music API & Bot System 🔥")
    print(f"🌐 Database: MongoDB Connected")
    print(f"🤖 Bot: @{config.BOT_USERNAME}")
    print(f"⚡ FastAPI: Running on port {config.API_PORT}")
    print("=" * 60)

    # Run FastAPI in a dedicated background thread
    api_thread = threading.Thread(target=start_api, daemon=True)
    api_thread.start()

    # Run Telegram Bot in main thread (for handling signals/reconnects)
    start_bot()
