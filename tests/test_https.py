import io
import os
import stat
import sys

import pytest

import https_proxy
from config import ConfigError, load_config
from https_proxy import HttpsError, build_caddyfile, platform_target, validate_domain
from supervisor import supervise, terminate

VALID_ENV = {
    "SECRET_KEY": "s" * 40,
    "MONIKA_MASTER_KEY": "A" * 43,
    "MONIKA_PASS": "uma-senha!",
    "MONIKA_DB_PATH": "/var/lib/monika/monika.db",
}


@pytest.mark.parametrize("domain", ["monika.duckdns.org", "Monika.DuckDNS.org.", "a-b.exemplo.com.br"])
def test_valid_domains(domain):
    assert validate_domain(domain) == domain.lower().rstrip(".")


@pytest.mark.parametrize("domain", [
    "", "localhost", "http://monika.duckdns.org", "monika.duckdns.org:443",
    "monika.duckdns.org/x", "1.2.3.4", "x.com {\n  respond 200\n}", "a b.com", "-x.com",
])
def test_invalid_domains_are_refused(domain):
    with pytest.raises(HttpsError):
        validate_domain(domain)


def test_caddyfile_contents():
    text = build_caddyfile("monika.duckdns.org", 2401, "eu@exemplo.com")
    assert "email eu@exemplo.com" in text
    assert "monika.duckdns.org {" in text
    assert "reverse_proxy 127.0.0.1:2401" in text
    assert "email" not in build_caddyfile("monika.duckdns.org", 2401)


def test_config_without_domain_listens_on_all_interfaces():
    config = load_config(VALID_ENV)
    assert config["DOMAIN"] == "" and config["BIND_HOST"] == "0.0.0.0"


def test_config_with_domain_listens_only_on_localhost():
    config = load_config({**VALID_ENV, "MONIKA_DOMAIN": "Monika.DuckDNS.org"})
    assert config["DOMAIN"] == "monika.duckdns.org"
    assert config["BIND_HOST"] == "127.0.0.1"
    assert config["TRUSTED_PROXY_COUNT"] == 1


def test_config_bind_host_can_be_overridden():
    config = load_config({**VALID_ENV, "MONIKA_DOMAIN": "monika.duckdns.org", "MONIKA_BIND_HOST": "0.0.0.0"})
    assert config["BIND_HOST"] == "0.0.0.0"


def test_config_rejects_bad_domain_and_email():
    with pytest.raises(ConfigError, match="MONIKA_DOMAIN"):
        load_config({**VALID_ENV, "MONIKA_DOMAIN": "http://x.com"})
    with pytest.raises(ConfigError, match="MONIKA_HTTPS_EMAIL"):
        load_config({**VALID_ENV, "MONIKA_DOMAIN": "monika.duckdns.org", "MONIKA_HTTPS_EMAIL": "invalido"})


def test_platform_target():
    assert platform_target("Linux", "x86_64") == ("linux", "amd64", "")
    assert platform_target("Linux", "aarch64") == ("linux", "arm64", "")
    assert platform_target("Linux", "armv7l") == ("linux", "arm", "&arm=7")
    assert platform_target("Windows", "AMD64") == ("windows", "amd64", "")
    with pytest.raises(HttpsError):
        platform_target("Plan9", "x86_64")
    with pytest.raises(HttpsError):
        platform_target("Linux", "riscv64")


def fake_caddy(path, version_exit=0):
    """Cria um 'caddy' falso (script) que responde a `version` e fica rodando em `run`."""
    path.write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = "version" ]; then echo "v2.fake"; exit {version_exit}; fi\n'
        'if [ "$1" = "run" ]; then echo "$@" > "$(dirname "$0")/args.txt"; env > "$(dirname "$0")/env.txt"; exec sleep 30; fi\n'
    )
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def test_custom_caddy_path_is_validated(tmp_path):
    assert https_proxy.ensure_caddy(tmp_path, str(fake_caddy(tmp_path / "caddy"))) == tmp_path / "caddy"
    broken = fake_caddy(tmp_path / "broken", version_exit=1)
    with pytest.raises(HttpsError):
        https_proxy.ensure_caddy(tmp_path, str(broken))


