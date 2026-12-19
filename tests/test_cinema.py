"""Trava do cinema no motor: `busca` existe aqui, sem ModuleNotFoundError.

Na máquina do dono, cinema.filme_por_id importava `busca` — módulo que só
existia no bot — e morria com No module named 'busca'. A arquitetura é
separada: o motor tem a própria busca, com deadline nas chamadas.
"""

import time

import busca
import cinema


def test_busca_existe_no_motor():
    assert "guerra" in busca.TERMOS
    assert callable(busca.procurar) and callable(busca.filme)


def test_filmes_sem_busca_e_so_catalogo_fixo(monkeypatch):
    monkeypatch.setenv("BUSCA_DESLIGADA", "1")
    filmes = cinema.filmes("guerra")
    assert [f["id"] for f in filmes] == [f["id"] for f in cinema.FILMES]


def test_filme_por_id_nao_morre_sem_o_filme(monkeypatch):
    monkeypatch.setenv("BUSCA_DESLIGADA", "1")
    monkeypatch.setattr(busca, "filme", lambda serie, filme_id: None)
    assert cinema.filme_por_id("guerra", "nao-existe") is None


def test_procurar_respeita_deadline(monkeypatch):
    """Página lenta não soma com a próxima: estourou o teto, pula."""
    monkeypatch.delenv("BUSCA_DESLIGADA", raising=False)
    monkeypatch.setenv("BUSCA_TETO_SEG", "1")
    busca.CACHE.pop("guerra", None)
    chamadas = []

    def pedir_lento(termo, limite, pagina=1, teto=15.0):
        chamadas.append(teto)
        time.sleep(0.4)
        return [{"identifier": f"filme-{len(chamadas)}", "title": "World War", "year": "1943"}]

    monkeypatch.setattr(busca, "_pedir", pedir_lento)
    inicio = time.monotonic()
    achados = busca.procurar("guerra")
    assert time.monotonic() - inicio < 2.5
    assert achados  # segue com o que achou, não volta de mãos vazias
    assert all(teto <= 1.0 for teto in chamadas)  # cada chamada cabe no restante
    busca.CACHE.pop("guerra", None)
