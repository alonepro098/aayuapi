import telebot
from telebot import types
import config
import database
import datetime
import html

bot = telebot.TeleBot(config.BOT_TOKEN)

def safe_send(chat_id: int, text: str, reply_markup=None):
    """Safely sends HTML message with automatic plain-text fallback."""
    try:
        return bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=reply_markup)
    except Exception:
        clean = (
            text.replace("<b>", "").replace("</b>", "")
            .replace("<i>", "").replace("</i>", "")
            .replace("<code>", "`").replace("</code>", "`")
            .replace("<pre>", "```\n").replace("</pre>", "\n```")
        )
        return bot.send_message(chat_id, clean, reply_markup=reply_markup)

def check_force_join(user_id: int) -> bool:
    """Verifies whether the user is subscribed to the mandatory Telegram channel."""
    # List of candidate channels in priority order
    channels = [config.FORCE_JOIN_CHANNEL, "@frozentools"]
    
    for ch in channels:
        if not ch:
            continue
        try:
            member = bot.get_chat_member(ch, user_id)
            if member.status in ["creator", "administrator", "member", "restricted"]:
                return True
            if member.status in ["left", "kicked"]:
                return False
        except Exception as e:
            err = str(e).lower()
            if "member list is inaccessible" in err:
                # Bot needs administrator status in the channel to inspect members
                print(f"[F-SUB NOTICE] Promote @testaayu113bot to Admin in {ch} to enforce strict F-Sub.")
                return True
            if "chat not found" in err:
                continue
    return True

def get_fsub_keyboard():
    channel = config.FORCE_JOIN_CHANNEL or "@frozentools"
    clean = channel.replace("@", "")
    keyboard = types.InlineKeyboardMarkup(row_width=1)
    b1 = types.InlineKeyboardButton("📢 Join Channel", url=f"https://t.me/{clean}")
    b2 = types.InlineKeyboardButton("🔄 Verify & Proceed", callback_data="cb_verify_fsub")
    keyboard.add(b1, b2)
    return keyboard

def send_fsub_warning(chat_id: int):
    ch = config.FORCE_JOIN_CHANNEL or "@frozentools"
    text = (
        f"⚠️ <b>Access Restricted! Channel Join Required</b>\n\n"
        f"AayuBots Music API use karne ya API Key pane ke liye aapko hamara official updates channel join karna compulsory hai.\n\n"
        f"📢 <b>Channel:</b> {ch}\n\n"
        f"👉 Pehle niche diye button se channel join karein, fir <b>Verify &amp; Proceed</b> dabayein!"
    )
    safe_send(chat_id, text, reply_markup=get_fsub_keyboard())

def get_main_keyboard():
    keyboard = types.InlineKeyboardMarkup(row_width=2)
    b1 = types.InlineKeyboardButton("🔑 Get API Key", callback_data="cb_getkey")
    b2 = types.InlineKeyboardButton("📊 My Key & Stats", callback_data="cb_mykey")
    b3 = types.InlineKeyboardButton("🔄 Regenerate Key", callback_data="cb_regen")
    b4 = types.InlineKeyboardButton("🌐 API Docs & Guide", callback_data="cb_docs")
    b5 = types.InlineKeyboardButton("📈 Platform Stats", callback_data="cb_stats")
    b6 = types.InlineKeyboardButton("🆘 Support", url="https://t.me/frozentools")
    keyboard.add(b1, b2)
    keyboard.add(b3, b4)
    keyboard.add(b5, b6)
    return keyboard

