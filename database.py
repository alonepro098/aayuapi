import uuid
import datetime
from pymongo import MongoClient
import config

client = MongoClient(config.MONGO_URI)
db = client[config.DB_NAME]

keys_col = db["api_keys"]
users_col = db["users"]
stats_col = db["api_stats"]
audio_cache_col = db["telegram_audio_cache"]

# Create index on video_id for instant O(1) cache lookups
audio_cache_col.create_index("video_id", unique=True)

def register_user(user_id: int, username: str = None, first_name: str = ""):
    """Registers or updates user profile in database."""
    users_col.update_one(
        {"user_id": user_id},
        {
            "$set": {
                "user_id": user_id,
                "username": username,
                "first_name": first_name,
                "last_active": datetime.datetime.utcnow()
            },
            "$setOnInsert": {
                "joined_at": datetime.datetime.utcnow(),
                "is_banned": False
            }
        },
        upsert=True
    )

def is_user_banned(user_id: int) -> bool:
    """Checks if user is banned from generating keys."""
    user = users_col.find_one({"user_id": user_id})
    return bool(user and user.get("is_banned", False))

def generate_api_key(user_id: int, username: str = None, plan: str = "Standard"):
    """Generates a new API key for the user, revoking old ones if existing."""
    # Revoke old keys
    keys_col.update_many({"user_id": user_id, "is_active": True}, {"$set": {"is_active": False, "revoked_at": datetime.datetime.utcnow()}})
    
    # Generate a sleek token like AAYU-API-XXXX-XXXX
    random_hex = uuid.uuid4().hex.upper()
    api_key = f"AAYU-API-{random_hex[:4]}-{random_hex[4:12]}"
    
    key_doc = {
        "user_id": user_id,
        "username": username,
        "api_key": api_key,
        "plan": plan,
        "is_active": True,
        "created_at": datetime.datetime.utcnow(),
        "total_requests": 0,
        "daily_requests": 0,
        "last_used": None
    }
    keys_col.insert_one(key_doc)
    return api_key

def get_user_key(user_id: int):
    """Fetches user's current active key if available."""
    return keys_col.find_one({"user_id": user_id, "is_active": True})

def validate_key(api_key: str):
    """Validates an API key and increments usage count."""
    if not api_key:
        return False, "Missing API Key"
    
    key_doc = keys_col.find_one({"api_key": api_key, "is_active": True})
    if not key_doc:
        return False, "Invalid or Revoked API Key"
    
    # Check if user is banned
    if is_user_banned(key_doc.get("user_id", 0)):
        return False, "User account is suspended"
    
    # Increment counter
    keys_col.update_one(
        {"_id": key_doc["_id"]},
        {
            "$inc": {"total_requests": 1, "daily_requests": 1},
            "$set": {"last_used": datetime.datetime.utcnow()}
        }
    )
    return True, key_doc

def revoke_key(api_key: str):
    """Revokes an API key manually."""
    return keys_col.update_one({"api_key": api_key}, {"$set": {"is_active": False, "revoked_at": datetime.datetime.utcnow()}})

# ----------------- Telegram Audio Cache System -----------------

def get_cached_telegram_audio(video_id: str):
    """Retrieves cached telegram file_id for instant zero-latency playback."""
    if not video_id:
        return None
    return audio_cache_col.find_one({"video_id": video_id})

def save_cached_telegram_audio(video_id: str, file_id: str, title: str = "", duration: int = 0, message_id: int = 0, source: str = ""):
    """Saves uploaded audio file_id from the dump channel permanently into MongoDB."""
    if not video_id or not file_id:
        return None
    
    doc = {
        "video_id": video_id,
        "file_id": file_id,
        "title": title,
        "duration": duration,
        "message_id": message_id,
        "source": source,
        "updated_at": datetime.datetime.utcnow()
    }
    return audio_cache_col.update_one(
        {"video_id": video_id},
        {"$set": doc, "$setOnInsert": {"created_at": datetime.datetime.utcnow()}},
        upsert=True
    )

def get_system_stats():
    """Returns overall platform metrics."""
    total_users = users_col.count_documents({})
    total_keys = keys_col.count_documents({})
    active_keys = keys_col.count_documents({"is_active": True})
    total_cached_songs = audio_cache_col.count_documents({})
    
    # Aggregate total requests
    pipeline = [{"$group": {"_id": None, "total": {"$sum": "$total_requests"}}}]
    res = list(keys_col.aggregate(pipeline))
    total_requests = res[0]["total"] if res else 0
    
    return {
        "total_users": total_users,
        "total_keys": total_keys,
        "active_keys": active_keys,
        "total_requests": total_requests,
        "total_cached_songs": total_cached_songs
    }
