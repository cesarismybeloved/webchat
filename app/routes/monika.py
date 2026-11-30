"""Painel da conta Monika.

Tudo aqui exige a sessão da conta Monika (checada no servidor). O id do usuário
na URL só escolhe qual conversa abrir; ele não concede permissão nenhuma.
Toda mensagem enviada daqui é escrita à mão por quem está logado.
"""
from flask import Blueprint, current_app, g, jsonify, render_template, request

from app.database.db import get_db
from app.routes.chat import int_arg
from app.security import ratelimit
from app.security.access import require_monika
from app.security.validation import ValidationError, clean_caption, clean_message
from app.services import images, messages

bp = Blueprint("monika", __name__)


def _conversation_or_404(user_id):
    conversation = messages.conversation_for_user(get_db(), user_id)
    if conversation is None:
        return None, (jsonify(error="Conversa não encontrada."), 404)
    return conversation, None


@bp.get("/monika")
@require_monika
def panel():
    return render_template("monika.html")


@bp.get("/api/monika/conversations")
@require_monika
def conversations():
    items = messages.list_conversations(get_db(), current_app.extensions["monika_vault"])
    return jsonify(conversations=items, unread_total=sum(i["unread"] for i in items))


@bp.get("/api/monika/conversations/<int:user_id>/messages")
@require_monika
def list_messages(user_id):
    conversation, error = _conversation_or_404(user_id)
    if error:
        return error
    payload = messages.fetch_messages(
        get_db(), current_app.extensions["monika_vault"], conversation, g.user["id"],
        after=int_arg("after"), before=int_arg("before"),
    )
    return jsonify(payload)


@bp.post("/api/monika/conversations/<int:user_id>/messages")
@require_monika
def send_message(user_id):
    config = current_app.config
    db = get_db()
    conversation, error = _conversation_or_404(user_id)
    if error:
        return error

    body = request.get_json(silent=True)
    try:
        if not isinstance(body, dict):
            raise ValidationError("Mensagem inválida.")
        text = clean_message(body.get("text"), config["MAX_MESSAGE_LENGTH"])
    except ValidationError as exc:
        return jsonify(error=str(exc)), 400

    if not ratelimit.allow(db, f"send:{g.user['id']}", config["MONIKA_SEND_LIMIT"], config["SEND_WINDOW"]):
        return jsonify(error="Muitas mensagens em pouco tempo. Aguarde um instante."), 429

    message_id, created_at = messages.add_message(
        db, current_app.extensions["monika_vault"], conversation, g.user["id"], text
    )
    return jsonify(message={
        "id": message_id, "mine": True, "text": text,
        "created_at": created_at, "unread": False, "corrupted": False,
    }), 201


@bp.post("/api/monika/conversations/<int:user_id>/images")
@require_monika
def send_image(user_id):
    """Imagens da Monika não têm cooldown nem cota."""
    config = current_app.config
    db = get_db()
    conversation, error = _conversation_or_404(user_id)
    if error:
        return error
    try:
        data, mime = images.read_upload(request.files.get("image"), config["IMAGE_MAX_BYTES"])
        caption = clean_caption(request.form.get("text"), config["MAX_MESSAGE_LENGTH"])
    except ValidationError as exc:
        return jsonify(error=str(exc)), 400

    if not ratelimit.allow(db, f"send:{g.user['id']}", config["MONIKA_SEND_LIMIT"], config["SEND_WINDOW"]):
        return jsonify(error="Muitas mensagens em pouco tempo. Aguarde um instante."), 429

    message_id, created_at = messages.add_image_message(
        db, current_app.extensions["monika_vault"], conversation, g.user["id"], data, mime, caption,
    )
    attachment_id = db.execute("SELECT id FROM attachments WHERE message_id = ?", (message_id,)).fetchone()["id"]
    return jsonify(message={
        "id": message_id, "mine": True, "text": caption,
        "image": {"url": f"/api/attachments/{attachment_id}"},
        "created_at": created_at, "unread": False, "corrupted": False,
    }), 201