@bot.message_handler(commands=["start"])
def handle_start(message: types.Message):
    user = message.from_user
    name = html.escape(user.first_name or "User")
    database.register_user(user.id, user.username, user.first_name)
    
    # Check Force Join
    if not check_force_join(user.id):
        send_fsub_warning(message.chat.id)
        return
    
    welcome_text = (
        f"👋 <b>Namaste {name}!</b>\n\n"
        f"⚡ <b>Welcome to AayuBots High-Speed Music Engine!</b>\n\n"
        f"Ye bot Telegram Music Bots (jaise <i>ShrutiMusic, Yukki, AnonX</i>) ke liye "
        f"high-speed YouTube, JioSaavn &amp; Telegram Cache stream keys provide karta hai.\n\n"
        f"🔥 <b>Key Features:</b>\n"
        f"• <b>Telegram Audio Cache:</b> Permanent instant playback (&lt; 0.5s)\n"
        f"• <b>JioSaavn 320kbps:</b> Direct CDN audio (No YT 403 blocks)\n"
        f"• <b>Anti-DDoS Protection:</b> Smart Rate Limiting\n\n"
        f"Niche diye buttons se apni <b>API Key</b> generate karein 👇"
    )
    safe_send(message.chat.id, welcome_text, reply_markup=get_main_keyboard())

@bot.message_handler(commands=["getkey"])
def cmd_getkey(message: types.Message):
    if not check_force_join(message.from_user.id):
        send_fsub_warning(message.chat.id)
        return
    generate_key_flow(message.chat.id, message.from_user)

@bot.message_handler(commands=["mykey"])
def cmd_mykey(message: types.Message):
    if not check_force_join(message.from_user.id):
        send_fsub_warning(message.chat.id)
        return
    mykey_flow(message.chat.id, message.from_user)

@bot.message_handler(commands=["regenkey"])
def cmd_regenkey(message: types.Message):
    if not check_force_join(message.from_user.id):
        send_fsub_warning(message.chat.id)
        return
    regen_key_flow(message.chat.id, message.from_user)

@bot.message_handler(commands=["stats"])
def cmd_stats(message: types.Message):
    stats_flow(message.chat.id)

@bot.message_handler(commands=["docs", "help"])
def cmd_docs(message: types.Message):
    docs_flow(message.chat.id)

# ----------------- Callback Handlers -----------------

@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call: types.CallbackQuery):
    user = call.from_user
    database.register_user(user.id, user.username, user.first_name)
    chat_id = call.message.chat.id

    if call.data == "cb_verify_fsub":
        if check_force_join(user.id):
            try:
                bot.answer_callback_query(call.id, "✅ Verification Successful! Welcome.", show_alert=False)
            except Exception: pass
            generate_key_flow(chat_id, user)
        else:
            try:
                bot.answer_callback_query(call.id, "❌ Aapne abhi tak channel join nahi kiya! Pehle join karein.", show_alert=True)
            except Exception: pass
        return

    # Check F-Sub for key operations
    if call.data in ["cb_getkey", "cb_regen"] and not check_force_join(user.id):
        try:
            bot.answer_callback_query(call.id, "⚠️ Pehle channel join karein!", show_alert=True)
        except Exception: pass
        send_fsub_warning(chat_id)
        return

    if call.data == "cb_getkey":
        generate_key_flow(chat_id, user)
    elif call.data == "cb_mykey":
        mykey_flow(chat_id, user)
    elif call.data == "cb_regen":
        regen_key_flow(chat_id, user)
    elif call.data == "cb_docs":
        docs_flow(chat_id)
    elif call.data == "cb_stats":
        stats_flow(chat_id)
    
    try:
        bot.answer_callback_query(call.id)
    except Exception:
        pass

# ----------------- Business Flows -----------------

def generate_key_flow(chat_id: int, user):
    existing = database.get_user_key(user.id)
    if existing:
        key = existing["api_key"]
        reqs = existing.get("total_requests", 0)
        safe_send(
            chat_id,
            f"ℹ️ <b>Aapki API Key already active hai:</b>\n\n"
            f"🔑 <code>{key}</code> <i>(Tap to Copy)</i>\n\n"
            f"📊 <b>Total Requests:</b> {reqs}\n"
            f"🛡️ <b>Status:</b> Active\n\n"
            f"Agar nayi key chahiye toh <b>Regenerate Key</b> use karein.",
            reply_markup=get_main_keyboard()
        )
        return

    new_key = database.generate_api_key(user.id, user.username)
    safe_send(
        chat_id,
        f"🎉 <b>Aapki New API Key Successfully Generate Ho Gayi!</b>\n\n"
        f"🔑 <b>API Key:</b>\n"
        f"<code>{new_key}</code> <i>(Tap to Copy)</i>\n\n"
        f"📌 <b>Music Bot Setup:</b>\n"
        f"Apne Music Bot ke <code>config.py</code> ya <code>.env</code> me ye dalein:\n"
        f"<code>API_KEY = {new_key}</code>\n"
        f"<code>API_URL = http://localhost:8080</code>\n\n"
        f"⚠️ <i>Is key ko safe rakhein aur kisi ke saath share na karein!</i>",
        reply_markup=get_main_keyboard()
    )

