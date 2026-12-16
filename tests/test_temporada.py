import asyncio
from datetime import datetime, timedelta

import pytest

import posts
import questao
import temporada


@pytest.fixture
def limpo(tmp_path, monkeypatch):
    monkeypatch.setattr(posts, "ARQUIVO", tmp_path / "posts.jsonl")
    monkeypatch.setattr(posts, "PUBLICADOS", tmp_path / "publicados.jsonl")
    monkeypatch.setenv("POST_HORARIOS", "08:00,12:00,19:00")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    monkeypatch.setattr(questao, "_subir", lambda dados, *a: f"https://x.test/{len(posts.listar())}.{a[0] if a else 'png'}")
    monkeypatch.setattr(questao, "_memoria", lambda: {})
    monkeypatch.setattr(questao, "_guardar_memoria", lambda dados: None)
    guardado = {}
    monkeypatch.setattr(temporada, "_ler", lambda: dict(guardado))
    monkeypatch.setattr(temporada, "_gravar", lambda dados: guardado.update(dados))
    return guardado


def _plano(serie, quantos=5):
    inicio = temporada.proximo_episodio(serie)
    return [
        {
            "ep": inicio + i,
            "gancho": f"cena {inicio + i}",
            "fato": f"fato {inicio + i}",
            "dica": f"dica {inicio + i}",
            "pergunta": f"Episódio {inicio + i}: pergunta {inicio + i}?",
            "temporada": "A caixa aberta",
            "historia": "o golpista muda de tática a cada episódio",
        }
        for i in range(quantos)
    ]


def test_temporada_enche_a_fila_um_episodio_por_dia(limpo, monkeypatch):
    async def falso_planejar(serie, quantos=5):
        return _plano(serie, quantos)

    monkeypatch.setattr(temporada, "planejar", falso_planejar)
    monkeypatch.setattr(posts, "_agora", lambda: datetime(2026, 12, 16, 9, 0, tzinfo=posts.FUSO))
    feitos = asyncio.run(questao.gerar_temporada("social", 5))

    assert [e["ep"] for e in feitos] == [1, 2, 3, 4, 5]
    dias = [e["post"]["quando"][:10] for e in feitos]
    assert len(set(dias)) == 5
    assert dias == sorted(dias)
    assert all(e["post"]["quando"].endswith("14:00:00-03:00") for e in feitos)
    assert all(e["post"]["serie"] == "social" for e in feitos)
    assert all("Episódio" in e["pergunta"] for e in feitos)


def test_cada_episodio_cita_o_numero_e_chama_a_palavra(limpo, monkeypatch):
    async def falso_planejar(serie, quantos=5):
        return _plano(serie, quantos)

    monkeypatch.setattr(temporada, "planejar", falso_planejar)
    feitos = asyncio.run(questao.gerar_temporada("reversa", 2, com_video=False))

    for ep in feitos:
        assert f"Episódio {ep['ep']}" in ep["pergunta"]
        assert "Comenta a palavra CAIXA" in ep["legenda"]


def test_card_mostra_o_episodio():
    assert questao._cabecalho("Engenharia Social", 3) == "ENGENHARIA SOCIAL · EPISÓDIO 3"


def test_temporada_seguinte_continua_a_numeracao(limpo, monkeypatch):
    async def falso_planejar(serie, quantos=5):
        return _plano(serie, quantos)

    monkeypatch.setattr(temporada, "planejar", falso_planejar)
    asyncio.run(questao.gerar_temporada("social", 5))
    segunda = asyncio.run(questao.gerar_temporada("social", 2))
    assert [e["ep"] for e in segunda] == [6, 7]


def test_episodios_planejados_alimentam_o_dia(limpo, monkeypatch):
    limpo["temporada:social"] = _plano("social", 2)

    async def nao_planeja(serie, quantos=5):
        raise AssertionError("não devia planejar de novo")

    monkeypatch.setattr(temporada, "planejar", nao_planeja)
    pronto = asyncio.run(questao.do_dia(serie="social"))
    assert pronto["ep"] == 1
    assert posts.listar()[0]["serie"] == "social"


def test_quando_da_serie_pula_dias_ocupados(limpo, monkeypatch):
    monkeypatch.setattr(questao, "_memoria", lambda: {})
    ocupado = questao.quando_da_serie("social", 0)
    posts.agendar("https://x.test/ocupado.png", "x", ocupado, serie="social")
    seguinte = questao.quando_da_serie("social", 1)
    assert seguinte != ocupado
    assert seguinte.endswith("14:00:00-03:00")


def test_cinema_abre_a_grade_da_madrugada():
    import series

    assert series.dados("cinema")["horario"] == "02:00"
    assert series.dados("cinema")["video"] is True
    assert series.bordao("cinema") == "Imagem antiga é prova, não saudade."
    assert "cinema" in series.ORDEM
