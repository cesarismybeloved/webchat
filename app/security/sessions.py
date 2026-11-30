"""Sessões e proteção CSRF.

O cookie (assinado pelo Flask) guarda só um identificador aleatório e o token CSRF.
A sessão de verdade fica no banco: sair ou trocar a senha da Monika a revoga na hora,
e todo login gera um identificador novo (contra session fixation).
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timezone

from flask import abort, current_app, g, request, session

from app.database.db import get_db, transaction

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _digest(sid):
    return hashlib.sha256(sid.encode("ascii", "ignore")).hexdigest()


def _stamp(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def start_session(db, user_id):
    session.clear()
    sid = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    expires = now + current_app.config["PERMANENT_SESSION_LIFETIME"]
    with transaction(db):
        db.execute("DELETE FROM sessions WHERE expires_at < ?", (_stamp(now),))
        db.execute(
            "INSERT INTO sessions (sid_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (_digest(sid), user_id, _stamp(now), _stamp(expires)),
        )
    session["sid"] = sid
    session["csrf"] = secrets.token_urlsafe(32)
    session.permanent = True


def end_session(db):
    sid = session.get("sid")
    if isinstance(sid, str):
        with transaction(db):
            db.execute("DELETE FROM sessions WHERE sid_hash = ?", (_digest(sid),))
    session.clear()


def csrf_token():
    token = session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf"] = token
    return token


def _load_user():
    g.user = None
    if request.endpoint in (None, "static"):
        return
    sid = session.get("sid")
    if not isinstance(sid, str):
        return
    row = get_db().execute(
        "SELECT u.id, u.username, u.is_monika FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.sid_hash = ? AND s.expires_at > ?",
        (_digest(sid), _stamp(datetime.now(timezone.utc))),
    ).fetchone()
    if row is None:
        session.clear()
        return
    g.user = row


def _check_csrf():
    if request.method in SAFE_METHODS or request.endpoint == "static":
        return
    sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token") or ""
    expected = session.get("csrf") or ""
    if not expected or not hmac.compare_digest(sent.encode("utf-8"), expected.encode("utf-8")):
        abort(403)


def init_app(app):
    app.before_request(_load_user)
    app.before_request(_check_csrf)
    app.jinja_env.globals["csrf_token"] = csrf_token
