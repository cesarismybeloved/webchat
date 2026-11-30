"""Criptografia das mensagens em repouso (AES-128-GCM).

Cada usuário tem uma chave própria de 128 bits, gerada com o CSPRNG do sistema.
As chaves não ficam em claro no banco: são cifradas (AES-GCM) com a chave mestra
vinda do ambiente. Cada mensagem usa um nonce aleatório de 96 bits, e o par
(conversa, nonce) é único por índice no banco.

O AAD amarra cada mensagem à sua conversa e ao remetente, de modo que copiar um
registro para outra conversa faz a verificação falhar.
"""
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_BYTES = 12
USER_KEY_BITS = 128


class DecryptionError(Exception):
    """Dados adulterados, chave errada ou contexto (AAD) diferente."""


def message_aad(conversation_id, sender_id):
    return f"monika:msg:v1:{conversation_id}:{sender_id}".encode("ascii")


def image_aad(conversation_id, sender_id):
    return f"monika:img:v1:{conversation_id}:{sender_id}".encode("ascii")


def _key_aad(username_key):
    return f"monika:userkey:v1:{username_key}".encode("utf-8")


class KeyVault:
    """Gera chaves de usuário e as guarda protegidas pela chave mestra."""

    def __init__(self, master_key):
        self._wrapper = AESGCM(master_key)

    def new_user_key(self, username_key):
        """Cria uma chave de usuário. Devolve (chave protegida, nonce) para gravar no banco."""
        user_key = AESGCM.generate_key(bit_length=USER_KEY_BITS)
        nonce = os.urandom(NONCE_BYTES)
        return self._wrapper.encrypt(nonce, user_key, _key_aad(username_key)), nonce

    def unwrap(self, wrapped_key, nonce, username_key):
        try:
            return self._wrapper.decrypt(nonce, wrapped_key, _key_aad(username_key))
        except InvalidTag:
            raise DecryptionError("Não foi possível abrir a chave do usuário (chave mestra incorreta?).")


def encrypt_message(user_key, plaintext, aad):
    """Devolve (nonce, texto cifrado com tag de autenticação)."""
    nonce = os.urandom(NONCE_BYTES)
    return nonce, AESGCM(user_key).encrypt(nonce, plaintext.encode("utf-8"), aad)


def decrypt_message(user_key, nonce, ciphertext, aad):
    try:
        return AESGCM(user_key).decrypt(nonce, ciphertext, aad).decode("utf-8")
    except (InvalidTag, UnicodeDecodeError, ValueError):
        raise DecryptionError("Falha na verificação de integridade da mensagem.")


def encrypt_bytes(user_key, data, aad):
    """Igual a encrypt_message, mas para bytes (imagens)."""
    nonce = os.urandom(NONCE_BYTES)
    return nonce, AESGCM(user_key).encrypt(nonce, data, aad)


def decrypt_bytes(user_key, nonce, ciphertext, aad):
    try:
        return AESGCM(user_key).decrypt(nonce, ciphertext, aad)
    except InvalidTag:
        raise DecryptionError("Falha na verificação de integridade do arquivo.")
