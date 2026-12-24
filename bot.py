import telebot
from telebot import types
import config
import database
import datetime
import html
import os

bot = telebot.TeleBot(config.BOT_TOKEN)

START_IMG = getattr(config, "START_IMG_URL", "https://i.ibb.co/NnfW2VRQ/file-3734.jpg")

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
            .replace("<blockquote>", "").replace("</blockquote>", "")
        )
        return bot.send_message(chat_id, clean, reply_markup=reply_markup)

def safe_send_photo(chat_id: int, photo: str, caption: str, reply_markup=None):
    """Sends photo with styled HTML caption, falling back to text if photo fails."""
    try:
        return bot.send_photo(chat_id, photo, caption=caption, parse_mode="HTML", reply_markup=reply_markup)
    except Exception:
        return safe_send(chat_id, caption, reply_markup=reply_markup)

def check_force_join(user_id: int) -> bool:
    """Verifies whether the user is subscribed to the mandatory Telegram channel."""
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
                return True
            if "chat not found" in err:
                continue
            return True
    return True

def get_fsub_keyboard():
    channel = config.FORCE_JOIN_CHANNEL or "@frozentools"
    clean = channel.replace("@", "")
    keyboard = types.InlineKeyboardMarkup(row_width=1)
    b1 = types.InlineKeyboardButton("📢 ᴊᴏɪɴ ᴜᴘᴅᴀᴛᴇs ᴄʜᴀɴɴᴇʟ", url=f"https://t.me/{clean}")
    b2 = types.InlineKeyboardButton("⚡ ᴠᴇʀɪғʏ & ᴘʀᴏᴄᴇᴇᴅ", callback_data="cb_verify_fsub")
    keyboard.add(b1, b2)
    return keyboard

def send_fsub_warning(chat_id: int):
    ch = config.FORCE_JOIN_CHANNEL or "@frozentools"
    text = (
        f"<blockquote>⛔ <b>ᴀᴄᴄᴇss ʀᴇsᴛʀɪᴄᴛᴇᴅ • ᴊᴏɪɴ ʀᴇǫᴜɪʀᴇᴅ</b></blockquote>\n\n"
        f"<b>ʜᴇʏ ᴜsᴇʀ,</b>\n\n"
        f"ᴀᴀʏᴜʙᴏᴛs ᴍᴜsɪᴄ ᴇɴɢɪɴᴇ ᴜsᴇ ᴋᴀʀɴᴇ ʏᴀ <b>ᴀᴘɪ ᴋᴇʏ</b> ɢᴇɴᴇʀᴀᴛᴇ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ "
        f"ᴏғғɪᴄɪᴀʟ ᴜᴘᴅᴀᴛᴇs ᴄʜᴀɴɴᴇʟ ᴊᴏɪɴ ᴋᴀʀɴᴀ ᴄᴏᴍᴘᴜʟsᴏʀʏ ʜᴀɪ.\n\n"
        f"» <b>ᴄʜᴀɴɴᴇʟ:</b> {ch}\n\n"
        f"<blockquote>ᴘᴇʜʟᴇ ɴɪᴄʜᴇ ᴅɪʏᴇ ʙᴜᴛᴛᴏɴ sᴇ ᴄʜᴀɴɴᴇʟ ᴊᴏɪɴ ᴋᴀʀᴇɪɴ, ғɪʀ <b>ᴠᴇʀɪғʏ &amp; ᴘʀᴏᴄᴇᴇᴅ</b> ᴅᴀʙᴀʏᴇɪɴ!</blockquote>"
    )
    safe_send(chat_id, text, reply_markup=get_fsub_keyboard())

