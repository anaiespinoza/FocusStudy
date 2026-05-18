import sqlite3

DB_NAME = "focusstudy.db"

def get_conn():
    return sqlite3.connect(DB_NAME)

def _column_exists(conn, table, column):
    cur = conn.cursor()
    cur.execute(f"PRAGMA table_info({table})")
    cols = [row[1] for row in cur.fetchall()]
    return column in cols

def init_db():
    conn = get_conn()
    cur = conn.cursor()

    # documents (add extracted_text so quiz + flashcards can come from notes)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS documents (
        doc_id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        topic_label TEXT,
        file_path TEXT,
        upload_date TEXT
    )
    """)
    if not _column_exists(conn, "documents", "extracted_text"):
        cur.execute("ALTER TABLE documents ADD COLUMN extracted_text TEXT")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS quiz_attempts (
        attempt_id INTEGER PRIMARY KEY AUTOINCREMENT,
        topic_label TEXT,
        score REAL,
        taken_at TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS study_sessions (
        session_id INTEGER PRIMARY KEY AUTOINCREMENT,
        topic_label TEXT,
        duration_minutes INTEGER,
        status TEXT,
        started_at TEXT,
        ended_at TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS reminder_settings (
        reminder_id INTEGER PRIMARY KEY AUTOINCREMENT,
        phone_number TEXT,
        message_text TEXT,
        days TEXT,
        time_of_day TEXT,
        is_enabled INTEGER
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS sms_log (
        sms_id INTEGER PRIMARY KEY AUTOINCREMENT,
        sent_at TEXT,
        to_number TEXT,
        status TEXT,
        error_message TEXT
    )
    """)

    conn.commit()
    conn.close()