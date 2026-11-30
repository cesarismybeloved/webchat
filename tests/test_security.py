import sqlite3

from app import create_app
from conftest import (
    CSRF_RE, MONIKA_PASSWORD, USER_PASSWORD, login, make_config, monika_client, page_token,
    post_json, register, send_as_monika, send_as_user, user_client, user_id,
)


def test_sql_injection_in_login_and_register(app, config):
    for payload in ("' OR '1'='1", "admin'--", "x'; DROP TABLE users;--"):
        assert login(app.test_client(), payload, payload).status_code == 401
        assert register(app.test_client(), payload).status_code == 400
    assert sqlite3.connect(config["DB_PATH"]).execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1  # só a Monika


def test_sql_injection_in_message_text_is_stored_as_plain_text(app, config):
    cesar = user_client(app, "cesar")
    payload = "'); DROP TABLE messages; --"
    assert send_as_user(cesar, payload).status_code == 201
    assert cesar.get("/api/chat/messages").get_json()["messages"][0]["text"] == payload
    assert sqlite3.connect(config["DB_PATH"]).execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 1


def test_sql_injection_in_url_parameters(app):
    cesar = user_client(app, "cesar")
    assert cesar.get("/api/chat/messages?after=1;DROP TABLE messages").status_code == 200
    monika = monika_client(app)
    assert monika.get("/api/monika/conversations/1 OR 1=1/messages").status_code == 404


def test_xss_payload_is_returned_as_data_and_never_rendered_into_html(app):
    cesar = user_client(app, "cesar")
    payload = "<script>alert(1)</script><img src=x onerror=alert(2)>"
    send_as_user(cesar, payload)

    page = cesar.get("/chat").get_data(as_text=True)
    assert "<script>alert" not in page and payload not in page  # mensagens nunca vão no HTML da página

    response = cesar.get("/api/chat/messages")
    assert response.mimetype == "application/json"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.get_json()["messages"][0]["text"] == payload  # texto cru; o JS usa textContent


def test_templates_escape_user_controlled_values(client):
    token = page_token(client, "/login")
    body = client.post("/login", data={"username": '"><script>alert(1)</script>', "password": "x", "csrf_token": token}).get_data(as_text=True)
    assert "<script>alert(1)" not in body


def test_front_end_never_uses_dangerous_html_sinks():
    from pathlib import Path
    js = "".join(p.read_text() for p in (Path(__file__).parent.parent / "app/static/js").glob("*.js"))
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert sink not in js


def test_security_headers(client):
    response = client.get("/login")
    csp = response.headers["Content-Security-Policy"]
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp and "'unsafe-inline'" not in csp
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Cache-Control"] == "no-store"
    assert "Strict-Transport-Security" not in response.headers  # só em HTTPS


def test_hsts_when_behind_https_proxy(client):
    response = client.get("/login", headers={"X-Forwarded-Proto": "https"})
    assert "max-age=" in response.headers["Strict-Transport-Security"]


def test_csrf_required_on_forms(client):
    page_token(client, "/login")  # cria a sessão
    assert client.post("/login", data={"username": "Monika", "password": MONIKA_PASSWORD}).status_code == 403
    assert client.post("/login", data={"username": "Monika", "password": MONIKA_PASSWORD, "csrf_token": "falso"}).status_code == 403
    assert client.post("/register", data={"username": "cesar", "password": USER_PASSWORD}).status_code == 403


def test_csrf_required_on_api_and_logout(app):
    cesar = user_client(app, "cesar")
    assert cesar.post("/api/chat/messages", json={"text": "sem token"}).status_code == 403
    assert cesar.post("/api/chat/messages", json={"text": "x"}, headers={"X-CSRF-Token": "errado"}).status_code == 403
    assert cesar.post("/logout").status_code == 403
    assert cesar.get("/chat").status_code == 200  # continua logado

    monika = monika_client(app)
    assert monika.post(f"/api/monika/conversations/{user_id(app, 'cesar')}/messages", json={"text": "x"}).status_code == 403


def test_csrf_token_from_another_session_is_rejected(app):
    ana = user_client(app, "ana")
    bia = user_client(app, "bia")
    ana_token = page_token(ana, "/chat")
    assert bia.post("/api/chat/messages", json={"text": "x"}, headers={"X-CSRF-Token": ana_token}).status_code == 403


def test_anonymous_access_is_refused(client):
    assert client.get("/api/chat/messages").status_code == 401
    assert client.get("/api/monika/conversations").status_code == 401
    assert client.get("/chat").status_code == 302
    assert client.get("/monika").status_code == 302


def test_regular_user_cannot_use_monika_area(app):
    cesar = user_client(app, "cesar")
    assert cesar.get("/monika").status_code == 403
    assert cesar.get("/api/monika/conversations").status_code == 403
    assert post_json(cesar, f"/api/monika/conversations/{user_id(app, 'cesar')}/messages", {"text": "me passando por ela"}).status_code == 403


