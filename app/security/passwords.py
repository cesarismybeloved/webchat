"""Hash de senhas com Argon2id.

O formato guardado é o PHC padrão:
    $argon2id$v=19$m=<memória KiB>,t=<iterações>,p=<lanes>$<salt>$<hash>
Cada senha ganha um salt aleatório próprio. Os parâmetros seguem a recomendação
mínima da OWASP (19 MiB, 2 iterações, 1 lane) e ficam gravados no hash, então
dá para aumentá-los depois e reprocessar as senhas no login.
"""
import base64
import os

from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

MEMORY_KIB = 19456
ITERATIONS = 2
LANES = 1
SALT_BYTES = 16
HASH_BYTES = 32

_dummy_hash = None


def _b64encode(data):
    return base64.b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(text):
    return base64.b64decode(text + "=" * (-len(text) % 4))


def _kdf(salt, length, memory, iterations, lanes):
    return Argon2id(salt=salt, length=length, iterations=iterations, lanes=lanes, memory_cost=memory)


def hash_password(password):
    salt = os.urandom(SALT_BYTES)
    digest = _kdf(salt, HASH_BYTES, MEMORY_KIB, ITERATIONS, LANES).derive(password.encode("utf-8"))
    return f"$argon2id$v=19$m={MEMORY_KIB},t={ITERATIONS},p={LANES}${_b64encode(salt)}${_b64encode(digest)}"


def _parse(stored):
    """Devolve (memória, iterações, lanes, salt, hash) ou None se o formato for inválido."""
    try:
        _, scheme, version, params, salt, digest = stored.split("$")
        if scheme != "argon2id" or version != "v=19":
            return None
        values = dict(item.split("=") for item in params.split(","))
        return int(values["m"]), int(values["t"]), int(values["p"]), _b64decode(salt), _b64decode(digest)
    except (ValueError, KeyError, AttributeError):
        return None


def verify_password(stored, password):
    parsed = _parse(stored)
    if parsed is None:
        return False
    memory, iterations, lanes, salt, digest = parsed
    try:
        _kdf(salt, len(digest), memory, iterations, lanes).verify(password.encode("utf-8"), digest)
    except InvalidKey:
        return False
    return True


def needs_rehash(stored):
    parsed = _parse(stored)
    return parsed is None or parsed[:3] != (MEMORY_KIB, ITERATIONS, LANES)


def burn_time():
    """Gasta o mesmo tempo de uma verificação real (usuário inexistente no login)."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password("senha-de-mentira")
    verify_password(_dummy_hash, "outra-senha")
