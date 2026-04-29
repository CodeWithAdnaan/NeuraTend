"""
NeuraTend AI - Smart Campus System
Run: python server.py
Then open: http://127.0.0.1:5000
"""
import os
import sqlite3
import math
import secrets
import hashlib
import json
import requests
from datetime import datetime, time as dtime, date
from functools import wraps
from flask import Flask, request, jsonify, session, send_from_directory, render_template
from dotenv import load_dotenv

load_dotenv(override=True)

# ---------- Config ----------
APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "neuratend.db")

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"

CAMPUS_LAT = 33.7313
CAMPUS_LNG = 75.1485
CAMPUS_RADIUS_M = 250

ATTENDANCE_START = dtime(9, 0)
ATTENDANCE_END = dtime(9, 15)

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = "neuratend-local-secret-key-change-me"

# ---------- Gemini AI Helper ----------
def call_gemini(prompt: str) -> str:
    """Call Gemini API with a prompt and return the response."""
    if not GEMINI_API_KEY:
        return "AI service is not configured. Please set GEMINI_API_KEY environment variable."
    
    try:
        headers = {"Content-Type": "application/json"}
        payload = {
            "contents": [{"parts": [{"text": prompt}]}]
        }
        response = requests.post(
            f"{GEMINI_API_URL}?key={GEMINI_API_KEY}",
            headers=headers,
            json=payload,
            timeout=30
        )
        if response.status_code == 200:
            data = response.json()
            if "candidates" in data and len(data["candidates"]) > 0:
                return data["candidates"][0]["content"]["parts"][0]["text"]
        
        print(f"Gemini API Error: Status {response.status_code}, Body: {response.text}")
        return f"I'm having trouble processing that request right now. (Status: {response.status_code})"
    except Exception as e:
        return f"AI service error: {str(e)}"

def build_user_context(con, user):
    """Build structured context from database for the AI."""
    context_parts = []
    
    # User info
    context_parts.append(f"User: {user['name']} (Role: {user['role']})")
    
    if user["role"] == "student":
        # Get attendance data
        today = date.today().isoformat()
        present_today = con.execute(
            "SELECT * FROM attendance WHERE user_id=? AND date=?", 
            (user["id"], today)
        ).fetchone()
        
        # Get attendance stats
        attendance_stats = con.execute(
            """SELECT COUNT(*) as total FROM attendance 
               WHERE user_id=? AND date(date) > date('now','-30 day')""",
            (user["id"],)
        ).fetchone()
        
        # Get marks
        marks_row = con.execute(
            "SELECT marks FROM student_marks WHERE user_id=?", 
            (user["id"],)
        ).fetchone()
        marks = marks_row["marks"] if marks_row else 0
        
        # Get today's events
        events = con.execute(
            "SELECT title, event_date, location FROM events WHERE event_date=?",
            (today,)
        ).fetchall()
        
        context_parts.append(f"Attendance Today: {'Present at ' + present_today['time'] if present_today else 'Not marked'}")
        context_parts.append(f"Attendance (last 30 days): {attendance_stats['total']} days")
        context_parts.append(f"Marks: {marks}%")
        
        if events:
            context_parts.append(f"Today's Events: {', '.join(e['title'] for e in events)}")
        else:
            context_parts.append("Today's Events: None")
    
    # Get today's attendance list (for teachers/admins)
    if user["role"] in ("teacher", "admin"):
        today = date.today().isoformat()
        present_list = con.execute(
            """SELECT u.name, a.time FROM attendance a 
               JOIN users u ON u.id=a.user_id WHERE a.date=?""",
            (today,)
        ).fetchall()
        if present_list:
            context_parts.append(f"Students Present Today: {', '.join(p['name'] + ' (' + p['time'] + ')' for p in present_list)}")
        else:
            context_parts.append("Students Present Today: None")
    
    # Get upcoming events
    upcoming_events = con.execute(
        "SELECT title, event_date, location FROM events WHERE event_date >= date('now') ORDER BY event_date LIMIT 5"
    ).fetchall()
    if upcoming_events:
        context_parts.append(f"Upcoming Events: {', '.join(e['title'] + ' (' + e['event_date'] + ')' for e in upcoming_events)}")
    
    return "\n".join(context_parts)

def get_teacher_presence(con):
    """Check if a specific teacher is present today."""
    today = date.today().isoformat()
    # Teachers marked attendance like students
    teachers_present = con.execute(
        """SELECT u.name, a.time FROM attendance a 
           JOIN users u ON u.id=a.user_id WHERE a.date=? AND u.role='teacher'""",
        (today,)
    ).fetchall()
    return teachers_present

# ---------- DB helpers ----------
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def hash_pw(pw: str) -> str:
    return hashlib.sha256(("neuratend::" + pw).encode()).hexdigest()

