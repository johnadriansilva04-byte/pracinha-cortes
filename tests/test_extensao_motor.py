"""Extensão do Muse no motor: pesquisa, baixa, corta e edita por peça."""

import json

import pytest

from novo import clipes as clipes_mod
from novo import fontes, midia
from novo.produzir import Motor
from novo.servidor import MANIFESTO


def _roteiro():
    texto = ("Você sabe o que aconteceu? "
             + "O Brasil guarda historias que o cinema registrou. " * 10
             + "Voce ja viu esse filme? Estamos no mesmo mundo? "
               "Segue aqui e comenta a palavra MUNDO que eu te "
               "mando o resto no direct.")
    return {
        "tema": "Teste do Muse",
        "roteiro": texto,
        "busca": ["brazil 1930"],
        "termos": ["brazil"],
        "termos_obrigatorios": ["brazil"],
        "termos_proibidos": [],
        "cenas": [{"visual": "acao", "descricao": "rua"}],
        "cta": "MUNDO",
    }


def _candidato():
    return {
        "identificador": "filme-x",
        "titulo": "Filme X",
        "licenca": "dominio_publico",
        "pontos": 5,
    }


def _filme(pasta):
    return {
        "identificador": "filme-x",
        "titulo": "Filme X",
        "licenca": "dominio_publico",
        "arquivo": str(pasta / "filme.mp4"),
        "duracao_s": 100.0,
        "pontos": 5,
        "tema_aprovado": True,
        "aprovado": True,
    }