def mykey_flow(chat_id: int, user):
    data = database.get_user_key(user.id)
    if not data:
        safe_send(
            chat_id,
            "❌ <b>Aapke paas koi active API Key nahi hai!</b>\n\n"
            "Nayi key generate karne ke liye <b>🔑 Get API Key</b> button dabayein.",
            reply_markup=get_main_keyboard()
        )
        return

    created = data.get("created_at")
    created_str = created.strftime("%d-%b-%Y %H:%M UTC") if isinstance(created, datetime.datetime) else "N/A"
    username_safe = html.escape(user.username or user.first_name or "User")

    safe_send(
        chat_id,
        f"📊 <b>Aapka API Account Overview:</b>\n\n"
        f"👤 <b>User:</b> @{username_safe}\n"
        f"🔑 <b>API Key:</b> <code>{data.get('api_key')}</code>\n"
        f"💎 <b>Plan:</b> {data.get('plan', 'Standard')}\n"
        f"🚀 <b>Total Songs Streamed:</b> {data.get('total_requests', 0)}\n"
        f"📅 <b>Created:</b> {created_str}\n"
        f"🟢 <b>Status:</b> Active",
        reply_markup=get_main_keyboard()
    )

def regen_key_flow(chat_id: int, user):
    new_key = database.generate_api_key(user.id, user.username)
    safe_send(
        chat_id,
        f"🔄 <b>Purani key revoke kar di gayi hai!</b>\n\n"
        f"✨ <b>Aapki Fresh API Key:</b>\n"
        f"<code>{new_key}</code> <i>(Tap to Copy)</i>\n\n"
        f"⚠️ <i>Apne bot me new key update kar lein warna puraana bot chalna band ho jayega.</i>",
        reply_markup=get_main_keyboard()
    )

def stats_flow(chat_id: int):
    st = database.get_system_stats()
    safe_send(
        chat_id,
        f"📈 <b>Live System Statistics:</b>\n\n"
        f"👥 <b>Total Developers / Users:</b> {st['total_users']}\n"
        f"🔑 <b>Total Active Keys:</b> {st['active_keys']}\n"
        f"⚡ <b>Total Songs Processed:</b> {st['total_requests']}\n"
        f"💾 <b>Cached Songs in Telegram Dump:</b> {st.get('total_cached_songs', 0)}\n"
        f"🟢 <b>API Engine:</b> Online 🚀",
        reply_markup=get_main_keyboard()
    )

def docs_flow(chat_id: int):
    safe_send(
        chat_id,
        f"📖 <b>API Integration Quickstart:</b>\n\n"
        f"<b>1. Song Download Endpoint (MusicBot):</b>\n"
        f"<code>GET /download?url=VIDEO_ID&amp;type=audio&amp;api_key=YOUR_KEY</code>\n\n"
        f"<b>2. JioSaavn Direct 320kbps Stream:</b>\n"
        f"<code>GET /saavn/stream?query=kesariya&amp;api_key=YOUR_KEY</code>\n\n"
        f"<b>3. Config in Bot:</b>\n"
        f"<code>API_URL = https://your-domain.com</code>\n"
        f"<code>API_KEY = YOUR_KEY</code>\n",
        reply_markup=get_main_keyboard()
    )

if __name__ == "__main__":
    print("🤖 Telegram KeyBot started on @testaayu113bot...")
    bot.infinity_polling(skip_pending=True)
