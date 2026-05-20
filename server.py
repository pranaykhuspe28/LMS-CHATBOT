"""
EduChat LMS API Server
Reads and writes to lms_permanent.db in real time.
Run: python3 server.py
API base: http://localhost:5000/api
"""

import sqlite3
import json
from datetime import datetime, timezone
from flask import Flask, request, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app)  # Allow requests from the widget HTML

DB_PATH = "./lms_permanent.db"


def initialize_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON")

    cur.execute(
        """CREATE TABLE IF NOT EXISTS universities (
               id INTEGER PRIMARY KEY,
               name TEXT NOT NULL,
               area TEXT
           )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS users (
               id INTEGER PRIMARY KEY,
               name TEXT NOT NULL,
               email TEXT,
               role TEXT NOT NULL,
               university_id INTEGER,
               isApproved INTEGER DEFAULT 1
           )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS results (
               id INTEGER PRIMARY KEY,
               studentId INTEGER,
               subjects TEXT,
               grade TEXT,
               createdAt TEXT
           )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS attendance (
               id INTEGER PRIMARY KEY,
               studentId INTEGER,
               date TEXT,
               status TEXT,
               note TEXT
           )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS calendar_events (
               id INTEGER PRIMARY KEY,
               title TEXT,
               description TEXT,
               startDate TEXT,
               endDate TEXT,
               publishFor TEXT,
               courseId INTEGER,
               createdByUser INTEGER,
               createdByRole TEXT,
               createdAt TEXT,
               updatedAt TEXT
           )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS announcements (
               id INTEGER PRIMARY KEY,
               university_id INTEGER,
               title TEXT,
               content TEXT,
               courseId INTEGER,
               createdByUser INTEGER,
               createdByRole TEXT,
               publishFor TEXT,
               priority TEXT,
               createdAt TEXT,
               updatedAt TEXT
           )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS courses (
               id INTEGER PRIMARY KEY,
               name TEXT,
               university_id INTEGER,
               mentorId INTEGER,
               description TEXT
           )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS assessments (
               id INTEGER PRIMARY KEY,
               title TEXT,
               description TEXT,
               startTime TEXT,
               isPublished INTEGER DEFAULT 0
           )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS assessment_attempts (
               id INTEGER PRIMARY KEY,
               assessmentId INTEGER,
               studentId INTEGER,
               score REAL,
               percentage REAL,
               result TEXT
           )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS live_classes (
               id INTEGER PRIMARY KEY,
               title TEXT,
               instructorId INTEGER,
               scheduledStartTime TEXT,
               description TEXT
           )"""
    )

    cur.execute("INSERT OR IGNORE INTO universities (id, name, area) VALUES (?, ?, ?)",
                (1, 'Starlight University', 'North Campus'))
    cur.executemany(
        "INSERT OR REPLACE INTO users (id, name, email, role, university_id, isApproved) VALUES (?, ?, ?, ?, ?, ?)",
        [
            (24, 'Abhishek Kumar', 'abhishek.kumar@starlight.edu', 'admin', 1, 1),
            (26, 'Maya Patel', 'maya.patel@starlight.edu', 'student', 1, 1),
            (28, 'Nisha Rao', 'nisha.rao@student.edu', 'student', 1, 1),
            (30, 'Rashmi Singh', 'rashmi.singh@student.edu', 'student', 1, 1),
            (31, 'Rishi Verma', 'rishi.verma@starlight.edu', 'mentor', 1, 1),
            (9, 'Test User', 'test.user@starlight.edu', 'student', 1, 1),
        ],
    )
    cur.execute("INSERT OR REPLACE INTO courses (id, name, university_id, mentorId, description) VALUES (?, ?, ?, ?, ?)",
                (1, 'Physics 101', 1, 31, 'Foundations of physics for first-year students'))
    conn.commit()
    conn.close()


# ── DB helpers ──────────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def rows_to_list(rows):
    return [dict(r) for r in rows]


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


