"""Servidor do motor novo: /saude pro vigia e POST /produzir pro bot.

Um render por vez (trava única): ocupado responde alto na hora em
vez de enfileirar trabalho invisível. Chave CORTES_CHAVE igual nos
dois lados, como já era.
"""
import json
import os
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import erros, imagens
from .config import Config
from .produzir import Motor

_TRAVA = threading.Lock()
ESTADO = {"ocupado": False, "ultima_chave": "", "ultimo_erro": ""}
TETO_CORPO = 2 * 1024 * 1024

MANIFESTO = {
    "nome": "pracinha-motor",
    "versao": "1",
    "descricao": (
        "Os três motores do Pracinha. O Muse manda a requisição; baixar, "
        "cortar, narrar, montar e conferir rodam na máquina do cliente."
    ),
    "motores": {
        "pesquisa": {"ferramentas": ["pesquisar"]},
        "download_corte": {"ferramentas": ["baixar", "cortar"]},
        "audiovisual": {"ferramentas": ["editar"]},
    },
    "ferramentas": [
        {
            "nome": "pesquisar",
            "metodo": "POST",
            "rota": "/pesquisar",
            "entrada": {"roteiro": "objeto aprovado com tema, busca, termos e cenas"},
            "saida": {"candidatos": "lista de {identificador, titulo, licenca, pontos, url_item}"},
        },
        {
            "nome": "baixar",
            "metodo": "POST",
            "rota": "/baixar",
            "entrada": {"candidato": "item de /pesquisar", "roteiro": "mesmo roteiro"},
            "saida": {"identificador": "id", "licenca": "texto", "duracao_s": "número"},
        },
        {
            "nome": "cortar",
            "metodo": "POST",
            "rota": "/cortar",
            "entrada": {"identificador": "id baixado", "roteiro": "objeto",
                        "segundos": "50", "tamanho": "4", "maximo": "16"},
            "saida": {"clipes": "lista de {indice, url, inicio_s, duracao_s, visual}"},
        },
        {
            "nome": "imagem",
            "metodo": "POST",
            "rota": "/imagem",
            "entrada": {"prompt": "texto do que desenhar",
                        "assunto": "o assunto do vídeo (vem primeiro no quadro)",
                        "cena": "a frase da cena, para o quadro ter a ver",
                        "largura": "1080",
                        "altura": "1920", "seed": "opcional"},
            "saida": {"url": "URL pública da imagem (confere e usa direto)",
                      "arquivo": "caminho", "seed": "número",
                      "licenca": "texto"},
        },
        {
            "nome": "longo",
            "metodo": "POST",
            "rota": "/longo",
            "entrada": {"roteiro": "{titulo, tema?, descricao?, "
                        "cenas:[{fala, busca, termos?, visual?}]}",
                        "chave": "id do episódio", "serie": "texto"},
            "saida": {"youtube": "URL do vídeo", "video_id": "id",
                      "duracao_s": "número", "conferencia": "objeto"},
        },
        {
            "nome": "editar",
            "metodo": "POST",
            "rota": "/editar",
            "entrada": {"identificador": "id", "roteiro": "objeto",
                        "clipes": "lista de índices escolhidos", "serie": "texto",
                        "quando": "ISO", "chave": "id do episódio", "nome": "texto"},
            "saida": {"video": "URL", "capa": "URL", "conferencia": "objeto",
                      "duracao_s": "número", "legenda": "texto"},
        },
    ],
}


def _resumo(caminho: str) -> str:
    return (caminho or "/").partition("?")[0].rstrip("/") or "/"


def _sem_teclado() -> None:
    """Filho herda o stdin do pai: com TTY, ffmpeg entra em modo
    interativo e fica parado esperando tecla no meio do render."""
    try:
        os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
    except OSError:
        pass


