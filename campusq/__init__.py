"""Flask application factory. All UI and JSON requests share a single origin."""

from collections import defaultdict, deque
from datetime import timedelta
from functools import wraps
import os, secrets, re, time, threading
from pathlib import Path

from flask import Flask, session, g, request, jsonify, abort, send_from_directory, current_app
from dotenv import load_dotenv
from werkzeug.exceptions import HTTPException
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.orm.exc import StaleDataError
from sqlalchemy.exc import IntegrityError

from .models import User, database, today
from .rag import DEPTS, BATCHES, ROOT


def required(role=None):
    def decorator(fn):
        @wraps(fn)
        def check(*args, **kwargs):
            if not g.user:
                abort(401, "Please sign in.")
            if role and g.user.role != role:
                abort(403, "This action is unavailable for your account.")
            return fn(*args, **kwargs)

        return check

    return decorator


def as_user(u):
    return dict(
        id=u.id, name=u.name, email=u.email, role=u.role, batch=u.batch, branch=u.branch
    )


def college_email(email):
    return len(email) <= 254 and bool(
        re.fullmatch(r"[a-z0-9_+-]+(?:\.[a-z0-9_+-]+)*@rguktrkv\.ac\.in", email)
    )


def authorized_account(user):
    # The demo officers use a shared password. Keep them local even on session refresh.
    if current_app.config["HOSTED"] and user.role == "staff" and user.email.startswith("demo."):
        return False
    return college_email(user.email) and (
        user.role == "student" or (user.role == "staff" and user.branch in DEPTS)
    )


def add_user(db, email, password, name, role, batch="", branch=""):
    email = email.lower().strip()
    if not college_email(email):
        raise ValueError("Use your @rguktrkv.ac.in college email.")
    if role == "staff" and branch not in DEPTS:
        raise ValueError("Choose a staff department with --department.")
    if not 10 <= len(password) <= 180:
        raise ValueError("Use a password with 10 to 180 characters.")
    if not name.strip() or len(name) > 100 or len(branch) > 50:
        raise ValueError("Check the name and department.")
    if role not in {"student", "staff"} or role == "student" and batch not in BATCHES:
        raise ValueError("Invalid role or student batch.")
    if db.scalar(select(User.id).where(User.email == email)):
        raise ValueError("Account already exists.")
    user = User(
        email=email,
        name=name.strip(),
        role=role,
        batch=batch,
        branch=branch,
        password=generate_password_hash(password),
    )
    db.add(user)
    db.flush()
    return user


