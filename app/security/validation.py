"""Validação de entradas. As mesmas regras existem no JavaScript, mas valem estas."""
import re
import unicodedata

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,24}$")
RESERVED_USERNAMES = {"monika"}
PASSWORD_MIN = 6
PASSWORD_MAX = 128


class ValidationError(ValueError):
    """Entrada inválida, com mensagem amigável para o usuário."""


def username_key(username):
    """Forma normalizada usada para unicidade e para o nome reservado."""
    return unicodedata.normalize("NFKC", username).strip().casefold()


def username_errors(username):
    errors = []
    if not USERNAME_RE.match(username):
        errors.append("O nome de usuário deve ter de 3 a 24 caracteres: letras, números, ponto, hífen ou sublinhado.")
    elif username_key(username) in RESERVED_USERNAMES:
        errors.append("Esse nome é reservado. Escolha outro.")
    return errors


def password_errors(password):
    errors = []
    if len(password) < PASSWORD_MIN:
        errors.append(f"A senha precisa ter pelo menos {PASSWORD_MIN} caracteres.")
    if len(password) > PASSWORD_MAX:
        errors.append(f"A senha pode ter no máximo {PASSWORD_MAX} caracteres.")
    if not any(not ch.isalnum() and not ch.isspace() for ch in password):
        errors.append("A senha precisa ter pelo menos um caractere especial (por exemplo ! @ # $ ?).")
    return errors


def clean_message(value, max_length):
    """Normaliza o texto de uma mensagem e confere o tamanho."""
    if not isinstance(value, str):
        raise ValidationError("Mensagem inválida.")
    text = value.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    text = "".join(ch for ch in text if ch == "\n" or unicodedata.category(ch) != "Cc").strip()
    if not text:
        raise ValidationError("Escreva alguma coisa antes de enviar.")
    if len(text) > max_length:
        raise ValidationError(f"Mensagem longa demais (máximo de {max_length} caracteres).")
    return text


def detect_image(data):
    """Identifica o formato pelos primeiros bytes. A extensão enviada pelo cliente não conta."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def clean_caption(value, max_length):
    """Legenda de imagem: opcional. Vazia devolve string vazia."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return ""
    return clean_message(value, max_length)
