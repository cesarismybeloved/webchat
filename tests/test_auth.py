import re

import pytest

from conftest import CSRF_RE, MONIKA_PASSWORD, USER_PASSWORD, login, logout, register, user_client


def test_register_creates_account_and_logs_in(client):
    response = register(client, "cesar")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/chat")
    assert client.get("/chat").status_code == 200


@pytest.mark.parametrize("password,fragment", [
    ("a!b", "pelo menos 6"),
    ("semespecial1", "caractere especial"),
    ("x" * 129 + "!", "no máximo"),
])
def test_register_rejects_bad_passwords(client, password, fragment):
    response = register(client, "cesar", password)
    assert response.status_code == 400
    assert fragment in response.get_data(as_text=True)


@pytest.mark.parametrize("username", ["ab", "nome com espaço", "x" * 25, "<script>", "a;b"])
def test_register_rejects_bad_usernames(client, username):
    assert register(client, username).status_code == 400


def test_duplicate_username_is_refused_case_insensitively(app):
    user_client(app, "Cesar")
    other = app.test_client()
    response = register(other, "cESAR")
    assert response.status_code == 409
    assert "já está em uso" in response.get_data(as_text=True)


@pytest.mark.parametrize("name", ["Monika", "monika", "MONIKA", "mOnIkA"])
def test_monika_name_is_reserved(client, name):
    response = register(client, name)
    assert response.status_code == 400
    assert "reservado" in response.get_data(as_text=True)


def test_login_and_logout(app):
    user_client(app, "cesar")
    client = app.test_client()
    assert login(client, "CESAR", USER_PASSWORD).status_code == 302  # maiúsculas não importam
    assert client.get("/chat").status_code == 200
    assert logout(client).status_code == 302
    assert client.get("/chat").status_code == 302  # volta para o login


def test_login_errors_do_not_reveal_whether_account_exists(app):
    user_client(app, "cesar")
    wrong_password = login(app.test_client(), "cesar", "errada!!")
    unknown_user = login(app.test_client(), "ninguem", "errada!!")
    assert wrong_password.status_code == unknown_user.status_code == 401

    def without_volatile_parts(response, username):
        html = response.get_data(as_text=True).replace(username, "USER")
        html = CSRF_RE.sub("TOKEN", html)
        return re.sub(r'(name="csrf_token" value=")[^"]+', r"\1TOKEN", html)

    assert without_volatile_parts(wrong_password, "cesar") == without_volatile_parts(unknown_user, "ninguem")


def test_passwords_are_stored_as_argon2id_with_individual_salt(app):
    user_client(app, "ana", "senha-da-ana!")
    user_client(app, "bia", "senha-da-ana!")  # mesma senha, salts diferentes
    with app.app_context():
        from app.database.db import get_db
        rows = get_db().execute("SELECT password_hash FROM users WHERE is_monika = 0").fetchall()
    hashes = [r["password_hash"] for r in rows]
    assert all(h.startswith("$argon2id$") for h in hashes)
    assert len(set(hashes)) == 2
    assert all("senha-da-ana" not in h for h in hashes)


def test_monika_account_created_from_environment_password(app):
    client = app.test_client()
    response = login(client, "monika", MONIKA_PASSWORD)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/monika")
    assert client.get("/monika").status_code == 200
    with app.app_context():
        from app.database.db import get_db
        row = get_db().execute("SELECT password_hash FROM users WHERE is_monika = 1").fetchone()
    assert row["password_hash"].startswith("$argon2id$")
    assert MONIKA_PASSWORD not in row["password_hash"]


def test_monika_wrong_password_is_refused(client):
    assert login(client, "Monika", "senha-errada!").status_code == 401


def test_monika_account_cannot_be_registered_publicly(app, client):
    assert register(client, "Monika", "outra-senha!").status_code == 400
    with app.app_context():
        from app.database.db import get_db
        assert get_db().execute("SELECT COUNT(*) AS n FROM users WHERE username_key = 'monika'").fetchone()["n"] == 1
