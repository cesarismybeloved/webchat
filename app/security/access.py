"""Decoradores de controle de acesso. A decisão vem sempre da sessão no servidor."""
from functools import wraps

from flask import g, jsonify, redirect, render_template, request, url_for


def _is_api():
    return request.path.startswith("/api/")


def _unauthenticated():
    if _is_api():
        return jsonify(error="Entre na sua conta para continuar."), 401
    return redirect(url_for("auth.login"))


def _forbidden():
    if _is_api():
        return jsonify(error="Acesso negado."), 403
    return render_template("error.html", status=403, message="Acesso negado."), 403


def require_user(view):
    """Só usuários comuns. A conta Monika é mandada para o painel dela."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            return _unauthenticated()
        if g.user["is_monika"]:
            if _is_api():
                return _forbidden()
            return redirect(url_for("monika.panel"))
        return view(*args, **kwargs)
    return wrapper


def require_monika(view):
    """Só a conta Monika."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            return _unauthenticated()
        if not g.user["is_monika"]:
            return _forbidden()
        return view(*args, **kwargs)
    return wrapper
