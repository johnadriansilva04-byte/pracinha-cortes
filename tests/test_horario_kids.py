"""Horário Kids: corte 9:16 com som original do desenho e
narração INTERCALADA do Pracinha (gancho adulto, desenho solo,
pergunta do filho no meio, desenho solo, fecho CTA aplicativo).
Sem música sobre o desenho; original é cortado na fala e volta no solo.
"""
from pathlib import Path

from novo import midia


def test_legenda_kids_tem_selo_tema_e_cta(tmp_path):
    leg = midia.legenda_kids(
        {"tema": "Steamboat Willie, 1928", "cta": "KIDS"},
        40.0, "HORÁRIO KIDS", tmp_path / "legenda.ass")
    texto = Path(leg["arquivo"]).read_text(encoding="utf-8")
    assert "HORÁRIO KIDS" in texto
    assert "Steamboat Willie, 1928" in texto
    assert "Comenta a palavra KIDS" in texto
    assert leg["aprovado"]


def test_corte_kids_leva_audio_original():
    import inspect
    fonte = inspect.getsource(midia.cortar)
    assert "audio_original" in fonte
    assert "concat=n={n}:v=1:a=1" in fonte


def test_montar_kids_corta_original_na_fala_sem_musica():
    # Dono 28/12 nao ouviu narracao: voz Kokoro ~-23 LUFS sem
    # normalizar + sidechain fraco = desenho por cima da fala.
    # Agora voz normalizada -14 e original cortado por janela.
    import inspect
    fonte = inspect.getsource(midia.montar_kids)
    assert "loudnorm=I=-14:TP=-1.5:LRA=7" in fonte
    assert "volume=0.02:enable=" in fonte
    assert "sidechaincompress" not in fonte
    assert "_trilha" not in fonte


def test_falas_kids_trinca_adulto():
    falas = midia.falas_kids({
        "cta": "KIDS",
        "roteiro": "Você sabe o nome desse desenho? Era assim que a "
                   "criançada ria. Comenta a palavra KIDS que eu te "
                   "mando o aplicativo no direct."})
    assert len(falas) == 3
    assert "nome desse desenho" in falas[0]
    assert "filho" in falas[1] and "século" in falas[1]
    assert "Comenta a palavra KIDS" in falas[2]


def test_linha_tempo_kids_desenho_respira():
    linha = midia.linha_tempo_kids([5.0, 5.0, 5.0], 44.0)
    assert linha[0]["inicio"] == 0.3
    assert linha[1]["inicio"] - linha[0]["fim"] >= 3.5
    assert linha[2]["inicio"] - linha[1]["fim"] >= 3.5
    assert linha[2]["fim"] <= 44.0
    import pytest
    with pytest.raises(RuntimeError):
        midia.linha_tempo_kids([15.0, 15.0, 15.0], 44.0)


def test_montar_kids_loudnorm_medida_e_correcao():
    # Betty Boop 28/12 reprovou audio_lufs_-14_aprox com loudnorm
    # de passada única em desenho antigo quieto com pico alto.
    import inspect
    fonte = inspect.getsource(midia.montar_kids)
    assert "measured_I=" in fonte
    assert "linear=true" in fonte
    assert "acompressor" in fonte


def test_legenda_kids_fecho_pergunta_e_cta(tmp_path):
    leg = midia.legenda_kids(
        {"tema": "Você sabe o nome desse desenho de 1930?",
         "cta": "KIDS",
         "roteiro": "Você sabe o nome? Qual cena ficou na tua cabeça? "
                    "Comenta a palavra KIDS."},
        40.0, "HORÁRIO KIDS", tmp_path / "legenda.ass")
    texto = Path(leg["arquivo"]).read_text(encoding="utf-8")
    assert "Você sabe o nome desse desenho de 1930?" in texto
    assert "Qual cena ficou na tua cabeça?" in texto
    assert "Comenta a palavra KIDS" in texto


def test_montar_kids_com_trinca_falada_executa(tmp_path):
    # Regressao 01/01/2027: montar_kids lia t["duracao_s"] da linha
    # do tempo, que so devolvia inicio/fim -> KeyError 'duracao_s'
    # em TODO Kids com narracao intercalada. Os testes antigos so
    # inspecionavam o fonte; este executa a montagem de verdade.
    import subprocess
    corte_arq = tmp_path / "corte.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=15:duration=36",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=36",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", str(corte_arq)],
        check=True, timeout=120)
    falas = []
    for i in range(3):
        arq = tmp_path / f"voz-{i}.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
             "-i", "sine=frequency=220:duration=4",
             "-ar", "48000", "-ac", "1", str(arq)],
            check=True, timeout=60)
        falas.append({"texto": f"fala {i}", "arquivo": str(arq),
                      "duracao_s": 4.0})
    linha = midia.linha_tempo_kids([4.0, 4.0, 4.0], 36.0)
    assert [t["duracao_s"] for t in linha] == [4.0, 4.0, 4.0]
    leg = midia.legenda_kids(
        {"tema": "desenho", "cta": "KIDS"}, 36.0, "HORARIO KIDS",
        tmp_path / "legenda.ass",
        falas=[{**f, **t} for f, t in zip(falas, linha)])
    montagem = midia.montar_kids(
        {"arquivo": str(corte_arq), "duracao_s": 36.0,
         "trechos": [{"inicio_s": 0}], "aprovado": True},
        leg, tmp_path / "video.mp4", tmp_path,
        voz={"falas": falas, "aprovado": True})
    assert montagem["aprovado"] and montagem["narracao_intercalada"]
    assert 30 <= montagem["duracao_s"] <= 46
    assert [t["duracao_s"] for t in montagem["falas_kids"]] == [4.0] * 3
