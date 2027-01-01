"""Regressão chiado/capa/marca (28/12): nenhum caminho aprova torto.

Medidos na mão antes do conserto: tortos com 36-53% da energia das
pausas entre 2-8 kHz, Kids limpo com 7,4%. A conferência não media
chiado, carimbo da fonte nem foto parada — e comercial devolvia
aprovado=True fixo, cache velho reaproveitava sem reconferir e o
estoque do longo publicava sem reconferir.
"""
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from novo import comercial, imagens, longo, midia

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"),
                                reason="sem ffmpeg no ambiente")


def _rodar(cmd):
    subprocess.run(cmd, check=True, capture_output=True, timeout=300)


@pytest.fixture(scope="module")
def videos(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("chiado-capa-marca")
    # Voz sintética com pausas + chiado 2-8 kHz nas pausas (torto) e
    # o mesmo sem chiado, só cama baixa (limpo).
    base = ["ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i",
            "testsrc2=size=720x1280:rate=15:duration=9",
            "-f", "lavfi", "-i",
            "sine=frequency=250:duration=9:sample_rate=48000"]
    _rodar(base + ["-f", "lavfi", "-i",
                   "anoisesrc=d=9:c=white:a=0.08:r=48000",
                   "-filter_complex",
                   "[1:a]volume='0.6*lt(mod(t,2),1.2)':eval=frame[v];"
                   "[2:a]highpass=f=2000,lowpass=f=8000,volume=0.5[n];"
                   "[v][n]amix=inputs=2:normalize=0,"
                   "loudnorm=I=-14:TP=-1.5,aresample=48000,"
                   "aformat=channel_layouts=stereo[a]",
                   "-map", "0:v", "-map", "[a]", "-c:v", "libx264",
                   "-preset", "veryfast", "-crf", "28", "-c:a", "aac",
                   "-ar", "48000", "-ac", "2", "-shortest",
                   str(pasta / "chiado.mp4")])
    _rodar(base + ["-f", "lavfi", "-i",
                   "sine=frequency=440:duration=9:sample_rate=48000",
                   "-filter_complex",
                   "[1:a]volume='0.6*lt(mod(t,2),1.2)':eval=frame[v];"
                   "[2:a]volume=0.03[m];"
                   "[v][m]amix=inputs=2:normalize=0,"
                   "loudnorm=I=-14:TP=-1.5,aresample=48000,"
                   "aformat=channel_layouts=stereo[a]",
                   "-map", "0:v", "-map", "[a]", "-c:v", "libx264",
                   "-preset", "veryfast", "-crf", "28", "-c:a", "aac",
                   "-ar", "48000", "-ac", "2", "-shortest",
                   str(pasta / "limpo.mp4")])
    # Carimbo parado no canto inferior direito sobre filme mexendo.
    _rodar(["ffmpeg", "-y", "-v", "error", "-i", str(pasta / "limpo.mp4"),
            "-vf", "drawbox=x=560:y=1180:w=140:h=70:color=white:t=fill,"
                   "drawbox=x=575:y=1195:w=110:h=12:color=black:t=fill,"
                   "drawbox=x=575:y=1220:w=80:h=12:color=black:t=fill",
            "-c:a", "copy", str(pasta / "marca.mp4")])
    # Foto de produto: deslizando (comercial) e parada (capa torta).
    _rodar(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
            "testsrc2=size=800x800:duration=1:rate=1",
            "-frames:v", "1", str(pasta / "produto.jpg")])
    comercial._clip_imagem(pasta / "produto.jpg",
                           pasta / "foto-desliza.mp4", 9, False, 120)
    _rodar(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", "9",
            "-i", str(pasta / "produto.jpg"), "-vf", "scale=720:1280",
            "-c:v", "libx264", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", str(pasta / "foto-parada.mp4")])
    # Stems: música limpa audível e stem de chiado alto.
    _rodar(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
            "sine=frequency=440:duration=9:sample_rate=48000",
            "-af", "volume=0.2", "-ac", "2", str(pasta / "stem-limpo.wav")])
    _rodar(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
            "anoisesrc=d=9:c=white:a=0.5:r=48000",
            "-af", "highpass=f=2000,lowpass=f=8000", "-ac", "2",
            str(pasta / "stem-chiado.wav")])
    _rodar(["ffmpeg", "-y", "-v", "error", "-ss", "2",
            "-i", str(pasta / "limpo.mp4"), "-frames:v", "1",
            str(pasta / "capa.jpg")])
    return pasta


