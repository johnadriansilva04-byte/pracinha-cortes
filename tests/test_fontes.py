"""Regressao filme fora do tema aprovado (29/12/2026).

Oswaldo Cruz saiu golfinho/LSD (scientist/laboratory/experiment
casaram por substring, pontos>0), Brasil do radio abriu cafe/
atletas e Voz das Maquinas entrevista generica sem robo (palavra
solta do termo atual generico da serie aprovava stock com
pontos=5), e a conferencia lia o carimbo tema_aprovado=True fixo
do download em vez de reavaliar titulo/descricao.
"""
import pytest

from novo import fontes


class _Registro:
    def gravar(self, *a, **k):
        pass


OSWALDO = {
    "busca": ["Oswaldo Cruz yellow fever vaccine"],
    "termos": ["oswaldo", "cruz", "vacina", "vaccine", "febre",
               "yellow fever", "scientist", "laboratory", "experiment"],
}
GOLFINHO = ("dolphin-lsd-experiments The Girl Who Talked to Dolphins "
            "scientist John Lilly laboratory experiment with dolphins "
            "and LSD")


def test_golfinho_lsd_nao_e_oswaldo_cruz():
    aprovado, _pontos, casados, motivo = fontes.avaliar_tema(
        OSWALDO, GOLFINHO, serie="personagens")
    assert aprovado is False
    assert "generico" in motivo
    assert set(casados) <= {"scientist", "laboratory", "experiment"}


def test_oswaldo_de_verdade_aprova():
    aprovado, pontos, casados, _ = fontes.avaliar_tema(
        OSWALDO,
        "Oswaldo Cruz and the yellow fever vaccine campaign in Rio",
        serie="personagens")
    assert aprovado is True and pontos >= 20
    assert "oswaldo" in casados and "yellow fever" in casados


def test_termo_casa_palavra_inteira_sem_acento():
    roteiro = {"termos": ["rádio", "microfone"]}
    assert fontes.avaliar_tema(
        roteiro, "historia do radio brasileiro com microfone de estudio"
    )[0] is True
    # substring nao casa: radiology nao e radio
    assert fontes.avaliar_tema(
        roteiro, "radiology department tour")[0] is False


def _pexels_falso(videos):
    return lambda url, headers=None, teto=30: {"videos": videos}


def _video_pexels(url, tags):
    return {"id": 1, "url": url, "tags": tags, "duration": 30,
            "video_files": [{"file_type": "video/mp4",
                             "link": "https://x/v.mp4",
                             "height": 720, "width": 1280}]}


def test_cafe_nao_abre_brasil_do_radio(monkeypatch):
    monkeypatch.setenv("PEXELS_KEY", "x")
    monkeypatch.setattr(fontes, "_get_json_stock", _pexels_falso([
        _video_pexels(
            "https://www.pexels.com/video/people-drinking-coffee-"
            "in-modern-cafe-1/",
            ["coffee", "modern", "cafe", "people", "athletes"])]))
    roteiro = {"busca": ["radio broadcasting Brazil history"],
               "termos": ["radio", "broadcasting", "microphone",
                          "studio"]}
    saida = {}
    # termo atual generico da serie nao aprova mais por palavra solta
    fontes._candidatos_pexels("modern city street traffic", roteiro,
                              _Registro(), (), saida, serie="brasil")
    assert saida == {}


def test_voz_exige_robo_ou_maquina(monkeypatch):
    monkeypatch.setenv("PEXELS_KEY", "x")
    roteiro = {"busca": ["artificial intelligence robot"],
               "termos": ["robot", "artificial", "intelligence",
                          "machine"]}
    monkeypatch.setattr(fontes, "_get_json_stock", _pexels_falso([
        _video_pexels(
            "https://www.pexels.com/video/modern-office-interview-2/",
            ["modern", "office", "interview", "talking",
             "intelligence"])]))
    saida = {}
    fontes._candidatos_pexels("modern computer server room", roteiro,
                              _Registro(), (), saida, serie="maquinas")
    assert saida == {}
    # com robo de verdade entra, com a prova gravada
    monkeypatch.setattr(fontes, "_get_json_stock", _pexels_falso([
        _video_pexels(
            "https://www.pexels.com/video/robot-arm-in-factory-3/",
            ["robot", "factory", "machine"])]))
    fontes._candidatos_pexels("robot arm factory working", roteiro,
                              _Registro(), (), saida, serie="maquinas")
    assert list(saida) == ["pexels:1"]
    assert "robot" in saida["pexels:1"]["termos_casados"]
    assert saida["pexels:1"]["texto_tema"]


def test_obrigatorio_e_proibido_valem_sempre():
    roteiro = {"termos": ["henrietta", "cells"],
               "termos_obrigatorios": ["henrietta"],
               "termos_proibidos": ["dolphin"]}
    assert fontes.avaliar_tema(
        roteiro, "cancer cells laboratory")[0] is False
    assert fontes.avaliar_tema(
        roteiro, "Henrietta Lacks cells and a dolphin")[0] is False
    assert fontes.avaliar_tema(
        roteiro, "Henrietta Lacks immortal cells")[0] is True


def test_baixar_reprova_candidato_fora_do_tema(tmp_path):
    candidato = {"identifier": "pexels:9", "fonte": "stock",
                 "title": "https://www.pexels.com/video/coffee-9/",
                 "texto_tema": "pexels:9 coffee modern cafe people",
                 "arquivo_url": "https://x/v.mp4",
                 "licenca": fontes.LICENCA_PEXELS, "pontos": 16,
                 "tema_aprovado": True}
    with pytest.raises(RuntimeError, match="fora do tema"):
        fontes.baixar(candidato, tmp_path, _Registro(),
                      roteiro={"termos": ["radio", "microphone"],
                               "serie": "brasil"})


def test_obrigatorio_generico_nao_fura_termo_forte():
    # Regressao 01/01/2027: obrigatorio generico casado aprovava
    # direto, sem termo forte. Ciencia Coca-Cola/Mentos aprovou
    # filme so com science/experiment/laboratory casados.
    roteiro = {"termos": ["coca", "mentos", "geyser", "science",
                          "experiment", "laboratory"],
               "termos_obrigatorios": ["science"]}
    aprovado, _p, casados, motivo = fontes.avaliar_tema(
        roteiro, "the big bounce science experiment laboratory film",
        serie="ciencia")
    assert aprovado is False
    assert "generico" in motivo
    assert set(casados) <= {"science", "experiment", "laboratory"}
    # com o objeto do tema no filme, aprova
    assert fontes.avaliar_tema(
        roteiro, "coca cola mentos geyser science experiment",
        serie="ciencia")[0] is True
    # obrigatorio forte continua aprovando sozinho
    assert fontes.avaliar_tema(
        {"termos": ["science", "laboratory"],
         "termos_obrigatorios": ["henrietta"]},
        "henrietta lacks science laboratory")[0] is True
    # generico solto nao aprova cafe quando o roteiro declara
    # termo forte (radio) que nao casou
    assert fontes.avaliar_tema(
        {"termos": ["radio", "microphone", "brazil"],
         "termos_obrigatorios": ["brazil"]},
        "brazil coffee cafe people", serie="brasil")[0] is False
    # sem termo forte declarado, o lugar obrigatorio e o tema
    assert fontes.avaliar_tema(
        {"termos_obrigatorios": ["brazil", "brasil"]},
        "ford film in brazil 1930", serie="brasil")[0] is True
