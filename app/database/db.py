"""Conexão SQLite, transações e migrações."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from flask import current_app, g

MIGRATIONS = [
    (1, """
    CREATE TABLE IF NOT EXISTS users (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        username      TEXT NOT NULL,
        username_key  TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        is_monika     INTEGER NOT NULL DEFAULT 0 CHECK (is_monika IN (0, 1)),
        wrapped_key   BLOB NOT NULL,
        key_nonce     BLOB NOT NULL UNIQUE,
        created_at    TEXT NOT NULL
    );
    CREATE UNIQUE INDEX IF NOT EXISTS one_monika ON users(is_monika) WHERE is_monika = 1;

    CREATE TABLE IF NOT EXISTS conversations (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id    INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS messages (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
        sender_id       INTEGER NOT NULL REFERENCES users(id),
        nonce           BLOB NOT NULL,
        ciphertext      BLOB NOT NULL,
        created_at      TEXT NOT NULL,
        read_at         TEXT
    );
    CREATE UNIQUE INDEX IF NOT EXISTS messages_nonce ON messages(conversation_id, nonce);
    CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages(conversation_id, id);
    CREATE INDEX IF NOT EXISTS messages_unread ON messages(conversation_id, sender_id)
        WHERE read_at IS NULL;

    CREATE TABLE IF NOT EXISTS sessions (
        sid_hash   TEXT PRIMARY KEY,
        user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS sessions_by_user ON sessions(user_id);

    CREATE TABLE IF NOT EXISTS rate_events (
        key TEXT NOT NULL,
        ts  REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS rate_events_by_key ON rate_events(key, ts);
    """),
    (2, """
    CREATE TABLE IF NOT EXISTS terms_acceptances (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        version     TEXT NOT NULL,
        accepted_at TEXT NOT NULL,
        UNIQUE (user_id, version)
    );
    """),
    (3, """
    CREATE TABLE IF NOT EXISTS attachments (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        message_id INTEGER NOT NULL UNIQUE REFERENCES messages(id) ON DELETE CASCADE,
        sender_id  INTEGER NOT NULL REFERENCES users(id),
        day        TEXT NOT NULL,
        ts         REAL NOT NULL,
        mime       TEXT NOT NULL,
        nonce      BLOB NOT NULL,
        ciphertext BLOB NOT NULL
    );
    CREATE INDEX IF NOT EXISTS attachments_by_sender_day ON attachments(sender_id, day);
    CREATE INDEX IF NOT EXISTS attachments_by_sender_ts ON attachments(sender_id, ts);
    """),
]


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_day():
    """Dia UTC da cota diária."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def connect(path):
    """Abre uma conexão com foreign keys, WAL e espera por travas de escrita."""
    conn = sqlite3.connect(path, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


@contextmanager
def transaction(conn):
    """Transação de escrita. BEGIN IMMEDIATE evita deadlock entre escritores."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def migrate(conn):
    """Aplica as migrações pendentes. Pode ser chamada a cada inicialização."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations "
        "(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    applied = {row["version"] for row in conn.execute("SELECT version FROM schema_migrations")}
    for version, sql in MIGRATIONS:
        if version in applied:
            continue
        try:
            conn.executescript(
                "BEGIN IMMEDIATE;\n" + sql +
                f"\nINSERT OR IGNORE INTO schema_migrations VALUES ({version}, '{utc_now()}');\nCOMMIT;"
            )
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise


def get_db():
    """Conexão da requisição atual (aberta sob demanda, fechada ao final)."""
    if "db" not in g:
        g.db = connect(current_app.config["DB_PATH"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()
