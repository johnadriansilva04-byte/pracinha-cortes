"""Traiva da cirurgia 19/12: fonte lenta não segura a trava nem queima o catálogo.

O divisor foi o filme-por-tema (8e838ea): externo antes do catálogo, sem
deadline de episódio, usados persistidos queimando os 5 INCE, cache
guardando falha e polling eterno no worker. A fila zerou com o archive
entregando — o problema era orçamento, não fonte fora do ar.
"""

import asyncio
import time
from datetime import datetime, timedelta, timezone

import cinema
import coleta
import material_livre
import narracao
import video
import worker_cortes


class Relogio:
    """Relógio falso: candidato 'lento' avança o tempo pelo teto que recebeu."""

    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t

    def time(self):
        return self.t


def _sem_usados(monkeypatch):
    monkeypatch.setattr(coleta, "_usados_persistidos", lambda: set())
    monkeypatch.setattr(coleta, "_registrar_usado", lambda chave: None)
    coleta._USADOS.clear()


def test_cache_de_busca_nao_guarda_falha_nem_vazio(monkeypatch):
    """Falha cacheada envenenava o processo: fonte voltava e nada entrava."""
    chamadas = []

    def archive(termo):
        chamadas.append(termo)
        if len(chamadas) == 1:
            raise RuntimeError("archive fora do ar")
        return [{"id": "a", "titulo": "Rio"}]

    monkeypatch.setattr(material_livre, "buscar_archive", archive)
    monkeypatch.setattr(material_livre, "buscar_commons", lambda t: [])
    coleta._CACHE_BUSCA.clear()
    assert coleta._buscar_tematico("rio-cache") == []
    assert "rio-cache" not in coleta._CACHE_BUSCA  # falha não envenena
    assert coleta._buscar_tematico("rio-cache")[0]["id"] == "a"  # tentou de novo
    assert coleta._buscar_tematico("rio-cache")[0]["id"] == "a"
    assert len(chamadas) == 2  # sucesso não-vazio, esse sim, fica no cache
    coleta._CACHE_BUSCA.clear()


def test_catalogo_queimado_reusa_em_vez_de_cartao(monkeypatch, tmp_path):
    """Os 5 INCE usados persistidos não podem esgotar o catálogo."""
    _sem_usados(monkeypatch)
    todos = {f["id"] for f in cinema.FILMES}
    monkeypatch.setattr(coleta, "_usados_persistidos", lambda: set(todos))
    monkeypatch.setattr(cinema, "filmes", lambda serie: list(cinema.FILMES))
    tentados = []

    def cortar(item, pasta, indice, segundos, sorte, teto=75):
        tentados.append(item["id"])
        return tmp_path / "bruto.mp4"

    monkeypatch.setattr(coleta, "_cortar_candidato", cortar)
    saida = coleta.trecho_de_fundo(
        tmp_path, 1, 6.0, 7, serie="cinema", tema_texto="assunto sem casamento"
    )
    assert saida is not None
    assert tentados and tentados[0] in todos  # reusou filme já usado


def test_cinema_catalogo_incondicional_antes_do_externo(monkeypatch, tmp_path):
    """Nota 0 não tira filme do catálogo de cinema/brasil, e ele vem primeiro."""
    _sem_usados(monkeypatch)
    monkeypatch.setattr(cinema, "filmes", lambda serie: list(cinema.FILMES))
    monkeypatch.setattr(
        coleta, "_buscar_tematico",
        lambda termo: (_ for _ in ()).throw(AssertionError("externo não devia entrar")),
    )
    monkeypatch.setattr(
        coleta, "_cortar_candidato",
        lambda item, pasta, indice, segundos, sorte, teto=75: tmp_path / "bruto.mp4",
    )
    saida = coleta.trecho_de_fundo(
        tmp_path, 1, 6.0, 7, serie="brasil", tema_texto="xyzzy sem gatilho"
    )
    assert saida is not None


