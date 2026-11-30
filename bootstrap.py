"""Verificações de inicialização: dependências e diretórios."""
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# Nome do pacote no pip -> nome do módulo importável (quando diferem).
IMPORT_NAMES = {"flask": "flask", "cryptography": "cryptography", "gunicorn": "gunicorn"}


def read_requirements(path=ROOT / "requirements.txt"):
    requirements = []
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.split("#")[0].strip()
        if line and not line.startswith("-"):
            requirements.append(line)
    return requirements


def _package_name(requirement):
    return re.split(r"[<>=!~\[; ]", requirement, maxsplit=1)[0].lower()


def missing_requirements():
    """Lista as linhas do requirements.txt cujo módulo não pode ser importado.

    Só confere a presença do pacote, não a versão.
    """
    missing = []
    for requirement in read_requirements():
        name = _package_name(requirement)
        module = IMPORT_NAMES.get(name, name.replace("-", "_"))
        if importlib.util.find_spec(module) is None:
            missing.append(requirement)
    return missing


def ensure_dependencies(auto_install=True):
    """Instala com pip o que estiver faltando e devolve o que continua faltando."""
    missing = missing_requirements()
    if missing and auto_install:
        print(f"[monika] Instalando dependências ausentes: {', '.join(missing)}")
        result = subprocess.run([sys.executable, "-m", "pip", "install", *missing])
        if result.returncode != 0:
            print("[monika] O pip não conseguiu instalar (verifique a rede ou o acesso ao PyPI).")
        missing = missing_requirements()
    return missing


def ensure_directories(*directories):
    for directory in directories:
        Path(directory).mkdir(parents=True, exist_ok=True)
