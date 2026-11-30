from pathlib import Path

from conftest import (
    login, monika_client, send_as_monika, send_as_user, user_client, user_id,
)


def fetch(client, url):
    response = client.get(url)
    assert response.status_code == 200
    return response.get_json()


def test_user_message_reaches_monika_inbox(app):
    cesar = user_client(app, "cesar")
    assert send_as_user(cesar, "Oi, Monika!").status_code == 201

    monika = monika_client(app)
    listing = fetch(monika, "/api/monika/conversations")
    entry = next(c for c in listing["conversations"] if c["username"] == "cesar")
    assert entry["unread"] == 1
    assert entry["preview"] == "Oi, Monika!"
    assert listing["unread_total"] == 1

    thread = fetch(monika, f"/api/monika/conversations/{entry['user_id']}/messages")
    assert [m["text"] for m in thread["messages"]] == ["Oi, Monika!"]
    assert thread["messages"][0]["mine"] is False
    assert thread["messages"][0]["unread"] is True


def test_monika_manual_reply_shows_up_for_user(app):
    cesar = user_client(app, "cesar")
    send_as_user(cesar, "Você está aí?")
    monika = monika_client(app)
    assert send_as_monika(monika, user_id(app, "cesar"), "Estou sim.").status_code == 201

    thread = fetch(cesar, "/api/chat/messages")
    assert [(m["mine"], m["text"]) for m in thread["messages"]] == [(True, "Você está aí?"), (False, "Estou sim.")]


def test_no_automatic_replies(app):
    cesar = user_client(app, "cesar")
    send_as_user(cesar, "Alguém responde?")
    send_as_user(cesar, "Olá?")
    thread = fetch(cesar, "/api/chat/messages")
    assert len(thread["messages"]) == 2
    assert all(m["mine"] for m in thread["messages"])


def test_monika_can_start_conversation_with_user_who_never_wrote(app):
    cesar = user_client(app, "cesar")
    monika = monika_client(app)
    listing = fetch(monika, "/api/monika/conversations")
    assert listing["conversations"][0]["last_id"] is None  # usuário sem mensagens também aparece
    assert send_as_monika(monika, user_id(app, "cesar"), "Bem-vindo ao clube!").status_code == 201
    assert fetch(cesar, "/api/chat/messages")["messages"][0]["text"] == "Bem-vindo ao clube!"


def test_message_sent_while_recipient_is_offline_is_kept(app):
    cesar = user_client(app, "cesar")
    send_as_user(cesar, "Deixei recado")
    # Monika entra depois, num cliente novo, e ainda encontra a mensagem não lida.
    monika = monika_client(app)
    assert fetch(monika, "/api/monika/conversations")["unread_total"] == 1

    send_as_monika(monika, user_id(app, "cesar"), "Recado recebido")
    # César volta em outro dispositivo.
    again = app.test_client()
    login(again, "cesar", "segredo!1")
    thread = fetch(again, "/api/chat/messages")
    assert thread["messages"][-1]["text"] == "Recado recebido"
    assert thread["messages"][-1]["unread"] is True


def test_read_status_flow(app):
    cesar = user_client(app, "cesar")
    send_as_user(cesar, "Primeira")
    monika = monika_client(app)
    uid = user_id(app, "cesar")

    # Antes de a Monika abrir a conversa, a mensagem de César não está lida.
    assert fetch(cesar, "/api/chat/messages")["peer_read_up_to"] == 0

    fetch(monika, f"/api/monika/conversations/{uid}/messages")  # abrir marca como lida
    assert fetch(monika, "/api/monika/conversations")["unread_total"] == 0
    thread = fetch(cesar, "/api/chat/messages")
    assert thread["peer_read_up_to"] == thread["messages"][0]["id"]

    # E a resposta da Monika fica não lida até César abrir.
    send_as_monika(monika, uid, "Resposta")
    first = fetch(cesar, "/api/chat/messages")
    assert first["messages"][-1]["unread"] is True
    second = fetch(cesar, "/api/chat/messages")
    assert second["messages"][-1]["unread"] is False


def test_polling_returns_only_newer_messages(app):
    cesar = user_client(app, "cesar")
    send_as_user(cesar, "um")
    first = fetch(cesar, "/api/chat/messages")
    last_id = first["messages"][-1]["id"]
    assert fetch(cesar, f"/api/chat/messages?after={last_id}")["messages"] == []
    send_as_user(cesar, "dois")
    newer = fetch(cesar, f"/api/chat/messages?after={last_id}")
    assert [m["text"] for m in newer["messages"]] == ["dois"]


def test_older_pages(app, monkeypatch):
    from app.services import messages
    monkeypatch.setattr(messages, "PAGE_SIZE", 3)
    cesar = user_client(app, "cesar")
    for n in range(7):
        send_as_user(cesar, f"m{n}")
    latest = fetch(cesar, "/api/chat/messages")
    assert [m["text"] for m in latest["messages"]] == ["m4", "m5", "m6"]
    assert latest["has_more"] is True
    older = fetch(cesar, f"/api/chat/messages?before={latest['messages'][0]['id']}")
    assert [m["text"] for m in older["messages"]] == ["m1", "m2", "m3"]
    assert fetch(cesar, f"/api/chat/messages?before={older['messages'][0]['id']}")["has_more"] is False


def test_conversations_are_isolated(app):
    ana = user_client(app, "ana")
    bia = user_client(app, "bia")
    send_as_user(ana, "segredo da ana")
    send_as_user(bia, "segredo da bia")
    monika = monika_client(app)
    send_as_monika(monika, user_id(app, "ana"), "para a ana")

    assert [m["text"] for m in fetch(ana, "/api/chat/messages")["messages"]] == ["segredo da ana", "para a ana"]
    assert [m["text"] for m in fetch(bia, "/api/chat/messages")["messages"]] == ["segredo da bia"]


def test_users_cannot_pick_another_conversation(app):
    ana = user_client(app, "ana")
    bia = user_client(app, "bia")
    send_as_user(ana, "só para a ana")
    ana_id = user_id(app, "ana")
    # Parâmetros de identificação enviados pelo cliente são ignorados.
    for query in (f"?user_id={ana_id}", f"?conversation_id=1", f"?uid={ana_id}&after=0"):
        assert fetch(bia, "/api/chat/messages" + query)["messages"] == []
    # E as rotas de Monika com id de outro usuário são proibidas para quem não é Monika.
    assert bia.get(f"/api/monika/conversations/{ana_id}/messages").status_code == 403


def test_messages_survive_new_logins_and_are_stored_only_encrypted(app, config):
    cesar = user_client(app, "cesar")
    send_as_user(cesar, "texto confidencial 123")
    import sqlite3
    raw = sqlite3.connect(config["DB_PATH"]).execute("SELECT ciphertext FROM messages").fetchone()[0]
    assert b"confidencial" not in raw
    # Nem no arquivo do banco, nem no WAL, o texto aparece em claro.
    for suffix in ("", "-wal"):
        path = config["DB_PATH"] + suffix
        if Path(path).exists():
            assert b"texto confidencial" not in Path(path).read_bytes()


def test_message_validation(app):
    cesar = user_client(app, "cesar")
    assert send_as_user(cesar, "").status_code == 400
    assert send_as_user(cesar, "   \n ").status_code == 400
    assert send_as_user(cesar, "x" * 2001).status_code == 400
    assert send_as_user(cesar, 123).status_code == 400
    assert send_as_user(cesar, "x" * 2000).status_code == 201
