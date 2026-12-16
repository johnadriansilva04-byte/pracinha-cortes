"""A busca por assunto: cada série procura o próprio tema no acervo."""

import busca
import cinema


def test_resposta_do_acervo_vira_filme_do_catalogo():
    filmes = busca._da_resposta(
        [{"identifier": "FightingLady", "title": "The Fighting Lady", "year": "1944"}], "guerra"
    )

    assert filmes[0]["id"] == "FightingLady"
    assert filmes[0]["ano"] == 1944
    assert filmes[0]["titulo"] == "The Fighting Lady"
    assert filmes[0]["gancho"] and filmes[0]["fato"] and filmes[0]["dica"]


def test_ano_sai_do_titulo_quando_o_acervo_nao_informa():
    assert busca._ano("Duck and Cover (1951)") == 1951
    assert busca._ano("Sem ano nenhum") == 0
    assert busca._ano("Sem ano", "1944") == 1944


def test_serie_de_guerra_usa_o_que_a_busca_achou_antes_do_catalogo_fixo(monkeypatch):
    procurado = {"id": "FightingLady", "titulo": "The Fighting Lady", "ano": 1944, "acervo": "ARQUIVO",
                 "gancho": "g", "fato": "f", "dica": "d", "procurado": True}
    monkeypatch.setattr(busca, "procurar", lambda serie, limite=8: [procurado])

    filmes = cinema.filmes("guerra")

    assert filmes[0]["id"] == "FightingLady"
    assert any(f["id"].startswith("modulo-19") for f in filmes[1:])


def test_filme_procurado_e_encontrado_pelo_id(monkeypatch):
    procurado = {"id": "TheLastBomb1945", "titulo": "The Last Bomb", "ano": 1945, "acervo": "ARQUIVO",
                 "gancho": "g", "fato": "f", "dica": "d", "procurado": True}
    monkeypatch.setattr(busca, "procurar", lambda serie, limite=8: [procurado])
    monkeypatch.setattr(busca, "filme", lambda serie, identificador: procurado)

    assert cinema.filme_por_id("guerra", "TheLastBomb1945") == procurado


def test_pergunta_sem_ano_nao_sai_com_zero():
    assert "0" not in cinema.pergunta({"titulo": "Duck and Cover", "ano": 0})
