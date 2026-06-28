from flask import Flask, request, jsonify, session, redirect, send_from_directory
import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "replace_with_strong_random_key"

DB_PATH = os.path.join(os.path.dirname(__file__), "database.db")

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
            image_url TEXT,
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
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("INSERT INTO users (email, password) VALUES (?, ?)", (email, hashed))
        conn.commit()
        conn.close()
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

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id, password FROM users WHERE email = ?", (email,))
    row = cursor.fetchone()
    conn.close()

    if row and check_password_hash(row[1], password):
        session["user_id"] = row[0]
        session["email"] = email
        return jsonify({"success": True})
    else:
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

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT email FROM users WHERE email LIKE ? AND id != ? LIMIT 8",
        (f"%{q}%", session["user_id"])
    )
    rows = cursor.fetchall()
    conn.close()

    return jsonify([r[0] for r in rows])

def attach_tags(cursor, item_ids):
    if not item_ids:
        return {}
    placeholders = ",".join("?" * len(item_ids))
    cursor.execute(f"""
        SELECT it.item_id, u.email
        FROM item_tags it
        JOIN users u ON u.id = it.user_id
        WHERE it.item_id IN ({placeholders})
    """, item_ids)
    tags = {}
    for item_id, email in cursor.fetchall():
        tags.setdefault(item_id, []).append(email)
    return tags

@app.route("/api/items", methods=["GET"])
def get_all_items():
    search = request.args.get("search", "").strip()
    category = request.args.get("category", "")
    item_type = request.args.get("type", "")
    current_user_id = session.get("user_id")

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

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(query, params)
    rows = [dict(r) for r in cursor.fetchall()]

    item_ids = [r["id"] for r in rows]
    tags = attach_tags(cursor, item_ids)
    conn.close()

    for row in rows:
        row["tags"] = tags.get(row["id"], [])
        row["tagged_me"] = (
            current_user_id is not None and
            any(True for item_id, emails in tags.items()
                if item_id == row["id"] and
                session.get("email") in emails)
        )

    rows.sort(key=lambda r: (0 if r["tagged_me"] else 1))

    return jsonify(rows)

@app.route("/api/items/<int:item_id>", methods=["GET"])
def get_item(item_id):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
        SELECT i.*, u.email AS contact_email
        FROM items i
        JOIN users u ON u.id = i.user_id
        WHERE i.id = ?
    """, (item_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Not found"}), 404

    item = dict(row)
    tags = attach_tags(cursor, [item_id])
    conn.close()

    item["tags"] = tags.get(item_id, [])
    return jsonify(item)

@app.route("/api/my-items", methods=["GET"])
def get_my_items():
    if "user_id" not in session:
        return jsonify({"error": "Unauthorised"}), 401

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM items WHERE user_id = ? ORDER BY date_reported DESC",
        (session["user_id"],)
    )
    rows = [dict(r) for r in cursor.fetchall()]
    item_ids = [r["id"] for r in rows]
    tags = attach_tags(cursor, item_ids)
    conn.close()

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
    image_url = data.get("image_url", "").strip()
    tagged_emails = data.get("tags", [])  

    if not all([item_type, name, category, description, location, date_reported]):
        return jsonify({"success": False, "message": "Please fill in all required fields."})
    if item_type not in ("lost", "found"):
        return jsonify({"success": False, "message": "Invalid item type."})

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO items (user_id, type, name, category, description,
                           location, date_reported, contact_name, image_url, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
    """, (session["user_id"], item_type, name, category, description,
          location, date_reported, contact_name or None, image_url or None))

    item_id = cursor.lastrowid

    for email in tagged_emails:
        email = email.strip().lower()
        cursor.execute("SELECT id FROM users WHERE email = ?", (email,))
        user_row = cursor.fetchone()
        if user_row:
            try:
                cursor.execute(
                    "INSERT INTO item_tags (item_id, user_id) VALUES (?, ?)",
                    (item_id, user_row[0])
                )
            except sqlite3.IntegrityError:
                pass  

    conn.commit()
    conn.close()

    return jsonify({"success": True, "message": "Item reported successfully."})

@app.route("/api/items/<int:item_id>/status", methods=["PUT"])
def update_status(item_id):
    if "user_id" not in session:
        return jsonify({"error": "Unauthorised"}), 401

    data = request.get_json()
    new_status = data.get("status", "").strip()

    if new_status not in ("pending", "found", "claimed"):
        return jsonify({"success": False, "message": "Invalid status."})

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE items SET status = ? WHERE id = ? AND user_id = ?",
        (new_status, item_id, session["user_id"])
    )
    updated = cursor.rowcount
    conn.commit()
    conn.close()

    if updated == 0:
        return jsonify({"success": False, "message": "Item not found or access denied."})
    return jsonify({"success": True})

@app.route("/api/items/<int:item_id>", methods=["DELETE"])
def delete_item(item_id):
    if "user_id" not in session:
        return jsonify({"error": "Unauthorised"}), 401

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM items WHERE id = ? AND user_id = ?",
        (item_id, session["user_id"])
    )
    deleted = cursor.rowcount
    conn.commit()
    conn.close()

    if deleted == 0:
        return jsonify({"success": False, "message": "Item not found or access denied."})
    return jsonify({"success": True})

if __name__ == "__main__":
    init_db()
    app.run(debug=True)