import sqlite3
from functools import wraps

from flask import (Flask, render_template, request, redirect,
                   url_for, session, flash, g, abort)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "change-this-to-a-long-random-string"
DATABASE = "tasks.db"


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            username      TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tasks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL,
            title       TEXT NOT NULL,
            description TEXT,
            status      TEXT NOT NULL DEFAULT 'Pending',
            created_at  TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        );
    """)
    db.commit()
    db.close()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def get_task_or_404(task_id):
    task = get_db().execute(
        "SELECT * FROM tasks WHERE id = ? AND user_id = ?",
        (task_id, session["user_id"]),
    ).fetchone()
    if task is None:
        abort(404)
    return task


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        if not username or len(password) < 6:
            flash("Enter a username and a password of at least 6 characters.", "danger")
        else:
            try:
                cur = get_db().execute(
                    "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                    (username, generate_password_hash(password)),
                )
                get_db().commit()
                session.clear()
                session["user_id"] = cur.lastrowid
                session["username"] = username
                flash("Welcome to TaskFlow!", "success")
                return redirect(url_for("index"))
            except sqlite3.IntegrityError:
                flash("That username is taken. Try another one.", "danger")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        user = get_db().execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            return redirect(url_for("index"))
        flash("Wrong username or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def index():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    sql = "SELECT * FROM tasks WHERE user_id = ?"
    params = [session["user_id"]]
    if q:
        sql += " AND (title LIKE ? OR description LIKE ?)"
        params += [f"%{q}%", f"%{q}%"]
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY created_at DESC"
    tasks = get_db().execute(sql, params).fetchall()
    return render_template("index.html", tasks=tasks, q=q, status=status)


@app.route("/add", methods=["POST"])
@login_required
def add():
    title = request.form["title"].strip()
    description = request.form["description"].strip()
    if not title:
        flash("A task needs a title.", "danger")
    else:
        get_db().execute(
            "INSERT INTO tasks (user_id, title, description) VALUES (?, ?, ?)",
            (session["user_id"], title, description),
        )
        get_db().commit()
        flash("Task added.", "success")
    return redirect(url_for("index"))


@app.route("/edit/<int:task_id>", methods=["GET", "POST"])
@login_required
def edit(task_id):
    task = get_task_or_404(task_id)
    if request.method == "POST":
        title = request.form["title"].strip()
        if not title:
            flash("A task needs a title.", "danger")
        else:
            get_db().execute(
                "UPDATE tasks SET title = ?, description = ?, status = ? WHERE id = ?",
                (title, request.form["description"].strip(),
                 request.form["status"], task_id),
            )
            get_db().commit()
            flash("Task updated.", "success")
            return redirect(url_for("index"))
    return render_template("edit.html", task=task)


@app.route("/done/<int:task_id>", methods=["POST"])
@login_required
def done(task_id):
    task = get_task_or_404(task_id)
    new_status = "Done" if task["status"] == "Pending" else "Pending"
    get_db().execute("UPDATE tasks SET status = ? WHERE id = ?", (new_status, task_id))
    get_db().commit()
    return redirect(url_for("index"))


@app.route("/delete/<int:task_id>", methods=["POST"])
@login_required
def delete(task_id):
    get_task_or_404(task_id)
    get_db().execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    get_db().commit()
    flash("Task deleted.", "success")
    return redirect(url_for("index"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
