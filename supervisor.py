"""Mantém os processos filhos (servidor e proxy HTTPS) vivos ou derruba tudo junto."""
import signal
import subprocess
import time


def terminate(process, grace=10):
    """Pede para o processo encerrar e, se ele não obedecer, força."""
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def supervise(processes):
    """Espera até um dos processos terminar (ou Ctrl+C/SIGTERM) e encerra os demais.

    `processes` é um dicionário {nome: Popen}. Devolve o código de saída do programa.
    """
    def stop(_signum, _frame):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    try:
        while True:
            for name, process in processes.items():
                code = process.poll()
                if code is not None:
                    print(f"[monika] {name} encerrou (código {code}). Finalizando os demais processos.")
                    return code or 1
            time.sleep(1)
    except (KeyboardInterrupt, SystemExit):
        return 0
    finally:
        for process in processes.values():
            terminate(process)