def get_main_keyboard():
    channel = config.FORCE_JOIN_CHANNEL or "@frozentools"
    clean = channel.replace("@", "")
    keyboard = types.InlineKeyboardMarkup(row_width=2)
    b1 = types.InlineKeyboardButton("🔑 ɢᴇᴛ ᴀᴘɪ ᴋᴇʏ", callback_data="cb_getkey")
    b2 = types.InlineKeyboardButton("📋 ᴍʏ ᴋᴇʏ & sᴛᴀᴛs", callback_data="cb_mykey")
    b3 = types.InlineKeyboardButton("🔄 ʀᴇɢᴇɴᴇʀᴀᴛᴇ", callback_data="cb_regen")
    b4 = types.InlineKeyboardButton("📖 ᴀᴘɪ ᴅᴏᴄs", callback_data="cb_docs")
    b5 = types.InlineKeyboardButton("📊 sʏsᴛᴇᴍ sᴛᴀᴛs", callback_data="cb_stats")
    b6 = types.InlineKeyboardButton("💬 sᴜᴘᴘᴏʀᴛ", url="https://t.me/frozentools")
    b7 = types.InlineKeyboardButton("📢 ᴏғғɪᴄɪᴀʟ ᴄʜᴀɴɴᴇʟ", url=f"https://t.me/{clean}")
    keyboard.add(b1, b2)
    keyboard.add(b3, b4)
    keyboard.add(b5, b6)
    keyboard.add(b7)
    return keyboard

@bot.message_handler(commands=["start"])
def handle_start(message: types.Message):
    user = message.from_user
    name = html.escape(user.first_name or "User")
    database.register_user(user.id, user.username, user.first_name)

    if not check_force_join(user.id):
        send_fsub_warning(message.chat.id)
        return

    welcome_text = (
        f"<blockquote>⚡ <b>ᴀᴀʏᴜʙᴏᴛs • ᴜʟᴛʀᴀ ᴍᴜsɪᴄ sᴛʀᴇᴀᴍɪɴɢ ᴀᴘɪ</b></blockquote>\n\n"
        f"👋 <b>ʜᴇʏ {name}</b>,\n\n"
        f"<blockquote>✦ <b>ᴡᴇʟᴄᴏᴍᴇ ᴛᴏ ᴀᴀʏᴜʙᴏᴛs ʜɪɢʜ-sᴘᴇᴇᴅ ᴍᴜsɪᴄ ᴇɴɢɪɴᴇ!</b>\n\n"
        f"⊚ <b>ᴘᴏᴡᴇʀᴇᴅ ʙʏ:</b> ʏᴛ-ᴅʟᴘ ᴀɴᴅʀᴏɪᴅ &amp; ᴊɪᴏsᴀᴀᴠɴ 𝟹𝟸𝟶ᴋʙᴘs\n"
        f"⊚ <b>ʟᴀᴛᴇɴᴄʏ:</b> &lt; 𝟶.𝟸s ɪɴsᴛᴀɴᴛ sᴛʀᴇᴀᴍ ʀᴇsᴘᴏɴsᴇ\n"
        f"⊚ <b>ʙᴜғғᴇʀɪɴɢ:</b> ᴢᴇʀᴏ ʟᴀɢ • ɴᴏ ɪᴘ ʙʟᴏᴄᴋs\n"
        f"⊚ <b>ᴄᴏᴠᴇʀᴀɢᴇ:</b> 𝟷𝟶𝟶% ᴀʟʟ sᴏɴɢs &amp; ᴘᴀᴋɪsᴛᴀɴɪ ᴏsᴛs</blockquote>\n\n"
        f"<b>🚀 ᴋᴇʏ ғᴇᴀᴛᴜʀᴇs :</b>\n"
        f"» <b>ᴛᴇʟᴇɢʀᴀᴍ ᴀᴜᴅɪᴏ ᴄᴀᴄʜᴇ :</b> ᴘᴇʀᴍᴀɴᴇɴᴛ ɪɴsᴛᴀɴᴛ ᴘʟᴀʏʙᴀᴄᴋ\n"
        f"» <b>ᴊɪᴏsᴀᴀᴠɴ 𝟹𝟸𝟶ᴋʙᴘs ᴄᴅɴ :</b> ᴄʀʏsᴛᴀʟ ᴄʟᴇᴀʀ ʜᴅ sᴏᴜɴᴅ\n"
        f"» <b>ɢᴇᴏ-ʙʟᴏᴄᴋ ʙʏᴘᴀss :</b> ᴀᴜᴛᴏ-sᴋɪᴘ ʙʟᴏᴄᴋᴇᴅ ᴠɪᴅᴇᴏs\n"
        f"» <b>ᴀɴᴛɪ-ᴅᴅᴏs ᴘʀᴏᴛᴇᴄᴛɪᴏɴ :</b> sᴍᴀʀᴛ ʀᴀᴛᴇ ʟɪᴍɪᴛɪɴɢ\n\n"
        f"<blockquote>💡 <i>ɴɪᴄʜᴇ ᴅɪʏᴇ ɢᴀʏᴇ ʙᴜᴛᴛᴏɴs sᴇ ᴀᴘɴɪ <b>ᴀᴘɪ ᴋᴇʏ</b> ɢᴇɴᴇʀᴀᴛᴇ ᴋᴀʀᴇɪɴ!</i></blockquote>"
    )
    safe_send_photo(message.chat.id, START_IMG, welcome_text, reply_markup=get_main_keyboard())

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
                bot.answer_callback_query(call.id, "✅ ᴠᴇʀɪғɪᴄᴀᴛɪᴏɴ sᴜᴄᴄᴇssғᴜʟ! ᴡᴇʟᴄᴏᴍᴇ.", show_alert=False)
            except Exception: pass
            generate_key_flow(chat_id, user)
        else:
            try:
                bot.answer_callback_query(call.id, "❌ ᴀᴀᴘɴᴇ ᴀʙʜɪ ᴛᴀᴋ ᴄʜᴀɴɴᴇʟ ᴊᴏɪɴ ɴᴀʜɪ ᴋɪʏᴀ! ᴘᴇʜʟᴇ ᴊᴏɪɴ ᴋᴀʀᴇɪɴ.", show_alert=True)
            except Exception: pass
        return

    if call.data in ["cb_getkey", "cb_regen"] and not check_force_join(user.id):
        try:
            bot.answer_callback_query(call.id, "⚠️ ᴘᴇʜʟᴇ ᴄʜᴀɴɴᴇʟ ᴊᴏɪɴ ᴋᴀʀᴇɪɴ!", show_alert=True)
        except Exception: pass
        send_fsub_warning(chat_id)
        return

    if call.data == "cb_getkey":
        try: bot.answer_callback_query(call.id)
        except Exception: pass
        generate_key_flow(chat_id, user)

    elif call.data == "cb_mykey":
        try: bot.answer_callback_query(call.id)
        except Exception: pass
        mykey_flow(chat_id, user)

    elif call.data == "cb_regen":
        try: bot.answer_callback_query(call.id)
        except Exception: pass
        regen_key_flow(chat_id, user)

    elif call.data == "cb_stats":
        try: bot.answer_callback_query(call.id)
        except Exception: pass
        stats_flow(chat_id)

    elif call.data == "cb_docs":
        try: bot.answer_callback_query(call.id)
        except Exception: pass
        docs_flow(chat_id)

    elif call.data == "cb_home":
        try: bot.answer_callback_query(call.id)
        except Exception: pass
        handle_start(call.message)

