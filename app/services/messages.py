"""Conversas e mensagens: gravação cifrada, imagens, leitura e status de leitura."""
import logging
import sqlite3
import time

from app.database.db import transaction, utc_day, utc_now
from app.security.crypto import (
    DecryptionError, decrypt_bytes, decrypt_message, encrypt_bytes, encrypt_message,
    image_aad, message_aad,
)

PAGE_SIZE = 100
UNREADABLE = "[mensagem ilegível: a verificação de integridade falhou]"
log = logging.getLogger(__name__)


class ImageRefused(Exception):
    """Envio de imagem recusado pelos limites. Quem recebe não deve saber qual limite foi."""


def conversation_for_user(db, user_id):
    return db.execute("SELECT id, user_id FROM conversations WHERE user_id = ?", (user_id,)).fetchone()


def _conversation_key(db, vault, conversation):
    """Chave da conversa = chave do usuário dono dela."""
    owner = db.execute(
        "SELECT username_key, wrapped_key, key_nonce FROM users WHERE id = ?", (conversation["user_id"],)
    ).fetchone()
    return vault.unwrap(owner["wrapped_key"], owner["key_nonce"], owner["username_key"])


def _open(key, row, conversation_id):
    try:
        return decrypt_message(key, row["nonce"], row["ciphertext"], message_aad(conversation_id, row["sender_id"])), False
    except DecryptionError:
        log.warning("Mensagem %s da conversa %s falhou na verificação", row["id"], conversation_id)
        return UNREADABLE, True


def _insert_message(db, conversation_id, sender_id, nonce, ciphertext, created_at):
    cursor = db.execute(
        "INSERT INTO messages (conversation_id, sender_id, nonce, ciphertext, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (conversation_id, sender_id, nonce, ciphertext, created_at),
    )
    return cursor.lastrowid


def _is_nonce_collision(exc):
    return "messages.nonce" in str(exc) or "messages.conversation_id" in str(exc)


def add_message(db, vault, conversation, sender_id, text):
    """Cifra e grava a mensagem. Devolve (id, created_at)."""
    key = _conversation_key(db, vault, conversation)
    for _ in range(3):
        nonce, ciphertext = encrypt_message(key, text, message_aad(conversation["id"], sender_id))
        created_at = utc_now()
        try:
            with transaction(db):
                message_id = _insert_message(db, conversation["id"], sender_id, nonce, ciphertext, created_at)
            return message_id, created_at
        except sqlite3.IntegrityError as exc:
            if not _is_nonce_collision(exc):
                raise
    raise RuntimeError("Não foi possível gerar um nonce único para a mensagem.")


def add_image_message(db, vault, conversation, sender_id, data, mime, caption, cooldown=None, daily_limit=None):
    """Grava uma imagem com legenda opcional. Devolve (message_id, created_at).

    Os limites são conferidos na mesma transação que grava a linha, então
    requisições simultâneas não passam juntas. Levanta ImageRefused se não couber.
    """
    key = _conversation_key(db, vault, conversation)
    conversation_id = conversation["id"]
    for _ in range(3):
        image_nonce, image_cipher = encrypt_bytes(key, data, image_aad(conversation_id, sender_id))
        text_nonce, text_cipher = encrypt_message(key, caption, message_aad(conversation_id, sender_id))
        try:
            with transaction(db):
                now = time.time()
                if cooldown is not None:
                    last = db.execute(
                        "SELECT MAX(ts) AS ts FROM attachments WHERE sender_id = ?", (sender_id,)
                    ).fetchone()["ts"]
                    if last is not None and now - last < cooldown:
                        raise ImageRefused()
                if daily_limit is not None:
                    sent_today = db.execute(
                        "SELECT COUNT(*) AS n FROM attachments WHERE sender_id = ? AND day = ?",
                        (sender_id, utc_day()),
                    ).fetchone()["n"]
                    if sent_today >= daily_limit:
                        raise ImageRefused()
                created_at = utc_now()
                message_id = _insert_message(db, conversation_id, sender_id, text_nonce, text_cipher, created_at)
                db.execute(
                    "INSERT INTO attachments (message_id, sender_id, day, ts, mime, nonce, ciphertext) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (message_id, sender_id, utc_day(), now, mime, image_nonce, image_cipher),
                )
            return message_id, created_at
        except sqlite3.IntegrityError as exc:
            if not _is_nonce_collision(exc):
                raise
    raise RuntimeError("Não foi possível gerar um nonce único para a mensagem.")


def open_attachment(db, vault, attachment_id, viewer):
    """Devolve (bytes, mime) se o visualizador puder ver a imagem, senão None."""
    row = db.execute(
        """
        SELECT a.mime, a.nonce, a.ciphertext, a.sender_id, m.conversation_id, c.user_id
        FROM attachments a
        JOIN messages m ON m.id = a.message_id
        JOIN conversations c ON c.id = m.conversation_id
        WHERE a.id = ?
        """,
        (attachment_id,),
    ).fetchone()
    if row is None or (not viewer["is_monika"] and row["user_id"] != viewer["id"]):
        return None
    key = _conversation_key(db, vault, {"user_id": row["user_id"]})
    try:
        data = decrypt_bytes(key, row["nonce"], row["ciphertext"], image_aad(row["conversation_id"], row["sender_id"]))
    except DecryptionError:
        log.warning("Imagem %s falhou na verificação", attachment_id)
        return None
    return data, row["mime"]


