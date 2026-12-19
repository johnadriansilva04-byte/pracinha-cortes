"""Trava do casamento filme x tema: episódio de IA não sai com orquídea."""

import tema


def test_termos_de_ia_nao_sao_de_natureza():
    termos = tema.termos_de_busca(
        "questao", "Ministra anuncia Instituto Nacional de Inteligência Artificial"
    )
    assert any("intelligence" in t or "robot" in t or "computer" in t for t in termos)
    assert not any("forest" in t or "orchid" in t for t in termos)


def test_escolher_prefere_quem_casa_com_o_tema():
    candidatos = [
        {"id": "orquideas", "titulo": "Orquídeas", "descricao": "flora brasileira"},
        {"id": "robo", "titulo": "Robot laboratory", "descricao": "artificial intelligence research"},
        {"id": "flor", "titulo": "Flores do Campo", "descricao": "trabalho rural"},
    ]
    escolhidos = tema.escolher(candidatos, "questao", "Instituto de Inteligência Artificial")
    assert escolhidos and escolhidos[0]["id"] == "robo"
    assert all(c["id"] not in ("orquideas", "flor") for c in escolhidos)


def test_escolher_nao_repete_usado():
    candidatos = [
        {"id": "guerra1", "titulo": "World War battle", "descricao": "soldiers in trench"},
        {"id": "guerra2", "titulo": "War map", "descricao": "battle of the decade"},
    ]
    escolhidos = tema.escolher(candidatos, "guerra", "guerra longa", usados={"guerra1"})
    assert [c["id"] for c in escolhidos] == ["guerra2"]


def test_documento_casa_com_arquivo_nao_com_arma():
    candidatos = [
        {"id": "arma", "titulo": "Replica gun", "descricao": "toy weapon"},
        {"id": "papel", "titulo": "Old documents archive", "descricao": "office paperwork"},
    ]
    escolhidos = tema.escolher(
        candidatos, "eugenia", "o processo e o documento protocolado no cartório"
    )
    assert escolhidos and escolhidos[0]["id"] == "papel"


def test_tecmo_football_nota_zero():
    """Provado: "battle" casou Tecmo Football pra episódio de guerra."""
    candidato = {"id": "tecmo", "titulo": "Tecmo Football Battle",
                 "descricao": "football videogame gameplay"}
    assert tema.pontuar(candidato, "guerra", "guerra longa") == 0
    assert tema.escolher([candidato], "guerra", "guerra longa") == []


def test_anime_e_oceano_nota_zero():
    for titulo in ("Battle Anime Episode 1", "Ocean Battle documentary",
                   "Cartoon soldiers toy commercial"):
        assert tema.pontuar({"titulo": titulo}, "guerra", "guerra") == 0, titulo


def test_world_war_nota_alta_e_termo_forte_vem_antes_de_battle():
    candidato = {"id": "ww", "titulo": "World War II: soldiers in the trench",
                 "descricao": "battle footage from the front"}
    assert tema.pontuar(candidato, "guerra", "guerra longa") >= 6
    termos = tema.termos_de_busca("guerra", "guerra longa")
    assert termos.index("world war") < termos.index("battle")
    assert termos.index("soldiers") < termos.index("battle")
    assert termos.index("trench") < termos.index("battle")
