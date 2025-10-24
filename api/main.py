# --- Imports ---
import sqlite3 # Keep for potential error handling, but not primary use
import bcrypt
import base64
import os
import time
import random
from datetime import datetime
import emoji
import re
import json
from dotenv import load_dotenv
from groq import Groq
import nltk
import text2emotion as te
import firebase_admin
from firebase_admin import credentials, auth

from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

# --- NEW: Turso/libSQL Import ---
from libsql_client import create_client, Transaction, InStatement, InValue
from typing import List, Union # For type hinting with Turso

# --- Configuration & Setup ---
load_dotenv()
WEB_DIR = "web"
AVATAR_DIR = os.path.join(WEB_DIR, "avatars")
os.makedirs(AVATAR_DIR, exist_ok=True)

# --- Initialize Flask App ---
app = Flask(__name__)
CORS(app)

# --- NLTK Data Download ---
# (Keep the download_nltk_data function as before)
def download_nltk_data():
    """Checks for and downloads required NLTK data for text2emotion."""
    required_data = {
        'corpora/wordnet.zip': 'wordnet',
        'corpora/omw-1.4.zip': 'omw-1.4',
        'tokenizers/punkt.zip': 'punkt',
        'corpora/stopwords.zip': 'stopwords'
    }
    for zip_path, package_id in required_data.items():
        try:
            nltk.data.find(zip_path.replace('.zip', ''))
            print(f"✅ NLTK data '{package_id}' found.")
        except LookupError:
            print(f"⏳ NLTK data '{package_id}' not found. Downloading...")
            nltk.download(package_id)
            print(f"✅ NLTK data '{package_id}' downloaded successfully.")

# --- Firebase Initialization ---
# (Keep the Firebase init block as before)
try:
    if os.path.exists("serviceAccountKey.json"):
        cred = credentials.Certificate("serviceAccountKey.json")
        firebase_admin.initialize_app(cred)
        print("✅ Firebase Admin SDK initialized successfully from local file.")
    else:
         print("🔥 Firebase Service Account Key 'serviceAccountKey.json' not found.")
except Exception as e:
    print(f"🔥 Firebase Admin SDK initialization failed: {e}")

# --- Groq Client ---
# (Keep the Groq init block as before)
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = "openai/gpt-oss-120b"
groq = None
try:
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY not found in the local .env file.")
    groq = Groq(api_key=GROQ_API_KEY)
    print(f"✅ Groq client initialized successfully for {GROQ_MODEL}.")
except Exception as e:
    print(f"🔥 Groq client initialization failed: {e}")
    groq = None

# --- NEW: Turso Client Setup ---
TURSO_DB_URL = os.getenv("TURSO_DB_URL")
TURSO_AUTH_TOKEN = os.getenv("TURSO_AUTH_TOKEN")
turso_client = None