def generate_key_flow(chat_id: int, user):
    existing = database.get_user_key(user.id)
    if existing:
        text = (
            f"<blockquote>🔑 <b>ʏᴏᴜʀ ᴀᴀʏᴜʙᴏᴛs ᴀᴘɪ ᴋᴇʏ</b></blockquote>\n\n"
            f"<b>ʏᴏᴜ ᴀʟʀᴇᴀᴅʏ ʜᴀᴠᴇ ᴀɴ ᴀᴄᴛɪᴠᴇ ᴀᴘɪ ᴋᴇʏ :</b>\n\n"
            f"<code>{existing['api_key']}</code> (<i>ᴛᴀᴘ ᴛᴏ ᴄᴏᴘʏ</i>)\n\n"
            f"» <b>ᴛᴏᴛᴀʟ ʀᴇǫᴜᴇsᴛs:</b> <code>{existing['total_requests']}</code>\n"
            f"» <b>sᴛᴀᴛᴜs:</b> <code>{existing['status'].upper()}</code>\n"
            f"» <b>ʀᴀᴛᴇ ʟɪᴍɪᴛ:</b> <code>{config.RATE_LIMIT_PER_MINUTE} ʀᴇǫ/ᴍɪɴ</code>\n\n"
            f"<blockquote>📌 <i>ᴀᴘɴᴇ ᴍᴜsɪᴄ ʙᴏᴛ ᴋᴇ <code>config.py</code> ᴍᴇɪɴ <code>API_KEY</code> ᴋᴏ ɪs ᴋᴇʏ sᴇ ʀᴇᴘʟᴀᴄᴇ ᴋᴀʀᴇɪɴ!</i></blockquote>"
        )
    else:
        new_key = database.generate_api_key(user.id, user.username or user.first_name)
        text = (
            f"<blockquote>🎉 <b>ᴀᴘɪ ᴋᴇʏ ɢᴇɴᴇʀᴀᴛᴇᴅ sᴜᴄᴄᴇssғᴜʟʟʏ!</b></blockquote>\n\n"
            f"<b>ʏᴏᴜʀ ɴᴇᴡ ᴀᴀʏᴜʙᴏᴛs ᴀᴘɪ ᴋᴇʏ :</b>\n\n"
            f"<code>{new_key}</code> (<i>ᴛᴀᴘ ᴛᴏ ᴄᴏᴘʏ</i>)\n\n"
            f"» <b>ʀᴀᴛᴇ ʟɪᴍɪᴛ:</b> <code>{config.RATE_LIMIT_PER_MINUTE} ʀᴇǫ/ᴍɪɴ</code>\n"
            f"» <b>ᴇxᴘɪʀʏ:</b> <code>ɴᴇᴠᴇʀ (ʟɪғᴇᴛɪᴍᴇ ғʀᴇᴇ)</code>\n"
            f"» <b>ғᴇᴀᴛᴜʀᴇs:</b> <code>𝟹𝟸𝟶ᴋʙᴘs + ᴛɢ ᴄᴀᴄʜᴇ + ʏᴛ-ᴅʟᴘ</code>\n\n"
            f"<blockquote>📌 <i>ᴀᴘɴᴇ ᴍᴜsɪᴄ ʙᴏᴛ ᴋᴇ <code>config.py</code> ᴍᴇɪɴ <code>API_KEY = \"{new_key}\"</code> sᴇᴛ ᴋᴀʀᴇɪɴ!</i></blockquote>"
        )
    keyboard = types.InlineKeyboardMarkup(row_width=2)
    b1 = types.InlineKeyboardButton("🔄 ʀᴇɢᴇɴᴇʀᴀᴛᴇ", callback_data="cb_regen")
    b2 = types.InlineKeyboardButton("📖 ᴀᴘɪ ᴅᴏᴄs", callback_data="cb_docs")
    b3 = types.InlineKeyboardButton("🔙 ʙᴀᴄᴋ ᴛᴏ ᴍᴇɴᴜ", callback_data="cb_home")
    keyboard.add(b1, b2)
    keyboard.add(b3)
    safe_send(chat_id, text, reply_markup=keyboard)