def test_chiado_nas_pausas_reprova_torto_e_aprova_limpo(videos):
    torto = midia._medir_chiado(videos / "chiado.mp4")
    limpo = midia._medir_chiado(videos / "limpo.mp4")
    # Calibração: torto medido 36-53% (sintético passa disso),
    # limpo tipo Kids 7,4% — limiar em 14% separa os dois.
    assert torto["fracao_pausas"] > midia.CHIADO_LIMIAR_PAUSAS
    assert torto["aprovado"] is False
    assert limpo["fracao_pausas"] <= midia.CHIADO_LIMIAR_PAUSAS
    assert limpo["aprovado"] is True


def test_chiado_no_stem_e_teto_do_stem_reprovam(videos):
    torto = midia._medir_chiado(videos / "limpo.mp4",
                                videos / "stem-chiado.wav")
    assert torto["fracao_stem"] > midia.CHIADO_LIMIAR_STEM
    assert torto["stem_db"] > midia.STEM_MUSICA_TETO_DB
    assert torto["aprovado"] is False
    limpo = midia._medir_chiado(videos / "limpo.mp4",
                                videos / "stem-limpo.wav")
    assert limpo["aprovado"] is True


def test_marca_no_canto_inferior_reprova_carimbo(videos):
    assert midia._sem_marca_fonte(videos / "marca.mp4")["aprovado"] is False
    assert midia._sem_marca_fonte(videos / "limpo.mp4")["aprovado"] is True


def test_marca_em_cena_curta_nao_some_na_mediana(videos):
    # Regressao 29/12: cena gerada de ~5s com carimbo pollinations.ai
    # num episodio de 40s aprovava porque a conferencia usava a
    # mediana de ~8 quadros. Quadro a quadro tem que reprovar.
    destino = videos / "marca-curta.mp4"
    _rodar(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
            "testsrc2=size=720x1280:rate=15:duration=40",
            "-vf",
            "drawbox=x=560:y=1180:w=140:h=70:color=white:t=fill:"
            "enable='between(t,15,20)',"
            "drawbox=x=575:y=1195:w=110:h=12:color=black:t=fill:"
            "enable='between(t,15,20)',"
            "drawbox=x=575:y=1220:w=80:h=12:color=black:t=fill:"
            "enable='between(t,15,20)'",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
            str(destino)])
    resultado = midia._sem_marca_fonte(destino)
    assert resultado["aprovado"] is False
    assert resultado["canto"]["quadros_com_carimbo"] >= 2


def test_marca_imagem_gerada_sem_prova_de_corte_reprova(videos):
    sem_prova = midia._sem_marca_fonte(
        videos / "limpo.mp4", imagens=[{"descricao": "cena"}])
    assert sem_prova["aprovado"] is False
    com_prova = midia._sem_marca_fonte(
        videos / "limpo.mp4", imagens=[{"sem_marca_fonte": True}])
    assert com_prova["aprovado"] is True


def test_capa_foto_parada_freeze_reprova_e_deslize_aprova(videos):
    parada = midia._congelamento(videos / "foto-parada.mp4")
    assert parada["maior_s"] >= 2.0 and parada["aprovado"] is False
    desliza = midia._congelamento(videos / "foto-desliza.mp4")
    assert desliza["aprovado"] is True
    assert midia._movimento(videos / "foto-parada.mp4")["aprovado"] is False


def test_comercial_conferencia_reprova_chiado_e_aprova_limpo(videos):
    # Comercial limpo de verdade: foto deslizando + áudio limpo.
    destino = videos / "comercial-limpo.mp4"
    _rodar(["ffmpeg", "-y", "-v", "error",
            "-i", str(videos / "foto-desliza.mp4"),
            "-i", str(videos / "limpo.mp4"),
            "-map", "0:v", "-map", "1:a", "-c:v", "copy",
            "-c:a", "copy", "-shortest", str(destino)])
    resultado = comercial.conferir(
        destino, videos / "stem-limpo.wav", videos / "capa.jpg",
        narracao=("Você sabe o que aconteceu? Olha isso. Estamos no "
                  "mesmo mundo? Segue aqui e comenta a palavra MUNDO "
                  "que eu te mando o resto no direct."),
        vinheta_s=5.667)
    assert resultado["aprovado"] is True
    assert resultado["itens"]["sem_chiado"] is True
    assert resultado["itens"]["sem_marca_fonte"] is True
    assert resultado["itens"]["capa_do_video"] is True
    with pytest.raises(RuntimeError, match="sem_chiado"):
        comercial.conferir(videos / "chiado.mp4",
                           videos / "stem-chiado.wav",
                           videos / "capa.jpg")


