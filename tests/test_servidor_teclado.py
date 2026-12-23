"""Serviço não tem teclado: ffmpeg filho não pode entrar em modo
interativo e ficar parado esperando tecla no meio do render."""
import subprocess
import sys


def test_stdin_do_servidor_vai_para_o_vao():
    codigo = (
        "import sys\n"
        "from novo import servidor\n"
        "servidor._sem_teclado()\n"
        "print(repr(sys.stdin.read()))\n"
    )
    r = subprocess.run([sys.executable, "-c", codigo], input="tecla\n",
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "''"
