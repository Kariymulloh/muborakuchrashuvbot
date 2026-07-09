import os
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime
from urllib.parse import urlparse

DATABASE_URL = os.environ.get('DATABASE_URL', '')


def get_connection():
    return psycopg2.connect(DATABASE_URL, sslmode='require')


def init_db(super_admin_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            telegram_id BIGINT PRIMARY KEY,
            username TEXT,
            full_name TEXT,
            phone_number TEXT,
            step TEXT DEFAULT 'start',
            created_at TEXT
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS channels (
            chat_id TEXT PRIMARY KEY,
            invite_link TEXT NOT NULL,
            title TEXT
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS admins (
            telegram_id BIGINT PRIMARY KEY,
            added_at TEXT
        )
    ''')

    conn.commit()

    cursor.execute("SELECT 1 FROM admins WHERE telegram_id = %s", (super_admin_id,))
    if not cursor.fetchone():
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute("INSERT INTO admins (telegram_id, added_at) VALUES (%s, %s)", (super_admin_id, now))
        conn.commit()

    cursor.close()
    conn.close()


# ── User functions ──────────────────────────────────────────────────────────────

def add_user(telegram_id, username):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM users WHERE telegram_id = %s", (telegram_id,))
    if not cursor.fetchone():
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute(
            "INSERT INTO users (telegram_id, username, step, created_at) VALUES (%s, %s, 'start', %s)",
            (telegram_id, username, now)
        )
        conn.commit()
    cursor.close()
    conn.close()


def get_user(telegram_id):
    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    cursor.execute("SELECT * FROM users WHERE telegram_id = %s", (telegram_id,))
    row = cursor.fetchone()
    cursor.close()
    conn.close()
    return dict(row) if row else None


def update_user_step(telegram_id, step):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET step = %s WHERE telegram_id = %s", (step, telegram_id))
    conn.commit()
    cursor.close()
    conn.close()


def update_user_name(telegram_id, full_name):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET full_name = %s WHERE telegram_id = %s", (full_name, telegram_id))
    conn.commit()
    cursor.close()
    conn.close()


def update_user_phone(telegram_id, phone_number):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET phone_number = %s WHERE telegram_id = %s", (phone_number, telegram_id))
    conn.commit()
    cursor.close()
    conn.close()


def get_registered_users():
    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    cursor.execute("SELECT * FROM users WHERE step = 'registered'")
    rows = cursor.fetchall()
    cursor.close()
    conn.close()
    return [dict(r) for r in rows]


def get_all_users():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT telegram_id FROM users")
    rows = cursor.fetchall()
    cursor.close()
    conn.close()
    return [r[0] for r in rows]


# ── Channel functions ────────────────────────────────────────────────────────────

def add_channel(chat_id, invite_link, title=None):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """INSERT INTO channels (chat_id, invite_link, title) VALUES (%s, %s, %s)
               ON CONFLICT (chat_id) DO UPDATE SET invite_link = EXCLUDED.invite_link, title = EXCLUDED.title""",
            (chat_id, invite_link, title)
        )
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        cursor.close()
        conn.close()


def delete_channel(chat_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM channels WHERE chat_id = %s", (chat_id,))
    conn.commit()
    cursor.close()
    conn.close()


def get_channels():
    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    cursor.execute("SELECT * FROM channels")
    rows = cursor.fetchall()
    cursor.close()
    conn.close()
    return [dict(r) for r in rows]


# ── Admin functions ─────────────────────────────────────────────────────────────

def add_admin(telegram_id):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute(
            "INSERT INTO admins (telegram_id, added_at) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (telegram_id, now)
        )
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        cursor.close()
        conn.close()


def delete_admin(telegram_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM admins WHERE telegram_id = %s", (telegram_id,))
    conn.commit()
    cursor.close()
    conn.close()


def is_admin(telegram_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM admins WHERE telegram_id = %s", (telegram_id,))
    row = cursor.fetchone()
    cursor.close()
    conn.close()
    return row is not None


def get_admins():
    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    cursor.execute("SELECT * FROM admins")
    rows = cursor.fetchall()
    cursor.close()
    conn.close()
    return [dict(r) for r in rows]
