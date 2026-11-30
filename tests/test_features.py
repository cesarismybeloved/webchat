"""Termos, envio de imagens, limites silenciosos e acesso aos anexos."""
import io
import sqlite3

import pytest

from conftest import (
    USER_PASSWORD, make_config, monika_client, page_token, register, user_client, user_id,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
GIF = b"GIF89a" + b"\x00" * 64
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 64
REFUSED_TEXT = "Não foi possível enviar a imagem agora"


def send_image(client, data=PNG, filename="foto.png", text=None, page="/chat", target=None):
    payload = {"image": (io.BytesIO(data), filename)}
    if text is not None:
        payload["text"] = text
    token = page_token(client, page)
    url = "/api/chat/images" if page == "/chat" else f"/api/monika/conversations/{target}/images"
    return client.post(url, data=payload, headers={"X-CSRF-Token": token}, content_type="multipart/form-data")


def _db(app):
    """Conexão própria: a do Flask fecha ao fim do contexto da requisição."""
    conn = sqlite3.connect(app.config["DB_PATH"])
    conn.row_factory = sqlite3.Row
    return conn


def test_terms_page_is_public_and_mentions_privacy(client):
    response = client.get("/termos")
    assert response.status_code == 200
    text = response.get_data(as_text=True)
    assert "Monika" in text and "privacidade" in text.lower()


def test_registration_requires_terms_acceptance(client):
    response = register(client, "cesar", accept_terms=False)
    assert response.status_code == 400
    assert "Leia os Termos" in response.get_data(as_text=True)
    assert client.get("/chat").status_code == 302  # não ficou logado


def test_refused_registration_creates_no_account(app):
    client = app.test_client()
    register(client, "cesar", accept_terms=False)
    assert _db(app).execute("SELECT COUNT(*) FROM users WHERE username_key='cesar'").fetchone()[0] == 0


def test_acceptance_is_stored_with_account_and_version(app):
    user_client(app, "cesar")
    row = _db(app).execute(
        "SELECT t.version, t.accepted_at FROM terms_acceptances t JOIN users u ON u.id = t.user_id "
        "WHERE u.username_key = 'cesar'"
    ).fetchone()
    assert row["version"] == app.config["TERMS_VERSION"]
    assert row["accepted_at"].endswith("Z")


def test_monika_has_no_terms_record_and_cannot_register(app):
    client = app.test_client()
    response = register(client, "Monika")
    assert response.status_code == 400


@pytest.fixture
def relaxed(tmp_path):
    """Sem cooldown e com cota alta, para testar o resto do fluxo."""
    return make_config(tmp_path, IMAGE_COOLDOWN=0, IMAGE_DAILY_LIMIT=1000)


def test_image_is_accepted_and_shows_in_both_inboxes(relaxed):
    from app import create_app
    app = create_app(relaxed)
    cesar = user_client(app, "cesar")
    response = send_image(cesar, text="Olhe o meu poema!")
    assert response.status_code == 201
    body = response.get_json()["message"]
    assert body["image"]["url"].startswith("/api/attachments/")
    assert body["text"] == "Olhe o meu poema!"

    image = cesar.get(body["image"]["url"])
    assert image.status_code == 200
    assert image.mimetype == "image/png"
    assert image.data == PNG

    monika = monika_client(app)
    thread = monika.get(f"/api/monika/conversations/{user_id(app, 'cesar')}/messages").get_json()
    assert thread["messages"][0]["image"]["url"] == body["image"]["url"]


def test_image_is_stored_encrypted_not_as_plain_bytes(relaxed):
    from app import create_app
    app = create_app(relaxed)
    cesar = user_client(app, "cesar")
    send_image(cesar, data=PNG)
    raw = sqlite3.connect(app.config["DB_PATH"]).execute("SELECT ciphertext FROM attachments").fetchone()[0]
    assert PNG not in raw
    assert not raw.startswith(b"\x89PNG")


@pytest.mark.parametrize("data,filename,mime", [
    (PNG, "a.png", "image/png"),
    (JPEG, "a.jpg", "image/jpeg"),
    (GIF, "a.gif", "image/gif"),
    (WEBP, "a.webp", "image/webp"),
])
def test_supported_formats_are_detected_by_content(relaxed, data, filename, mime):
    from app import create_app
    app = create_app(relaxed)
    cesar = user_client(app, "cesar")
    response = send_image(cesar, data=data, filename=filename)
    assert response.status_code == 201
    assert cesar.get(response.get_json()["message"]["image"]["url"]).mimetype == mime


def test_renamed_non_image_is_refused(relaxed):
    from app import create_app
    app = create_app(relaxed)
    cesar = user_client(app, "cesar")
    response = send_image(cesar, data=b"<html><script>alert(1)</script>", filename="foto.png")
    assert response.status_code == 400
    assert "PNG, JPEG, WebP ou GIF" in response.get_json()["error"]


def test_svg_is_not_accepted(relaxed):
    from app import create_app
    app = create_app(relaxed)
    cesar = user_client(app, "cesar")
    svg = b"<svg xmlns='http://www.w3.org/2000/svg' onload='alert(1)'></svg>"
    assert send_image(cesar, data=svg, filename="x.svg").status_code == 400


def test_oversized_image_is_refused(tmp_path):
    from app import create_app
    app = create_app(make_config(tmp_path, IMAGE_MAX_BYTES=1024, IMAGE_COOLDOWN=0))
    cesar = user_client(app, "cesar")
    assert send_image(cesar, data=PNG + b"\x00" * 2048).status_code == 400


def test_missing_file_is_refused(relaxed):
    from app import create_app
    app = create_app(relaxed)
    cesar = user_client(app, "cesar")
    token = page_token(cesar, "/chat")
    response = cesar.post("/api/chat/images", data={}, headers={"X-CSRF-Token": token}, content_type="multipart/form-data")
    assert response.status_code == 400


def test_image_upload_requires_csrf(relaxed):
    from app import create_app
    app = create_app(relaxed)
    cesar = user_client(app, "cesar")
    response = cesar.post(
        "/api/chat/images", data={"image": (io.BytesIO(PNG), "a.png")}, content_type="multipart/form-data",
    )
    assert response.status_code == 403


def test_image_without_session_is_refused(relaxed):
    from app import create_app
    app = create_app(relaxed)
    client = app.test_client()
    token = page_token(client, "/login")
    response = client.post(
        "/api/chat/images", data={"image": (io.BytesIO(PNG), "a.png")},
        headers={"X-CSRF-Token": token}, content_type="multipart/form-data",
    )
    assert response.status_code == 401


def test_cooldown_blocks_second_image_with_generic_message(tmp_path):
    from app import create_app
    app = create_app(make_config(tmp_path, IMAGE_COOLDOWN=30, IMAGE_DAILY_LIMIT=25))
    cesar = user_client(app, "cesar")
    assert send_image(cesar).status_code == 201
    refused = send_image(cesar)
    assert refused.status_code == 429
    error = refused.get_json()["error"]
    assert error.startswith(REFUSED_TEXT)
    for leak in ("30", "segundo", "25", "dia", "amanhã", "limite"):
        assert leak not in error


def test_cooldown_is_per_user(tmp_path):
    from app import create_app
    app = create_app(make_config(tmp_path, IMAGE_COOLDOWN=30))
    cesar = user_client(app, "cesar")
    bia = user_client(app, "bia")
    assert send_image(cesar).status_code == 201
    assert send_image(bia).status_code == 201


def test_daily_limit_blocks_extra_images_per_user(tmp_path):
    from app import create_app
    app = create_app(make_config(tmp_path, IMAGE_COOLDOWN=0, IMAGE_DAILY_LIMIT=3))
    cesar = user_client(app, "cesar")
    codes = [send_image(cesar).status_code for _ in range(4)]
    assert codes == [201, 201, 201, 429]
    bia = user_client(app, "bia")
    assert send_image(bia).status_code == 201  # cota é individual


def test_limit_survives_a_fresh_session_and_page_reload(tmp_path):
    from app import create_app
    app = create_app(make_config(tmp_path, IMAGE_COOLDOWN=30))
    cesar = user_client(app, "cesar")
    assert send_image(cesar).status_code == 201
    fresh = app.test_client()
    from conftest import login
    login(fresh, "cesar", USER_PASSWORD)
    assert send_image(fresh).status_code == 429


def test_failed_image_upload_does_not_consume_quota(tmp_path):
    from app import create_app
    app = create_app(make_config(tmp_path, IMAGE_COOLDOWN=0, IMAGE_DAILY_LIMIT=1))
    cesar = user_client(app, "cesar")
    assert send_image(cesar, data=b"not an image", filename="x.png").status_code == 400
    assert send_image(cesar).status_code == 201


def test_concurrent_requests_cannot_exceed_cooldown(tmp_path):
    """Duas gravações quase simultâneas: a checagem e a gravação ficam na mesma transação."""
    from app import create_app
    from app.services import messages
    app = create_app(make_config(tmp_path, IMAGE_COOLDOWN=30, IMAGE_DAILY_LIMIT=25))
    cesar = user_client(app, "cesar")
    assert send_image(cesar).status_code == 201

    with app.app_context():
        from app.database.db import connect
        conn = connect(app.config["DB_PATH"])
        conversation = messages.conversation_for_user(conn, user_id(app, "cesar"))
        with pytest.raises(messages.ImageRefused):
            messages.add_image_message(
                conn, app.extensions["monika_vault"], conversation, user_id(app, "cesar"),
                PNG, "image/png", "", cooldown=30, daily_limit=25,
            )
        conn.close()


def test_limits_are_not_mentioned_on_terms_page(app):
    text = app.test_client().get("/termos").get_data(as_text=True)
    for number in ("30 segundos", "25 imagens", "IMAGE_COOLDOWN", "IMAGE_DAILY"):
        assert number not in text


def test_other_users_cannot_open_an_image(relaxed):
    from app import create_app
    app = create_app(relaxed)
    cesar = user_client(app, "cesar")
    bia = user_client(app, "bia")
    url = send_image(cesar).get_json()["message"]["image"]["url"]
    assert bia.get(url).status_code == 404  # mesmo resposta de id inexistente


def test_anonymous_visitor_cannot_open_an_image(relaxed):
    from app import create_app
    app = create_app(relaxed)
    cesar = user_client(app, "cesar")
    url = send_image(cesar).get_json()["message"]["image"]["url"]
    assert app.test_client().get(url).status_code == 401


def test_nonexistent_attachment_id_is_not_found(relaxed):
    from app import create_app
    app = create_app(relaxed)
    assert user_client(app, "cesar").get("/api/attachments/999999").status_code == 404


def test_monika_can_send_an_image_to_a_user(relaxed):
    from app import create_app
    app = create_app(relaxed)
    cesar = user_client(app, "cesar")
    monika = monika_client(app)
    response = send_image(monika, data=JPEG, filename="c.jpg", page="/monika", target=user_id(app, "cesar"))
    assert response.status_code == 201
    shown = cesar.get("/api/chat/messages").get_json()["messages"][0]
    assert shown["mine"] is False
    assert cesar.get(shown["image"]["url"]).mimetype == "image/jpeg"


def test_monika_image_upload_ignores_user_limits(tmp_path):
    from app import create_app
    app = create_app(make_config(tmp_path, IMAGE_COOLDOWN=600, IMAGE_DAILY_LIMIT=1))
    cesar = user_client(app, "cesar")
    monika = monika_client(app)
    target = user_id(app, "cesar")
    for _ in range(3):
        assert send_image(monika, page="/monika", target=target).status_code == 201
    assert len(cesar.get("/api/chat/messages").get_json()["messages"]) == 3


def test_inbox_preview_shows_image_label_for_image_only_message(relaxed):
    from app import create_app
    app = create_app(relaxed)
    cesar = user_client(app, "cesar")
    send_image(cesar)
    listing = monika_client(app).get("/api/monika/conversations").get_json()
    entry = next(c for c in listing["conversations"] if c["username"] == "cesar")
    assert entry["preview"] == "Imagem enviada"


def test_large_json_body_is_still_refused(app):
    cesar = user_client(app, "cesar")
    token = page_token(cesar, "/chat")
    response = cesar.post(
        "/api/chat/messages", json={"text": "x" * 40000}, headers={"X-CSRF-Token": token},
    )
    assert response.status_code == 413


def test_terms_acceptance_survives_restart(tmp_path):
    from app import create_app
    config = make_config(tmp_path)
    app = create_app(config)
    user_client(app, "cesar")
    app2 = create_app(config)
    count = _db(app2).execute("SELECT COUNT(*) FROM terms_acceptances").fetchone()[0]
    assert count == 1


def test_profile_asset_priority_is_webp_png_jpg(tmp_path):
    from app import resolve_asset
    names = ("perfil.webp", "perfil.png", "perfil.jpg")
    fallback = "images/monika-placeholder.svg"
    assert resolve_asset(tmp_path, names, fallback) == fallback
    (tmp_path / "perfil.jpg").write_bytes(b"x")
    assert resolve_asset(tmp_path, names, fallback) == "assets/perfil.jpg"
    (tmp_path / "perfil.png").write_bytes(b"x")
    assert resolve_asset(tmp_path, names, fallback) == "assets/perfil.png"
    (tmp_path / "perfil.webp").write_bytes(b"x")
    assert resolve_asset(tmp_path, names, fallback) == "assets/perfil.webp"


def test_devtools_asset_uses_tools_name_with_same_priority(tmp_path):
    from app import resolve_asset
    names = ("tools.webp", "tools.png", "tools.jpg")
    (tmp_path / "tools.png").write_bytes(b"x")
    (tmp_path / "perfil.webp").write_bytes(b"x")  # não é o arquivo da ferramenta
    assert resolve_asset(tmp_path, names, "images/monika-placeholder.svg") == "assets/tools.png"


def test_templates_read_profile_and_devtools_assets(app):
    """Sem arquivos em assets/, as páginas usam o retrato genérico original."""
    cesar = user_client(app, "cesar")
    page = cesar.get("/chat").get_data(as_text=True)
    assert 'src="/static/images/monika-placeholder.svg"' in page
    assert 'data-devtools="/static/images/monika-placeholder.svg"' in page
