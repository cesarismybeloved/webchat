"""Leitura de imagens enviadas pelo formulário. Os limites de envio ficam em messages."""
from app.security.validation import ValidationError, detect_image


def read_upload(upload, max_bytes):
    """Devolve (bytes, mime) ou levanta ValidationError com uma mensagem para o usuário."""
    if upload is None or not upload.filename:
        raise ValidationError("Escolha uma imagem para enviar.")
    data = upload.read(max_bytes + 1)
    if not data:
        raise ValidationError("Escolha uma imagem para enviar.")
    if len(data) > max_bytes:
        raise ValidationError(f"Essa imagem é grande demais (máximo de {max_bytes // (1024 * 1024)} MB).")
    mime = detect_image(data)
    if mime is None:
        raise ValidationError("Use uma imagem PNG, JPEG, WebP ou GIF.")
    return data, mime