def _preparar_baixar(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(fontes, "carregar_banidos", lambda cfg, reg: [])
    monkeypatch.setattr(
        fontes, "buscar",
        lambda rot, reg, banidos=(), serie="": [{
            "identifier": "filme-x", "title": "Filme X",
            "licenca": "dominio_publico", "pontos": 5,
        }],
    )
    monkeypatch.setattr(
        fontes, "baixar",
        lambda cand, pasta, reg, teto=240, roteiro=None: _filme(pasta),
    )
    return Motor()


def _preparar_cortar(monkeypatch, motor):
    monkeypatch.setattr(
        midia, "selecionar",
        lambda filme, segundos=44, roteiro=None, teto=300: {
            "trechos": [{"inicio_s": 10.0, "duracao_s": 8.8,
                         "visual": "acao", "nota": 9}],
            "janelas_aprovadas": 3, "aprovado": True,
        },
    )
    monkeypatch.setattr(
        clipes_mod, "cortar",
        lambda filme, trechos, pasta, tamanho=4.0, maximo=12: [{
            "indice": 1, "arquivo": str(pasta / "clipe-01.mp4"),
            "inicio_s": 10.0, "duracao_s": 4.0,
            "visual": "acao", "nota": 9,
        }],
    )
    monkeypatch.setattr(
        motor, "_subir_ou_aviso",
        lambda arq, nome, tipo: (f"https://x.test/{nome}", ""),
    )


def _preparar_editar(monkeypatch, motor, voz_s=3.0):
    monkeypatch.setattr(
        midia, "narrar",
        lambda rot, destino, modelo, teto=180: {
            "arquivo": str(destino), "duracao_s": voz_s, "aprovado": True,
        },
    )
    monkeypatch.setattr(
        midia, "legenda",
        lambda rot, voz, nome, destino: {
            "arquivo": str(destino), "trechos": 2, "aprovado": True,
        },
    )
    monkeypatch.setattr(
        midia, "montar",
        lambda corte, voz, leg, destino, pasta, teto=300, serie="": {
            "arquivo": str(destino), "duracao_s": 3.8,
            "aprovado": True, "trechos_aprovados": True,
        },
    )
    monkeypatch.setattr(
        midia, "capa",
        lambda corte, mont, destino, teto=120: {
            "arquivo": str(destino), "segundo": 1.0, "aprovado": True,
        },
    )
    monkeypatch.setattr(
        midia, "conferir",
        lambda rot, filme, mont, cap, quadros: {
            "aprovado": True, "itens": {"filme_do_tema": True},
        },
    )
    monkeypatch.setattr(
        clipes_mod, "juntar",
        lambda pedacos, destino, teto=180: destino,
    )


def test_manifesto_tem_os_tres_motores():
    assert set(MANIFESTO["motores"]) == {
        "pesquisa", "download_corte", "audiovisual"
    }
    nomes = {f["nome"] for f in MANIFESTO["ferramentas"]}
    assert nomes == {"pesquisar", "baixar", "cortar", "editar", "imagem",
                     "longo"}


def test_pesquisar_devolve_candidato_sem_baixar(monkeypatch, tmp_path):
    motor = _preparar_baixar(monkeypatch, tmp_path)
    resultado = motor.pesquisar(_roteiro())
    assert resultado["candidatos"][0]["identificador"] == "filme-x"
    assert resultado["candidatos"][0]["licenca"] == "dominio_publico"
    assert resultado["candidatos"][0]["url_item"].endswith("filme-x")
    assert not (tmp_path / "fontes").exists()


def test_baixar_guarda_filme_no_disco(monkeypatch, tmp_path):
    motor = _preparar_baixar(monkeypatch, tmp_path)
    resultado = motor.baixar(_candidato(), _roteiro())
    assert resultado["identificador"] == "filme-x"
    guardado = tmp_path / "extensao" / "filme-x" / "filme.json"
    assert guardado.exists()
    assert json.loads(guardado.read_text())["arquivo"].endswith("filme.mp4")


def test_cortar_devolve_clipes_com_url(monkeypatch, tmp_path):
    motor = _preparar_baixar(monkeypatch, tmp_path)
    motor.baixar(_candidato(), _roteiro())
    _preparar_cortar(monkeypatch, motor)
    resultado = motor.cortar("filme-x", _roteiro())
    assert resultado["clipes"][0]["indice"] == 1
    assert resultado["clipes"][0]["url"].startswith("https://")
    assert (tmp_path / "extensao" / "filme-x" / "clipes.json").exists()


def test_editar_devolve_episodio_conferido(monkeypatch, tmp_path):
    motor = _preparar_baixar(monkeypatch, tmp_path)
    motor.baixar(_candidato(), _roteiro())
    _preparar_cortar(monkeypatch, motor)
    motor.cortar("filme-x", _roteiro())
    _preparar_editar(monkeypatch, motor)
    resultado = motor.editar(
        "filme-x", _roteiro(), [1],
        serie="brasil", quando="2026-12-21T07:00:00-03:00",
        chave="brasil-2026-12-21-0700", nome="Brasil",
    )
    assert resultado["chave"] == "brasil-2026-12-21-0700"
    assert resultado["serie"] == "brasil"
    assert resultado["tema"] == "Teste do Muse"
    assert resultado["video"].startswith("https://")
    assert resultado["capa"].startswith("https://")
    assert resultado["conferencia"]["aprovado"] is True
    assert "#brasil" in resultado["legenda"]
    assert resultado["clipes"] == [1]


def test_editar_recusa_clipes_curtos_para_a_voz(monkeypatch, tmp_path):
    motor = _preparar_baixar(monkeypatch, tmp_path)
    motor.baixar(_candidato(), _roteiro())
    _preparar_cortar(monkeypatch, motor)
    motor.cortar("filme-x", _roteiro())
    _preparar_editar(monkeypatch, motor, voz_s=40.0)
    with pytest.raises(RuntimeError, match="escolha mais"):
        motor.editar("filme-x", _roteiro(), [1])


def test_editar_sem_cortar_primeiro_falha_alto(monkeypatch, tmp_path):
    motor = _preparar_baixar(monkeypatch, tmp_path)
    motor.baixar(_candidato(), _roteiro())
    with pytest.raises(RuntimeError, match="corte os clipes primeiro"):
        motor.editar("filme-x", _roteiro(), [1])
