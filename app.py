from flask import Flask, request, jsonify, session, redirect, send_from_directory, g
import sqlite3
import os
import time
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "replace_with_strong_random_key_in_production"
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024

DB_PATH = os.path.join(os.path.dirname(__file__), "database.db")

failed_login_attempts = {}
MAX_ATTEMPTS = 5
LOCKOUT_SECONDS = 60

def is_locked_out(key):
    record = failed_login_attempts.get(key)
    if not record:
        return False
    count, locked_until = record
    if locked_until and time.time() < locked_until:
        return True
    if locked_until and time.time() >= locked_until:
        failed_login_attempts.pop(key, None)
    return False

def register_failed_attempt(key):
    count, _ = failed_login_attempts.get(key, (0, None))
    count += 1
    if count >= MAX_ATTEMPTS:
        failed_login_attempts[key] = (count, time.time() + LOCKOUT_SECONDS)
    else:
        failed_login_attempts[key] = (count, None)

def clear_failed_attempts(key):
    failed_login_attempts.pop(key, None)

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            type TEXT NOT NULL CHECK(type IN ('lost', 'found')),
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            location TEXT NOT NULL,
            date_reported TEXT NOT NULL,
            contact_name TEXT,
            image_data TEXT,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'found', 'claimed')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS item_tags (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            UNIQUE(item_id, user_id),
            FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.commit()
    conn.close()

@app.route("/")
def root():
    return send_from_directory(".", "login.html")

@app.route("/home.html")
def home():
    if "user_id" not in session:
        return redirect("/")
    return send_from_directory(".", "home.html")

@app.route("/<path:filename>")
def static_files(filename):
    return send_from_directory(".", filename)

@app.route("/service-worker.js")
def service_worker():
    return send_from_directory("static", "service-worker.js",
                               mimetype="application/javascript")

@app.route("/manifest.json")
def manifest():
    return send_from_directory("static", "manifest.json",
                               mimetype="application/manifest+json")

@app.route("/offline")
def offline():
    return send_from_directory(".", "offline.html")

@app.route("/api/session")
def get_session():
    if "user_id" not in session:
        return jsonify({"email": None})
    return jsonify({"email": session.get("email"), "user_id": session.get("user_id")})

@app.route("/register", methods=["POST"])
def register():
    data = request.get_json()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    confirm = data.get("confirm", "")

    if not email or not password or not confirm:
        return jsonify({"success": False, "message": "Please fill in all fields."})
    if password != confirm:
        return jsonify({"success": False, "message": "Passwords do not match."})
    if len(password) < 6:
        return jsonify({"success": False, "message": "Password must be at least 6 characters."})

    hashed = generate_password_hash(password)

    try:
        db = get_db()
        db.execute("INSERT INTO users (email, password) VALUES (?, ?)", (email, hashed))
        db.commit()
        return jsonify({"success": True, "message": "Account created! Please log in."})
    except sqlite3.IntegrityError:
        return jsonify({"success": False, "message": "An account with this email already exists."})

@app.route("/login", methods=["POST"])
def login():
    data = request.get_json()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"success": False, "message": "Please fill in all fields."})

    if is_locked_out(email):
        return jsonify({"success": False, "message": "Too many failed attempts. Please try again in a minute."})

    db = get_db()
    row = db.execute("SELECT id, password FROM users WHERE email = ?", (email,)).fetchone()

    if row and check_password_hash(row["password"], password):
        clear_failed_attempts(email)
        session["user_id"] = row["id"]
        session["email"] = email
        return jsonify({"success": True})

    register_failed_attempt(email)
    return jsonify({"success": False, "message": "Incorrect email or password."})

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

@app.route("/api/users/search")
def search_users():
    if "user_id" not in session:
        return jsonify({"error": "Unauthorised"}), 401

    q = request.args.get("q", "").strip().lower()
    if len(q) < 2:
        return jsonify([])

    db = get_db()
    rows = db.execute(
        "SELECT email FROM users WHERE email LIKE ? AND id != ? LIMIT 8",
        (f"%{q}%", session["user_id"])
    ).fetchall()

    return jsonify([r["email"] for r in rows])

def attach_tags(db, item_ids):
    """Returns a dict mapping item_id -> [email, ...] for all given item IDs."""
    if not item_ids:
        return {}
    placeholders = ",".join("?" * len(item_ids))
    rows = db.execute(f"""
        SELECT it.item_id, u.email
        FROM item_tags it
        JOIN users u ON u.id = it.user_id
        WHERE it.item_id IN ({placeholders})
    """, item_ids).fetchall()

    tags = {}
    for row in rows:
        tags.setdefault(row["item_id"], []).append(row["email"])
    return tags

