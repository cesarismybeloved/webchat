"""Limitação de taxa guardada no SQLite.

Fica no banco (e não em memória) para valer entre os workers do Gunicorn e
sobreviver a reinicializações.
"""
import random
import time

from app.database.db import transaction

_CLEANUP_AFTER = 24 * 60 * 60


def hits(db, key, window):
    cutoff = time.time() - window
    row = db.execute("SELECT COUNT(*) AS n FROM rate_events WHERE key = ? AND ts > ?", (key, cutoff)).fetchone()
    return row["n"]


def record(db, key):
    with transaction(db):
        db.execute("INSERT INTO rate_events (key, ts) VALUES (?, ?)", (key, time.time()))
        if random.random() < 0.01:
            db.execute("DELETE FROM rate_events WHERE ts < ?", (time.time() - _CLEANUP_AFTER,))


def blocked(db, key, limit, window):
    return hits(db, key, window) >= limit


def allow(db, key, limit, window):
    """Registra uma ação e diz se ela ainda cabe no limite."""
    now = time.time()
    with transaction(db):
        row = db.execute("SELECT COUNT(*) AS n FROM rate_events WHERE key = ? AND ts > ?", (key, now - window)).fetchone()
        if row["n"] >= limit:
            return False
        db.execute("INSERT INTO rate_events (key, ts) VALUES (?, ?)", (key, now))
    return True


def clear(db, key):
    with transaction(db):
        db.execute("DELETE FROM rate_events WHERE key = ?", (key,))
