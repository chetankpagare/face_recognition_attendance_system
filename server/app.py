import io
import os
import sqlite3
import zipfile
from contextlib import contextmanager
from datetime import date, datetime
from functools import wraps
from pathlib import Path
from xml.etree import ElementTree as ET

import cv2
import numpy as np
from flask import Flask, jsonify, render_template, request, send_file, session
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("ATTENDANCE_DATA_DIR", ROOT / "data"))
FACE_DIR = DATA_DIR / "faces"
DB_PATH = DATA_DIR / "attendance.sqlite3"
FACE_CASCADE = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = os.environ.get("ATTENDANCE_SECRET_KEY") or os.urandom(32)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = False
ADMIN_PASSWORD_HASH = generate_password_hash(os.environ.get("ATTENDANCE_ADMIN_PASSWORD", "Attedance@123"))
recognizer = cv2.face.LBPHFaceRecognizer_create() if hasattr(cv2, "face") else None
face_labels = set()
recognizer_ready = False


@contextmanager
def connect_db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_db():
    with connect_db() as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS students (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, roll_number TEXT NOT NULL UNIQUE, class_name TEXT NOT NULL, photo_file TEXT, created_at TEXT NOT NULL)")
        connection.execute("CREATE TABLE IF NOT EXISTS attendance (id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE, attendance_date TEXT NOT NULL, marked_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'camera', UNIQUE(student_id, attendance_date))")
    FACE_DIR.mkdir(parents=True, exist_ok=True)


def require_admin(handler):
    @wraps(handler)
    def wrapped(*args, **kwargs):
        if not session.get("admin"):
            return jsonify(error="Please sign in as an administrator."), 401
        return handler(*args, **kwargs)
    return wrapped


def student_dict(row):
    return {"id": row["id"], "name": row["name"], "roll_number": row["roll_number"], "class_name": row["class_name"], "has_face": bool(row["photo_file"])}


def find_face(image):
    if image is None or image.size == 0:
        raise ValueError("The uploaded file is not a readable image.")
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    faces = FACE_CASCADE.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(70, 70))
    if len(faces) != 1:
        raise ValueError("Use a clear photo with exactly one visible face.")
    x, y, width, height = faces[0]
    margin_x, margin_y = int(width * 0.14), int(height * 0.14)
    x1, y1 = max(0, x - margin_x), max(0, y - margin_y)
    x2, y2 = min(gray.shape[1], x + width + margin_x), min(gray.shape[0], y + height + margin_y)
    return cv2.resize(gray[y1:y2, x1:x2], (200, 200), interpolation=cv2.INTER_AREA)


def retrain_recognizer():
    global recognizer, face_labels, recognizer_ready
    recognizer_ready = False
    face_labels = set()
    if recognizer is None:
        return
    images, labels = [], []
    with connect_db() as connection:
        rows = connection.execute("SELECT id, photo_file FROM students WHERE photo_file IS NOT NULL").fetchall()
    for row in rows:
        image = cv2.imread(str(FACE_DIR / row["photo_file"]), cv2.IMREAD_GRAYSCALE)
        if image is not None:
            images.append(cv2.resize(image, (200, 200)))
            labels.append(row["id"])
            face_labels.add(row["id"])
    if images:
        recognizer = cv2.face.LBPHFaceRecognizer_create()
        recognizer.train(images, np.asarray(labels, dtype=np.int32))
        recognizer_ready = True


def mark_present(student_id, status):
    now = datetime.now().astimezone()
    with connect_db() as connection:
        cursor = connection.execute("INSERT OR IGNORE INTO attendance(student_id, attendance_date, marked_at, status) VALUES (?, ?, ?, ?)", (student_id, now.date().isoformat(), now.isoformat(timespec="seconds"), status))
        row = connection.execute("SELECT id, status FROM attendance WHERE student_id = ? AND attendance_date = ?", (student_id, now.date().isoformat())).fetchone()
    return row, cursor.rowcount == 0


@app.get("/api/health")
def health():
    return jsonify(ok=True, face_engine=recognizer is not None)


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/session")
def session_status():
    return jsonify(authenticated=bool(session.get("admin")))


@app.post("/api/login")
def login():
    password = (request.get_json(silent=True) or {}).get("password", "")
    if not check_password_hash(ADMIN_PASSWORD_HASH, password):
        return jsonify(error="Incorrect administrator password."), 401
    session.clear()
    session["admin"] = True
    return jsonify(authenticated=True)


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@app.get("/api/students")
@require_admin
def list_students():
    with connect_db() as connection:
        rows = connection.execute("SELECT * FROM students ORDER BY name COLLATE NOCASE").fetchall()
    return jsonify(students=[student_dict(row) for row in rows])


