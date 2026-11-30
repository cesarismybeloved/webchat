import base64
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app  # noqa: E402

MONIKA_PASSWORD = "monika-secret!"
USER_PASSWORD = "segredo!1"
CSRF_RE = re.compile(r'<meta name="csrf-token" content="([^"]+)">')


def make_config(tmp_path, **extra):
    config = {
        "ENV": "testing",
        "SECRET_KEY": "k" * 48,
        "MASTER_KEY": bytes(range(32)),
        "MONIKA_PASS": MONIKA_PASSWORD,
        "DB_PATH": str(tmp_path / "monika.db"),
        "COOKIE_SECURE": False,
    }
    config.update(extra)
    return config


@pytest.fixture
def config(tmp_path):
    return make_config(tmp_path)


@pytest.fixture
def app(config):
    return create_app(config)


@pytest.fixture
def client(app):
    return app.test_client()


def page_token(client, path):
    """Lê o token CSRF embutido numa página."""
    response = client.get(path, follow_redirects=True)
    match = CSRF_RE.search(response.get_data(as_text=True))
    assert match, f"sem token CSRF em {path}"
    return match.group(1)


def register(client, username="cesar", password=USER_PASSWORD, accept_terms=True):
    token = page_token(client, "/register")
    data = {"username": username, "password": password, "csrf_token": token}
    if accept_terms:
        data["accept_terms"] = "on"
    return client.post("/register", data=data)


def login(client, username, password):
    token = page_token(client, "/login")
    return client.post("/login", data={"username": username, "password": password, "csrf_token": token})


def logout(client):
    token = page_token(client, "/chat")
    return client.post("/logout", data={"csrf_token": token})


def user_client(app, username="cesar", password=USER_PASSWORD):
    """Cliente já cadastrado e logado como usuário comum."""
    client = app.test_client()
    assert register(client, username, password).status_code == 302
    return client


def monika_client(app):
    client = app.test_client()
    assert login(client, "Monika", MONIKA_PASSWORD).status_code == 302
    return client


def post_json(client, url, payload, page="/chat"):
    return client.post(url, json=payload, headers={"X-CSRF-Token": page_token(client, page)})


def send_as_user(client, text):
    return post_json(client, "/api/chat/messages", {"text": text}, "/chat")


def user_id(app, username):
    with app.app_context():
        from app.database.db import get_db
        return get_db().execute("SELECT id FROM users WHERE username_key = ?", (username.casefold(),)).fetchone()["id"]


def send_as_monika(client, target_id, text):
    return post_json(client, f"/api/monika/conversations/{target_id}/messages", {"text": text}, "/monika")