def test_monika_account_is_sent_to_her_panel_not_user_chat(app):
    monika = monika_client(app)
    assert monika.get("/chat").headers["Location"].endswith("/monika")
    assert monika.get("/api/chat/messages").status_code == 403


def test_unknown_conversation_is_404(app):
    monika = monika_client(app)
    assert monika.get("/api/monika/conversations/9999/messages").status_code == 404
    monika_id = user_id(app, "monika")
    assert monika.get(f"/api/monika/conversations/{monika_id}/messages").status_code == 404  # Monika não tem conversa


def test_cookie_flags(config):
    secure_app = create_app({**config, "COOKIE_SECURE": True})
    cookie = secure_app.test_client().get("/login").headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=Lax" in cookie


def test_session_id_changes_on_login(app):
    client = app.test_client()
    page_token(client, "/login")
    before = client.get_cookie("monika_session").value
    login(client, "Monika", MONIKA_PASSWORD)
    assert client.get_cookie("monika_session").value != before


def test_forged_session_cookie_is_useless(app):
    cesar = user_client(app, "cesar")
    cookie = cesar.get_cookie("monika_session").value
    attacker = app.test_client()
    attacker.set_cookie("monika_session", cookie[:-3] + "AAA")
    assert attacker.get("/api/chat/messages").status_code == 401


def test_logout_revokes_the_session_on_the_server(app):
    cesar = user_client(app, "cesar")
    stolen = cesar.get_cookie("monika_session").value
    token = page_token(cesar, "/chat")
    cesar.post("/logout", data={"csrf_token": token})

    replay = app.test_client()
    replay.set_cookie("monika_session", stolen)  # cookie antigo ainda tem assinatura válida
    assert replay.get("/api/chat/messages").status_code == 401


def test_expired_session_is_refused(app, config):
    cesar = user_client(app, "cesar")
    with sqlite3.connect(config["DB_PATH"]) as conn:
        conn.execute("UPDATE sessions SET expires_at = '2000-01-01T00:00:00Z'")
    assert cesar.get("/api/chat/messages").status_code == 401


def test_login_attempts_are_limited(app):
    client = app.test_client()
    for _ in range(5):
        assert login(client, "cesar", "errada!!").status_code == 401
    blocked = login(client, "cesar", "errada!!")
    assert blocked.status_code == 429
    assert "Muitas tentativas" in blocked.get_data(as_text=True)


def test_lockout_applies_even_with_correct_password(app):
    user_client(app, "cesar")
    client = app.test_client()
    for _ in range(5):
        login(client, "cesar", "errada!!")
    assert login(client, "cesar", USER_PASSWORD).status_code == 429


def test_failed_logins_do_not_block_other_accounts_from_the_same_ip(app):
    user_client(app, "cesar")
    client = app.test_client()
    for _ in range(5):
        login(client, "outra", "errada!!")
    assert login(client, "cesar", USER_PASSWORD).status_code == 302


def test_registration_is_rate_limited(config):
    app = create_app({**config, "REGISTER_LIMIT": 2})
    for name in ("ana", "bia"):
        assert register(app.test_client(), name).status_code == 302
    assert register(app.test_client(), "caio").status_code == 429


def test_message_sending_is_rate_limited(config):
    app = create_app({**config, "SEND_LIMIT": 3})
    cesar = user_client(app, "cesar")
    assert [send_as_user(cesar, f"m{n}").status_code for n in range(4)] == [201, 201, 201, 429]


def test_rate_limit_uses_forwarded_client_ip(app):
    for _ in range(5):
        login(app.test_client(), "x", "errada!!")
    other_ip = app.test_client()
    token = page_token(other_ip, "/login")
    response = other_ip.post("/login", data={"username": "x", "password": "errada!!", "csrf_token": token},
                             headers={"X-Forwarded-For": "203.0.113.9"})
    assert response.status_code == 401  # IP diferente, contagem própria


def test_errors_do_not_leak_internals(app):
    @app.route("/boom")
    def boom():
        raise RuntimeError("segredo-interno-123")

    response = app.test_client().get("/boom")
    body = response.get_data(as_text=True)
    assert response.status_code == 500
    assert "segredo-interno-123" not in body and "Traceback" not in body

    api = app.test_client().get("/api/nao-existe")
    assert api.status_code == 404 and api.is_json


def test_oversized_request_is_rejected(app):
    cesar = user_client(app, "cesar")
    response = cesar.post("/api/chat/messages", data="x" * 40000, content_type="application/json",
                          headers={"X-CSRF-Token": page_token(cesar, "/chat")})
    assert response.status_code == 413


def test_logs_do_not_contain_passwords_or_message_text(app, caplog):
    import logging
    caplog.set_level(logging.DEBUG)
    cesar = user_client(app, "cesar", "senha-super-secreta!")
    send_as_user(cesar, "conteúdo privado da mensagem")
    login(app.test_client(), "cesar", "senha-errada-123!")
    logged = caplog.text
    for secret in ("senha-super-secreta", "conteúdo privado", "senha-errada-123", MONIKA_PASSWORD):
        assert secret not in logged