@app.route("/api/items", methods=["GET"])
def get_all_items():
    search = request.args.get("search", "").strip()
    category = request.args.get("category", "")
    item_type = request.args.get("type", "")

    query = """
        SELECT i.id, i.type, i.name, i.category, i.description,
               i.location, i.date_reported, i.status,
               i.contact_name, u.email AS contact_email
        FROM items i
        JOIN users u ON u.id = i.user_id
        WHERE 1=1
    """
    params = []

    if search:
        query += " AND (i.name LIKE ? OR i.description LIKE ? OR i.location LIKE ?)"
        like = f"%{search}%"
        params.extend([like, like, like])
    if category:
        query += " AND i.category = ?"
        params.append(category)
    if item_type in ("lost", "found"):
        query += " AND i.type = ?"
        params.append(item_type)

    query += " ORDER BY i.date_reported DESC"

    db = get_db()
    rows = [dict(r) for r in db.execute(query, params).fetchall()]
    item_ids = [r["id"] for r in rows]
    tags = attach_tags(db, item_ids)
    current_email = session.get("email")

    for row in rows:
        row["tags"] = tags.get(row["id"], [])
        row["tagged_me"] = current_email in row["tags"] if current_email else False

    rows.sort(key=lambda r: 0 if r["tagged_me"] else 1)
    return jsonify(rows)

@app.route("/api/items/<int:item_id>", methods=["GET"])
def get_item(item_id):
    db = get_db()
    row = db.execute("""
        SELECT i.*, u.email AS contact_email
        FROM items i
        JOIN users u ON u.id = i.user_id
        WHERE i.id = ?
    """, (item_id,)).fetchone()

    if not row:
        return jsonify({"error": "Not found"}), 404

    item = dict(row)
    item["tags"] = attach_tags(db, [item_id]).get(item_id, [])
    return jsonify(item)

@app.route("/api/my-items", methods=["GET"])
def get_my_items():
    if "user_id" not in session:
        return jsonify({"error": "Unauthorised"}), 401

    db = get_db()
    rows = [dict(r) for r in db.execute(
        "SELECT * FROM items WHERE user_id = ? ORDER BY date_reported DESC",
        (session["user_id"],)
    ).fetchall()]

    item_ids = [r["id"] for r in rows]
    tags = attach_tags(db, item_ids)
    for row in rows:
        row["tags"] = tags.get(row["id"], [])

    return jsonify(rows)

@app.route("/api/items", methods=["POST"])
def report_item():
    if "user_id" not in session:
        return jsonify({"error": "Unauthorised"}), 401

    data = request.get_json()
    item_type = data.get("type", "").strip().lower()
    name = data.get("name", "").strip()
    category = data.get("category", "").strip()
    description = data.get("description", "").strip()
    location = data.get("location", "").strip()
    date_reported = data.get("date_reported", "").strip()
    contact_name = data.get("contact_name", "").strip()
    image_data = data.get("image_data", "").strip()
    tagged_emails = data.get("tags", [])

    if not all([item_type, name, category, description, location, date_reported]):
        return jsonify({"success": False, "message": "Please fill in all required fields."})
    if item_type not in ("lost", "found"):
        return jsonify({"success": False, "message": "Invalid item type."})

    db = get_db()
    cursor = db.execute("""
        INSERT INTO items (user_id, type, name, category, description,
                           location, date_reported, contact_name, image_data, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
    """, (session["user_id"], item_type, name, category, description,
          location, date_reported, contact_name or None, image_data or None))

    item_id = cursor.lastrowid

    for email in tagged_emails:
        email = email.strip().lower()
        user_row = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if user_row:
            try:
                db.execute(
                    "INSERT INTO item_tags (item_id, user_id) VALUES (?, ?)",
                    (item_id, user_row["id"])
                )
            except sqlite3.IntegrityError:
                pass

    db.commit()
    return jsonify({"success": True, "message": "Item reported successfully."})

@app.route("/api/items/<int:item_id>/status", methods=["PUT"])
def update_status(item_id):
    if "user_id" not in session:
        return jsonify({"error": "Unauthorised"}), 401

    data = request.get_json()
    new_status = data.get("status", "").strip()

    if new_status not in ("pending", "found", "claimed"):
        return jsonify({"success": False, "message": "Invalid status."})

    db = get_db()
    cursor = db.execute(
        "UPDATE items SET status = ? WHERE id = ? AND user_id = ?",
        (new_status, item_id, session["user_id"])
    )
    db.commit()

    if cursor.rowcount == 0:
        return jsonify({"success": False, "message": "Item not found or access denied."})
    return jsonify({"success": True})

@app.route("/api/items/<int:item_id>", methods=["DELETE"])
def delete_item(item_id):
    if "user_id" not in session:
        return jsonify({"error": "Unauthorised"}), 401

    db = get_db()
    cursor = db.execute(
        "DELETE FROM items WHERE id = ? AND user_id = ?",
        (item_id, session["user_id"])
    )
    db.commit()

    if cursor.rowcount == 0:
        return jsonify({"success": False, "message": "Item not found or access denied."})
    return jsonify({"success": True})

if __name__ == "__main__":
    init_db()
    app.run(debug=True)