# ── USER ────────────────────────────────────────────────────────
@app.route("/api/user/<int:user_id>")
def get_user(user_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, name, email, role, university_id, isApproved FROM users WHERE id = ?",
        (user_id,),
    )
    row = cur.fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "User not found"}), 404

    u = dict(row)
    # Derive initials
    parts = u["name"].strip().split()
    u["initials"] = (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()
    return jsonify(u)


# ── USERS (list for admin/mentor) ───────────────────────────────
@app.route("/api/users")
def get_users():
    uni = request.args.get("universityId", type=int)
    role = request.args.get("role")  # optional filter e.g. 'student'
    conn = get_db()
    cur = conn.cursor()
    q = "SELECT id, name, email, role, university_id FROM users WHERE 1=1"
    params = []
    if uni:
        q += " AND university_id = ?"
        params.append(uni)
    if role:
        q += " AND role = ?"
        params.append(role)
    cur.execute(q, params)
    users = rows_to_list(cur.fetchall())
    conn.close()
    for u in users:
        parts = u["name"].strip().split()
        u["initials"] = (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()
    return jsonify(users)


# ── UNIVERSITIES ────────────────────────────────────────────────
@app.route("/api/universities")
def get_universities():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, name, area FROM universities")
    data = rows_to_list(cur.fetchall())
    conn.close()
    return jsonify(data)


# ── RESULTS ─────────────────────────────────────────────────────
@app.route("/api/results")
def get_results():
    student_id = request.args.get("studentId", type=int)
    university_id = request.args.get("universityId", type=int)
    conn = get_db()
    cur = conn.cursor()

    if student_id:
        cur.execute(
            "SELECT * FROM results WHERE studentId = ? ORDER BY id DESC", (student_id,)
        )
    elif university_id:
        # Fetch all results for students in this university
        cur.execute(
            """SELECT r.* FROM results r
               JOIN users u ON u.id = r.studentId
               WHERE u.university_id = ? ORDER BY r.id DESC""",
            (university_id,),
        )
    else:
        cur.execute("SELECT * FROM results ORDER BY id DESC")

    rows = rows_to_list(cur.fetchall())
    conn.close()

    # Parse subjects JSON string
    for r in rows:
        if isinstance(r.get("subjects"), str):
            try:
                r["subjects"] = json.loads(r["subjects"])
            except Exception:
                r["subjects"] = []

    return jsonify(rows)


# ── ATTENDANCE ──────────────────────────────────────────────────
@app.route("/api/attendance")
def get_attendance():
    student_id = request.args.get("studentId", type=int)
    university_id = request.args.get("universityId", type=int)
    conn = get_db()
    cur = conn.cursor()

    if student_id:
        cur.execute(
            "SELECT * FROM attendance WHERE studentId = ? ORDER BY date DESC",
            (student_id,),
        )
        rows = rows_to_list(cur.fetchall())
    elif university_id:
        cur.execute(
            """SELECT a.*, u.name as studentName FROM attendance a
               JOIN users u ON u.id = a.studentId
               WHERE u.university_id = ? ORDER BY a.date DESC""",
            (university_id,),
        )
        rows = rows_to_list(cur.fetchall())
    else:
        cur.execute("SELECT * FROM attendance ORDER BY date DESC")
        rows = rows_to_list(cur.fetchall())

    conn.close()
    return jsonify(rows)


# ── CALENDAR EVENTS ──────────────────────────────────────────────
@app.route("/api/events")
def get_events():
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM calendar_events ORDER BY startDate ASC"
    )
    data = rows_to_list(cur.fetchall())
    conn.close()
    return jsonify(data)


@app.route("/api/events", methods=["POST"])
def create_event():
    body = request.get_json(force=True)
    title = body.get("title", "").strip()
    description = body.get("description", "").strip()
    start_date = body.get("startDate", "")
    end_date = body.get("endDate", start_date)
    publish_for = body.get("publishFor", "all")
    created_by_user = body.get("createdByUser")
    created_by_role = body.get("createdByRole", "admin")
    course_id = body.get("courseId")

    if not title or not start_date:
        return jsonify({"error": "title and startDate are required"}), 400

    ts = now_iso()
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO calendar_events
           (title, description, startDate, endDate, publishFor, courseId,
            createdByUser, createdByRole, createdAt, updatedAt)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (title, description, start_date, end_date, publish_for,
         course_id, created_by_user, created_by_role, ts, ts),
    )
    conn.commit()
    new_id = cur.lastrowid
    cur.execute("SELECT * FROM calendar_events WHERE id = ?", (new_id,))
    row = dict(cur.fetchone())
    conn.close()
    return jsonify(row), 201