def mykey_flow(chat_id: int, user):
    key_info = database.get_user_key(user.id)
    if not key_info:
        text = (
            f"<blockquote>❌ <b>ɴᴏ ᴀᴘɪ ᴋᴇʏ ғᴏᴜɴᴅ!</b></blockquote>\n\n"
            f"Aapne abhi tak koi API Key generate nahi ki hai.\n\n"
            f"Niche diye <b>ɢᴇᴛ ᴀᴘɪ ᴋᴇʏ</b> button par click karke apni key prapt karein!"
        )
        keyboard = types.InlineKeyboardMarkup(row_width=1)
        keyboard.add(types.InlineKeyboardButton("🔑 ɢᴇᴛ ᴀᴘɪ ᴋᴇʏ", callback_data="cb_getkey"))
        keyboard.add(types.InlineKeyboardButton("🔙 ʙᴀᴄᴋ ᴛᴏ ᴍᴇɴᴜ", callback_data="cb_home"))
        return safe_send(chat_id, text, reply_markup=keyboard)

    created_at = key_info.get("created_at")
    created_str = created_at.strftime("%Y-%m-%d %H:%M") if isinstance(created_at, datetime.datetime) else "N/A"
    last_used = key_info.get("last_used")
    used_str = last_used.strftime("%Y-%m-%d %H:%M") if isinstance(last_used, datetime.datetime) else "Never"

    text = (
        f"<blockquote>📋 <b>ʏᴏᴜʀ ᴀᴘɪ ᴋᴇʏ ᴅᴇᴛᴀɪʟs &amp; sᴛᴀᴛs</b></blockquote>\n\n"
        f"» <b>ᴀᴘɪ ᴋᴇʏ:</b> <code>{key_info['api_key']}</code>\n"
        f"» <b>sᴛᴀᴛᴜs:</b> <code>{key_info.get('status', 'active').upper()}</code>\n"
        f"» <b>ᴛᴏᴛᴀʟ ʀᴇǫᴜᴇsᴛs:</b> <code>{key_info.get('total_requests', 0)}</code>\n"
        f"» <b>ʀᴀᴛᴇ ʟɪᴍɪᴛ:</b> <code>{config.RATE_LIMIT_PER_MINUTE} ʀᴇǫ/ᴍɪɴ</code>\n"
        f"» <b>ᴄʀᴇᴀᴛᴇᴅ ᴏɴ:</b> <code>{created_str} UTC</code>\n"
        f"» <b>ʟᴀsᴛ ᴜsᴇᴅ:</b> <code>{used_str}</code>\n\n"
        f"<blockquote>💡 <i>ʏᴏᴜʀ ᴋᴇʏ ɪs ᴀᴄᴛɪᴠᴇ ᴀɴᴅ ʀᴇᴀᴅʏ ғᴏʀ ᴜʟᴛʀᴀ-ғᴀsᴛ sᴛʀᴇᴀᴍɪɴɢ!</i></blockquote>"
    )
    keyboard = types.InlineKeyboardMarkup(row_width=2)
    b1 = types.InlineKeyboardButton("🔄 ʀᴇɢᴇɴᴇʀᴀᴛᴇ", callback_data="cb_regen")
    b2 = types.InlineKeyboardButton("📖 sᴇᴛᴜᴘ ᴅᴏᴄs", callback_data="cb_docs")
    b3 = types.InlineKeyboardButton("🔙 ʙᴀᴄᴋ ᴛᴏ ᴍᴇɴᴜ", callback_data="cb_home")
    keyboard.add(b1, b2)
    keyboard.add(b3)
    safe_send(chat_id, text, reply_markup=keyboard)

