"""Criação e autenticação de usuários."""
import logging
import sqlite3

from app.database.db import transaction, utc_now
from app.security.passwords import burn_time, hash_password, needs_rehash, verify_password
from app.security.validation import username_key

MONIKA_USERNAME = "Monika"
log = logging.getLogger(__name__)


class UsernameTaken(Exception):
    pass


def create_user(db, vault, username, password, terms_version):
    """Cria usuário, conversa e aceite dos termos numa única transação."""
    key = username_key(username)
    wrapped_key, key_nonce = vault.new_user_key(key)
    password_hash = hash_password(password)  # lento: fica fora da transação
    now = utc_now()
    try:
        with transaction(db):
            cursor = db.execute(
                "INSERT INTO users (username, username_key, password_hash, wrapped_key, key_nonce, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (username, key, password_hash, wrapped_key, key_nonce, now),
            )
            db.execute("INSERT INTO conversations (user_id, created_at) VALUES (?, ?)", (cursor.lastrowid, now))
            db.execute(
                "INSERT INTO terms_acceptances (user_id, version, accepted_at) VALUES (?, ?, ?)",
                (cursor.lastrowid, terms_version, now),
            )
    except sqlite3.IntegrityError:
        raise UsernameTaken(username)
    return cursor.lastrowid


def authenticate(db, username, password):
    """Devolve a linha do usuário se a senha conferir, senão None.

    Quando o usuário não existe ainda assim gasta o tempo de um hash, para que a
    resposta não revele quais nomes estão cadastrados.
    """
    row = db.execute(
        "SELECT id, username, is_monika, password_hash FROM users WHERE username_key = ?",
        (username_key(username),),
    ).fetchone()
    if row is None:
        burn_time()
        return None
    if not verify_password(row["password_hash"], password):
        return None
    if needs_rehash(row["password_hash"]):
        with transaction(db):
            db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(password), row["id"]))
    return row


def ensure_monika_account(db, vault, password):
    """Cria a conta Monika ou atualiza o hash se MONIKA_PASS mudou.

    Devolve "created", "updated" ou "unchanged".
    """
    row = db.execute("SELECT id, password_hash FROM users WHERE is_monika = 1").fetchone()
    now = utc_now()
    if row is None:
        key = username_key(MONIKA_USERNAME)
        wrapped_key, key_nonce = vault.new_user_key(key)
        with transaction(db):
            db.execute(
                "INSERT OR IGNORE INTO users "
                "(username, username_key, password_hash, is_monika, wrapped_key, key_nonce, created_at) "
                "VALUES (?, ?, ?, 1, ?, ?, ?)",
                (MONIKA_USERNAME, key, hash_password(password), wrapped_key, key_nonce, now),
            )
        return "created"
    if verify_password(row["password_hash"], password) and not needs_rehash(row["password_hash"]):
        return "unchanged"
    with transaction(db):
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(password), row["id"]))
        # Quem estava logado como Monika com a senha antiga perde a sessão.
        db.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
    return "updated"