def test_fase_externa_nao_come_a_reserva_do_catalogo(monkeypatch, tmp_path):
    """Externo lento estoura a fase dele e o INCE ainda tem tempo de nascer."""
    _sem_usados(monkeypatch)
    relogio = Relogio()
    monkeypatch.setattr(coleta, "time", relogio)
    monkeypatch.setattr(cinema, "filmes", lambda serie: list(cinema.FILMES))
    monkeypatch.setattr(
        coleta, "_buscar_tematico",
        lambda termo: [{"id": "externo-lento", "titulo": "World War battle soldiers",
                        "fonte": "archive.org"}],
    )
    monkeypatch.setattr(material_livre, "buscar_fotos", lambda termo: [])
    tentativas = []

    def cortar(item, pasta, indice, segundos, sorte, teto=75):
        tentativas.append((item["id"], teto))
        relogio.t += teto  # consome o teto inteiro e falha/sucede
        return None if item["id"] == "externo-lento" else tmp_path / "bruto.mp4"

    monkeypatch.setattr(coleta, "_cortar_candidato", cortar)
    saida = coleta.trecho_de_fundo(
        tmp_path, 1, 6.0, 7, serie="guerra", tema_texto="guerra batalha",
        teto_seg=150.0,
    )
    assert saida is not None  # nasceu pelo catálogo, com a reserva
    assert tentativas[0][0] == "externo-lento"
    assert tentativas[0][1] <= 90.0  # 150 - 60 de reserva
    assert tentativas[1][1] <= 60.0 and tentativas[1][1] > 5
    assert relogio.t - 1000.0 <= 150.0


def test_cena_nao_soma_candidato_sobre_candidato(monkeypatch, tmp_path):
    """Catálogo inteiro lento: a cena para no teto, sem somar 5 tentativas."""
    _sem_usados(monkeypatch)
    relogio = Relogio()
    monkeypatch.setattr(coleta, "time", relogio)
    monkeypatch.setattr(cinema, "filmes", lambda serie: list(cinema.FILMES))
    monkeypatch.setattr(coleta, "_buscar_tematico", lambda termo: [])
    monkeypatch.setattr(material_livre, "buscar_fotos", lambda termo: [])
    tetos = []

    def cortar(item, pasta, indice, segundos, sorte, teto=75):
        tetos.append(teto)
        relogio.t += teto
        return None

    monkeypatch.setattr(coleta, "_cortar_candidato", cortar)
    saida = coleta.trecho_de_fundo(
        tmp_path, 1, 6.0, 7, serie="cinema", tema_texto="cinema filme",
        teto_seg=150.0,
    )
    assert saida is None
    assert relogio.t - 1000.0 <= 150.0
    assert all(t <= coleta.TETO_CANDIDATO_CATALOGO_SEG for t in tetos)
    assert len(tetos) >= 3  # teto menor por filme = mais filmes tentados


def test_metadado_conta_no_teto_do_candidato(monkeypatch, tmp_path):
    """dados_do_arquivo era rede fora da conta, somada a cada tentativa."""
    relogio = Relogio()
    monkeypatch.setattr(coleta, "time", relogio)
    visto = {}

    def dados(item, timeout=30.0):
        visto["timeout"] = timeout
        relogio.t += 10.0
        return "https://archive.org/download/x/x.mp4", 600.0

    def cortar(origem, destino, segundos, inicio, com_som=True, teto=600):
        visto["teto_ffmpeg"] = teto
        return destino

    monkeypatch.setattr(cinema, "dados_do_arquivo", dados)
    monkeypatch.setattr(coleta, "cortar_em_vertical", cortar)
    item = {"id": "filme", "titulo": "Filme", "fonte": "archive.org"}
    coleta._cortar_candidato(item, tmp_path, 1, 6.0, coleta.random.Random(1), teto=45.0)
    assert visto["timeout"] <= 15.0
    assert visto["teto_ffmpeg"] == 35.0  # 45 - 10 do metadado


def test_candidato_remoto_tem_rw_timeout(monkeypatch, tmp_path):
    visto = {}
    monkeypatch.setattr(coleta, "_rodar", lambda cmd, teto=600: visto.update(cmd=cmd, teto=teto))
    monkeypatch.setattr(coleta, "conferir", lambda destino: destino)
    coleta.cortar_em_vertical("https://exemplo.test/f.mp4", tmp_path / "s.mp4",
                              6.0, 2.0, com_som=False, teto=75.0)
    assert "-rw_timeout" in visto["cmd"]
    assert visto["teto"] == 75.0


