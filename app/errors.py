"""Tratamento de erros: nunca expõe stack trace ao usuário."""
from flask import current_app, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

MESSAGES = {
    400: "Requisição inválida.",
    403: "Acesso negado. Se a página ficou aberta por muito tempo, recarregue e tente de novo.",
    404: "Não encontramos o que você procurava.",
    405: "Método não permitido.",
    413: "O conteúdo enviado é grande demais.",
    429: "Muitas tentativas. Aguarde um pouco e tente de novo.",
}


def _respond(status, message):
    if request.path.startswith("/api/"):
        return jsonify(error=message), status
    return render_template("error.html", status=status, message=message), status


def _http_error(exc):
    return _respond(exc.code, MESSAGES.get(exc.code, "Algo deu errado."))


def _unexpected_error(exc):
    current_app.logger.exception("Erro inesperado em %s %s", request.method, request.path)
    return _respond(500, "Algo deu errado do nosso lado. Tente novamente em instantes.")


def init_app(app):
    app.register_error_handler(HTTPException, _http_error)
    app.register_error_handler(Exception, _unexpected_error)
