import sys
import io
import time
import threading
import uvicorn
import config

if sys.platform == "win32":
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    except Exception:
        pass

from api_server import app

def run_bot_safe():
    """Runs Telegram bot polling safely in background.
    If another instance is polling the same bot token (409 Conflict),
    it will wait and retry without ever crashing the API server."""
    try:
        import bot
        while True:
            try:
                print(f"[TELEGRAM BOT] Polling @{config.BOT_USERNAME}...")
                bot.bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=20)
            except Exception as e:
                print(f"[TELEGRAM BOT NOTICE]: {e}")
                print("[TELEGRAM BOT] Sleeping 20s before reconnecting (API remains unaffected)...")
                time.sleep(20)
    except Exception as e:
        print(f"[TELEGRAM BOT INIT ERROR]: {e}")

if __name__ == "__main__":
    print("=" * 60)
    print("🔥 Starting AayuBots Complete Music API & Bot System 🔥")
    print("🌐 Database: MongoDB Connected")
    print(f"🤖 Bot: @{config.BOT_USERNAME}")
    print(f"⚡ FastAPI: Running on port {config.API_PORT}")
    print("=" * 60)

    # 1. Start Telegram Key Bot safely in background thread
    bot_thread = threading.Thread(target=run_bot_safe, daemon=True)
    bot_thread.start()

    # 2. Run FastAPI in MAIN thread (Guarantees API stays alive 24/7 on Render)
    print(f"🚀 [API SERVER] Starting on http://{config.API_HOST}:{config.API_PORT} ...")
    uvicorn.run(app, host=config.API_HOST, port=config.API_PORT, log_level="info")