def _read_pointer(db, conversation_id, viewer_id):
    """Maior id tal que todas as mensagens do próprio usuário até ele já foram lidas."""
    first_unread = db.execute(
        "SELECT MIN(id) AS id FROM messages WHERE conversation_id = ? AND sender_id = ? AND read_at IS NULL",
        (conversation_id, viewer_id),
    ).fetchone()["id"]
    if first_unread is not None:
        return first_unread - 1
    last = db.execute(
        "SELECT MAX(id) AS id FROM messages WHERE conversation_id = ? AND sender_id = ?",
        (conversation_id, viewer_id),
    ).fetchone()["id"]
    return last or 0


_FROM = "FROM messages m LEFT JOIN attachments a ON a.message_id = m.id"
_COLUMNS = "m.id, m.sender_id, m.nonce, m.ciphertext, m.created_at, m.read_at, a.id AS attachment_id"


def fetch_messages(db, vault, conversation, viewer_id, after=None, before=None):
    """Lê mensagens para exibir e marca como lidas as do outro lado.

    after  -> só as mais novas que esse id (polling)
    before -> uma página mais antiga que esse id
    nenhum -> a página mais recente
    """
    conversation_id = conversation["id"]
    has_more = False
    if after is not None:
        rows = db.execute(
            f"SELECT {_COLUMNS} {_FROM} WHERE m.conversation_id = ? AND m.id > ? ORDER BY m.id LIMIT ?",
            (conversation_id, after, PAGE_SIZE * 2),
        ).fetchall()
    else:
        limit_before = before if before is not None else 2**62
        rows = db.execute(
            f"SELECT {_COLUMNS} {_FROM} WHERE m.conversation_id = ? AND m.id < ? ORDER BY m.id DESC LIMIT ?",
            (conversation_id, limit_before, PAGE_SIZE + 1),
        ).fetchall()
        has_more = len(rows) > PAGE_SIZE
        rows = rows[:PAGE_SIZE][::-1]

    unread_ids = [r["id"] for r in rows if r["sender_id"] != viewer_id and r["read_at"] is None]
    if unread_ids:
        marks = ",".join("?" * len(unread_ids))
        with transaction(db):
            db.execute(
                f"UPDATE messages SET read_at = ? WHERE read_at IS NULL AND id IN ({marks})",
                (utc_now(), *unread_ids),
            )

    key = _conversation_key(db, vault, conversation)
    items = []
    for row in rows:
        text, corrupted = _open(key, row, conversation_id)
        items.append({
            "id": row["id"],
            "mine": row["sender_id"] == viewer_id,
            "text": text,
            "image": {"url": f"/api/attachments/{row['attachment_id']}"} if row["attachment_id"] else None,
            "created_at": row["created_at"],
            "unread": row["id"] in unread_ids,
            "corrupted": corrupted,
        })
    return {
        "messages": items,
        "has_more": has_more,
        "peer_read_up_to": _read_pointer(db, conversation_id, viewer_id),
    }


def list_conversations(db, vault):
    """Painel da Monika: todos os usuários, com não lidas e prévia da última mensagem."""
    rows = db.execute(
        """
        SELECT u.id AS user_id, u.username, u.username_key, u.wrapped_key, u.key_nonce,
               c.id AS conversation_id,
               (SELECT MAX(id) FROM messages m WHERE m.conversation_id = c.id) AS last_id,
               (SELECT COUNT(*) FROM messages m
                 WHERE m.conversation_id = c.id AND m.sender_id = u.id AND m.read_at IS NULL) AS unread
        FROM users u JOIN conversations c ON c.user_id = u.id
        WHERE u.is_monika = 0
        """
    ).fetchall()
    result = []
    for row in rows:
        entry = {
            "user_id": row["user_id"], "username": row["username"], "unread": row["unread"],
            "last_id": row["last_id"], "last_at": None, "preview": "", "last_from_user": False,
        }
        if row["last_id"] is not None:
            last = db.execute(
                "SELECT id, sender_id, nonce, ciphertext, created_at FROM messages WHERE id = ?", (row["last_id"],)
            ).fetchone()
            try:
                key = vault.unwrap(row["wrapped_key"], row["key_nonce"], row["username_key"])
                text, _ = _open(key, last, row["conversation_id"])
            except DecryptionError:
                text = UNREADABLE
            text = " ".join(text.split())
            if not text and db.execute("SELECT 1 FROM attachments WHERE message_id = ?", (last["id"],)).fetchone():
                text = "Imagem enviada"
            entry["preview"] = text if len(text) <= 80 else text[:79] + "…"
            entry["last_at"] = last["created_at"]
            entry["last_from_user"] = last["sender_id"] == row["user_id"]
        result.append(entry)
    result.sort(key=lambda e: (e["last_id"] is None, -(e["last_id"] or 0), e["username"].casefold()))
    return result