def test_existing_local_binary_is_reused_without_download(tmp_path, monkeypatch):
    monkeypatch.setattr(https_proxy.shutil, "which", lambda _: None)
    monkeypatch.setattr(https_proxy, "download_caddy", lambda *_: pytest.fail("não deveria baixar"))
    local = fake_caddy(tmp_path / "caddy")
    assert https_proxy.ensure_caddy(tmp_path) == local


def test_missing_binary_triggers_download(tmp_path, monkeypatch):
    monkeypatch.setattr(https_proxy.shutil, "which", lambda _: None)
    calls = []
    monkeypatch.setattr(https_proxy, "download_caddy", lambda dest: calls.append(dest) or dest)
    assert https_proxy.ensure_caddy(tmp_path) == calls[0] == tmp_path / "caddy"


def test_download_success_makes_executable_binary(tmp_path, monkeypatch):
    script = b"#!/bin/sh\necho v2.fake\n" + b"#" * (https_proxy.MIN_BINARY_SIZE + 10)
    requested = []

    def fake_urlopen(url, timeout):
        requested.append(url)
        return io.BytesIO(script)

    monkeypatch.setattr(https_proxy.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(https_proxy, "platform_target", lambda: ("linux", "amd64", ""))
    target = https_proxy.download_caddy(tmp_path / "bin" / "caddy")
    assert target.is_file() and os.access(target, os.X_OK)
    assert requested == ["https://caddyserver.com/api/download?os=linux&arch=amd64"]
    assert [p.name for p in target.parent.iterdir()] == ["caddy"]  # sem arquivos temporários


def test_download_rejects_html_error_page_and_cleans_up(tmp_path, monkeypatch):
    monkeypatch.setattr(https_proxy.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(b"<html>erro</html>"))
    monkeypatch.setattr(https_proxy, "platform_target", lambda: ("linux", "amd64", ""))
    with pytest.raises(HttpsError, match="pequeno demais"):
        https_proxy.download_caddy(tmp_path / "caddy")
    assert list(tmp_path.iterdir()) == []


def test_download_network_failure_gives_actionable_message(tmp_path, monkeypatch):
    def refuse(url, timeout):
        raise https_proxy.urllib.error.URLError("sem rede")

    monkeypatch.setattr(https_proxy.urllib.request, "urlopen", refuse)
    monkeypatch.setattr(https_proxy, "platform_target", lambda: ("linux", "amd64", ""))
    with pytest.raises(HttpsError, match="MONIKA_CADDY_PATH"):
        https_proxy.download_caddy(tmp_path / "caddy")


def test_start_caddy_writes_config_and_keeps_state_in_data_dir(tmp_path):
    binary = fake_caddy(tmp_path / "mycaddy")
    config = {
        "DOMAIN": "monika.duckdns.org", "HTTPS_EMAIL": "eu@exemplo.com", "CADDY_PATH": str(binary),
        "DB_PATH": str(tmp_path / "data" / "monika.db"), "PORT": 2401,
    }
    process = https_proxy.start_caddy(config)
    try:
        caddy_dir = tmp_path / "data" / "caddy"
        caddyfile = (caddy_dir / "Caddyfile").read_text()
        assert "monika.duckdns.org {" in caddyfile and "127.0.0.1:2401" in caddyfile
        for _ in range(50):  # espera o script falso gravar os arquivos
            if (tmp_path / "args.txt").exists() and (tmp_path / "env.txt").exists():
                break
            import time; time.sleep(0.1)
        assert "run --config" in (tmp_path / "args.txt").read_text()
        env = (tmp_path / "env.txt").read_text()
        assert f"XDG_DATA_HOME={caddy_dir / 'data'}" in env
    finally:
        terminate(process)
    assert process.poll() is not None


def test_supervisor_stops_everything_when_one_process_dies():
    import subprocess
    long_running = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    short = subprocess.Popen([sys.executable, "-c", "raise SystemExit(3)"])
    code = supervise({"servidor": long_running, "proxy": short})
    assert code == 3
    assert long_running.poll() is not None  # foi derrubado junto