def test_comercial_cache_velho_sem_versao_nao_reaproveita(tmp_path,
                                                         monkeypatch):
    cfg = SimpleNamespace(data_dir=tmp_path, teto_render=60,
                          piper_model="")
    pasta = tmp_path / "comerciais" / "chave1"
    pasta.mkdir(parents=True)
    (pasta / "resultado.json").write_text(json.dumps(
        {"video": "https://x/velho.mp4", "aprovado": True}))
    registro = SimpleNamespace(gravar=lambda *a, **k: None)
    # Sem arquivo local pra reconferir, tem que regerar: a regeração
    # começa baixando as fotos (sentinela), nunca devolve o cache.
    monkeypatch.setattr(
        comercial, "_baixar_imagens",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("regerou")))
    with pytest.raises(RuntimeError, match="regerou"):
        comercial.gerar(cfg, registro,
                        {"titulo": "Fone", "narracao": "Olha esse fone.",
                         "imagens": ["https://x/1.jpg"],
                         "chave": "chave1"},
                        subir=lambda *a: "https://x/novo.mp4")
    # Cache da versão vigente com conferência aprovada reaproveita.
    (pasta / "resultado.json").write_text(json.dumps(
        {"video": "https://x/novo.mp4", "versao": comercial.VERSAO,
         "aprovado": True, "conferencia": {"aprovado": True}}))
    salvo = comercial.gerar(cfg, registro,
                            {"titulo": "Fone",
                             "narracao": "Olha esse fone.",
                             "imagens": ["https://x/1.jpg"],
                             "chave": "chave1"},
                            subir=lambda *a: "https://x/outro.mp4")
    assert salvo["video"] == "https://x/novo.mp4"


def test_kids_limpeza_chiado_e_lufs_estereo_48k(tmp_path, monkeypatch):
    comandos = []

    def rodar_falso(cmd, teto, etapa):
        comandos.append(cmd)
        for arg in cmd:
            if str(arg).endswith((".mp4", ".wav")):
                Path(arg).parent.mkdir(parents=True, exist_ok=True)
                Path(arg).write_bytes(b"x")
    monkeypatch.setattr(midia, "rodar", rodar_falso)
    monkeypatch.setattr(midia, "duracao", lambda arquivo: 40.0)
    loud = iter([{"lufs": -20.0, "pico_tp": -3.0},
                 {"lufs": -14.0, "pico_tp": -1.5}])
    monkeypatch.setattr(midia, "_loudness", lambda arquivo: next(loud))
    corte = {"arquivo": str(tmp_path / "corte.mp4"), "duracao_s": 40.0,
             "trechos": [{}], "aprovado": True}
    leg = {"arquivo": str(tmp_path / "leg.ass"), "aprovado": True}
    midia.montar_kids(corte, leg, tmp_path / "video.mp4", tmp_path)
    filtro = comandos[0][comandos[0].index("-filter_complex") + 1]
    # Kids era o único caminho sem limpeza de chiado.
    assert "afftdn" in filtro and "highpass" in filtro
    assert "lowpass" in filtro
    # Segunda passada LUFS com -ar/-ac (antes voltava sem formato).
    segunda = comandos[1]
    assert segunda[segunda.index("-ar") + 1] == "48000"
    assert segunda[segunda.index("-ac") + 1] == "2"


def test_kids_lufs_nao_engole_excecao(tmp_path, monkeypatch):
    monkeypatch.setattr(midia, "rodar", lambda cmd, teto, etapa: None)
    monkeypatch.setattr(midia, "duracao", lambda arquivo: 40.0)
    monkeypatch.setattr(
        midia, "_loudness",
        lambda arquivo: (_ for _ in ()).throw(
            RuntimeError("loudness nao medido")))
    corte = {"arquivo": str(tmp_path / "corte.mp4"), "duracao_s": 40.0,
             "trechos": [{}], "aprovado": True}
    leg = {"arquivo": str(tmp_path / "leg.ass"), "aprovado": True}
    with pytest.raises(RuntimeError, match="loudness"):
        midia.montar_kids(corte, leg, tmp_path / "video.mp4", tmp_path)


