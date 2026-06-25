from flask import Flask, request, jsonify, session, redirect, send_from_directory
import sqlite3
import os
from datetime import date
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "replace_with_strong_random_key_in_production"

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
            contact_name TEXT NOT NULL,
            contact_email TEXT NOT NULL,
            image_url TEXT,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'found', 'claimed')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.commit()
    conn.close()

# ── Static pages ──────────────────────────────────────────────────────────────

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

# ── Auth ──────────────────────────────────────────────────────────────────────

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

# ── Items API ─────────────────────────────────────────────────────────────────

@app.route("/api/items", methods=["GET"])
def get_all_items():
    """Browse items - returns all items for the browse tab."""
    search = request.args.get("search", "").strip()
    category = request.args.get("category", "")
    item_type = request.args.get("type", "")

    query = "SELECT id, type, name, category, description, location, date_reported, status FROM items WHERE 1=1"
    params = []

    if search:
        query += " AND (name LIKE ? OR description LIKE ? OR location LIKE ?)"
        like = f"%{search}%"
        params.extend([like, like, like])
    if category:
        query += " AND category = ?"
        params.append(category)
    if item_type in ("lost", "found"):
        query += " AND type = ?"
        params.append(item_type)

    query += " ORDER BY date_reported DESC"

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()

    return jsonify([dict(r) for r in rows])

@app.route("/api/my-items", methods=["GET"])
def get_my_items():
    """Pending requests - returns only the logged-in user's items."""
    if "user_id" not in session:
        return jsonify({"error": "Unauthorised"}), 401

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM items WHERE user_id = ? ORDER BY date_reported DESC",
        (session["user_id"],)
    )
    rows = cursor.fetchall()
    conn.close()

    return jsonify([dict(r) for r in rows])

@app.route("/api/items", methods=["POST"])
def report_item():
    """Submit a new lost or found item report."""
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
    contact_email = data.get("contact_email", "").strip()
    image_url = data.get("image_url", "").strip()

    if not all([item_type, name, category, description, location, date_reported, contact_name, contact_email]):
        return jsonify({"success": False, "message": "Please fill in all required fields."})
    if item_type not in ("lost", "found"):
        return jsonify({"success": False, "message": "Invalid item type."})

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO items (user_id, type, name, category, description, location, date_reported, contact_name, contact_email, image_url, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
    """, (session["user_id"], item_type, name, category, description, location, date_reported, contact_name, contact_email, image_url or None))
    conn.commit()
    conn.close()

    return jsonify({"success": True, "message": "Item reported successfully."})

@app.route("/api/items/<int:item_id>/status", methods=["PUT"])
def update_status(item_id):
    """Update item status — only the owner can do this."""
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
    """Delete an item — only the owner can do this."""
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