def regen_key_flow(chat_id: int, user):
    new_key = database.generate_api_key(user.id, user.username or user.first_name)
    text = (
        f"<blockquote>🔄 <b>ᴀᴘɪ ᴋᴇʏ ʀᴇɢᴇɴᴇʀᴀᴛᴇᴅ!</b></blockquote>\n\n"
        f"Aapki purani key invalidate kar di gayi hai. Nayi API Key:\n\n"
        f"<code>{new_key}</code> (<i>ᴛᴀᴘ ᴛᴏ ᴄᴏᴘʏ</i>)\n\n"
        f"<blockquote>⚠️ <b>ɪᴍᴘᴏʀᴛᴀɴᴛ:</b> ᴀᴘɴᴇ ᴍᴜsɪᴄ ʙᴏᴛ ᴋᴇ <code>config.py</code> ᴍᴇɪɴ ɴᴀʏɪ ᴋᴇʏ ᴜᴘᴅᴀᴛᴇ ᴋᴀʀᴋᴇ ʙᴏᴛ ʀᴇsᴛᴀʀᴛ ᴋᴀʀᴇɪɴ!</blockquote>"
    )
    keyboard = types.InlineKeyboardMarkup(row_width=1)
    keyboard.add(types.InlineKeyboardButton("🔙 ʙᴀᴄᴋ ᴛᴏ ᴍᴇɴᴜ", callback_data="cb_home"))
    safe_send(chat_id, text, reply_markup=keyboard)