def init_db():
    con = db()
    c = con.cursor()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL,
      email TEXT UNIQUE NOT NULL,
      password TEXT NOT NULL,
      role TEXT NOT NULL CHECK(role IN ('student','teacher','admin')),
      wellness TEXT NOT NULL DEFAULT 'Normal',
      created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS attendance(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER NOT NULL REFERENCES users(id),
      date TEXT NOT NULL,
      time TEXT NOT NULL,
      lat REAL, lng REAL, distance_m REAL,
      status TEXT NOT NULL,
      UNIQUE(user_id, date)
    );
    CREATE TABLE IF NOT EXISTS student_marks(
      user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
      marks INTEGER NOT NULL DEFAULT 0 CHECK(marks BETWEEN 0 AND 100),
      updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS sos(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER NOT NULL REFERENCES users(id),
      lat REAL, lng REAL,
      message TEXT,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      resolved INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS events(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      title TEXT NOT NULL,
      description TEXT,
      event_date TEXT NOT NULL,
      location TEXT,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS event_registrations(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
      user_id INTEGER NOT NULL REFERENCES users(id),
      checked_in INTEGER NOT NULL DEFAULT 0,
      checked_in_at TEXT,
      UNIQUE(event_id, user_id)
    );
    CREATE TABLE IF NOT EXISTS complaints(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER NOT NULL REFERENCES users(id),
      subject TEXT NOT NULL,
      body TEXT NOT NULL,
      category TEXT NOT NULL DEFAULT 'Personal',
      priority TEXT NOT NULL DEFAULT 'Low',
      ai_summary TEXT,
      status TEXT NOT NULL DEFAULT 'open',
      created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      resolved_at TEXT
    );
    CREATE TABLE IF NOT EXISTS scan_attempts(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER NOT NULL REFERENCES users(id),
      lat REAL, lng REAL,
      result TEXT NOT NULL,
      reason TEXT,
      suspicious INTEGER NOT NULL DEFAULT 0,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS settings(
      key TEXT PRIMARY KEY,
      value TEXT
    );
    CREATE TABLE IF NOT EXISTS emergencies(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      message TEXT,
      ai_summary TEXT,
      active INTEGER NOT NULL DEFAULT 1,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      ended_at TEXT
    );
    """)

    for table, column, ddl in [
        ("complaints", "category", "ALTER TABLE complaints ADD COLUMN category TEXT NOT NULL DEFAULT 'Personal'"),
        ("complaints", "priority", "ALTER TABLE complaints ADD COLUMN priority TEXT NOT NULL DEFAULT 'Low'"),
        ("complaints", "ai_summary", "ALTER TABLE complaints ADD COLUMN ai_summary TEXT"),
        ("emergencies", "ai_summary", "ALTER TABLE emergencies ADD COLUMN ai_summary TEXT"),
    ]:
        cols = [r["name"] for r in c.execute(f"PRAGMA table_info({table})").fetchall()]
        if column not in cols:
            c.execute(ddl)

    # seed users
    c.execute("SELECT COUNT(*) AS n FROM users")
    if c.fetchone()["n"] == 0:
        seed = [
            ("Admin",   "admin@neuratend.local",   hash_pw("admin123"),   "admin",   "Normal"),
            ("Prof. Khan", "teacher@neuratend.local", hash_pw("teacher123"), "teacher", "Normal"),
            ("Aman Student",  "aman@neuratend.local",   hash_pw("student123"), "student", "Normal"),
            ("Zoya Student",  "zoya@neuratend.local",   hash_pw("student123"), "student", "Potentially Unwell"),
            ("Rahul Student", "rahul@neuratend.local",  hash_pw("student123"), "student", "Normal"),
        ]
        c.executemany("INSERT INTO users(name,email,password,role,wellness) VALUES (?,?,?,?,?)", seed)

    # default settings
    c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES ('geo_bypass','0')")
    c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES ('time_bypass','0')")

    c.execute("""INSERT OR IGNORE INTO student_marks(user_id, marks)
        SELECT id,
          CASE email
            WHEN 'aman@neuratend.local' THEN 84
            WHEN 'zoya@neuratend.local' THEN 46
            WHEN 'rahul@neuratend.local' THEN 68
            ELSE 0
          END
        FROM users WHERE role='student'""")
    con.commit()
    con.close()

def get_setting(key, default="0"):
    con = db()
    r = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    con.close()
    return r["value"] if r else default

def set_setting(key, value):
    con = db()
    con.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))
    con.commit()
    con.close()

def marks_band(marks):
    if marks >= 75:
        return "green"
    if marks >= 50:
        return "amber"
    return "red"

def ai_risk_level(attendance_percent, marks, anomalies):
    if marks < 50 and attendance_percent < 75:
        return "High"
    if anomalies >= 3 or marks < 50 or attendance_percent < 75:
        return "Medium"
    return "Low"

def ai_risk_text(summary):
    level = ai_risk_level(summary["attendance_percent"], summary["marks"], summary["anomalies"])
    if level == "High":
        reason = "low marks and repeated absences"
    elif summary["marks"] < 50:
        reason = "marks below the academic threshold"
    elif summary["attendance_percent"] < 75:
        reason = f"{summary['absences']} absences in the last academic window"
    elif summary["anomalies"]:
        reason = "flagged scan activity"
    else:
        reason = "stable attendance, marks, and scan behavior"
    return level, f"{level} Risk: {reason}."

def ai_face_scan_text(face_ok, distance, time_ok, warnings):
    if not face_ok:
        return "Face not verified. Identity confidence is low and a spoof attempt is possible."
    if warnings:
        return "Face detected, but security warnings require review: " + " ".join(warnings)
    if distance is None:
        return "Face detected. Identity verified. Location confidence is reduced because GPS is unavailable."
    if distance > CAMPUS_RADIUS_M:
        return "Face detected. Identity verified, but campus location does not match."
    if not time_ok:
        return "Face detected. Identity verified. Attendance window is currently closed."
    return "Face detected. Identity verified. No anomalies."

def classify_complaint(subject, body):
    text = f"{subject} {body}".lower()
    safety_words = ("unsafe", "harass", "threat", "violence", "emergency", "security", "accident", "medical", "fire")
    academic_words = ("marks", "exam", "class", "teacher", "assignment", "attendance", "lecture", "result", "grade")
    if any(w in text for w in safety_words):
        category = "Safety"
        priority = "High"
    elif any(w in text for w in academic_words):
        category = "Academic"
        priority = "Medium"
    else:
        category = "Personal"
        priority = "Low"
    if "urgent" in text or "immediate" in text:
        priority = "High"
    summary = f"{category} complaint classified as {priority.lower()} priority."
    return category, priority, summary

def ai_sos_message(user_name, lat=None, lng=None, message=""):
    place = "campus"
    if lat is not None and lng is not None:
        place = f"near {float(lat):.4f}, {float(lng):.4f}"
    detail = f" Reported issue: {message}." if message and message != "Emergency" else ""
    return f"Emergency alert from {user_name} {place}. Immediate attention required.{detail}"

def ai_admin_insights(analytics):
    parts = []
    if analytics["trend_delta"] < 0:
        parts.append(f"Attendance trend is down {abs(analytics['trend_delta'])} points.")
    else:
        parts.append(f"Attendance trend is stable or improving ({analytics['trend_delta']:+.1f} points).")
    parts.append(f"{len(analytics['high_risk'])} high-risk student(s) need intervention.")
    parts.append(f"{len(analytics['anomalies'])} unusual scan event(s) are in the audit log.")
    return parts

def ai_emergency_summary(present, missing, high_risk):
    return f"{len(present)} students are marked present, {len(missing)} are missing, and {len(high_risk)} high-risk student(s) need priority follow-up."

def academic_summary(con, user_id, name=None):
    marks_row = con.execute("SELECT marks, updated_at FROM student_marks WHERE user_id=?", (user_id,)).fetchone()
    marks = int(marks_row["marks"]) if marks_row else 0
    present_days = con.execute("""SELECT COUNT(*) AS n FROM attendance
        WHERE user_id=? AND date(date) > date('now','-30 day')""", (user_id,)).fetchone()["n"]
    attendance_percent = round((present_days / 22.0) * 100, 1) if present_days else 0
    absences = max(0, 22 - present_days)
    anomaly_count = con.execute("""SELECT COUNT(*) AS n FROM scan_attempts
        WHERE user_id=? AND (suspicious=1 OR result='fail') AND datetime(created_at) > datetime('now','-30 day')""", (user_id,)).fetchone()["n"]
    security_score = max(0, 100 - (anomaly_count * 15))
    trust_score = round((attendance_percent * 0.4) + (marks * 0.45) + (security_score * 0.15), 1)
    reasons = []
    if attendance_percent < 75:
        reasons.append(f"{absences} absences")
    if marks < 50:
        reasons.append("low marks")
    if anomaly_count:
        reasons.append(f"{anomaly_count} flagged scan attempt(s)")
    if not reasons:
        reasons.append("attendance, marks, and scan behavior are stable")
    high_risk = marks < 50 and attendance_percent < 75
    risk_label = "High Risk" if high_risk else ("Watch" if attendance_percent < 75 or marks < 50 or anomaly_count else "Stable")
    summary = {
        "id": user_id,
        "name": name,
        "marks": marks,
        "percentage": marks,
        "marks_band": marks_band(marks),
        "attendance_percent": attendance_percent,
        "present_days": present_days,
        "absences": absences,
        "anomalies": anomaly_count,
        "trust_score": trust_score,
        "risk_label": risk_label,
        "high_risk": high_risk,
        "reasons": reasons,
        "explanation": f"{risk_label} due to {', '.join(reasons)}."
    }
    level, text = ai_risk_text(summary)
    summary["ai_risk_level"] = level
    summary["ai_explanation"] = text
    return summary

# ---------- Geo ----------
def haversine_m(lat1, lon1, lat2, lon2):
    R = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dlmb/2)**2
    return 2 * R * math.asin(math.sqrt(a))

def verification_state(identity=False, location=False, time_ok=False, distance=None, note=""):
    return {
        "identity": bool(identity),
        "location": bool(location),
        "time": bool(time_ok),
        "distance_m": round(distance, 1) if distance is not None else None,
        "note": note
    }

# ---------- Auth ----------
def current_user():
    uid = session.get("uid")
    if not uid: return None
    con = db()
    u = con.execute("SELECT id,name,email,role,wellness FROM users WHERE id=?", (uid,)).fetchone()
    con.close()
    return dict(u) if u else None

def login_required(roles=None):
    def deco(fn):
        @wraps(fn)
        def wrap(*a, **k):
            u = current_user()
            if not u:
                return jsonify({"error":"unauthorized"}), 401
            if roles and u["role"] not in roles:
                return jsonify({"error":"forbidden"}), 403
            return fn(*a, **k)
        return wrap
    return deco

# ---------- Routes: pages ----------
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/static/<path:p>")
def static_files(p):
    return send_from_directory(app.static_folder, p)

# ---------- API: auth ----------
@app.post("/api/login")
def api_login():
    data = request.get_json(force=True)
    email = (data.get("email") or "").strip().lower()
    pw = data.get("password") or ""
    con = db()
    u = con.execute("SELECT * FROM users WHERE email=? AND password=?", (email, hash_pw(pw))).fetchone()
    con.close()
    if not u:
        return jsonify({"error":"Invalid credentials"}), 401
    session["uid"] = u["id"]
    return jsonify({"user": {"id":u["id"], "name":u["name"], "email":u["email"], "role":u["role"], "wellness":u["wellness"]}})

@app.post("/api/register")
def api_register():
    data = request.get_json(force=True)
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    pw = data.get("password") or ""
    role = data.get("role") or "student"
    if role not in ("student","teacher"):
        return jsonify({"error":"invalid role"}), 400
    if not (name and email and pw):
        return jsonify({"error":"missing fields"}), 400
    con = db()
    try:
        cur = con.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)", (name,email,hash_pw(pw),role))
        con.commit()
        uid = cur.lastrowid
        if role == "student":
            con.execute("INSERT OR IGNORE INTO student_marks(user_id,marks) VALUES(?,0)", (uid,))
            con.commit()
    except sqlite3.IntegrityError:
        con.close()
        return jsonify({"error":"email already exists"}), 400
    con.close()
    session["uid"] = uid
    return jsonify({"user":{"id":uid,"name":name,"email":email,"role":role,"wellness":"Normal"}})

@app.post("/api/logout")
def api_logout():
    session.clear()
    return jsonify({"ok":True})

@app.get("/api/me")
def api_me():
    u = current_user()
    if not u: return jsonify({"user":None})
    em = db().execute("SELECT * FROM emergencies WHERE active=1 ORDER BY id DESC LIMIT 1").fetchone()
    return jsonify({"user":u, "emergency": dict(em) if em else None,
                    "settings":{"geo_bypass":get_setting("geo_bypass")=="1",
                                "time_bypass":get_setting("time_bypass")=="1"},
                    "campus":{"lat":CAMPUS_LAT,"lng":CAMPUS_LNG,"radius":CAMPUS_RADIUS_M}})

# ---------- API: attendance ----------
@app.post("/api/attendance/scan")
@login_required()
def api_scan():
    u = current_user()
    data = request.get_json(force=True)
    lat = data.get("lat"); lng = data.get("lng")
    face_ok = bool(data.get("face_ok"))  # simulated face match from webcam capture
    today = date.today().isoformat()
    now = datetime.now().time()

    geo_bypass = get_setting("geo_bypass") == "1"
    time_bypass = get_setting("time_bypass") == "1"

    con = db()
    # anomaly: rapid repeated scans and repeated failures
    recent = con.execute("SELECT COUNT(*) AS n FROM scan_attempts WHERE user_id=? AND datetime(created_at) > datetime('now','-1 minute')", (u["id"],)).fetchone()["n"]
    recent_failures = con.execute("""SELECT COUNT(*) AS n FROM scan_attempts
        WHERE user_id=? AND result='fail' AND datetime(created_at) > datetime('now','-5 minutes')""", (u["id"],)).fetchone()["n"]
    suspicious = 1 if recent >= 3 or recent_failures >= 2 else 0
    warnings = []
    if recent >= 3:
        warnings.append("Multiple rapid scan attempts detected.")
    if recent_failures >= 2:
        warnings.append("Repeated failed verification may indicate spoofing.")

    # already present
    existing = con.execute("SELECT * FROM attendance WHERE user_id=? AND date=?", (u["id"], today)).fetchone()
    if existing:
        con.execute("INSERT INTO scan_attempts(user_id,lat,lng,result,reason,suspicious) VALUES(?,?,?,?,?,?)",
                    (u["id"], lat, lng, "duplicate", "already marked", suspicious))
        con.commit(); con.close()
        warnings.append("Duplicate attendance attempt blocked.")
        return jsonify({"ok":False, "reason":"Attendance already marked today.", "duplicate": True,
                        "suspicious": bool(suspicious), "warnings": warnings,
                        "ai_face_analysis": "Face scan skipped. Attendance is already marked for today.",
                        "verification": verification_state(note="Duplicate attempt")})

    # identity
    if not face_ok:
        warnings.append("Identity check failed. Possible spoof attempt.")
        con.execute("INSERT INTO scan_attempts(user_id,lat,lng,result,reason,suspicious) VALUES(?,?,?,?,?,?)",
                    (u["id"], lat, lng, "fail", "face not verified", 1 if recent_failures else suspicious))
        con.commit(); con.close()
        return jsonify({"ok":False, "reason":"Identity (face) not verified.",
                        "suspicious": True if recent_failures else bool(suspicious), "warnings": warnings,
                        "ai_face_analysis": ai_face_scan_text(False, None, False, warnings),
                        "verification": verification_state(identity=False, note="Identity failed")})

    # location
    distance = None
    if lat is not None and lng is not None:
        distance = haversine_m(float(lat), float(lng), CAMPUS_LAT, CAMPUS_LNG)
    loc_ok = geo_bypass or (distance is not None and distance <= CAMPUS_RADIUS_M)
    if not loc_ok:
        sus = 1 if (distance and distance > CAMPUS_RADIUS_M*4) else suspicious
        if sus:
            warnings.append("Location is far outside the approved campus boundary.")
        con.execute("INSERT INTO scan_attempts(user_id,lat,lng,result,reason,suspicious) VALUES(?,?,?,?,?,?)",
                    (u["id"], lat, lng, "fail", f"outside campus ({distance:.0f}m)" if distance else "no location", sus))
        con.commit(); con.close()
        msg = f"Outside campus ({distance:.0f}m from center)." if distance else "Location unavailable."
        return jsonify({"ok":False, "reason":msg, "suspicious":bool(sus), "warnings": warnings,
                        "ai_face_analysis": ai_face_scan_text(True, distance, False, warnings),
                        "verification": verification_state(identity=True, location=False, distance=distance, note="Location failed")})

    # time
    time_ok = time_bypass or (ATTENDANCE_START <= now <= ATTENDANCE_END)
    if not time_ok:
        con.execute("INSERT INTO scan_attempts(user_id,lat,lng,result,reason,suspicious) VALUES(?,?,?,?,?,?)",
                    (u["id"], lat, lng, "fail", f"outside time window {now.strftime('%H:%M')}", suspicious))
        con.commit(); con.close()
        return jsonify({"ok":False, "reason":f"Outside time window (allowed 09:00-09:15). Now: {now.strftime('%H:%M')}",
                        "suspicious": bool(suspicious), "warnings": warnings,
                        "ai_face_analysis": ai_face_scan_text(True, distance, False, warnings),
                        "verification": verification_state(identity=True, location=True, time_ok=False, distance=distance, note="Time failed")})

    # mark present
    con.execute("INSERT INTO attendance(user_id,date,time,lat,lng,distance_m,status) VALUES(?,?,?,?,?,?,?)",
                (u["id"], today, now.strftime("%H:%M:%S"), lat, lng, distance, "Present"))
    con.execute("INSERT INTO scan_attempts(user_id,lat,lng,result,reason,suspicious) VALUES(?,?,?,?,?,?)",
                (u["id"], lat, lng, "success", "marked present", suspicious))
    con.commit(); con.close()
    return jsonify({"ok":True, "message":"Attendance marked successfully.", "distance_m": distance,
                    "suspicious": bool(suspicious), "warnings": warnings,
                    "ai_face_analysis": ai_face_scan_text(True, distance, True, warnings),
                    "verification": verification_state(identity=True, location=True, time_ok=True, distance=distance, note="Verified")})

@app.get("/api/attendance/me")
@login_required()
def api_my_attendance():
    u = current_user()
    con = db()
    rows = con.execute("SELECT date,time,status,distance_m FROM attendance WHERE user_id=? ORDER BY date DESC LIMIT 60", (u["id"],)).fetchall()
    con.close()
    return jsonify({"records":[dict(r) for r in rows]})

@app.get("/api/attendance/admin")
@login_required(["admin"])
def api_admin_attendance():
    con = db()
    rows = con.execute("""SELECT a.*, u.name AS user_name, u.email
        FROM attendance a JOIN users u ON u.id=a.user_id
        ORDER BY a.date DESC, a.time DESC LIMIT 120""").fetchall()
    students = con.execute("SELECT id,name,email FROM users WHERE role='student' ORDER BY name").fetchall()
    con.close()
    return jsonify({"records":[dict(r) for r in rows], "students":[dict(r) for r in students]})

@app.post("/api/attendance/admin")
@login_required(["admin"])
def api_admin_attendance_mark():
    data = request.get_json(force=True)
    try:
        uid = int(data.get("user_id"))
    except (TypeError, ValueError):
        return jsonify({"error":"student is required"}), 400
    att_date = (data.get("date") or date.today().isoformat()).strip()
    att_time = (data.get("time") or datetime.now().strftime("%H:%M:%S")).strip()
    if len(att_time) == 5:
        att_time += ":00"
    con = db()
    student = con.execute("SELECT id FROM users WHERE id=? AND role='student'", (uid,)).fetchone()
    if not student:
        con.close()
        return jsonify({"error":"student not found"}), 404
    con.execute("""INSERT INTO attendance(user_id,date,time,lat,lng,distance_m,status)
        VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(user_id,date) DO UPDATE SET time=excluded.time,status=excluded.status""",
        (uid, att_date, att_time, data.get("lat"), data.get("lng"), data.get("distance_m"), data.get("status","Present")))
    con.commit(); con.close()
    return jsonify({"ok":True, "message":"Attendance corrected."})

@app.delete("/api/attendance/admin/<int:uid>/<att_date>")
@login_required(["admin"])
def api_admin_attendance_delete(uid, att_date):
    con = db()
    con.execute("DELETE FROM attendance WHERE user_id=? AND date=?", (uid, att_date))
    con.commit(); con.close()
    return jsonify({"ok":True})

@app.get("/api/marks/me")
@login_required()
def api_my_marks():
    u = current_user()
    if u["role"] != "student":
        return jsonify({"error":"forbidden"}), 403
    con = db()
    summary = academic_summary(con, u["id"], u["name"])
    con.close()
    return jsonify({"academic": summary})

@app.post("/api/marks/<int:uid>")
@login_required(["admin"])
def api_update_marks(uid):
    data = request.get_json(force=True)
    try:
        marks = int(data.get("marks"))
    except (TypeError, ValueError):
        return jsonify({"error":"marks must be a number"}), 400
    if marks < 0 or marks > 100:
        return jsonify({"error":"marks must be between 0 and 100"}), 400
    con = db()
    student = con.execute("SELECT id,name FROM users WHERE id=? AND role='student'", (uid,)).fetchone()
    if not student:
        con.close()
        return jsonify({"error":"student not found"}), 404
    con.execute("""INSERT INTO student_marks(user_id,marks,updated_at) VALUES(?,?,CURRENT_TIMESTAMP)
        ON CONFLICT(user_id) DO UPDATE SET marks=excluded.marks, updated_at=CURRENT_TIMESTAMP""", (uid, marks))
    con.commit()
    summary = academic_summary(con, uid, student["name"])
    con.close()
    return jsonify({"ok":True, "academic": summary})

# ---------- API: SOS ----------
@app.post("/api/sos")
@login_required()
def api_sos():
    u = current_user()
    data = request.get_json(force=True)
    lat = data.get("lat"); lng = data.get("lng")
    smart_message = ai_sos_message(u["name"], lat, lng, data.get("message",""))
    con = db()
    con.execute("INSERT INTO sos(user_id,lat,lng,message) VALUES(?,?,?,?)",
                (u["id"], lat, lng, smart_message))
    con.commit(); con.close()
    return jsonify({"ok":True, "message": smart_message})

@app.get("/api/sos")
@login_required(["admin","teacher"])
def api_sos_list():
    con = db()
    rows = con.execute("""SELECT s.*, u.name AS user_name FROM sos s
                          JOIN users u ON u.id=s.user_id ORDER BY s.id DESC LIMIT 100""").fetchall()
    con.close()
    return jsonify({"items":[dict(r) for r in rows]})

@app.post("/api/sos/<int:sid>/resolve")
@login_required(["admin","teacher"])
def api_sos_resolve(sid):
    con = db()
    con.execute("UPDATE sos SET resolved=1 WHERE id=?", (sid,))
    con.commit(); con.close()
    return jsonify({"ok":True})

# ---------- API: wellness ----------
@app.post("/api/wellness/<int:uid>")
@login_required(["admin","teacher"])
def api_wellness(uid):
    data = request.get_json(force=True)
    status = data.get("status")
    if status not in ("Normal","Potentially Unwell"):
        return jsonify({"error":"invalid"}), 400
    con = db()
    con.execute("UPDATE users SET wellness=? WHERE id=?", (status, uid))
    con.commit(); con.close()
    return jsonify({"ok":True})

# ---------- API: events ----------
@app.get("/api/events")
@login_required()
def api_events_list():
    u = current_user()
    con = db()
    rows = con.execute("""SELECT e.*,
            (SELECT COUNT(*) FROM event_registrations r WHERE r.event_id=e.id) AS registered,
            (SELECT COUNT(*) FROM event_registrations r WHERE r.event_id=e.id AND r.user_id=?) AS me_registered,
            (SELECT checked_in FROM event_registrations r WHERE r.event_id=e.id AND r.user_id=?) AS me_checked_in
            FROM events e ORDER BY event_date DESC""", (u["id"], u["id"])).fetchall()
    con.close()
    return jsonify({"items":[dict(r) for r in rows]})

@app.post("/api/events")
@login_required(["admin","teacher"])
def api_events_create():
    d = request.get_json(force=True)
    con = db()
    con.execute("INSERT INTO events(title,description,event_date,location) VALUES(?,?,?,?)",
                (d.get("title"), d.get("description",""), d.get("event_date"), d.get("location","")))
    con.commit(); con.close()
    return jsonify({"ok":True})

@app.post("/api/events/<int:eid>/register")
@login_required()
def api_event_register(eid):
    u = current_user()
    con = db()
    try:
        con.execute("INSERT INTO event_registrations(event_id,user_id) VALUES(?,?)", (eid, u["id"]))
        con.commit()
    except sqlite3.IntegrityError:
        pass
    con.close()
    return jsonify({"ok":True})

@app.post("/api/events/<int:eid>/checkin")
@login_required()
def api_event_checkin(eid):
    u = current_user()
    data = request.get_json(force=True)
    lat = data.get("lat"); lng = data.get("lng"); face_ok = bool(data.get("face_ok"))
    geo_bypass = get_setting("geo_bypass") == "1"
    if not face_ok:
        return jsonify({"ok":False, "reason":"Identity not verified."})
    distance = None
    if lat is not None and lng is not None:
        distance = haversine_m(float(lat), float(lng), CAMPUS_LAT, CAMPUS_LNG)
    if not (geo_bypass or (distance is not None and distance <= CAMPUS_RADIUS_M)):
        return jsonify({"ok":False, "reason":"Outside campus."})
    con = db()
    r = con.execute("SELECT id FROM event_registrations WHERE event_id=? AND user_id=?", (eid, u["id"])).fetchone()
    if not r:
        con.close()
        return jsonify({"ok":False, "reason":"Not registered for this event."})
    con.execute("UPDATE event_registrations SET checked_in=1, checked_in_at=CURRENT_TIMESTAMP WHERE id=?", (r["id"],))
    con.commit(); con.close()
    return jsonify({"ok":True})

# ---------- API: complaints ----------
@app.get("/api/complaints")
@login_required()
def api_complaints():
    u = current_user()
    con = db()
    if u["role"] in ("admin","teacher"):
        rows = con.execute("""SELECT c.*, u.name AS user_name FROM complaints c
                              JOIN users u ON u.id=c.user_id ORDER BY c.id DESC""").fetchall()
    else:
        rows = con.execute("SELECT * FROM complaints WHERE user_id=? ORDER BY id DESC", (u["id"],)).fetchall()
    con.close()
    return jsonify({"items":[dict(r) for r in rows]})

@app.post("/api/complaints")
@login_required()
def api_complaint_create():
    u = current_user()
    d = request.get_json(force=True)
    subject = d.get("subject","")
    body = d.get("body","")
    category, priority, ai_summary = classify_complaint(subject, body)
    con = db()
    con.execute("INSERT INTO complaints(user_id,subject,body,category,priority,ai_summary) VALUES(?,?,?,?,?,?)",
                (u["id"], subject, body, category, priority, ai_summary))
    con.commit(); con.close()
    return jsonify({"ok":True, "category": category, "priority": priority, "ai_summary": ai_summary})

@app.post("/api/complaints/<int:cid>/resolve")
@login_required(["admin","teacher"])
def api_complaint_resolve(cid):
    con = db()
    con.execute("UPDATE complaints SET status='resolved', resolved_at=CURRENT_TIMESTAMP WHERE id=?", (cid,))
    con.commit(); con.close()
    return jsonify({"ok":True})

# ---------- API: analytics / users / security ----------
@app.get("/api/analytics")
@login_required(["admin","teacher"])
def api_analytics():
    today = date.today().isoformat()
    con = db()
    total = con.execute("SELECT COUNT(*) AS n FROM users WHERE role='student'").fetchone()["n"]
    present = con.execute("SELECT COUNT(*) AS n FROM attendance WHERE date=?", (today,)).fetchone()["n"]
    week_present = con.execute("""SELECT COUNT(*) AS n FROM attendance
        WHERE date(date) > date('now','-7 day')""").fetchone()["n"]
    prev_week_present = con.execute("""SELECT COUNT(*) AS n FROM attendance
        WHERE date(date) <= date('now','-7 day') AND date(date) > date('now','-14 day')""").fetchone()["n"]
    students = con.execute("SELECT id,name FROM users WHERE role='student' ORDER BY name").fetchall()
    summaries = [academic_summary(con, r["id"], r["name"]) for r in students]
    at_risk = [s for s in summaries if s["attendance_percent"] < 75]
    high_risk = [s for s in summaries if s["high_risk"]]
    low_marks = [s for s in summaries if s["marks"] < 50]
    health = con.execute("SELECT id,name,wellness FROM users WHERE wellness='Potentially Unwell'").fetchall()
    sos_open = con.execute("SELECT COUNT(*) AS n FROM sos WHERE resolved=0").fetchone()["n"]
    suspicious = con.execute("""SELECT s.*, u.name AS user_name FROM scan_attempts s
        JOIN users u ON u.id=s.user_id
        WHERE s.suspicious=1 OR s.result='fail' ORDER BY s.id DESC LIMIT 25""").fetchall()
    con.close()
    pct_today = round((present/total)*100, 1) if total else 0
    week_capacity = max(total * 5, 1)
    prev_capacity = max(total * 5, 1)
    week_pct = round((week_present / week_capacity) * 100, 1) if total else 0
    prev_week_pct = round((prev_week_present / prev_capacity) * 100, 1) if total else 0
    trend_delta = round(week_pct - prev_week_pct, 1)
    insights = []
    if prev_week_present and trend_delta <= -5:
        insights.append(f"Attendance dropped this week by {abs(trend_delta)} percentage points.")
    elif week_present:
        insights.append(f"Attendance is {'up' if trend_delta >= 0 else 'slightly down'} this week ({trend_delta:+.1f} pts).")
    if at_risk:
        insights.append(f"{len(at_risk)} students at risk due to low attendance.")
    if low_marks:
        insights.append(f"{len(low_marks)} students need academic support due to marks below 50%.")
    if high_risk:
        names = ", ".join(s["name"] for s in high_risk[:3])
        insights.append(f"Student at high risk due to low attendance and low marks: {names}.")
    if sos_open:
        insights.append(f"{sos_open} SOS request(s) still open.")
    if not insights:
        insights.append("Campus indicators are stable today.")
    payload = {
        "total_students": total,
        "present_today": present,
        "attendance_percent": pct_today,
        "week_attendance_percent": week_pct,
        "previous_week_attendance_percent": prev_week_pct,
        "trend_delta": trend_delta,
        "average_marks": round(sum(s["marks"] for s in summaries) / len(summaries), 1) if summaries else 0,
        "average_trust_score": round(sum(s["trust_score"] for s in summaries) / len(summaries), 1) if summaries else 0,
        "insights": insights,
        "at_risk": at_risk,
        "high_risk": high_risk,
        "students": summaries,
        "health_alerts":[dict(r) for r in health],
        "sos_open": sos_open,
        "anomalies":[dict(r) for r in suspicious]
    }
    payload["ai_insights"] = ai_admin_insights(payload)
    return jsonify(payload)

@app.get("/api/users")
@login_required(["admin","teacher"])
def api_users():
    con = db()
    rows = con.execute("SELECT id,name,email,role,wellness FROM users ORDER BY role, name").fetchall()
    items = []
    for row in rows:
        item = dict(row)
        if item["role"] == "student":
            item.update(academic_summary(con, item["id"], item["name"]))
        items.append(item)
    con.close()
    return jsonify({"items": items})

# ---------- API: emergency mode + settings ----------
@app.post("/api/emergency/start")
@login_required(["admin"])
def api_emergency_start():
    d = request.get_json(force=True) or {}
    con = db()
    today = date.today().isoformat()
    present = con.execute("""SELECT u.id,u.name FROM users u
        JOIN attendance a ON a.user_id=u.id AND a.date=? WHERE u.role='student'""",(today,)).fetchall()
    missing = con.execute("""SELECT u.id,u.name FROM users u WHERE u.role='student'
        AND u.id NOT IN (SELECT user_id FROM attendance WHERE date=?)""",(today,)).fetchall()
    students = con.execute("SELECT id,name FROM users WHERE role='student'").fetchall()
    high_risk = [academic_summary(con, s["id"], s["name"]) for s in students]
    high_risk = [s for s in high_risk if s["high_risk"]]
    ai_summary = ai_emergency_summary(present, missing, high_risk)
    con.execute("UPDATE emergencies SET active=0, ended_at=CURRENT_TIMESTAMP WHERE active=1")
    con.execute("INSERT INTO emergencies(message,ai_summary,active) VALUES(?,?,1)", (d.get("message","Campus emergency declared"), ai_summary))
    con.commit(); con.close()
    return jsonify({"ok":True, "ai_summary": ai_summary})

@app.post("/api/emergency/stop")
@login_required(["admin"])
def api_emergency_stop():
    con = db()
    con.execute("UPDATE emergencies SET active=0, ended_at=CURRENT_TIMESTAMP WHERE active=1")
    con.commit(); con.close()
    return jsonify({"ok":True})

@app.get("/api/emergency/status")
@login_required(["admin","teacher"])
def api_emergency_status():
    today = date.today().isoformat()
    con = db()
    em = con.execute("SELECT * FROM emergencies WHERE active=1 ORDER BY id DESC LIMIT 1").fetchone()
    present = con.execute("""SELECT u.id,u.name FROM users u
        JOIN attendance a ON a.user_id=u.id AND a.date=? WHERE u.role='student'""",(today,)).fetchall()
    missing = con.execute("""SELECT u.id,u.name FROM users u WHERE u.role='student'
        AND u.id NOT IN (SELECT user_id FROM attendance WHERE date=?)""",(today,)).fetchall()
    students = con.execute("SELECT id,name FROM users WHERE role='student'").fetchall()
    high_risk = [academic_summary(con, s["id"], s["name"]) for s in students]
    high_risk = [s for s in high_risk if s["high_risk"]]
    ai_summary = em["ai_summary"] if em and "ai_summary" in em.keys() and em["ai_summary"] else ai_emergency_summary(present, missing, high_risk)
    con.close()
    return jsonify({"active": bool(em), "message": em["message"] if em else None,
                    "ai_summary": ai_summary,
                    "present":[dict(r) for r in present], "missing":[dict(r) for r in missing]})

@app.post("/api/settings")
@login_required(["admin"])
def api_settings_update():
    d = request.get_json(force=True)
    if "geo_bypass" in d: set_setting("geo_bypass", "1" if d["geo_bypass"] else "0")
    if "time_bypass" in d: set_setting("time_bypass", "1" if d["time_bypass"] else "0")
    return jsonify({"ok":True})

# ---------- API: AI Chat Assistant ----------
@app.post("/api/ai-chat")
@login_required()
def api_ai_chat():
    """AI Chat endpoint that uses Gemini API with database context."""
    u = current_user()
    data = request.get_json(force=True)
    user_message = (data.get("message") or "").strip()
    
    if not user_message:
        return jsonify({"error": "Message is required"}), 400
    
    con = db()
    
    # Build context from database
    context = build_user_context(con, u)
    
    # Handle specific queries that need database lookups
    user_message_lower = user_message.lower()
    
    # Check for teacher presence query
    if "fayaz" in user_message_lower or "teacher" in user_message_lower and "present" in user_message_lower:
        teachers = get_teacher_presence(con)
        if teachers:
            context += f"\nTeacher(s) Present: {', '.join(t['name'] + ' (' + t['time'] + ')' for t in teachers)}"
        else:
            context += "\nTeacher(s) Present: No teachers have marked attendance today"
    
    # Check for attendance query
    if "attendance" in user_message_lower or "present" in user_message_lower:
        if u["role"] == "student":
            today = date.today().isoformat()
            present = con.execute(
                "SELECT * FROM attendance WHERE user_id=? AND date=?", 
                (u["id"], today)
            ).fetchone()
            if present:
                context += f"\nYour attendance today: Present at {present['time']}"
            else:
                context += "\nYour attendance today: Not marked"
    
    # Check for risk query
    if "risk" in user_message_lower or "at risk" in user_message_lower:
        if u["role"] == "student":
            summary = academic_summary(con, u["id"], u["name"])
            context += f"\nYour Risk Level: {summary['ai_risk_level']}"
            context += f"\nRisk Explanation: {summary['ai_explanation']}"
    
    # Check for events query
    if "event" in user_message_lower:
        today = date.today().isoformat()
        events = con.execute(
            "SELECT title, event_date, location FROM events WHERE event_date=?",
            (today,)
        ).fetchall()
        if events:
            context += f"\nToday's Events: {', '.join(e['title'] + ' at ' + (e['location'] or 'TBD') for e in events)}"
        else:
            context += "\nToday's Events: None scheduled"
    
    # Check for classes query
    if "class" in user_message_lower and "how many" in user_message_lower:
        if u["role"] == "student":
            attendance_stats = con.execute(
                """SELECT COUNT(*) as total FROM attendance 
                   WHERE user_id=? AND date(date) > date('now','-30 day')""",
                (u["id"],)
            ).fetchone()
            context += f"\nClasses attended (last 30 days): {attendance_stats['total']}"
    
    con.close()
    
    # Create prompt for Gemini
    prompt = f"""You are a helpful campus AI assistant for NeuraTend AI Smart Campus System.
Use ONLY the data below to answer questions. Be concise and friendly.

DATA:
{context}

Answer this user question clearly and briefly:
{user_message}"""
    
    # Call Gemini API
    ai_response = call_gemini(prompt)
    
    return jsonify({
        "response": ai_response,
        "context_used": True
    })

# ---------- main ----------
if __name__ == "__main__":
    init_db()
    print("="*60)
    print(" NeuraTend AI - Smart Campus System")
    print(" Running at: http://127.0.0.1:5000")
    print(" Demo logins:")
    print("   admin@neuratend.local   / admin123")
    print("   teacher@neuratend.local / teacher123")
    print("   aman@neuratend.local    / student123")
    print("="*60)
    app.run(host="127.0.0.1", port=5000, debug=False)
