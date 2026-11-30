"""HTTPS automático: baixa o Caddy, gera o Caddyfile e inicia o proxy.

O Caddy emite e renova o certificado Let's Encrypt sozinho para o domínio
configurado em MONIKA_DOMAIN. Tudo (binário, Caddyfile e certificados) fica
dentro da pasta do banco, que é a pasta persistente da hospedagem.
"""
import os
import platform
import re
import shutil
import stat
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

DOWNLOAD_URL = "https://caddyserver.com/api/download?os={os}&arch={arch}{extra}"
MIN_BINARY_SIZE = 5 * 1024 * 1024  # o Caddy tem dezenas de MB; menos que isso é página de erro
DOMAIN_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
EMAIL_RE = re.compile(r"^[^@\s{}]+@[^@\s{}]+\.[^@\s{}]+$")


class HttpsError(RuntimeError):
    """Não foi possível preparar ou iniciar o HTTPS."""


def validate_domain(domain):
    """Devolve o domínio normalizado ou levanta HttpsError.

    A validação rígida também impede que o valor injete diretivas no Caddyfile.
    """
    value = domain.strip().lower().rstrip(".")
    if not DOMAIN_RE.match(value):
        raise HttpsError(
            f"MONIKA_DOMAIN inválido: {domain!r}. Use só o nome, por exemplo "
            "monika.duckdns.org (sem http://, porta ou barras)."
        )
    return value


def validate_email(email):
    value = email.strip()
    if value and not EMAIL_RE.match(value):
        raise HttpsError(f"MONIKA_HTTPS_EMAIL inválido: {email!r}.")
    return value


def platform_target(system=None, machine=None):
    """Traduz o sistema atual para os nomes usados pelo download do Caddy."""
    system = (system or platform.system()).lower()
    machine = (machine or platform.machine()).lower()
    os_names = {"linux": "linux", "darwin": "darwin", "windows": "windows"}
    arch_names = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}
    if system not in os_names:
        raise HttpsError(f"Sistema {system!r} sem download automático do Caddy. Use MONIKA_CADDY_PATH.")
    if machine in arch_names:
        return os_names[system], arch_names[machine], ""
    if machine.startswith("armv7") or machine == "armv6l":
        return os_names[system], "arm", "&arm=7"
    raise HttpsError(f"Arquitetura {machine!r} sem download automático do Caddy. Use MONIKA_CADDY_PATH.")


def build_caddyfile(domain, upstream_port, email=""):
    lines = []
    if email:
        lines += ["{", f"    email {email}", "}", ""]
    lines += [
        f"{domain} {{",
        "    encode gzip",
        f"    reverse_proxy 127.0.0.1:{int(upstream_port)}",
        "}",
        "",
    ]
    return "\n".join(lines)


def caddy_version(binary):
    """Roda `caddy version`. Devolve o texto ou None se o binário não funcionar."""
    try:
        result = subprocess.run([str(binary), "version"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else None


def download_caddy(destination):
    """Baixa o binário do Caddy para `destination` (substituição atômica)."""
    os_name, arch, extra = platform_target()
    url = DOWNLOAD_URL.format(os=os_name, arch=arch, extra=extra)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    print(f"[monika] Baixando o Caddy ({os_name}/{arch})...")

    handle, temp_name = tempfile.mkstemp(dir=destination.parent, prefix="caddy-download-")
    try:
        with os.fdopen(handle, "wb") as out, urllib.request.urlopen(url, timeout=60) as response:
            shutil.copyfileobj(response, out)
        if Path(temp_name).stat().st_size < MIN_BINARY_SIZE:
            raise HttpsError("O arquivo baixado é pequeno demais para ser o Caddy.")
        os.chmod(temp_name, os.stat(temp_name).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        if caddy_version(temp_name) is None:
            raise HttpsError("O arquivo baixado não executou como Caddy.")
        os.replace(temp_name, destination)
    except (urllib.error.URLError, OSError) as exc:
        raise HttpsError(
            f"Não foi possível baixar o Caddy ({exc}). Baixe o binário manualmente em "
            "https://caddyserver.com/download e aponte MONIKA_CADDY_PATH para ele."
        )
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
    return destination


def ensure_caddy(caddy_dir, custom_path=""):
    """Devolve o caminho de um Caddy funcional, baixando se for preciso."""
    if custom_path:
        if caddy_version(custom_path) is None:
            raise HttpsError(f"MONIKA_CADDY_PATH ({custom_path}) não é um Caddy executável.")
        return Path(custom_path)

    found = shutil.which("caddy")
    if found and caddy_version(found):
        return Path(found)

    name = "caddy.exe" if platform.system().lower() == "windows" else "caddy"
    local = Path(caddy_dir) / name
    if local.is_file() and caddy_version(local):
        return local
    return download_caddy(local)


def start_caddy(config):
    """Prepara os arquivos e inicia o Caddy. Devolve o processo (subprocess.Popen)."""
    domain = validate_domain(config["DOMAIN"])
    email = validate_email(config.get("HTTPS_EMAIL", ""))
    caddy_dir = Path(config["DB_PATH"]).resolve().parent / "caddy"
    caddy_dir.mkdir(parents=True, exist_ok=True)

    binary = ensure_caddy(caddy_dir, config.get("CADDY_PATH", ""))
    caddyfile = caddy_dir / "Caddyfile"
    caddyfile.write_text(build_caddyfile(domain, config["PORT"], email), encoding="utf-8")

    # Certificados e estado do Caddy ficam na pasta persistente.
    env = dict(os.environ)
    env["XDG_DATA_HOME"] = str(caddy_dir / "data")
    env["XDG_CONFIG_HOME"] = str(caddy_dir / "config")
    env["APPDATA"] = str(caddy_dir / "config")

    print(f"[monika] Iniciando HTTPS em https://{domain} (Caddy: {caddy_version(binary)})")
    print("[monika] O certificado é emitido na primeira visita; as portas 80 e 443 precisam estar livres e abertas.")
    return subprocess.Popen(
        [str(binary), "run", "--config", str(caddyfile), "--adapter", "caddyfile"],
        env=env, cwd=caddy_dir,
    )
