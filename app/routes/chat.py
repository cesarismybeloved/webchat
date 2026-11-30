"""Conversa do usuário comum com a Monika.

Nenhuma rota recebe id de usuário ou de conversa: a conversa é sempre a da sessão.
"""
from flask import Blueprint, Response, current_app, g, jsonify, render_template, request

from app.database.db import get_db
from app.security import ratelimit
from app.security.access import require_user
from app.security.validation import ValidationError, clean_caption, clean_message
from app.services import images, messages
from app.services.messages import ImageRefused

bp = Blueprint("chat", __name__)
REFUSED = "Não foi possível enviar a imagem agora. Tente de novo mais tarde."


def int_arg(name):
    value = request.args.get(name, type=int)
    return None if value is None else max(value, 0)


@bp.get("/chat")
@require_user
def page():
    return render_template("chat.html")


@bp.get("/api/chat/messages")
@require_user
def list_messages():
    db = get_db()
    conversation = messages.conversation_for_user(db, g.user["id"])
    payload = messages.fetch_messages(
        db, current_app.extensions["monika_vault"], conversation, g.user["id"],
        after=int_arg("after"), before=int_arg("before"),
    )
    return jsonify(payload)


@bp.post("/api/chat/messages")
@require_user
def send_message():
    config = current_app.config
    db = get_db()
    body = request.get_json(silent=True)
    try:
        if not isinstance(body, dict):
            raise ValidationError("Mensagem inválida.")
        text = clean_message(body.get("text"), config["MAX_MESSAGE_LENGTH"])
    except ValidationError as exc:
        return jsonify(error=str(exc)), 400

    if not ratelimit.allow(db, f"send:{g.user['id']}", config["SEND_LIMIT"], config["SEND_WINDOW"]):
        return jsonify(error="Você está enviando mensagens rápido demais. Aguarde um instante."), 429

    conversation = messages.conversation_for_user(db, g.user["id"])
    message_id, created_at = messages.add_message(
        db, current_app.extensions["monika_vault"], conversation, g.user["id"], text
    )
    return jsonify(message={
        "id": message_id, "mine": True, "text": text, "image": None,
        "created_at": created_at, "unread": False, "corrupted": False,
    }), 201


@bp.post("/api/chat/images")
@require_user
def send_image():
    config = current_app.config
    db = get_db()
    try:
        data, mime = images.read_upload(request.files.get("image"), config["IMAGE_MAX_BYTES"])
        caption = clean_caption(request.form.get("text"), config["MAX_MESSAGE_LENGTH"])
    except ValidationError as exc:
        return jsonify(error=str(exc)), 400

    if not ratelimit.allow(db, f"send:{g.user['id']}", config["SEND_LIMIT"], config["SEND_WINDOW"]):
        return jsonify(error=REFUSED), 429

    conversation = messages.conversation_for_user(db, g.user["id"])
    try:
        message_id, created_at = messages.add_image_message(
            db, current_app.extensions["monika_vault"], conversation, g.user["id"], data, mime, caption,
            cooldown=config["IMAGE_COOLDOWN"], daily_limit=config["IMAGE_DAILY_LIMIT"],
        )
    except ImageRefused:
        return jsonify(error=REFUSED), 429

    attachment_id = db.execute("SELECT id FROM attachments WHERE message_id = ?", (message_id,)).fetchone()["id"]
    return jsonify(message={
        "id": message_id, "mine": True, "text": caption,
        "image": {"url": f"/api/attachments/{attachment_id}"},
        "created_at": created_at, "unread": False, "corrupted": False,
    }), 201


@bp.get("/api/attachments/<int:attachment_id>")
def attachment(attachment_id):
    if g.user is None:
        return jsonify(error="Entre na sua conta para continuar."), 401
    found = messages.open_attachment(get_db(), current_app.extensions["monika_vault"], attachment_id, g.user)
    if found is None:
        return jsonify(error="Não encontramos o que você procurava."), 404
    data, mime = found
    response = Response(data, mimetype=mime)
    response.headers["Content-Disposition"] = "inline"
    return response