def test_orcamento_do_episodio_reparte_entre_cenas(monkeypatch, tmp_path):
    """Cena que estoura a fatia não rouba o orçamento das seguintes."""
    relogio = Relogio()
    monkeypatch.setattr(video, "time", relogio)
    monkeypatch.setattr(video, "_memoria_livre_mb", lambda: 9999)
    monkeypatch.setattr(video, "ORCAMENTO_COLETA_SEG", 100.0)
    monkeypatch.setattr(video, "_cena", lambda *a, **k: b"png")
    monkeypatch.setattr(video, "_rodar", lambda *a, **k: "")
    tetos = []

    def bruto(pasta, indice, duracao, semente, serie="", tema_texto="",
              usados=None, teto_seg=150.0):
        tetos.append(teto_seg)
        relogio.t += 30.0  # cena lenta consome além da fatia
        return None

    monkeypatch.setattr(video, "_bruto", bruto)
    cenas = [("K", f"cena {i} com texto") for i in range(5)]
    video._gravar_cenas(cenas, tmp_path / "reel.mp4", False, 0, "", "guerra")
    assert tetos[0] == 20.0  # 100 / 5 cenas
    assert tetos[1] == 17.5  # sobrou 70 para 4 cenas
    assert all(t <= 20.0 for t in tetos)


def test_bruto_sem_orcamento_nao_coleta(monkeypatch, tmp_path):
    """Orçamento estourado: nem autor, nem foto, nem coleta — reaproveita."""
    monkeypatch.setattr(
        video, "_clipe_do_autor",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("não devia coletar")),
    )
    assert video._bruto(tmp_path, 1, 6.0, 7, "guerra", teto_seg=0.0) is None


def test_narracao_hang_vira_falha_rapida(monkeypatch, tmp_path):
    async def falar_lento(texto, destino):
        await asyncio.sleep(30)
        return True

    monkeypatch.setattr(narracao, "falar", falar_lento)
    monkeypatch.setattr(narracao, "TETO_VOZ_SEG", 0.2)
    inicio = time.monotonic()
    assert narracao.falar_sincrono("texto", tmp_path / "voz.mp3") is False
    assert time.monotonic() - inicio < 5


def test_trabalho_desconhecido_e_terminal(monkeypatch):
    """pronto: True + ok: False encerra o polling do bot, sem quebrar contrato."""
    monkeypatch.setattr(worker_cortes.cofre, "ler", lambda *a, **k: {})
    worker_cortes._TRABALHOS.clear()
    estado = asyncio.run(worker_cortes.reel_estado("nada"))
    assert estado == {"pronto": True, "ok": False, "erro": "trabalho desconhecido"}


def test_trabalho_vencido_e_terminal_e_vivo_nao(monkeypatch):
    monkeypatch.setattr(worker_cortes.cofre, "ler", lambda *a, **k: {})
    worker_cortes._TRABALHOS.clear()
    velho = datetime.now(timezone.utc) - timedelta(
        seconds=worker_cortes.TETO_TRABALHO_SEG + 600)
    worker_cortes._TRABALHOS["velho"] = {"pronto": False, "quando": velho.isoformat()}
    estado = asyncio.run(worker_cortes.reel_estado("velho"))
    assert estado["pronto"] is True and estado["ok"] is False and "vencido" in estado["erro"]
    # trabalho vivo (recente) continua pronto: False, bot segue esperando
    worker_cortes._TRABALHOS["vivo"] = {
        "pronto": False,
        "quando": datetime.now(timezone.utc).isoformat(),
    }
    assert asyncio.run(worker_cortes.reel_estado("vivo"))["pronto"] is False
    worker_cortes._TRABALHOS.clear()


def test_trabalho_tem_deadline_contando_a_fila(monkeypatch):
    """Render pendurado vira erro terminal rápido, não polling eterno."""
    capturado = {}
    monkeypatch.setattr(worker_cortes, "TETO_TRABALHO_SEG", 0.2)
    monkeypatch.setattr(worker_cortes, "_montar_reel",
                        lambda texto, dados: time.sleep(3) or {"video": "x"})
    monkeypatch.setattr(worker_cortes, "_registrar_trabalho",
                        lambda tid, estado: capturado.update(estado))
    async def rodar():
        # mede dentro do loop: asyncio.run espera a thread órfã no
        # fechamento, mas no motor o loop segue vivo e o erro já saiu
        inicio = time.monotonic()
        await worker_cortes._trabalho("abc", {"pergunta": "oi"}, {})
        return time.monotonic() - inicio

    assert asyncio.run(rodar()) < 2
    assert capturado["pronto"] is True and capturado["ok"] is False
    assert "teto" in capturado["erro"]