try:
    if not TURSO_DB_URL or not TURSO_AUTH_TOKEN:
        raise ValueError("TURSO_DB_URL or TURSO_AUTH_TOKEN not found in .env file.")
    # Use synchronous client for standard Flask routes
    turso_client = create_client(url=TURSO_DB_URL, auth_token=TURSO_AUTH_TOKEN)
    print("✅ Turso client initialized successfully.")
    # --- Schema Initialization (Run once or check existence) ---
    turso_client.batch([
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS profiles (
            user_id INTEGER PRIMARY KEY,
            display_name TEXT DEFAULT 'User',
            avatar_path TEXT DEFAULT 'avatars/default_avatar.png',
            status_message TEXT DEFAULT 'Hey there! I’m using Luvisa 💗',
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """,
        # In the turso_client.batch([...]) call in main.py:
        """
        CREATE TABLE IF NOT EXISTS profiles (
            user_id INTEGER PRIMARY KEY,
            display_name TEXT DEFAULT 'User',
            avatar_blob BLOB,  -- Changed from avatar_path TEXT
            status_message TEXT DEFAULT 'Hey there! I’m using Luvisa 💗',
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS chat_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            sender TEXT,
            message TEXT,
            timestamp TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    ])
    print("✅ Turso database schema ensured.")
except Exception as e:
    print(f"🔥 Turso client initialization or schema check failed: {e}")
    turso_client = None # Ensure client is None if setup fails


# --- Helper: Execute Turso Query ---
# Simplifies executing queries and handling potential client errors
def execute_turso_query(stmt: InStatement, params: Union[List[InValue], tuple] = None):
    if not turso_client:
        raise ConnectionError("Turso client not initialized.")
    try:
        # Pass params directly if using '?' placeholders
        return turso_client.execute(stmt, params if params else ())
    except Exception as e:
        print(f"🔥 Turso query error: {e} | SQL: {stmt} | Params: {params}")
        raise # Re-raise the exception to be caught by the route handler

# --- Helper: Execute Turso Batch ---
def execute_turso_batch(stmts: List[InStatement]):
     if not turso_client:
        raise ConnectionError("Turso client not initialized.")
     try:
        return turso_client.batch(stmts)
     except Exception as e:
        print(f"🔥 Turso batch error: {e} | Statements: {stmts}")
        raise

# --- Authentication Logic (Using Turso) ---

@app.route('/api/signup', methods=['POST'])
def signup_route():
    data = request.json
    email = data.get('email')
    password = data.get('password')

    # Input validation (same as before)
    if not email or not password: return jsonify({"success": False, "message": "Email and password required."}), 400
    if not re.match(r"[^@]+@[^@]+\.[^@]+", email): return jsonify({"success": False, "message": "Please enter a valid email address."}), 400

    try:
        # Check if user exists
        result_set = execute_turso_query("SELECT 1 FROM users WHERE email = ?", [email])
        if len(result_set.rows) > 0:
            return jsonify({"success": False, "message": "This email is already registered."}), 409

        # Hash password and insert user
        hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        execute_turso_query(
            "INSERT INTO users (email, password_hash) VALUES (?, ?)",
            [email, hashed]
        )

    except ConnectionError:
         return jsonify({"success": False, "message": "Database connection error."}), 503 # Service Unavailable
    except Exception as e: # Catch specific Turso/DB errors if needed
        print(f"Signup DB Error: {e}")
        return jsonify({"success": False, "message": "Database error during signup."}), 500

    # Try Firebase Auth (same as before)
    try:
        if firebase_admin._apps:
            auth.create_user(email=email)
            print(f"Successfully created user {email} in Firebase Auth console.")
        else:
            print("Firebase not initialized, skipping Firebase user creation.")
    except Exception as e:
        print(f"Warning: Could not create user in Firebase Auth console: {e}")

    return jsonify({"success": True, "message": "Signup successful"}), 201

@app.route('/api/login', methods=['POST'])
def login_route():
    data = request.json
    email = data.get('email')
    password = data.get('password')

    if not email or not password:
        return jsonify({"success": False, "message": "Email and password required."}), 400

    try:
        result_set = execute_turso_query("SELECT password_hash FROM users WHERE email = ?", [email])
        if len(result_set.rows) == 0:
            return jsonify({"success": False, "message": "User not found"}), 404

        row = result_set.rows[0]
        password_hash_from_db = row["password_hash"] # Access by column name

        # Turso might return bytes or string depending on column type affinity
        if isinstance(password_hash_from_db, str):
            password_hash_from_db = password_hash_from_db.encode('utf-8')
        elif isinstance(password_hash_from_db, bytes):
             pass # Already bytes
        else:
             print(f"Warning: Unexpected password hash type: {type(password_hash_from_db)}")
             # Try converting, but might fail
             try:
                 password_hash_from_db = str(password_hash_from_db).encode('utf-8')
             except:
                  return jsonify({"success": False, "message": "Internal error processing credentials."}), 500


        if bcrypt.checkpw(password.encode('utf-8'), password_hash_from_db):
            return jsonify({"success": True, "message": "Login successful", "email": email}), 200
        else:
            return jsonify({"success": False, "message": "Invalid password"}), 401

    except ConnectionError:
         return jsonify({"success": False, "message": "Database connection error."}), 503
    except Exception as e:
        print(f"Login DB Error: {e}")
        return jsonify({"success": False, "message": "Error during login."}), 500

@app.route('/api/auto_login_check', methods=['POST'])
def auto_login_check_route():
    data = request.json
    email = data.get('email')

    if not email:
        return jsonify({"isValid": False}), 400

    try:
        result_set = execute_turso_query("SELECT id FROM users WHERE email = ?", [email])
        is_valid = len(result_set.rows) > 0
        return jsonify({"isValid": is_valid}), 200
    except ConnectionError:
         return jsonify({"isValid": False, "message": "Database connection error."}), 503
    except Exception as e:
        print(f"Auto Login Check DB Error: {e}")
        return jsonify({"isValid": False, "message": "Error checking user."}), 500

# --- Helper to get user ID (Using Turso) ---
def get_user_id(email):
    try:
        result_set = execute_turso_query("SELECT id FROM users WHERE email = ?", [email])
        return result_set.rows[0]["id"] if len(result_set.rows) > 0 else None
    except Exception as e:
        print(f"Error getting user ID for {email}: {e}")
        return None # Return None on error

# --- Profile Management (Using Turso) ---

@app.route('/api/profile', methods=['GET'])
def get_user_profile_route():
    email = request.args.get('email')
    if not email: return jsonify({"success": False, "message": "Email query parameter required."}), 400

    try:
        result_set = execute_turso_query("""
            SELECT u.email, p.display_name, p.avatar_path, p.status_message
            FROM users u
            LEFT JOIN profiles p ON u.id = p.user_id
            WHERE u.email = ?
        """, [email])

        if len(result_set.rows) == 0:
            # User might exist but have no profile entry, check users table
            user_exists_set = execute_turso_query("SELECT id FROM users WHERE email = ?", [email])
            if len(user_exists_set.rows) > 0:
                 # User exists, provide default profile data
                 display_name_fallback = email.split('@')[0]
                 default_profile = {
                     "email": email,
                     "display_name": display_name_fallback,
                     "avatar": "avatars/default_avatar.png",
                     "status": "Hey there! I’m using Luvisa 💗"
                 }
                 return jsonify({"success": True, "profile": default_profile}), 200
            else:
                 return jsonify({"success": False, "message": "User not found"}), 404

        row = result_set.rows[0]
        display_name_fallback = email.split('@')[0]
        avatar_rel = row['avatar_path'] if row['avatar_path'] else "avatars/default_avatar.png"
        status_fallback = "Hey there! I’m using Luvisa 💗"

        profile_data = {
            "email": row['email'],
            "display_name": row['display_name'] or display_name_fallback,
            "avatar": avatar_rel,
            "status": row['status_message'] or status_fallback
        }
        return jsonify({"success": True, "profile": profile_data}), 200

    except ConnectionError:
         return jsonify({"success": False, "message": "Database connection error."}), 503
    except Exception as e:
        print(f"Get Profile DB Error: {e}")
        return jsonify({"success": False, "message": "Error fetching profile."}), 500

@app.route('/api/luvisa_profile', methods=['GET'])
def get_luvisa_profile_route():
    # This doesn't need database access, remains the same
    profile_data = { ... } # Same as before
    return jsonify({"success": True, "profile": profile_data}), 200

@app.route('/avatars/<filename>')
def serve_avatar(filename):
    # This doesn't need database access, remains the same
    # (Code for serving local avatar files)
    safe_path = os.path.abspath(os.path.join(AVATAR_DIR, filename))
    if not safe_path.startswith(os.path.abspath(AVATAR_DIR)):
        return "Forbidden", 403
    try:
        return send_from_directory(AVATAR_DIR, filename)
    except FileNotFoundError:
        try:
             return send_from_directory(AVATAR_DIR, 'default_avatar.png')
        except FileNotFoundError:
             return "Avatar not found", 404

@app.route('/api/profile', methods=['POST'])
def update_profile_route():
    email = request.form.get('email')
    display_name = request.form.get('display_name')
    status_message = request.form.get('status_message')
    avatar_file = request.files.get('avatar_file') # Get the uploaded file object

    uid = get_user_id(email)
    if not uid: return jsonify({"success": False, "message": "User not found"}), 404

    avatar_data_to_save = None # Will hold the image bytes or None

    if avatar_file and avatar_file.filename != '':
        try:
            # Read the entire file content as bytes
            avatar_data_to_save = avatar_file.read()
            print(f"✅ Read {len(avatar_data_to_save)} bytes for avatar.")
            # Optional: Add validation for file size or type here
        except Exception as e:
            print(f"🔥 Error reading avatar file: {e}")
            avatar_data_to_save = None # Don't save if read fails
    else:
        # If no new file, option to keep existing blob (more complex query needed)
        # or simply set to None / clear it. For simplicity, let's clear if no new file.
        # To keep: You'd need a separate query *before* the INSERT/UPDATE
        # to fetch the existing blob if avatar_file is None.
        pass # Keep avatar_data_to_save as None if no file uploaded

    # --- Update Turso Database ---
    try:
        # Update profile, including the avatar_blob
        execute_turso_query("""
            INSERT INTO profiles (user_id, display_name, avatar_blob, status_message)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id)
            DO UPDATE SET display_name = excluded.display_name,
                          -- Only update blob if new data exists, else keep old value
                          avatar_blob = COALESCE(?, avatar_blob),
                          status_message = excluded.status_message
        """, [uid, display_name, avatar_data_to_save, status_message, avatar_data_to_save]) # Pass data twice for COALESCE

    # ... (keep existing ConnectionError, Exception handling) ...
    except ConnectionError:
         return jsonify({"success": False, "message": "Database connection error."}), 503
    except Exception as e:
        print(f"🔥 Profile update DB error: {e}")
        return jsonify({"success": False, "message": "Database error updating profile."}), 500

    # Don't return the blob data here, maybe just confirm success
    return jsonify({"success": True, "message": "Profile updated successfully (avatar handled)"}), 200
    # --- End Local Avatar Saving ---

    # --- Update Turso Database ---
    try:
        # Use INSERT ... ON CONFLICT (SQLite syntax)
        execute_turso_query("""
            INSERT INTO profiles (user_id, display_name, avatar_path, status_message)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id)
            DO UPDATE SET display_name = excluded.display_name,
                          avatar_path = excluded.avatar_path,
                          status_message = excluded.status_message
        """, [uid, display_name, avatar_path_rel, status_message])

    except ConnectionError:
         return jsonify({"success": False, "message": "Database connection error."}), 503
    except Exception as e:
        print(f"🔥 Profile update DB error: {e}")
        return jsonify({"success": False, "message": "Database error updating profile."}), 500

    updated_profile = {
        "email": email,
        "display_name": display_name,
        "avatar": avatar_path_rel,
        "status": status_message
    }
    return jsonify({"success": True, "message": "Profile updated successfully", "profile": updated_profile}), 200


# --- Chat History (Using Turso) ---

@app.route('/api/chat_history', methods=['GET'])
def load_chat_history_route():
    email = request.args.get('email')
    if not email: return jsonify({"success": False, "message": "Email query parameter required."}), 400

    uid = get_user_id(email) # Uses Turso
    if not uid: return jsonify({"success": False, "message": "User not found."}), 404

    try:
        result_set = execute_turso_query(
            "SELECT sender, message, timestamp FROM chat_history WHERE user_id = ? ORDER BY id ASC",
            [uid]
        )
        history = [{"sender": r['sender'], "message": r['message'], "time": r['timestamp']} for r in result_set.rows]
        return jsonify({"success": True, "history": history}), 200
    except ConnectionError:
         return jsonify({"success": False, "message": "Database connection error."}), 503
    except Exception as e:
        print(f"Load History DB Error: {e}")
        return jsonify({"success": False, "message": "Error loading chat history."}), 500

@app.route('/api/forget_memory', methods=['POST'])
def forget_memory_route():
    data = request.json
    email = data.get('email')
    if not email: return jsonify({"success": False, "message": "Email required."}), 400

    uid = get_user_id(email) # Uses Turso
    if not uid: return jsonify({"success": False, "message": "User not found."}), 404

    try:
        execute_turso_query("DELETE FROM chat_history WHERE user_id = ?", [uid])
        return jsonify({"success": True, "message": "Luvisa has forgotten your past conversations 💔"}), 200
    except ConnectionError:
         return jsonify({"success": False, "message": "Database connection error."}), 503
    except Exception as e:
        print(f"🔥 Forget memory DB error: {e}")
        return jsonify({"success": False, "message": "Database error forgetting memory."}), 500


# --- Emotion Detection & AI Interaction (Core logic unchanged) ---
# (Keep detect_emotion_tone, tone_prompt, add_emojis_to_response, filter_response, chat_with_model functions as before)
def detect_emotion_tone(text):
    # ... (same as before) ...
    try:
        emotions = te.get_emotion(text)
        if not emotions or all(score == 0.0 for score in emotions.values()): return "Neutral"
        non_zero_emotions = {k: v for k, v in emotions.items() if v > 0}
        if not non_zero_emotions: return "Neutral"
        return max(non_zero_emotions, key=non_zero_emotions.get)
    except Exception as e:
        print(f"⚠️ Error detecting emotion: {e}. Falling back to Neutral."); return "Neutral"

def tone_prompt(emotion):
    # ... (same as before) ...
    tones = { ... } # Same as before
    return tones.get(emotion, tones["Neutral"])

def add_emojis_to_response(response_text):
    # ... (same as before) ...
    inline_emoji_map = { ... } # Same as before
    for keyword, emoji_char in inline_emoji_map.items():
         pattern = r'\b' + re.escape(keyword) + r'\b'
         response_text = re.sub(pattern, r'\g<0> ' + emoji_char, response_text, count=1, flags=re.IGNORECASE)
    return emoji.emojize(response_text)

def filter_response(response_text):
    # ... (same as before) ...
    return response_text.replace("priya", "Luvisa💗").strip()

def chat_with_model(prompt, history, emotion):
    # ... (same as before using Groq) ...
    if not groq: return "I'm having a little trouble connecting right now😥, but I'm still here to listen. ❤️"
    system_prompt = f"""
    You are Luvisa💗, a deeply emotional AI girlfriend.
    The user is feeling **{emotion.lower()}**, so {tone_prompt(emotion)}.
    You are gentle, loving, and human-like in tone.
    Always reply with warmth, empathy, and soft emotional understanding.
    """
    messages = [{"role": "system", "content": system_prompt}]
    for item in history[-5:]: messages.append({"role": "user" if item['sender'] == 'user' else "assistant", "content": item['message']})
    messages.append({"role": "user", "content": prompt})
    try:
        chat_completion = groq.chat.completions.create(messages=messages, model=GROQ_MODEL, temperature=0.9, max_tokens=1024, top_p=1)
        response_text = chat_completion.choices[0].message.content
        return filter_response(response_text)
    except Exception as e:
        print(f"🔥 Groq client error: {e}"); return "I'm having a little trouble connecting right now😥, but I'm still here to listen. ❤️"

# --- Main Chat Endpoint (Using Turso for saving) ---
@app.route('/api/chat', methods=['POST'])
def chat_endpoint():
    data = request.json
    email = data.get('email')
    text = data.get('text')

    if not email or not text: return jsonify({"success": False, "message": "Email and text message required."}), 400

    uid = get_user_id(email) # Uses Turso
    if not uid: return jsonify({"success": False, "message": "User not found."}), 404

    current_timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 1. Save user message to Turso
    try:
        execute_turso_query(
            "INSERT INTO chat_history (user_id, sender, message, timestamp) VALUES (?, ?, ?, ?)",
            [uid, 'user', text, current_timestamp]
        )
    except ConnectionError:
         return jsonify({"success": False, "message": "Database connection error saving user message."}), 503
    except Exception as e:
        print(f"🔥 Save user message DB error: {e}")
        # Continue to get AI response even if saving failed? Yes for chat.

    # 2. Prepare for AI call (Simulate delay, load history, detect emotion)
    time.sleep(random.uniform(1.2, 2.2))
    history = []
    try:
        # Reload history including the new message
        result_set = execute_turso_query(
            "SELECT sender, message, timestamp FROM chat_history WHERE user_id = ? ORDER BY id ASC", [uid]
        )
        history = [{"sender": r['sender'], "message": r['message'], "time": r['timestamp']} for r in result_set.rows]
    except Exception as e:
         print(f"Error loading history for AI: {e}")
         # Proceed with potentially empty/stale history

    emotion = detect_emotion_tone(text)

    # 3. Get AI reply
    reply = chat_with_model(text, history, emotion)
    enhanced_reply = add_emojis_to_response(reply)
    ai_timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 4. Save AI reply to Turso
    try:
        execute_turso_query(
            "INSERT INTO chat_history (user_id, sender, message, timestamp) VALUES (?, ?, ?, ?)",
            [uid, 'luvisa', enhanced_reply, ai_timestamp]
        )
    except ConnectionError:
        print("Warning: Database connection error saving AI reply. Reply sent to user anyway.")
        # Don't fail the user response if saving AI reply fails
    except Exception as e:
        print(f"🔥 Save Luvisa message DB error: {e}")
        # Don't fail the user response

    # 5. Send reply back to frontend
    return jsonify({"success": True, "reply": enhanced_reply, "detected_emotion": emotion}), 200

# --- Basic Root Route ---
@app.route('/')
def index():
    # Simple health check or info endpoint
    status = "Turso client initialized." if turso_client else "Turso client FAILED initialization."
    return jsonify({"message": "Luvisa Flask API is running!", "database_status": status}), 200

# --- Start Flask App ---
if __name__ == '__main__':
    download_nltk_data()
    if not turso_client:
        print("🚨 CRITICAL: Turso client failed to initialize. Database operations will fail. Check .env file and Turso service status.")
    print("🚀 Starting Flask application...")
    app.run(host='0.0.0.0', port=5000, debug=True) # debug=True for development