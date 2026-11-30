#!/usr/bin/env python3
"""Ponto de entrada: confere o ambiente e sobe a aplicação na porta 2401.

    python run.py                 # produção (Gunicorn)
    python run.py --dev           # servidor do Flask, sem Gunicorn
    python run.py --gen-secrets   # imprime SECRET_KEY e MONIKA_MASTER_KEY novas

Com MONIKA_DOMAIN definido, o Caddy é baixado e iniciado automaticamente para
servir HTTPS (certificado Let's Encrypt) na frente do aplicativo.
"""
import argparse
import base64
import os
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

from bootstrap import ensure_dependencies, ensure_directories  # noqa: E402


def print_new_secrets():
    master = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
    print(f"SECRET_KEY={secrets.token_urlsafe(48)}")
    print(f"MONIKA_MASTER_KEY={master}")
    print("\nGuarde a MONIKA_MASTER_KEY em local seguro: sem ela, as mensagens já gravadas não podem ser lidas.")


def start_https(config):
    """Inicia o Caddy se houver domínio configurado. Devolve o processo ou None."""
    if not config["DOMAIN"]:
        return None
    from https_proxy import HttpsError, start_caddy
    try:
        return start_caddy(config)
    except HttpsError as exc:
        sys.exit(f"[monika] HTTPS não iniciado: {exc}")


def run_gunicorn(config, proxy):
    from supervisor import supervise
    host, port = config["BIND_HOST"], config["PORT"]
    print(f"[monika] Iniciando Gunicorn em {host}:{port}")
    server = subprocess.Popen([
        sys.executable, "-m", "gunicorn",
        "--bind", f"{host}:{port}",
        "--workers", str(config["WORKERS"]),
        "--threads", str(config["THREADS"]),
        "--timeout", "30",
        "--access-logfile", "-",
        "wsgi:app",
    ])
    processes = {"Gunicorn": server}
    if proxy is not None:
        processes["Caddy"] = proxy
    return supervise(processes)


def run_flask_dev(app, config, proxy):
    import signal
    from supervisor import terminate
    host, port = config["BIND_HOST"], config["PORT"]
    print(f"[monika] Servidor de desenvolvimento do Flask em {host}:{port} (não use em produção)")
    # SIGTERM vira SystemExit para o `finally` abaixo derrubar o Caddy junto.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        app.run(host=host, port=port, threaded=True)
    finally:
        terminate(proxy)


def main():
    parser = argparse.ArgumentParser(description="Servidor do Monika")
    parser.add_argument("--gen-secrets", action="store_true", help="gera chaves novas e sai")
    parser.add_argument("--dev", action="store_true", help="usa o servidor do Flask em vez do Gunicorn")
    args = parser.parse_args()

    if args.gen_secrets:
        print_new_secrets()
        return

    # 1 e 2: dependências
    still_missing = ensure_dependencies(os.environ.get("MONIKA_AUTO_INSTALL", "1") != "0")
    fatal = [m for m in still_missing if not m.lower().startswith("gunicorn")]
    if fatal:
        sys.exit(f"[monika] Dependências ausentes: {', '.join(fatal)}")
    gunicorn_available = not still_missing

    # 6: variáveis de ambiente
    from config import ConfigError, load_config, load_env_file

    load_env_file()
    try:
        config = load_config()
    except ConfigError as exc:
        sys.exit(f"[monika] Configuração inválida:\n{exc}")

    # 3, 4 e 5: diretórios, banco, migrações e conta Monika
    ensure_directories(Path(config["DB_PATH"]).parent)
    from app import create_app

    app = create_app(config)

    production = config["ENV"] == "production"
    use_gunicorn = gunicorn_available and not args.dev
    if not use_gunicorn and production:
        sys.exit("[monika] O Gunicorn é obrigatório em produção e não está instalado.")

    # 7: HTTPS (opcional) e servidor
    proxy = start_https(config)
    if use_gunicorn:
        sys.exit(run_gunicorn(config, proxy))
    run_flask_dev(app, config, proxy)


if __name__ == "__main__":
    main()
