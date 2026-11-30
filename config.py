"""Configuração da aplicação, lida das variáveis de ambiente."""
import base64
import binascii
import os
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

PORT = 2401

# Valores que podem ser sobrescritos por quem chama create_app() (os testes fazem isso).
DEFAULTS = {
    "ENV": "production",
    "PORT": PORT,
    "DB_PATH": str(BASE_DIR / "data" / "monika.db"),
    "COOKIE_SECURE": True,
    "TRUSTED_PROXY_COUNT": 1,
    "SESSION_DAYS": 7,
    "MAX_MESSAGE_LENGTH": 2000,
    "LOGIN_USER_LIMIT": 5,      # falhas por IP + usuário
    "LOGIN_IP_LIMIT": 20,       # falhas por IP
    "LOGIN_WINDOW": 15 * 60,
    "REGISTER_LIMIT": 10,       # cadastros por IP
    "REGISTER_WINDOW": 60 * 60,
    "SEND_LIMIT": 20,           # mensagens por usuário
    "SEND_WINDOW": 60,
    "MONIKA_SEND_LIMIT": 60,
    "WORKERS": 2,
    "THREADS": 4,
    "DOMAIN": "",
    "HTTPS_EMAIL": "",
    "CADDY_PATH": "",
    "BIND_HOST": "0.0.0.0",
    "TERMS_VERSION": "2026.1",
    "IMAGE_MAX_BYTES": 3 * 1024 * 1024,
    "IMAGE_COOLDOWN": 30,       # segundos entre envios de imagem, por usuário
    "IMAGE_DAILY_LIMIT": 25,    # imagens por dia (UTC), por usuário
}


class ConfigError(RuntimeError):
    """Configuração ausente ou inválida."""


def load_env_file(path=BASE_DIR / ".env"):
    """Lê pares CHAVE=valor de um arquivo .env sem sobrescrever o ambiente real."""
    path = Path(path)
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


def decode_master_key(text):
    """Decodifica a chave mestra (base64) e confere o tamanho."""
    text = text.strip()
    try:
        raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError):
        raise ConfigError("MONIKA_MASTER_KEY não é um base64 válido.")
    if len(raw) not in (16, 32):
        raise ConfigError(
            "MONIKA_MASTER_KEY deve ter 16 ou 32 bytes em base64 "
            "(gere uma com: python run.py --gen-secrets)."
        )
    return raw


def _flag(value, default):
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "sim", "on")


def _integer(env, name, default, problems):
    raw = env.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        problems.append(f"{name} deve ser um número inteiro.")
        return default


def load_config(environ=None):
    """Monta a configuração a partir do ambiente e valida tudo de uma vez."""
    env = os.environ if environ is None else environ
    config = dict(DEFAULTS)
    problems = []

    config["ENV"] = env.get("MONIKA_ENV", "production").strip().lower()
    production = config["ENV"] == "production"

    secret = env.get("SECRET_KEY", "")
    if len(secret) < 32:
        problems.append(
            "SECRET_KEY ausente ou curta demais (mínimo de 32 caracteres). "
            "Gere uma com: python run.py --gen-secrets"
        )
    config["SECRET_KEY"] = secret

    master = env.get("MONIKA_MASTER_KEY", "")
    if not master.strip():
        problems.append("MONIKA_MASTER_KEY ausente. Gere uma com: python run.py --gen-secrets")
    else:
        try:
            config["MASTER_KEY"] = decode_master_key(master)
        except ConfigError as exc:
            problems.append(str(exc))

    monika_pass = env.get("MONIKA_PASS", "")
    if not monika_pass.strip():
        problems.append(
            "MONIKA_PASS ausente ou vazia. Defina a senha da conta Monika "
            "na variável de ambiente MONIKA_PASS."
        )
    config["MONIKA_PASS"] = monika_pass

    if env.get("MONIKA_DB_PATH"):
        config["DB_PATH"] = env["MONIKA_DB_PATH"]
    db_path = Path(config["DB_PATH"]).resolve()
    if production and tempfile.gettempdir() in [str(p) for p in db_path.parents]:
        problems.append(f"O banco não pode ficar em diretório temporário ({db_path}).")

    config["COOKIE_SECURE"] = _flag(env.get("MONIKA_COOKIE_SECURE"), production)
    config["TRUSTED_PROXY_COUNT"] = _integer(env, "MONIKA_TRUSTED_PROXIES", 1, problems)
    config["PORT"] = _integer(env, "MONIKA_PORT", PORT, problems)

    # HTTPS automático (Caddy). Com domínio, o app só escuta em localhost: o acesso
    # externo passa pelo proxy, que fala TLS e repassa para a porta 2401.
    config["DOMAIN"] = env.get("MONIKA_DOMAIN", "").strip()
    config["HTTPS_EMAIL"] = env.get("MONIKA_HTTPS_EMAIL", "").strip()
    config["CADDY_PATH"] = env.get("MONIKA_CADDY_PATH", "").strip()
    config["BIND_HOST"] = env.get("MONIKA_BIND_HOST", "").strip() or (
        "127.0.0.1" if config["DOMAIN"] else "0.0.0.0"
    )
    if config["DOMAIN"]:
        from https_proxy import HttpsError, validate_domain, validate_email
        try:
            config["DOMAIN"] = validate_domain(config["DOMAIN"])
            config["HTTPS_EMAIL"] = validate_email(config["HTTPS_EMAIL"])
        except HttpsError as exc:
            problems.append(str(exc))
        if "MONIKA_TRUSTED_PROXIES" not in env:
            config["TRUSTED_PROXY_COUNT"] = 1
    config["WORKERS"] = _integer(env, "MONIKA_WORKERS", DEFAULTS["WORKERS"], problems)
    config["THREADS"] = _integer(env, "MONIKA_THREADS", DEFAULTS["THREADS"], problems)

    if problems:
        raise ConfigError("\n".join(f"  - {p}" for p in problems))
    return config
