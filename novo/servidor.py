"""Servidor do motor novo: /saude pro vigia e POST /produzir pro bot.

Um render por vez (trava única): ocupado responde alto na hora em
vez de enfileirar trabalho invisível. Chave CORTES_CHAVE igual nos
dois lados, como já era.
"""
import json
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import Config
from .produzir import Motor

_TRAVA = threading.Lock()
ESTADO = {"ocupado": False, "ultima_chave": "", "ultimo_erro": ""}


def servir():
    cfg = Config()
    motor = Motor(cfg)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _responder(self, status, corpo):
            dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)

        def do_GET(self):
            if self.path.startswith("/saude"):
                self._responder(200, {"ok": True, "novo": True, **ESTADO})
            else:
                self._responder(200, {"ok": True, "novo": True,
                                      "servico": "pracinha-novo motor"})

        def do_POST(self):
            if not self.path.startswith("/produzir"):
                self._responder(404, {"erro": "rota desconhecida"})
                return
            if cfg.cortes_chave and \
                    self.headers.get("X-Cortes-Chave") != cfg.cortes_chave:
                self._responder(403, {"erro": "chave do motor não confere"})
                return
            tamanho = int(self.headers.get("Content-Length") or 0)
            try:
                pedido = json.loads(self.rfile.read(tamanho).decode("utf-8"))
                vaga, chave, roteiro = (pedido["vaga"], pedido["chave"],
                                        pedido["roteiro"])
            except Exception as exc:
                self._responder(400, {"erro": f"pedido inválido: {exc}"})
                return
            if not _TRAVA.acquire(blocking=False):
                self._responder(409, {"erro": "motor ocupado, um render por vez"})
                return
            ESTADO.update(ocupado=True, ultima_chave=chave)
            try:
                episodio = motor.produzir(vaga, chave, roteiro)
                ESTADO.update(ultimo_erro="")
                self._responder(200, episodio)
            except Exception as exc:
                ESTADO.update(ultimo_erro=str(exc)[:300])
                print(f"[novo-motor] ERRO_ALTO {chave}: {exc}", flush=True)
                traceback.print_exc()
                self._responder(500, {"erro": str(exc)[:500]})
            finally:
                ESTADO.update(ocupado=False)
                _TRAVA.release()

    print(f"[novo-motor] de pé na porta {cfg.port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", cfg.port), Handler).serve_forever()
