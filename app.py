import streamlit as st
from datetime import datetime, timedelta
from pathlib import Path
from pypdf import PdfReader
import time
import random
import re
import pandas as pd

from db import init_db, get_conn

st.set_page_config(page_title="FocusStudy", layout="centered")
init_db()

PAGES = [
    "Dashboard",
    "Upload Notes",
    "Generate Quiz (from Notes)",
    "Flashcards (from Notes)",
    "Study Session",
    "Weekly Report",
    "Reminders",
]
page = st.sidebar.radio("Menu", PAGES)

st.title("FocusStudy")

# ------------------ DB helpers ------------------
def save_document(title, topic_label, file_path, extracted_text):
    conn = get_conn()
    conn.execute(
        "INSERT INTO documents (title, topic_label, file_path, upload_date, extracted_text) VALUES (?, ?, ?, ?, ?)",
        (title, topic_label, file_path, datetime.now().isoformat(), extracted_text)
    )
    conn.commit()
    conn.close()

def save_attempt(topic_label, score):
    conn = get_conn()
    conn.execute(
        "INSERT INTO quiz_attempts (topic_label, score, taken_at) VALUES (?, ?, ?)",
        (topic_label, score, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

def save_session(topic_label, duration, status, started_at, ended_at):
    conn = get_conn()
    conn.execute(
        "INSERT INTO study_sessions (topic_label, duration_minutes, status, started_at, ended_at) VALUES (?, ?, ?, ?, ?)",
        (topic_label, duration, status, started_at, ended_at)
    )
    conn.commit()
    conn.close()

def get_latest_doc_for_topic(topic_label):
    conn = get_conn()
    row = conn.execute(
        "SELECT title, file_path, extracted_text, upload_date FROM documents WHERE topic_label=? ORDER BY doc_id DESC LIMIT 1",
        (topic_label,)
    ).fetchone()
    conn.close()
    return row

# ------------------ Quiz generation from notes ------------------
def split_into_sentences(text: str):
    text = re.sub(r"\s+", " ", (text or "")).strip()
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+", text)
    parts = [p.strip() for p in parts if len(p.strip()) >= 40]
    return parts

def make_fill_blank_question(sentence: str):
    words = re.findall(r"[A-Za-z]{5,}", sentence)
    if not words:
        return None
    word = random.choice(words)
    pattern = re.compile(re.escape(word), re.IGNORECASE)
    blanked = pattern.sub("_____", sentence, count=1)
    return blanked, word

def generate_quiz_from_text(text: str, n_questions: int = 5):
    sentences = split_into_sentences(text)
    random.shuffle(sentences)

    questions = []
    used = set()

    for s in sentences:
        q = make_fill_blank_question(s)
        if not q:
            continue
        blanked, answer = q
        key = (blanked.lower(), answer.lower())
        if key in used:
            continue
        used.add(key)
        questions.append((blanked, answer))
        if len(questions) >= n_questions:
            break

    return questions

# ------------------ Flashcards from notes ------------------
def extract_flashcards_from_text(text: str, max_cards: int = 30):
    """
    Pull flashcards from notes using simple patterns:
    - Term: definition (best)
    - Term - definition (backup)
    Returns list of (term, definition).
    """
    lines = [ln.strip() for ln in (text or "").splitlines()]
    cards = []
    seen = set()

    for ln in lines:
        if not ln:
            continue

        # Term: definition
        if ":" in ln:
            left, right = ln.split(":", 1)
            term = left.strip()
            definition = right.strip()
            if 3 <= len(term) <= 60 and 5 <= len(definition) <= 250:
                key = (term.lower(), definition.lower())
                if key not in seen:
                    seen.add(key)
                    cards.append((term, definition))

        # Term - definition
        elif " - " in ln:
            left, right = ln.split(" - ", 1)
            term = left.strip()
            definition = right.strip()
            if 3 <= len(term) <= 60 and 5 <= len(definition) <= 250:
                key = (term.lower(), definition.lower())
                if key not in seen:
                    seen.add(key)
                    cards.append((term, definition))

        if len(cards) >= max_cards:
            break

    return cards

# ------------------ UI pages ------------------
if page == "Dashboard":
    st.subheader("Dashboard")

    conn = get_conn()
    docs = conn.execute(
        "SELECT title, topic_label, upload_date FROM documents ORDER BY doc_id DESC LIMIT 10"
    ).fetchall()
    attempts = conn.execute(
        "SELECT topic_label, score, taken_at FROM quiz_attempts ORDER BY attempt_id DESC LIMIT 10"
    ).fetchall()
    sessions = conn.execute(
        "SELECT topic_label, duration_minutes, status, started_at FROM study_sessions ORDER BY session_id DESC LIMIT 10"
    ).fetchall()
    conn.close()

    st.write("### Recent uploads")
    if docs:
        df_docs = pd.DataFrame(docs, columns=["File", "Topic", "Uploaded At"])
        st.dataframe(df_docs, use_container_width=True)
    else:
        st.write("No uploads yet.")

    st.write("### Recent quiz attempts")
    if attempts:
        df_attempts = pd.DataFrame(attempts, columns=["Topic", "Score (%)", "Taken At"])
        st.dataframe(df_attempts, use_container_width=True)
    else:
        st.write("No quiz attempts yet.")

    st.write("### Recent study sessions")
    if sessions:
        df_sessions = pd.DataFrame(sessions, columns=["Topic", "Minutes", "Status", "Started At"])
        st.dataframe(df_sessions, use_container_width=True)
    else:
        st.write("No study sessions yet.")

elif page == "Upload Notes":
    st.subheader("Upload Notes (PDF)")

    topic = st.text_input("Topic/Class label (example: CTC 387 - Week 3)")
    uploaded = st.file_uploader("Upload PDF", type=["pdf"])

    if uploaded and topic:
        Path("uploads").mkdir(exist_ok=True)
        file_path = Path("uploads") / uploaded.name

        with open(file_path, "wb") as f:
            f.write(uploaded.getbuffer())

        # Extract text (first 3 pages for speed)
        reader = PdfReader(str(file_path))
        extracted = ""
        for pg in reader.pages[:3]:
            extracted += (pg.extract_text() or "") + "\n"

        save_document(uploaded.name, topic, str(file_path), extracted)

        st.success("Upload saved!")
        st.write("Preview (first few pages):")
        st.text(extracted[:2000])

elif page == "Generate Quiz (from Notes)":
    st.subheader("Generate Quiz (from your uploaded notes)")

    topic = st.text_input("Topic label (must match an upload topic)")
    n_questions = st.selectbox("Number of questions", [3, 5, 7, 10], index=1)

    if st.button("Generate Quiz"):
        if not topic.strip():
            st.error("Please type a topic label.")
        else:
            row = get_latest_doc_for_topic(topic.strip())
            if not row:
                st.error("No notes found for that topic. Upload a PDF first and use the same topic label.")
            else:
                title, file_path, extracted_text, upload_date = row
                quiz = generate_quiz_from_text(extracted_text or "", n_questions=n_questions)

                if not quiz:
                    st.error("I couldn’t generate questions from that PDF text. Try a different PDF or one with more text.")
                else:
                    st.success(f"Quiz generated from: {title}")
                    st.session_state["current_quiz_topic"] = topic.strip()
                    st.session_state["current_quiz"] = quiz

    if "current_quiz" in st.session_state and st.session_state.get("current_quiz"):
        quiz = st.session_state["current_quiz"]
        topic_saved = st.session_state.get("current_quiz_topic", "Unknown Topic")

        st.write("### Quiz")
        user_answers = []
        for i, (qtext, correct) in enumerate(quiz, start=1):
            ans = st.text_input(f"Q{i}: {qtext}", key=f"notequiz_{i}")
            user_answers.append((ans, correct))

        if st.button("Submit Quiz"):
            correct_count = 0
            for ans, correct in user_answers:
                if ans and ans.strip().lower() == correct.strip().lower():
                    correct_count += 1
            score_pct = (correct_count / len(quiz)) * 100
            st.success(f"Score: {score_pct:.0f}%")
            save_attempt(topic_saved, score_pct)

elif page == "Flashcards (from Notes)":
    st.subheader("Flashcards (from your uploaded notes)")

    topic = st.text_input("Topic label (must match an upload topic)")
    max_cards = st.selectbox("How many cards max?", [10, 20, 30, 40], index=1)

    if st.button("Generate Flashcards"):
        if not topic.strip():
            st.error("Please type a topic label.")
        else:
            row = get_latest_doc_for_topic(topic.strip())
            if not row:
                st.error("No notes found for that topic. Upload a PDF first and use the same topic label.")
            else:
                title, file_path, extracted_text, upload_date = row
                cards = extract_flashcards_from_text(extracted_text or "", max_cards=max_cards)

                if not cards:
                    st.error("I couldn’t find any flashcards in this file. Tip: use 'Term: definition' lines in your notes.")
                else:
                    st.success(f"Flashcards generated from: {title}")
                    st.session_state["flash_topic"] = topic.strip()
                    st.session_state["flashcards"] = cards
                    st.session_state["flash_index"] = 0
                    st.session_state["show_answer"] = False

    if "flashcards" in st.session_state and st.session_state.get("flashcards"):
        cards = st.session_state["flashcards"]
        i = st.session_state.get("flash_index", 0)
        i = max(0, min(i, len(cards) - 1))
        st.session_state["flash_index"] = i

        term, definition = cards[i]

        st.write(f"### Card {i+1} of {len(cards)}")
        st.write("**Front (Term):**")
        st.info(term)

        col1, col2 = st.columns(2)
        with col1:
            if st.button("Show Answer"):
                st.session_state["show_answer"] = True

        with col2:
            if st.button("Next Card"):
                st.session_state["flash_index"] = (i + 1) % len(cards)
                st.session_state["show_answer"] = False

        if st.session_state.get("show_answer"):
            st.write("**Back (Definition):**")
            st.success(definition)

elif page == "Study Session":
    st.subheader("Study Session Timer")

    topic = st.text_input("Topic label for this session")
    duration = st.selectbox("Minutes", [25, 30, 45, 60])

    if "start_time" not in st.session_state:
        st.session_state.start_time = None

    col1, col2 = st.columns(2)
    with col1:
        if st.button("Start"):
            st.session_state.start_time = time.time()
            st.session_state.started_at_iso = datetime.now().isoformat()
    with col2:
        if st.button("End"):
            if st.session_state.start_time:
                ended_at_iso = datetime.now().isoformat()
                if topic:
                    save_session(topic, duration, "Incomplete", st.session_state.started_at_iso, ended_at_iso)
            st.session_state.start_time = None
            st.info("Session ended (saved as Incomplete if ended early).")

    if st.session_state.start_time:
        elapsed = int(time.time() - st.session_state.start_time)
        remaining = max(0, duration * 60 - elapsed)
        st.write(f"Time remaining: {remaining//60}:{remaining%60:02d}")
        if remaining == 0:
            ended_at_iso = datetime.now().isoformat()
            if topic:
                save_session(topic, duration, "Completed", st.session_state.started_at_iso, ended_at_iso)
            st.success("Session complete!")
            st.session_state.start_time = None

elif page == "Weekly Report":
    st.subheader("Weekly Report (Stats)")

    now = datetime.now()
    start = now - timedelta(days=7)

    conn = get_conn()
    sessions = conn.execute("SELECT topic_label, duration_minutes, status, started_at FROM study_sessions").fetchall()
    attempts = conn.execute("SELECT topic_label, score, taken_at FROM quiz_attempts").fetchall()
    conn.close()

    sess_rows = []
    for t, mins, status, started_at in sessions:
        try:
            dt = datetime.fromisoformat(started_at)
        except Exception:
            continue
        if dt >= start:
            sess_rows.append((t, mins, status, dt.date()))

    att_rows = []
    for t, score, taken_at in attempts:
        try:
            dt = datetime.fromisoformat(taken_at)
        except Exception:
            continue
        if dt >= start:
            att_rows.append((t, score, dt.date()))

    total_minutes = sum(r[1] for r in sess_rows)
    num_sessions = len(sess_rows)
    completed = sum(1 for r in sess_rows if (r[2] or "").lower() == "completed")
    completion_rate = (completed / num_sessions * 100) if num_sessions else 0
    avg_score = (sum(r[1] for r in att_rows) / len(att_rows)) if att_rows else 0

    c1, c2, c3 = st.columns(3)
    c1.metric("Minutes studied (last 7 days)", total_minutes)
    c2.metric("Sessions", num_sessions)
    c3.metric("Avg quiz score", f"{avg_score:.0f}%")

    st.write(f"Completion rate: {completion_rate:.0f}%")

    if sess_rows:
        df = pd.DataFrame(sess_rows, columns=["Topic", "Minutes", "Status", "Day"])
        per_day = df.groupby("Day")["Minutes"].sum().reset_index()
        st.write("### Minutes studied per day")
        st.bar_chart(per_day.set_index("Day"))
        st.write("### Sessions table")
        st.dataframe(df, use_container_width=True)
    else:
        st.write("No sessions in the last 7 days yet.")

    if att_rows:
        df2 = pd.DataFrame(att_rows, columns=["Topic", "Score", "Day"])
        st.write("### Quiz attempts (last 7 days)")
        st.dataframe(df2, use_container_width=True)
    else:
        st.write("No quiz attempts in the last 7 days yet.")

elif page == "Reminders":
    st.subheader("SMS Reminders (Settings)")
    phone = st.text_input("Phone number (example: +19095551234)")
    message = st.text_input("Reminder message", value="Time to study — open FocusStudy.")
    days = st.text_input("Days", value="Mon,Tue,Wed,Thu,Fri")
    time_of_day = st.text_input("Time (24h)", value="18:00")
    enabled = st.checkbox("Enable reminders", value=True)

    if st.button("Save Reminder Settings"):
        conn = get_conn()
        conn.execute("DELETE FROM reminder_settings")
        conn.execute(
            "INSERT INTO reminder_settings (phone_number, message_text, days, time_of_day, is_enabled) VALUES (?, ?, ?, ?, ?)",
            (phone, message, days, time_of_day, 1 if enabled else 0)
        )
        conn.commit()
        conn.close()
        st.success("Saved reminder settings.")
        st.info("Next step (planned): a scheduled script will read these settings and send SMS via Twilio.")