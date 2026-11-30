import base64
import sqlite3

import pytest

from app import create_app
from bootstrap import missing_requirements, read_requirements
from config import ConfigError, decode_master_key, load_config
from conftest import (
    MONIKA_PASSWORD, USER_PASSWORD, login, make_config, monika_client, send_as_monika,
    send_as_user, user_client, user_id,
)

VALID_ENV = {
    "SECRET_KEY": "s" * 40,
    "MONIKA_MASTER_KEY": base64.urlsafe_b64encode(bytes(32)).decode(),
    "MONIKA_PASS": "uma-senha!",
    "MONIKA_DB_PATH": "/var/lib/monika/monika.db",
}


def test_data_survives_application_restart(tmp_path):
    config = make_config(tmp_path)
    first = create_app(config)
    cesar = user_client(first, "cesar")
    send_as_user(cesar, "antes do reinício")
    send_as_monika(monika_client(first), user_id(first, "cesar"), "resposta antes do reinício")

    restarted = create_app(config)  # novo processo, mesmo banco e mesmas chaves
    again = restarted.test_client()
    assert login(again, "cesar", USER_PASSWORD).status_code == 302
    texts = [m["text"] for m in again.get("/api/chat/messages").get_json()["messages"]]
    assert texts == ["antes do reinício", "resposta antes do reinício"]


def test_restart_does_not_duplicate_or_reset_accounts(tmp_path):
    config = make_config(tmp_path)
    for _ in range(3):
        create_app(config)
    conn = sqlite3.connect(config["DB_PATH"])
    assert conn.execute("SELECT COUNT(*) FROM users WHERE is_monika = 1").fetchone()[0] == 1
    from app.database.db import MIGRATIONS
    assert conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0] == len(MIGRATIONS)


def test_database_uses_wal_foreign_keys_and_indexes(tmp_path, app):
    conn = sqlite3.connect(app.config["DB_PATH"])
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    indexes = {r[1] for r in conn.execute("PRAGMA index_list(messages)")}
    assert {"messages_nonce", "messages_by_conversation"} <= indexes
    with app.app_context():
        from app.database.db import get_db
        assert get_db().execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_wrong_master_key_cannot_read_existing_messages(tmp_path):
    config = make_config(tmp_path)
    app = create_app(config)
    cesar = user_client(app, "cesar")
    send_as_user(cesar, "protegida pela chave mestra")

    wrong = create_app({**config, "MASTER_KEY": bytes(range(1, 33))})
    client = wrong.test_client()
    login(client, "cesar", USER_PASSWORD)
    response = client.get("/api/chat/messages")
    assert response.status_code == 500  # falha fechada, sem vazar detalhes
    assert "protegida" not in response.get_data(as_text=True)
    assert "chave" not in response.get_data(as_text=True).lower()


def test_changing_monika_pass_updates_hash_and_revokes_old_sessions(tmp_path):
    config = make_config(tmp_path)
    app = create_app(config)
    old_session = monika_client(app)
    assert old_session.get("/api/monika/conversations").status_code == 200

    rotated = create_app({**config, "MONIKA_PASS": "nova-senha-forte!"})
    assert old_session.get("/api/monika/conversations").status_code == 401  # sessão antiga revogada (mesmo banco)
    assert login(rotated.test_client(), "Monika", MONIKA_PASSWORD).status_code == 401
    assert login(rotated.test_client(), "Monika", "nova-senha-forte!").status_code == 302


def test_unchanged_monika_pass_keeps_hash_and_sessions(tmp_path):
    config = make_config(tmp_path)
    app = create_app(config)
    monika = monika_client(app)
    before = sqlite3.connect(config["DB_PATH"]).execute("SELECT password_hash FROM users WHERE is_monika = 1").fetchone()[0]
    create_app(config)
    after = sqlite3.connect(config["DB_PATH"]).execute("SELECT password_hash FROM users WHERE is_monika = 1").fetchone()[0]
    assert before == after
    assert monika.get("/api/monika/conversations").status_code == 200


def test_config_loads_valid_environment():
    config = load_config({**VALID_ENV, "MONIKA_ENV": "development"})
    assert config["PORT"] == 2401
    assert len(config["MASTER_KEY"]) == 32
    assert config["COOKIE_SECURE"] is False


def test_production_defaults_to_secure_cookies():
    assert load_config(VALID_ENV)["COOKIE_SECURE"] is True


@pytest.mark.parametrize("missing", ["MONIKA_PASS", "SECRET_KEY", "MONIKA_MASTER_KEY"])
def test_missing_required_variables_abort_with_clear_message(missing):
    env = {k: v for k, v in VALID_ENV.items() if k != missing}
    with pytest.raises(ConfigError, match=missing):
        load_config(env)


def test_empty_monika_pass_is_refused():
    with pytest.raises(ConfigError, match="MONIKA_PASS"):
        load_config({**VALID_ENV, "MONIKA_PASS": "   "})


def test_all_problems_are_reported_together():
    with pytest.raises(ConfigError) as info:
        load_config({})
    message = str(info.value)
    assert "SECRET_KEY" in message and "MONIKA_MASTER_KEY" in message and "MONIKA_PASS" in message


@pytest.mark.parametrize("bad", ["not base64 !!", base64.b64encode(b"curta").decode()])
def test_bad_master_key_is_refused(bad):
    with pytest.raises(ConfigError):
        decode_master_key(bad)


def test_database_in_temp_directory_is_refused_in_production():
    import tempfile
    with pytest.raises(ConfigError, match="temporário"):
        load_config({**VALID_ENV, "MONIKA_DB_PATH": f"{tempfile.gettempdir()}/monika.db"})


def test_requirements_file_lists_flask_cryptography_gunicorn():
    names = {r.split(">")[0].split("=")[0].lower() for r in read_requirements()}
    assert {"flask", "cryptography", "gunicorn"} <= names
    assert isinstance(missing_requirements(), list)
