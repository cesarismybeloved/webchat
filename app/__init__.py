"""Fábrica da aplicação Monika."""
import logging
import os
from datetime import timedelta

from flask import Flask, abort, request
from werkzeug.middleware.proxy_fix import ProxyFix

from config import BASE_DIR, DEFAULTS, load_config, load_env_file

# Imagens personalizadas ficam em app/static/assets/, na ordem de prioridade abaixo.
ASSETS_DIR = BASE_DIR / "app" / "static" / "assets"
PROFILE_CANDIDATES = ("perfil.webp", "perfil.png", "perfil.jpg")
DEVTOOLS_CANDIDATES = ("tools.webp", "tools.png", "tools.jpg")
FALLBACK_IMAGE = "images/monika-placeholder.svg"


def resolve_asset(directory, candidates, fallback):
    """Caminho relativo a static/ do primeiro candidato que existir."""
    for name in candidates:
        if (directory / name).is_file():
            return f"assets/{name}"
    return fallback


def create_app(overrides=None):
    """Cria a aplicação. Sem argumentos, lê a configuração do ambiente."""
    if overrides is None:
        load_env_file()
        config = load_config()
    else:
        config = {**DEFAULTS, **overrides}

    app = Flask(__name__)
    app.config.update(
        config,
        SESSION_COOKIE_NAME="monika_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=config["COOKIE_SECURE"],
        PERMANENT_SESSION_LIFETIME=timedelta(days=config["SESSION_DAYS"]),
        # Teto geral alto o bastante para uma imagem (com folga para o formulário).
        MAX_CONTENT_LENGTH=config["IMAGE_MAX_BYTES"] + 64 * 1024,
    )
    if not app.logger.handlers and not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    proxies = config["TRUSTED_PROXY_COUNT"]
    if proxies > 0:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxies, x_proto=proxies, x_host=proxies)

    from app.database import db
    from app.security import headers, sessions
    from app.security.crypto import KeyVault
    from app.services.users import ensure_monika_account

    app.extensions["monika_vault"] = KeyVault(config["MASTER_KEY"])
    app.teardown_appcontext(db.close_db)

    # Banco, migrações e conta Monika. Idempotente: não apaga nada que já exista.
    os.makedirs(os.path.dirname(os.path.abspath(config["DB_PATH"])), exist_ok=True)
    conn = db.connect(config["DB_PATH"])
    try:
        db.migrate(conn)
        outcome = ensure_monika_account(conn, app.extensions["monika_vault"], config["MONIKA_PASS"])
    finally:
        conn.close()
    if outcome != "unchanged":
        app.logger.info("Conta Monika: %s", outcome)

    sessions.init_app(app)
    headers.init_app(app)

    @app.before_request
    def _limit_body():
        # Requisições comuns continuam com 32 KB. Só o envio de imagens pode ser maior.
        if request.path.endswith("/images"):
            return None
        if (request.content_length or 0) > 32 * 1024:
            abort(413)
        return None

    from app import errors
    from app.routes import auth, chat, monika

    errors.init_app(app)
    app.register_blueprint(auth.bp)
    app.register_blueprint(chat.bp)
    app.register_blueprint(monika.bp)

    @app.context_processor
    def template_globals():
        # Lido a cada página: trocar a imagem em assets/ não exige reiniciar o servidor.
        return {
            "avatar_path": resolve_asset(ASSETS_DIR, PROFILE_CANDIDATES, FALLBACK_IMAGE),
            "devtools_path": resolve_asset(ASSETS_DIR, DEVTOOLS_CANDIDATES, FALLBACK_IMAGE),
            "max_message_length": config["MAX_MESSAGE_LENGTH"],
        }

    return app