def stats_flow(chat_id: int):
    stats = database.get_system_stats()
    text = (
        f"<blockquote>📊 <b>ᴀᴀʏᴜʙᴏᴛs ᴘʟᴀᴛғᴏʀᴍ sᴛᴀᴛɪsᴛɪᴄs</b></blockquote>\n\n"
        f"» <b>ᴛᴏᴛᴀʟ ʀᴇɢɪsᴛᴇʀᴇᴅ ᴜsᴇʀs:</b> <code>{stats.get('total_users', 0)}</code>\n"
        f"» <b>ᴛᴏᴛᴀʟ ᴀᴄᴛɪᴠᴇ ᴀᴘɪ ᴋᴇʏs:</b> <code>{stats.get('total_keys', 0)}</code>\n"
        f"» <b>ᴛᴏᴛᴀʟ ᴀᴘɪ ʀᴇǫᴜᴇsᴛs:</b> <code>{stats.get('total_requests', 0)}</code>\n"
        f"» <b>ᴛᴇʟᴇɢʀᴀᴍ ᴄᴀᴄʜᴇᴅ ᴛʀᴀᴄᴋs:</b> <code>{stats.get('cached_audios', 0)}</code>\n"
        f"» <b>ᴇɴɢɪɴᴇ ᴠᴇʀsɪᴏɴ:</b> <code>{config.API_VERSION}</code>\n"
        f"» <b>ᴜᴘᴛɪᴍᴇ / sᴛᴀᴛᴜs:</b> <code>𝟷𝟶𝟶% ᴏᴘᴇʀᴀᴛɪᴏɴᴀʟ 🟢</code>\n\n"
        f"<blockquote>⚡ <i>sᴇʀᴠɪɴɢ ʜɪɢʜ-sᴘᴇᴇᴅ 𝟹𝟸𝟶ᴋʙᴘs sᴛʀᴇᴀᴍs ᴡᴏʀʟᴅᴡɪᴅᴇ!</i></blockquote>"
    )
    keyboard = types.InlineKeyboardMarkup(row_width=1)
    keyboard.add(types.InlineKeyboardButton("🔙 ʙᴀᴄᴋ ᴛᴏ ᴍᴇɴᴜ", callback_data="cb_home"))
    safe_send(chat_id, text, reply_markup=keyboard)

def docs_flow(chat_id: int):
    api_url = getattr(config, "API_URL", "https://aayuapi.onrender.com")
    text = (
        f"<blockquote>📖 <b>ᴀᴀʏᴜʙᴏᴛs ᴀᴘɪ ɪɴᴛᴇɢʀᴀᴛɪᴏɴ ɢᴜɪᴅᴇ</b></blockquote>\n\n"
        f"<b>𝟷. sᴇᴛᴜᴘ ɪɴ ʏᴏᴜʀ ᴍᴜsɪᴄ ʙᴏᴛ (config.py):</b>\n"
        f"<pre>"
        f"API_URL = \"{api_url}\"\n"
        f"API_KEY = \"YOUR_GENERATED_API_KEY\"\n"
        f"</pre>\n\n"
        f"<b>𝟸. ᴀᴠᴀɪʟᴀʙʟᴇ ᴇɴᴅᴘᴏɪɴᴛs:</b>\n"
        f"• <b>ᴅᴏᴡɴʟᴏᴀᴅ / sᴛʀᴇᴀᴍ:</b>\n"
        f"<code>GET /download?url={{video_id}}&amp;type=audio&amp;api_key={{key}}</code>\n\n"
        f"• <b>sᴇᴀʀᴄʜ (ʏᴛ-ᴅʟᴘ ᴀɴᴅʀᴏɪᴅ):</b>\n"
        f"<code>GET /search?query={{song_name}}&amp;limit=1&amp;api_key={{key}}</code>\n\n"
        f"• <b>ᴘʀᴇғᴇᴛᴄʜ (ᴏɴ ǫᴜᴇᴜᴇ):</b>\n"
        f"<code>GET /prefetch?url={{video_id}}&amp;api_key={{key}}</code>\n\n"
        f"<blockquote>💡 <i>ғᴏʀ ᴀɴʏ ʜᴇʟᴘ, ᴊᴏɪɴ ᴏᴜʀ sᴜᴘᴘᴏʀᴛ ɢʀᴏᴜᴘ!</i></blockquote>"
    )
    keyboard = types.InlineKeyboardMarkup(row_width=2)
    keyboard.add(types.InlineKeyboardButton("💬 sᴜᴘᴘᴏʀᴛ", url="https://t.me/frozentools"))
    keyboard.add(types.InlineKeyboardButton("🔙 ʙᴀᴄᴋ ᴛᴏ ᴍᴇɴᴜ", callback_data="cb_home"))
    safe_send(chat_id, text, reply_markup=keyboard)