def parse_face_upload():
    photo = request.files.get("photo")
    if not photo:
        return None
    if request.form.get("consent") != "true":
        raise ValueError("Confirm appropriate consent before storing a face photo.")
    raw = np.frombuffer(photo.read(), dtype=np.uint8)
    return find_face(cv2.imdecode(raw, cv2.IMREAD_COLOR))


@app.post("/api/students")
@require_admin
def create_student():
    name = request.form.get("name", "").strip()
    roll_number = request.form.get("roll_number", "").strip()
    class_name = request.form.get("class_name", "").strip()
    if not name or not roll_number or not class_name:
        return jsonify(error="Name, student ID, and class are required."), 400
    try:
        face = parse_face_upload()
    except (ValueError, cv2.error) as error:
        return jsonify(error=str(error)), 400
    photo_file = f"{os.urandom(16).hex()}.jpg" if face is not None else None
    try:
        with connect_db() as connection:
            cursor = connection.execute("INSERT INTO students(name, roll_number, class_name, photo_file, created_at) VALUES (?, ?, ?, ?, ?)", (name, roll_number, class_name, photo_file, datetime.now().astimezone().isoformat(timespec="seconds")))
            student_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        return jsonify(error="That student ID is already in use."), 409
    if face is not None:
        cv2.imwrite(str(FACE_DIR / photo_file), face)
        retrain_recognizer()
    return jsonify(id=student_id), 201


@app.put("/api/students/<int:student_id>")
@require_admin
def update_student(student_id):
    with connect_db() as connection:
        row = connection.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
    if row is None:
        return jsonify(error="Student not found."), 404
    name = request.form.get("name", "").strip()
    roll_number = request.form.get("roll_number", "").strip()
    class_name = request.form.get("class_name", "").strip()
    if not name or not roll_number or not class_name:
        return jsonify(error="Name, student ID, and class are required."), 400
    try:
        face = parse_face_upload()
    except (ValueError, cv2.error) as error:
        return jsonify(error=str(error)), 400
    photo_file = row["photo_file"]
    if face is not None:
        photo_file = f"{os.urandom(16).hex()}.jpg"
        cv2.imwrite(str(FACE_DIR / photo_file), face)
    try:
        with connect_db() as connection:
            connection.execute("UPDATE students SET name = ?, roll_number = ?, class_name = ?, photo_file = ? WHERE id = ?", (name, roll_number, class_name, photo_file, student_id))
    except sqlite3.IntegrityError:
        if face is not None:
            (FACE_DIR / photo_file).unlink(missing_ok=True)
        return jsonify(error="That student ID is already in use."), 409
    if face is not None:
        if row["photo_file"]:
            (FACE_DIR / row["photo_file"]).unlink(missing_ok=True)
        retrain_recognizer()
    return jsonify(ok=True)


@app.delete("/api/students/<int:student_id>")
@require_admin
def delete_student(student_id):
    with connect_db() as connection:
        row = connection.execute("SELECT photo_file FROM students WHERE id = ?", (student_id,)).fetchone()
        if row is None:
            return jsonify(error="Student not found."), 404
        connection.execute("DELETE FROM students WHERE id = ?", (student_id,))
    if row["photo_file"]:
        (FACE_DIR / row["photo_file"]).unlink(missing_ok=True)
    retrain_recognizer()
    return jsonify(ok=True)


@app.get("/api/attendance/today")
@require_admin
def today_attendance():
    with connect_db() as connection:
        rows = connection.execute("SELECT a.id, a.student_id, s.name, s.roll_number, s.class_name, a.status, a.marked_at FROM attendance a JOIN students s ON s.id = a.student_id WHERE a.attendance_date = ? ORDER BY a.marked_at DESC", (date.today().isoformat(),)).fetchall()
    return jsonify(attendance=[dict(row) for row in rows])


@app.post("/api/attendance/manual")
@require_admin
def manual_attendance():
    student_id = (request.get_json(silent=True) or {}).get("student_id")
    if not student_id:
        return jsonify(error="Student ID is required."), 400
    with connect_db() as connection:
        exists = connection.execute("SELECT id FROM students WHERE id = ?", (student_id,)).fetchone()
    if not exists:
        return jsonify(error="Student not found."), 404
    mark_present(student_id, "manual")
    return jsonify(ok=True)


