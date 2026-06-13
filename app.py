from http import HTTPStatus
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from string import Template
from urllib.parse import parse_qs, urlparse
import hashlib
import hmac
import html
import secrets
import sqlite3


ROOT = Path(__file__).parent
TEMPLATES = ROOT / "templates"
DB_PATH = ROOT / "money_tracker.db"
CATEGORIES = [
    "Food",
    "Transport",
    "Bills",
    "Shopping",
    "Health",
    "Entertainment",
    "Income",
    "Savings",
    "Other",
]


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                kind TEXT NOT NULL CHECK(kind IN ('income', 'expense')),
                amount REAL NOT NULL CHECK(amount > 0),
                category TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                transaction_date TEXT NOT NULL
            )
            """
        )
        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(transactions)").fetchall()
        }
        if "user_id" not in columns:
            conn.execute("ALTER TABLE transactions ADD COLUMN user_id INTEGER")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
            """
        )


def money(value):
    return f"${value:,.2f}"


def esc(value):
    return html.escape(str(value), quote=True)


def render_template(name, **context):
    page = Template((TEMPLATES / name).read_text())
    layout = Template((TEMPLATES / "layout.html").read_text())
    body = page.safe_substitute(**context)
    return layout.safe_substitute(body=body, **context).encode()


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        120_000,
    ).hex()
    return f"{salt}${digest}"


def verify_password(password, stored_hash):
    try:
        salt, expected = stored_hash.split("$", 1)
    except ValueError:
        return False
    actual = hash_password(password, salt).split("$", 1)[1]
    return hmac.compare_digest(actual, expected)


def normalize_email(value):
    return value.strip().lower()


def create_session(conn, user_id):
    token = secrets.token_urlsafe(32)
    conn.execute(
        "INSERT INTO sessions (token, user_id) VALUES (?, ?)",
        (token, user_id),
    )
    return token


def category_options(selected=""):
    options = []
    for category in CATEGORIES:
        mark = " selected" if category == selected else ""
        options.append(f'<option value="{esc(category)}"{mark}>{esc(category)}</option>')
    return "\n".join(options)


def transaction_rows(rows):
    if not rows:
        return """
        <tr>
            <td colspan="5" class="empty">No transactions yet. Add the first one above.</td>
        </tr>
        """

    output = []
    for row in rows:
        kind_class = "income" if row["kind"] == "income" else "expense"
        sign = "+" if row["kind"] == "income" else "-"
        output.append(
            f"""
            <tr>
                <td>{esc(row["transaction_date"])}</td>
                <td>
                    <strong>{esc(row["category"])}</strong>
                    <span>{esc(row["note"]) or "No note"}</span>
                </td>
                <td class="{kind_class}">{sign}{money(row["amount"])}</td>
                <td>{esc(row["kind"]).title()}</td>
                <td>
                    <form method="post" action="/delete">
                        <input type="hidden" name="id" value="{row["id"]}">
                        <button class="icon-button" title="Delete transaction" aria-label="Delete transaction">x</button>
                    </form>
                </td>
            </tr>
            """
        )
    return "\n".join(output)


def summary_cards(income, expenses, balance):
    cards = [
        ("Balance", money(balance), "balance"),
        ("Income", money(income), "income"),
        ("Expenses", money(expenses), "expense"),
    ]
    return "\n".join(
        f"""
        <article class="stat {css_class}">
            <span>{label}</span>
            <strong>{value}</strong>
        </article>
        """
        for label, value, css_class in cards
    )


def auth_controls(user):
    if user:
        email = esc(user["email"])
        return f"""
        <div class="auth-controls signed-in">
            <span class="account-pill">{email}</span>
            <form method="post" action="/logout">
                <button class="auth-link" type="submit">Logout</button>
            </form>
        </div>
        """
    return """
    <div class="auth-controls">
        <button class="auth-link" type="button" data-open-modal="login-modal">Login</button>
        <button class="auth-primary" type="button" data-open-modal="signup-modal">Sign up</button>
    </div>
    """


def auth_message(query):
    message = query.get("message", [""])[0]
    if not message:
        return ""
    return f'<p class="auth-message">{esc(message)}</p>'


def category_breakdown(rows):
    totals = {}
    for row in rows:
        if row["kind"] == "expense":
            totals[row["category"]] = totals.get(row["category"], 0) + row["amount"]

    if not totals:
        return '<p class="empty small">Expense categories will appear here.</p>'

    max_total = max(totals.values())
    pieces = []
    for category, total in sorted(totals.items(), key=lambda item: item[1], reverse=True):
        width = int((total / max_total) * 100)
        pieces.append(
            f"""
            <div class="bar-row">
                <div>
                    <strong>{esc(category)}</strong>
                    <span>{money(total)}</span>
                </div>
                <meter min="0" max="100" value="{width}">{width}%</meter>
            </div>
            """
        )
    return "\n".join(pieces)


class MoneyHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        route = parsed.path
        if route != "/":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        query = parse_qs(parsed.query)
        user = self.current_user()

        with connect() as conn:
            if user:
                params = (user["id"],)
                where = "user_id = ?"
            else:
                params = ()
                where = "user_id IS NULL"

            rows = conn.execute(
                f"SELECT * FROM transactions WHERE {where} ORDER BY transaction_date DESC, id DESC",
                params,
            ).fetchall()
            income = conn.execute(
                f"SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE {where} AND kind = 'income'",
                params,
            ).fetchone()[0]
            expenses = conn.execute(
                f"SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE {where} AND kind = 'expense'",
                params,
            ).fetchone()[0]

        body = render_template(
            "index.html",
            title="Money Tracker",
            auth_controls=auth_controls(user),
            auth_message=auth_message(query),
            initial_modal=esc(query.get("auth", [""])[0]),
            stats=summary_cards(income, expenses, income - expenses),
            category_options=category_options(),
            rows=transaction_rows(rows),
            breakdown=category_breakdown(rows),
        )
        self.respond(body)

    def do_POST(self):
        route = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", 0))
        data = parse_qs(self.rfile.read(length).decode())

        if route == "/add":
            self.add_transaction(data)
        elif route == "/delete":
            self.delete_transaction(data)
        elif route == "/signup":
            self.signup(data)
            return
        elif route == "/login":
            self.login(data)
            return
        elif route == "/logout":
            self.logout()
            return
        elif route == "/google-auth":
            self.redirect("/?auth=login&message=Google+login+needs+OAuth+credentials+before+it+can+be+used.")
            return
        else:
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        self.redirect("/")

    def add_transaction(self, data):
        user = self.current_user()
        kind = data.get("kind", ["expense"])[0]
        amount = data.get("amount", ["0"])[0]
        category = data.get("category", ["Other"])[0]
        note = data.get("note", [""])[0].strip()
        transaction_date = data.get("transaction_date", [""])[0]

        if kind not in {"income", "expense"}:
            kind = "expense"
        if category not in CATEGORIES:
            category = "Other"

        try:
            parsed_amount = float(amount)
        except ValueError:
            parsed_amount = 0

        if parsed_amount <= 0 or not transaction_date:
            return

        with connect() as conn:
            conn.execute(
                """
                INSERT INTO transactions (user_id, kind, amount, category, note, transaction_date)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    user["id"] if user else None,
                    kind,
                    parsed_amount,
                    category,
                    note[:80],
                    transaction_date,
                ),
            )

    def delete_transaction(self, data):
        user = self.current_user()
        transaction_id = data.get("id", [""])[0]
        if transaction_id.isdigit():
            with connect() as conn:
                if user:
                    conn.execute(
                        "DELETE FROM transactions WHERE id = ? AND user_id = ?",
                        (transaction_id, user["id"]),
                    )
                else:
                    conn.execute(
                        "DELETE FROM transactions WHERE id = ? AND user_id IS NULL",
                        (transaction_id,),
                    )

    def signup(self, data):
        email = normalize_email(data.get("email", [""])[0])
        password = data.get("password", [""])[0]
        if "@" not in email or "." not in email or len(password) < 6:
            self.redirect(
                "/?auth=signup&message=Use+a+valid+email+and+a+password+with+at+least+6+characters."
            )
            return

        with connect() as conn:
            try:
                cursor = conn.execute(
                    "INSERT INTO users (email, password_hash) VALUES (?, ?)",
                    (email, hash_password(password)),
                )
            except sqlite3.IntegrityError:
                self.redirect("/?auth=signup&message=That+email+already+has+an+account.")
                return
            token = create_session(conn, cursor.lastrowid)

        self.redirect("/", cookie=f"session={token}; Path=/; HttpOnly; SameSite=Lax")

    def login(self, data):
        email = normalize_email(data.get("email", [""])[0])
        password = data.get("password", [""])[0]
        with connect() as conn:
            user = conn.execute(
                "SELECT * FROM users WHERE email = ?",
                (email,),
            ).fetchone()
            if not user or not verify_password(password, user["password_hash"]):
                self.redirect("/?auth=login&message=Invalid+email+or+password.")
                return
            token = create_session(conn, user["id"])

        self.redirect("/", cookie=f"session={token}; Path=/; HttpOnly; SameSite=Lax")

    def logout(self):
        token = self.session_token()
        if token:
            with connect() as conn:
                conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        self.redirect("/", cookie="session=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax")

    def session_token(self):
        cookie = self.headers.get("Cookie", "")
        for part in cookie.split(";"):
            name, _, value = part.strip().partition("=")
            if name == "session":
                return value
        return ""

    def current_user(self):
        token = self.session_token()
        if not token:
            return None
        with connect() as conn:
            return conn.execute(
                """
                SELECT users.* FROM users
                JOIN sessions ON sessions.user_id = users.id
                WHERE sessions.token = ?
                """,
                (token,),
            ).fetchone()

    def respond(self, body):
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def redirect(self, location, cookie=None):
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", location)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    init_db()
    server = HTTPServer(("127.0.0.1", 8000), MoneyHandler)
    print("Money Tracker is running at http://127.0.0.1:8000")
    server.serve_forever()