def test_longo_ganho_musica_sem_chiado_menos30_teto2(tmp_path,
                                                     monkeypatch):
    capturado = {}
    monkeypatch.setattr(longo.midia, "_trilha", lambda serie: "epica")
    monkeypatch.setattr(longo.midia, "_musica",
                        lambda pasta, trilha, teto=180: tmp_path / "m.mp3")
    monkeypatch.setattr(
        longo.midia, "_gain_musica",
        lambda arquivo, alvo_db=-30.0, teto=2.0: capturado.update(
            alvo_db=alvo_db, teto=teto) or 1.0)
    monkeypatch.setattr(longo.midia, "duracao", lambda p: 25.0)
    monkeypatch.setattr(longo.midia, "rodar", lambda cmd, *a, **k: None)
    monkeypatch.setattr(longo.midia, "_registrar_uso", lambda trilha: None)
    monkeypatch.setattr(longo.midia, "prepend_vinheta",
                        lambda origem, destino, pasta, **k: {
                            "vinheta_mundo": True, "vinheta": "vinheta-a.mp4",
                            "vinheta_s": 4.467, "duracao_s": 29.467})
    tomadas = [{"video": str(tmp_path / "a.mp4"), "voz": {},
                "fala": "Era uma vez."}]
    longo._montar(tomadas, tmp_path / "voz.wav", tmp_path / "v.mp4",
                  tmp_path, "documentario", teto=60)
    assert capturado == {"alvo_db": -30.0, "teto": 2.0}


def test_longo_estoque_reprovado_nao_publica_e_regera(tmp_path,
                                                      monkeypatch):
    cfg = SimpleNamespace(data_dir=tmp_path, teto_render=60,
                          piper_model="")
    pasta = tmp_path / "longos" / "historia1"
    pasta.mkdir(parents=True)
    (pasta / "video.mp4").write_bytes(b"torto")
    (pasta / "pronto.json").write_text(json.dumps(
        {"pronto": True, "formato_versao": 3, "conferencia": {}}))
    registro = SimpleNamespace(gravar=lambda *a, **k: None)
    roteiro = {"titulo": "Historia", "cenas": [{"fala": "x",
                                                "busca": ["y"]}]}
    monkeypatch.setattr(longo, "aprovar", lambda r: {**r,
                                                     "aprovado": True})
    monkeypatch.setattr(
        longo, "_reconferir_estoque",
        lambda *a: (_ for _ in ()).throw(
            RuntimeError("conferencia longa reprovou: sem_chiado")))
    publicou = []
    monkeypatch.setattr(longo.youtube, "publicar",
                        lambda *a, **k: publicou.append(a))
    # Regeração começa buscando banidos (sentinela): prova que não
    # publicou o estoque torto e caiu pra regerar/segurar.
    monkeypatch.setattr(
        longo.fontes, "carregar_banidos",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("regerou")))
    with pytest.raises(RuntimeError, match="regerou"):
        longo.gerar(cfg, registro,
                    {"roteiro": roteiro, "chave": "historia1",
                     "publicar": True})
    assert publicou == []


def test_imagens_corte_da_marca_falha_reprova_e_nao_recorta(tmp_path):
    ruim = tmp_path / "ruim.jpg"
    ruim.write_bytes(b"nao e imagem" * 100)
    with pytest.raises(RuntimeError, match="marca"):
        imagens._cortar_faixa_da_marca(ruim, altura_pedida=200)
    boa = tmp_path / "boa.jpg"
    _rodar(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
            "testsrc2=size=100x200:duration=1:rate=1",
            "-frames:v", "1", str(boa)])
    imagens._cortar_faixa_da_marca(boa, altura_pedida=200)
    assert imagens._altura(boa) == 180
    # Cache já cortado não corta de novo (senão encolhe a cada uso).
    imagens._cortar_faixa_da_marca(boa, altura_pedida=200)
    assert imagens._altura(boa) == 180
