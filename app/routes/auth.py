"""Tela inicial, cadastro, login e logout."""
from flask import Blueprint, current_app, g, redirect, render_template, request, url_for

from app.database.db import get_db
from app.security import ratelimit
from app.security.sessions import end_session, start_session
from app.security.validation import password_errors, username_errors, username_key
from app.services.users import UsernameTaken, authenticate, create_user

bp = Blueprint("auth", __name__)

LOGIN_FAILED = "Nome de usuário ou senha incorretos."


def client_ip():
    # Com ProxyFix ativo, remote_addr já é o IP do cliente real.
    return request.remote_addr or "desconhecido"


def home_for(user):
    return url_for("monika.panel") if user["is_monika"] else url_for("chat.page")


@bp.get("/")
def index():
    if g.user:
        return redirect(home_for(g.user))
    return render_template("index.html")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(home_for(g.user))
    if request.method == "GET":
        return render_template("login.html")

    db = get_db()
    config = current_app.config
    username = request.form.get("username", "").strip()[:64]
    password = request.form.get("password", "")[:256]
    user_key = f"login:{client_ip()}:{username_key(username)}"
    ip_key = f"login:{client_ip()}"

    if (ratelimit.blocked(db, user_key, config["LOGIN_USER_LIMIT"], config["LOGIN_WINDOW"])
            or ratelimit.blocked(db, ip_key, config["LOGIN_IP_LIMIT"], config["LOGIN_WINDOW"])):
        return render_template(
            "login.html", username=username,
            errors=["Muitas tentativas de entrada. Aguarde alguns minutos e tente de novo."],
        ), 429

    user = authenticate(db, username, password)
    if user is None:
        ratelimit.record(db, user_key)
        ratelimit.record(db, ip_key)
        return render_template("login.html", username=username, errors=[LOGIN_FAILED]), 401

    ratelimit.clear(db, user_key)
    start_session(db, user["id"])
    return redirect(home_for(user))


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(home_for(g.user))
    if request.method == "GET":
        return render_template("register.html", start_step="form")

    db = get_db()
    config = current_app.config
    if not ratelimit.allow(db, f"register:{client_ip()}", config["REGISTER_LIMIT"], config["REGISTER_WINDOW"]):
        return render_template(
            "register.html", errors=["Muitos cadastros a partir desta conexão. Tente de novo mais tarde."],
        ), 429

    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    accepted = request.form.get("accept_terms") in ("on", "1", "true")
    errors = username_errors(username) + password_errors(password)
    if errors:
        return render_template("register.html", username=username, errors=errors, start_step="form"), 400
    if not accepted:
        return render_template(
            "register.html", username=username, start_step="terms",
            errors=["Leia os Termos e marque a caixa para concluir o cadastro."],
        ), 400

    try:
        user_id = create_user(
            db, current_app.extensions["monika_vault"], username, password, config["TERMS_VERSION"],
        )
    except UsernameTaken:
        return render_template(
            "register.html", username=username, start_step="form",
            errors=["Esse nome de usuário já está em uso."],
        ), 409

    start_session(db, user_id)
    return redirect(url_for("chat.page"))


@bp.get("/termos")
def terms():
    return render_template("terms.html")


@bp.post("/logout")
def logout():
    end_session(get_db())
    return redirect(url_for("auth.index"))