def servir():
    _sem_teclado()
    cfg = Config()
    motor = Motor(cfg)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _responder(self, status, corpo):
            # Cliente que caiu no meio (deploy/timeout do bot) nao
            # transforma render pronto em erro: Broken pipe aqui e
            # so a resposta sem destinatario, o trabalho ja foi
            # feito e a trava solta no finally (28/12/2026).
            dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _autorizado(self) -> bool:
            if not cfg.cortes_chave:
                return True
            return self.headers.get("X-Cortes-Chave") == cfg.cortes_chave

        def _corpo(self) -> dict:
            tamanho = int(self.headers.get("Content-Length") or 0)
            if tamanho <= 0:
                return {}
            if tamanho > TETO_CORPO:
                raise ValueError(f"corpo maior que {TETO_CORPO} bytes")
            dados = json.loads(self.rfile.read(tamanho).decode("utf-8"))
            if not isinstance(dados, dict):
                raise ValueError("corpo precisa ser um objeto JSON")
            return dados

        def _executar(self, funcao, *args, chave: str = ""):
            if not _TRAVA.acquire(blocking=False):
                self._responder(409, {"erro": "motor ocupado, um render por vez"})
                return
            ESTADO.update(ocupado=True, ultima_chave=chave or ESTADO["ultima_chave"])
            try:
                resultado = funcao(*args)
                ESTADO.update(ultimo_erro="")
                self._responder(200, resultado)
            except erros.PedidoInvalido as exc:
                # Pedido errado é 422: a IA que comanda corrige o payload.
                # 500 faria ela achar que o motor quebrou e repetir igual.
                ESTADO.update(ultimo_erro=str(exc)[:300])
                print(f"[novo-motor] PEDIDO_INVALIDO {chave}: {exc}", flush=True)
                self._responder(422, exc.corpo())
            except erros.Pausado as exc:
                # Standby pedido pelo dono: não é falha. O render longo
                # gravou o checkpoint e soltou a trava; o mesmo pedido
                # retoma de onde parou.
                print(f"[novo-motor] PAUSADO {chave}: {exc}", flush=True)
                self._responder(200, exc.corpo())
            except Exception as exc:
                ESTADO.update(ultimo_erro=str(exc)[:300])
                print(f"[novo-motor] ERRO_ALTO {chave}: {exc}", flush=True)
                traceback.print_exc()
                self._responder(500, {"erro": str(exc)[:500]})
            finally:
                ESTADO.update(ocupado=False)
                _TRAVA.release()

        def do_GET(self):
            caminho = _resumo(self.path)
            if caminho == "/saude":
                self._responder(200, {"ok": True, "novo": True, **ESTADO})
            elif caminho in ("/ferramentas", "/muse/ferramentas"):
                self._responder(200, MANIFESTO)
            else:
                self._responder(200, {"ok": True, "novo": True,
                                      "servico": "pracinha-novo motor",
                                      "ferramentas": "/ferramentas"})

        def do_POST(self):
            caminho = _resumo(self.path)
            rotas = {"/produzir", "/pesquisar", "/baixar", "/cortar",
                     "/editar", "/imagem", "/longo", "/comercial",
                     "/pausar"}
            if caminho not in rotas:
                self._responder(404, {"erro": "rota desconhecida"})
                return
            if not self._autorizado():
                self._responder(403, {"erro": "chave do motor não confere"})
                return
            if caminho == "/pausar":
                # Não é render: arma a bandeira e responde na hora. O
                # render em curso termina a cena atual, grava o estado
                # e devolve a trava — a grade pode entrar.
                bandeira = Path(cfg.data_dir) / ".pausar-render"
                try:
                    bandeira.write_text("1", encoding="utf-8")
                except OSError as exc:
                    self._responder(500, {"erro": str(exc)[:200]})
                    return
                self._responder(200, {"ok": True, "pausando": True,
                                      "aviso": "o render termina a cena "
                                               "atual e entra em standby"})
                return
            try:
                pedido = self._corpo()
            except Exception as exc:
                self._responder(400, {"erro": f"pedido inválido: {exc}"})
                return

            if caminho == "/produzir":
                try:
                    vaga, chave, roteiro = (pedido["vaga"], pedido["chave"],
                                            pedido["roteiro"])
                except Exception as exc:
                    self._responder(400, {"erro": f"pedido inválido: {exc}"})
                    return
                self._executar(motor.produzir, vaga, chave, roteiro, chave=chave)
                return

            if caminho == "/pesquisar":
                self._executar(motor.pesquisar, pedido.get("roteiro") or {},
                               chave=str(pedido.get("chave") or "pesquisar"))
            elif caminho == "/baixar":
                self._executar(
                    motor.baixar,
                    pedido.get("candidato") or {},
                    pedido.get("roteiro") or {},
                    chave=str((pedido.get("candidato") or {}).get("identificador") or "baixar"),
                )
            elif caminho == "/cortar":
                self._executar(
                    motor.cortar,
                    str(pedido.get("identificador") or ""),
                    pedido.get("roteiro") or {},
                    int(pedido.get("segundos") or 50),
                    float(pedido.get("tamanho") or 4.0),
                    int(pedido.get("maximo") or 16),
                    chave=str(pedido.get("identificador") or "cortar"),
                )
            elif caminho == "/imagem":
                prompt = str(pedido.get("prompt") or "")
                if not prompt.strip():
                    self._responder(400, {"erro": "prompt vazio"})
                    return
                self._executar(
                    imagens.gerar, prompt, cfg,
                    int(pedido.get("largura") or 1080),
                    int(pedido.get("altura") or 1920),
                    pedido.get("seed"),
                    "flux",
                    str(pedido.get("assunto") or ""),
                    str(pedido.get("cena") or ""),
                    chave=f"imagem:{prompt[:40]}",
                )
            elif caminho == "/longo":
                self._executar(
                    motor.longo, pedido,
                    chave=str(pedido.get("chave") or "longo"))
            elif caminho == "/comercial":
                self._executar(
                    motor.comercial, pedido,
                    chave=str(pedido.get("chave") or "comercial"))
            else:  # /editar
                self._executar(
                    motor.editar,
                    str(pedido.get("identificador") or ""),
                    pedido.get("roteiro") or {},
                    pedido.get("clipes") or [],
                    str(pedido.get("serie") or ""),
                    str(pedido.get("quando") or ""),
                    str(pedido.get("chave") or ""),
                    str(pedido.get("nome") or ""),
                    chave=str(pedido.get("chave") or "editar"),
                )

    print(f"[novo-motor] de pé na porta {cfg.port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", cfg.port), Handler).serve_forever()