@app.post("/api/attendance/recognize")
@require_admin
def recognize_attendance():
    if recognizer is None:
        return jsonify(error="Install opencv-contrib-python to enable face matching."), 503
    if not recognizer_ready:
        return jsonify(error="No face profiles are enrolled yet."), 409
    frame = request.files.get("frame")
    if frame is None:
        return jsonify(error="Camera frame is missing."), 400
    raw = np.frombuffer(frame.read(), dtype=np.uint8)
    image = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    try:
        face = find_face(image)
    except (ValueError, cv2.error):
        return jsonify(matched=False, message="No single face found.")
    label, confidence = recognizer.predict(face)
    if confidence > 62 or label not in face_labels:
        return jsonify(matched=False, message="No confident match.")
    with connect_db() as connection:
        student = connection.execute("SELECT * FROM students WHERE id = ?", (int(label),)).fetchone()
    if student is None:
        return jsonify(matched=False, message="No confident match.")
    _, already_marked = mark_present(student["id"], "camera")
    return jsonify(matched=True, student=student_dict(student), already_marked=already_marked)


@app.get("/api/attendance/export")
@require_admin
def export_attendance():
    with connect_db() as connection:
        rows = connection.execute("SELECT s.name, s.roll_number, s.class_name, a.attendance_date, a.marked_at, a.status FROM attendance a JOIN students s ON s.id = a.student_id ORDER BY a.attendance_date DESC, s.name COLLATE NOCASE").fetchall()
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    relationship_namespace = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    package_namespace = "http://schemas.openxmlformats.org/package/2006/relationships"
    content_namespace = "http://schemas.openxmlformats.org/package/2006/content-types"
    ET.register_namespace("", namespace)
    ET.register_namespace("r", relationship_namespace)
    sheet_data = ET.Element(f"{{{namespace}}}worksheet")
    data = ET.SubElement(sheet_data, f"{{{namespace}}}sheetData")
    values = [["Student name", "Student ID", "Class", "Date", "Time", "Marked via"]]
    for row in rows:
        marked = datetime.fromisoformat(row["marked_at"])
        values.append([row["name"], row["roll_number"], row["class_name"], row["attendance_date"], marked.strftime("%H:%M:%S"), row["status"].title()])
    for row_number, values_row in enumerate(values, start=1):
        row_element = ET.SubElement(data, f"{{{namespace}}}row", {"r": str(row_number)})
        for column_number, value in enumerate(values_row):
            column_name = chr(ord("A") + column_number)
            cell = ET.SubElement(row_element, f"{{{namespace}}}c", {"r": f"{column_name}{row_number}", "t": "inlineStr"})
            inline = ET.SubElement(cell, f"{{{namespace}}}is")
            text = ET.SubElement(inline, f"{{{namespace}}}t")
            text.text = str(value)
    if values:
        ET.SubElement(sheet_data, f"{{{namespace}}}autoFilter", {"ref": f"A1:F{len(values)}"})
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as workbook:
        content_types = ET.Element(f"{{{content_namespace}}}Types")
        ET.SubElement(content_types, f"{{{content_namespace}}}Default", {"Extension": "rels", "ContentType": "application/vnd.openxmlformats-package.relationships+xml"})
        ET.SubElement(content_types, f"{{{content_namespace}}}Default", {"Extension": "xml", "ContentType": "application/xml"})
        ET.SubElement(content_types, f"{{{content_namespace}}}Override", {"PartName": "/xl/workbook.xml", "ContentType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"})
        ET.SubElement(content_types, f"{{{content_namespace}}}Override", {"PartName": "/xl/worksheets/sheet1.xml", "ContentType": "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"})
        workbook.writestr("[Content_Types].xml", ET.tostring(content_types, encoding="utf-8", xml_declaration=True))
        package_rels = ET.Element(f"{{{package_namespace}}}Relationships")
        ET.SubElement(package_rels, f"{{{package_namespace}}}Relationship", {"Id": "rId1", "Type": "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument", "Target": "xl/workbook.xml"})
        workbook.writestr("_rels/.rels", ET.tostring(package_rels, encoding="utf-8", xml_declaration=True))
        book = ET.Element(f"{{{namespace}}}workbook")
        sheets = ET.SubElement(book, f"{{{namespace}}}sheets")
        ET.SubElement(sheets, f"{{{namespace}}}sheet", {"name": "Attendance", "sheetId": "1", f"{{{relationship_namespace}}}id": "rId1"})
        workbook.writestr("xl/workbook.xml", ET.tostring(book, encoding="utf-8", xml_declaration=True))
        book_rels = ET.Element(f"{{{package_namespace}}}Relationships")
        ET.SubElement(book_rels, f"{{{package_namespace}}}Relationship", {"Id": "rId1", "Type": "http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet", "Target": "worksheets/sheet1.xml"})
        workbook.writestr("xl/_rels/workbook.xml.rels", ET.tostring(book_rels, encoding="utf-8", xml_declaration=True))
        workbook.writestr("xl/worksheets/sheet1.xml", ET.tostring(sheet_data, encoding="utf-8", xml_declaration=True))
    output.seek(0)
    return send_file(output, as_attachment=True, download_name="attendance.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


initialize_db()
retrain_recognizer()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