# ── ANNOUNCEMENTS ────────────────────────────────────────────────
@app.route("/api/announcements")
def get_announcements():
    uni = request.args.get("universityId", type=int)
    conn = get_db()
    cur = conn.cursor()
    if uni:
        cur.execute(
            "SELECT * FROM announcements WHERE university_id = ? ORDER BY createdAt DESC",
            (uni,),
        )
    else:
        cur.execute("SELECT * FROM announcements ORDER BY createdAt DESC")
    data = rows_to_list(cur.fetchall())
    conn.close()
    return jsonify(data)


@app.route("/api/announcements", methods=["POST"])
def create_announcement():
    body = request.get_json(force=True)
    title = body.get("title", "").strip()
    content = body.get("content", "").strip()
    priority = body.get("priority", "normal")
    publish_for = body.get("publishFor", "all")
    university_id = body.get("universityId")
    created_by_user = body.get("createdByUser")
    created_by_role = body.get("createdByRole", "admin")
    course_id = body.get("courseId")

    if not title or not content:
        return jsonify({"error": "title and content are required"}), 400

    ts = now_iso()
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO announcements
           (university_id, title, content, courseId, createdByUser, createdByRole,
            publishFor, priority, createdAt, updatedAt)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (university_id, title, content, course_id, created_by_user,
         created_by_role, publish_for, priority, ts, ts),
    )
    conn.commit()
    new_id = cur.lastrowid
    cur.execute("SELECT * FROM announcements WHERE id = ?", (new_id,))
    row = dict(cur.fetchone())
    conn.close()
    return jsonify(row), 201


# ── COURSES ──────────────────────────────────────────────────────
@app.route("/api/courses")
def get_courses():
    uni = request.args.get("universityId", type=int)
    mentor_id = request.args.get("mentorId", type=int)
    conn = get_db()
    cur = conn.cursor()
    q = "SELECT c.*, u.name as mentorName FROM courses c LEFT JOIN users u ON u.id = c.mentorId WHERE 1=1"
    params = []
    if uni:
        q += " AND c.university_id = ?"
        params.append(uni)
    if mentor_id:
        q += " AND c.mentorId = ?"
        params.append(mentor_id)
    q += " ORDER BY c.id"
    cur.execute(q, params)
    data = rows_to_list(cur.fetchall())
    conn.close()
    return jsonify(data)


# ── ASSESSMENTS ──────────────────────────────────────────────────
@app.route("/api/assessments")
def get_assessments():
    student_id = request.args.get("studentId", type=int)
    conn = get_db()
    cur = conn.cursor()
    if student_id:
        cur.execute(
            """SELECT a.*, aa.score, aa.percentage, aa.result
               FROM assessments a
               LEFT JOIN assessment_attempts aa ON aa.assessmentId = a.id AND aa.studentId = ?
               WHERE a.isPublished = 1 ORDER BY a.startTime DESC""",
            (student_id,),
        )
    else:
        cur.execute("SELECT * FROM assessments ORDER BY startTime DESC")
    data = rows_to_list(cur.fetchall())
    conn.close()
    return jsonify(data)


# ── LIVE CLASSES ─────────────────────────────────────────────────
@app.route("/api/live-classes")
def get_live_classes():
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """SELECT lc.*, u.name as instructorName
           FROM live_classes lc
           LEFT JOIN users u ON u.id = lc.instructorId
           ORDER BY lc.scheduledStartTime DESC"""
    )
    data = rows_to_list(cur.fetchall())
    conn.close()
    return jsonify(data)


# ── HEALTH ───────────────────────────────────────────────────────
@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "db": DB_PATH, "time": now_iso()})


if __name__ == "__main__":
    initialize_db()
    print("[EduChat] API running at http://localhost:5000")
    print(f"[DB] Database: {DB_PATH}")
    app.run(host="0.0.0.0", port=5000, debug=True)