def create_app(settings=None):
    load_dotenv(ROOT / ".env")
    app = Flask(__name__, static_folder=None)
    home = Path(os.getenv("CAMPUSQ_DATA", ROOT / "instance")).resolve()
    app.config.from_mapping(
        HOSTED=os.getenv("CAMPUS_MITHRA_HOSTED") == "1",
        SECRET_KEY=os.getenv("SECRET_KEY"),
        DATABASE_URL=os.getenv("DATABASE_URL")
        or f"sqlite:///{home.as_posix()}/campusq.db",
        GEMINI_API_KEY=os.getenv("GEMINI_API_KEY", ""),
        GEMINI_MODEL=os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite"),
        MAX_CONTENT_LENGTH=11 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "0") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        SESSION_COOKIE_NAME="campusq_session",
    )
    app.config.update(settings or {})
    if app.config["HOSTED"]:
        if not app.secret_key or len(app.secret_key) < 32:
            raise ValueError("Set a private SECRET_KEY of at least 32 characters.")
        url = make_url(app.config["DATABASE_URL"])
        if url.get_backend_name() not in ("postgres", "postgresql") or not url.host:
            raise ValueError("Set DATABASE_URL to the hosted PostgreSQL connection.")
        if url.query.get("sslmode") not in ("require", "verify-ca", "verify-full"):
            url = url.update_query_dict({"sslmode": "require"})
        app.config.update(
            DATABASE_URL=url.render_as_string(hide_password=False),
            SESSION_COOKIE_SECURE=True,
            SESSION_COOKIE_NAME="campus_mithra_hosted",
        )
    app.config.setdefault("OFFICIAL_LOOKUP", bool(app.config["GEMINI_API_KEY"]) and not app.testing)
    if not app.testing:
        home.mkdir(parents=True, exist_ok=True)
    if not app.secret_key:
        keyfile = home / "session.key"
        if not keyfile.exists():
            try:
                with keyfile.open("x") as f:
                    f.write(secrets.token_hex(32))
                keyfile.chmod(0o600)
            except FileExistsError:
                pass
        app.secret_key = keyfile.read_text().strip()
    if len(app.secret_key) < 32:
        raise ValueError("Set SECRET_KEY to a random secret of at least 32 characters.")
    factory = database(app.config["DATABASE_URL"])
    app.extensions["session_factory"] = factory
    attempts = defaultdict(deque)
    lock = threading.Lock()
    dummy = generate_password_hash(secrets.token_hex(16))

    @app.before_request
    def start():
        if not request.path.startswith("/api/"):
            return
        g.db = factory()
        g.user = g.db.get(User, session["id"]) if "id" in session else None
        if g.user and (
            g.user.revision != session.get("rev") or not authorized_account(g.user)
        ):
            session.clear()
            g.user = None
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            token = request.headers.get("X-CSRF-Token", "")
            if (
                not token
                or not token.isascii()
                or not secrets.compare_digest(token, session.get("csrf", ""))
            ):
                abort(403, "Refresh the page to renew this session.")
        if (
            not app.testing
            and request.method == "POST"
            and request.path in ("/api/login", "/api/ask", "/api/documents")
        ):
            key = (request.path, g.user.id if g.user else request.remote_addr)
            with lock:
                history = attempts[key]
                ts = time.monotonic()
                while history and ts - history[0] > 60:
                    history.popleft()
                if len(history) >= (12 if request.path == "/api/login" else 30):
                    abort(429, "Too many attempts. Try again in one minute.")
                history.append(ts)

    @app.teardown_request
    def finish(exc):
        if "db" in g:
            g.db.close()

    @app.errorhandler(HTTPException)
    def handle(e):
        return jsonify(error=str(e.description)), e.code

    @app.errorhandler(StaleDataError)
    @app.errorhandler(IntegrityError)
    def conflict(e):
        g.db.rollback()
        return (
            jsonify(error="Another update was just saved. Reload and try again."),
            409,
        )

    @app.errorhandler(500)
    def internal(e):
        return (
            jsonify(error="The request failed. Check the server log and try again."),
            500,
        )

    @app.after_request
    def headers(r):
        if request.path.startswith("/api/"):
            r.headers["Cache-Control"] = "private, no-store"
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "same-origin"
        r.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        )
        return r

    @app.get("/")
    def index():
        return send_from_directory(ROOT / "frontend", "index.html")

    @app.get("/healthz")
    def health():
        return jsonify(status="ok")

    @app.get("/<filename>")
    def asset(filename):
        return send_from_directory(ROOT / "frontend", filename)

    @app.get("/api/session")
    def current():
        return jsonify(
            user=as_user(g.user) if g.user else None,
            csrf=session.setdefault("csrf", secrets.token_urlsafe(32)),
            day=today(),
            departments=[g.user.branch] if g.user and g.user.role == "staff" else DEPTS,
            generation="gemini" if app.config["GEMINI_API_KEY"] else "excerpt",
        )

    @app.post("/api/login")
    def login():
        data = request.get_json()
        if not isinstance(data, dict):
            abort(400)
        email = str(data.get("email", "")).lower().strip()[:255]
        password = str(data.get("password", ""))
        if len(password) > 180:
            abort(400, "Invalid password length.")
        if not college_email(email):
            abort(400, "Use your @rguktrkv.ac.in college email.")
        user = g.db.scalar(select(User).where(User.email == email))
        valid = check_password_hash(user.password if user else dummy, password)
        if not user or not valid or not authorized_account(user):
            abort(401, "Incorrect email or password.")
        session.clear()
        session.permanent = True
        session.update(id=user.id, rev=user.revision, csrf=secrets.token_urlsafe(32))
        g.user = user
        return current()

    @app.post("/api/logout")
    def logout():
        session.clear()
        g.user = None
        return current()

    from .api import api

    app.register_blueprint(api, url_prefix="/api")
    return app
