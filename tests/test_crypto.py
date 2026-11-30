import sqlite3

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.security.crypto import DecryptionError, KeyVault, decrypt_message, encrypt_message, message_aad
from conftest import send_as_user, user_client

AAD = message_aad(1, 1)


def new_key():
    return AESGCM.generate_key(bit_length=128)


def test_roundtrip():
    key = new_key()
    nonce, blob = encrypt_message(key, "olá, mundo — ação!", AAD)
    assert decrypt_message(key, nonce, blob, AAD) == "olá, mundo — ação!"
    assert "olá".encode("utf-8") not in blob


def test_uses_128_bit_keys_and_96_bit_nonces():
    vault = KeyVault(bytes(range(32)))
    wrapped, nonce = vault.new_user_key("cesar")
    assert len(vault.unwrap(wrapped, nonce, "cesar")) == 16
    assert len(nonce) == 12


def test_nonces_are_unique_per_operation():
    key = new_key()
    nonces = {encrypt_message(key, "igual", AAD)[0] for _ in range(500)}
    assert len(nonces) == 500


def test_same_plaintext_gives_different_ciphertexts():
    key = new_key()
    assert encrypt_message(key, "igual", AAD)[1] != encrypt_message(key, "igual", AAD)[1]


def test_tampered_ciphertext_is_rejected():
    key = new_key()
    nonce, blob = encrypt_message(key, "intacta", AAD)
    tampered = bytes([blob[0] ^ 1]) + blob[1:]
    with pytest.raises(DecryptionError):
        decrypt_message(key, nonce, tampered, AAD)
    with pytest.raises(DecryptionError):
        decrypt_message(key, nonce, blob[:-1], AAD)  # tag truncada


def test_wrong_key_or_wrong_context_is_rejected():
    key = new_key()
    nonce, blob = encrypt_message(key, "x", AAD)
    with pytest.raises(DecryptionError):
        decrypt_message(new_key(), nonce, blob, AAD)
    with pytest.raises(DecryptionError):
        decrypt_message(key, nonce, blob, message_aad(2, 1))  # outra conversa
    with pytest.raises(DecryptionError):
        decrypt_message(key, nonce, blob, message_aad(1, 2))  # outro remetente


def test_user_keys_are_individual_and_protected_by_master_key():
    vault = KeyVault(bytes(range(32)))
    wrapped_a, nonce_a = vault.new_user_key("ana")
    wrapped_b, nonce_b = vault.new_user_key("bia")
    assert vault.unwrap(wrapped_a, nonce_a, "ana") != vault.unwrap(wrapped_b, nonce_b, "bia")
    with pytest.raises(DecryptionError):  # chave mestra errada
        KeyVault(bytes(range(1, 33))).unwrap(wrapped_a, nonce_a, "ana")
    with pytest.raises(DecryptionError):  # chave de outro usuário não vale para este
        vault.unwrap(wrapped_a, nonce_a, "bia")


def test_each_user_has_distinct_key_in_database(app, config):
    user_client(app, "ana")
    user_client(app, "bia")
    rows = sqlite3.connect(config["DB_PATH"]).execute("SELECT wrapped_key FROM users").fetchall()
    assert len({r[0] for r in rows}) == len(rows)


def test_database_tampering_is_detected_and_does_not_crash(app, config):
    cesar = user_client(app, "cesar")
    send_as_user(cesar, "mensagem íntegra")
    with sqlite3.connect(config["DB_PATH"]) as conn:
        blob = bytearray(conn.execute("SELECT ciphertext FROM messages").fetchone()[0])
        blob[3] ^= 0x01  # inverte um bit
        conn.execute("UPDATE messages SET ciphertext = ?", (bytes(blob),))
    message = cesar.get("/api/chat/messages").get_json()["messages"][0]
    assert message["corrupted"] is True
    assert "íntegra" not in message["text"]


def test_moving_a_message_to_another_conversation_fails_authentication(app, config):
    ana = user_client(app, "ana")
    bia = user_client(app, "bia")
    send_as_user(ana, "só da ana")
    with sqlite3.connect(config["DB_PATH"]) as conn:
        ids = dict(conn.execute("SELECT u.username_key, c.id FROM conversations c JOIN users u ON u.id = c.user_id"))
        conn.execute("UPDATE messages SET conversation_id = ?", (ids["bia"],))
    message = bia.get("/api/chat/messages").get_json()["messages"][0]
    assert message["corrupted"] is True
