"""Roteiro do formato longo: validação antes de gastar render."""
import pytest

from novo import longo


def _roteiro(palavras=100, cenas=6):
    fala = "palavra " * palavras
    buscas = ["guerra", "batalha", "vitoria", "cerco", "fuga", "tratado"]
    return {
        "titulo": "A história",
        "cenas": [{"fala": fala, "busca": [buscas[i % len(buscas)]]}
                  for i in range(cenas)],
    }


def test_aprovar_roteiro_valido():
    r = longo.aprovar(_roteiro())
    assert r["aprovado"] and r["titulo"] == "A história"


def test_cenas_demais_recusa():
    r = _roteiro()
    r["cenas"] = r["cenas"] * 6  # 18 cenas
    with pytest.raises(Exception):
        longo.aprovar(r)


def test_cena_sem_busca_recusa():
    r = _roteiro()
    r["cenas"][0]["busca"] = []
    with pytest.raises(Exception):
        longo.aprovar(r)


def test_texto_curto_demais_recusa():
    # 6 cenas x 30 palavras = 180, abaixo do mínimo de história
    r = _roteiro(palavras=30)
    r["titulo"] = "x"
    with pytest.raises(Exception):
        longo.aprovar(r)


def test_sem_titulo_recusa():
    r = _roteiro()
    r["titulo"] = ""
    with pytest.raises(Exception):
        longo.aprovar(r)


def test_pedido_repetido_devolve_o_video_que_ja_subiu(tmp_path, monkeypatch):
    """Deploy no meio da produção reenfileira: não sobe segunda cópia."""
    chave = "historia-x"
    pasta = tmp_path / "longos" / chave
    pasta.mkdir(parents=True)
    (pasta / "resultado.json").write_text(
        '{"ok": true, "youtube": "https://youtu.be/abc", "video_id": "abc"}',
        encoding="utf-8")

    class Cfg:
        data_dir = tmp_path

    class Registro:
        def __init__(self):
            self.linhas = []

        def gravar(self, *a):
            self.linhas.append(a)

    def nao_chama(*a, **k):
        raise AssertionError("não devia produzir de novo")

    monkeypatch.setattr(longo.midia, "narrar_longo", nao_chama)
    registro = Registro()
    pedido = {"chave": chave, "roteiro": _roteiro()}
    resultado = longo.gerar(Cfg(), registro, pedido)
    assert resultado["youtube"] == "https://youtu.be/abc"
    assert any(l[1] == "REAPROVEITOU" for l in registro.linhas)


def test_montagem_estica_o_video_quando_a_voz_e_maior(tmp_path, monkeypatch):
    """Corte em quadro-chave deixa o vídeo menor: a voz não pode ser cortada."""
    destino = tmp_path / "video.mp4"
    stem = tmp_path / "musica-stem.wav"
    voz = tmp_path / "voz-total.wav"
    voz.write_bytes(b"")
    tomadas = [{"video": str(tmp_path / "a.mp4")},
               {"video": str(tmp_path / "b.mp4")}]
    comandos = []

    monkeypatch.setattr(longo.midia, "_trilha", lambda serie: "epica")
    monkeypatch.setattr(longo.midia, "_musica",
                        lambda pasta, trilha, teto=180: tmp_path / "m.mp3")
    monkeypatch.setattr(longo.midia, "duracao",
                        lambda p: 60.0 if str(p) == str(voz) else 25.0)
    monkeypatch.setattr(longo.midia, "rodar",
                        lambda cmd, *a, **k: comandos.append(cmd))
    monkeypatch.setattr(
        longo.midia, "prepend_vinheta",
        lambda origem, destino, pasta, **k: {
            "vinheta_mundo": True, "vinheta": "vinheta-a.mp4",
            "vinheta_s": 4.467, "duracao_s": 64.467})
    longo._montar(tomadas, voz, destino, tmp_path, "documentario", teto=60)

    filtro = comandos[0][comandos[0].index("-filter_complex") + 1]
    # 60s de voz - 50s de vídeo = 10s de sobra SEM quadro congelado
    # (28/12): repete o rabo do filme em movimento, nunca tpad clone.
    assert "tpad=stop_mode=clone" not in filtro
    assert "trim=40.000:50.000" in filtro


def test_montagem_de_verdade_gera_um_video_com_uma_trilha(tmp_path, monkeypatch):
    """A montagem longa roda ffmpeg de verdade: a voz entra em dois
    filtros (ducking e mixagem) e cada saída só pode ser usada uma vez.
    Foi assim que o formato longo nunca saiu do lugar."""
    import json
    import shutil
    import subprocess

    if not shutil.which("ffmpeg"):
        pytest.skip("sem ffmpeg no ambiente")

    def clipe(nome):
        destino = tmp_path / nome
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
             "testsrc=size=1280x720:rate=30:duration=1.5",
             "-c:v", "libx264", "-preset", "ultrafast",
             "-pix_fmt", "yuv420p", str(destino)], check=True)
        return str(destino)

    tomadas = [{"video": clipe("a.mp4")}, {"video": clipe("b.mp4")}]
    voz = tmp_path / "voz.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         "sine=frequency=220:duration=2.5", "-ar", "44100", "-ac", "1",
         str(voz)], check=True)

    musica = tmp_path / "musica.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         "sine=frequency=110:duration=4", "-c:a", "libmp3lame",
         str(musica)], check=True)
    monkeypatch.setattr(longo.midia, "_musica",
                        lambda pasta, trilha, teto=180: musica)
    montagem = longo._montar(tomadas, voz, tmp_path / "video.mp4", tmp_path,
                             "documentario", teto=300)

    assert 8.0 <= montagem["duracao_s"] <= 8.5  # corpo+vinheta+fecho-transições
    assert montagem["vinheta_mundo"] is True
    info = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,width,height", "-of", "json",
         montagem["arquivo"]], capture_output=True, text=True).stdout
    streams = json.loads(info)["streams"]
    video = [s for s in streams if s["codec_type"] == "video"][0]
    assert (video["width"], video["height"]) == (1280, 720)
    assert sum(1 for s in streams if s["codec_type"] == "audio") == 1


def test_cena_soma_fontes_ate_cobrir(tmp_path, monkeypatch):
    """Henrietta Lacks 26/12: nenhuma fonte cobria 40s sozinha e a
    história morreu. Cena tem que somar trechos até cobrir."""
    from pathlib import Path

    class Cfg:
        teto_render = 60

    class Registro:
        def gravar(self, *a):
            pass

    candidatos = [{"identifier": f"fonte-{i}", "duracao_s": 30}
                  for i in range(4)]
    monkeypatch.setattr(longo.fontes, "buscar",
                        lambda *a, **k: candidatos)
    monkeypatch.setattr(
        longo.fontes, "baixar",
        lambda c, pasta, registro, roteiro=None: {
            "identificador": c["identifier"], "duracao_s": 30,
            "titulo": c["identifier"], "licenca": "CC", "url_item": ""})

    def selecionar(filme, segundos, roteiro=None, teto=60):
        if segundos > 16:
            raise RuntimeError("faltou trecho bom")
        return {"trechos": [{"inicio_s": 0, "duracao_s": segundos}]}

    monkeypatch.setattr(longo.midia, "selecionar", selecionar)
    monkeypatch.setattr(longo.clipes, "cortar_janela",
                        lambda filme, ini, dur, destino, teto=60:
                        str(destino))
    monkeypatch.setattr(longo.clipes, "juntar",
                        lambda partes, destino, teto=60: destino)
    monkeypatch.setattr(longo.midia, "rodar", lambda *a, **k: None)
    monkeypatch.setattr(longo.midia, "duracao", lambda p: 40.0)
    cena = {"fala": "x", "busca": ["laboratorio celulas"]}
    r = longo._cobrir_cena(Cfg(), Registro(), cena, 0, 40.0,
                           tmp_path, set(), 6)
    assert r["duracao_s"] == 40.0
    assert r["fontes_somadas"] >= 3


def test_cena_alarga_busca_ate_cobrir(tmp_path, monkeypatch):
    """Cena 4 da Henrietta somou 0s: primeiros candidatos falham,
    busca alarga e a cena cobre em vez de desistir."""
    chamadas = {"n": 0}
    def buscar(mini, registro, banidos, serie=""):
        chamadas["n"] += 1
        if chamadas["n"] == 1:
            return [{"identifier": f"ruim{i}"} for i in range(10)]
        return [{"identifier": "boa", "duracao_s": 120}]
    monkeypatch.setattr(longo.fontes, "buscar", buscar)
    def baixar(cand, destino, registro, roteiro=None):
        if cand["identifier"].startswith("ruim"):
            raise RuntimeError("sem mp4")
        return {"identificador": "boa", "arquivo": "boa.mp4",
                "duracao_s": 120.0, "titulo": "boa", "licenca": "cc"}
    monkeypatch.setattr(longo.fontes, "baixar", baixar)
    monkeypatch.setattr(longo.midia, "selecionar",
        lambda filme, segundos, roteiro, teto: {"trechos": [
            {"inicio_s": 0, "duracao_s": segundos}]})
    monkeypatch.setattr(longo.clipes, "cortar_janela",
        lambda filme, i, d, destino, teto: str(destino))
    monkeypatch.setattr(longo.clipes, "juntar",
        lambda partes, destino, teto: destino)
    monkeypatch.setattr(longo.midia, "rodar", lambda *a, **k: None)
    monkeypatch.setattr(longo.midia, "duracao", lambda p: 39.0)
    class Cfg: teto_render = 60
    class Reg:
        def gravar(self, *a): pass
    cena = {"fala": "x", "busca": ["henrietta lacks cells"],
            "termos_obrigatorios": ["henrietta"]}
    r = longo._cobrir_cena(Cfg(), Reg(), cena, 3, 39.0, tmp_path, [], 6)
    assert r["fontes_somadas"] == 1 and chamadas["n"] >= 2


def test_montagem_longa_usa_ganho_por_faixa(tmp_path, monkeypatch):
    """Volume fixo 0.45 reprovava musica_audivel_stem (agi, 5x)."""
    voz = tmp_path / "voz-total.wav"; voz.write_bytes(b"")
    comandos = []
    monkeypatch.setattr(longo.midia, "_trilha", lambda serie: "epica")
    monkeypatch.setattr(longo.midia, "_musica",
                        lambda pasta, trilha, teto=180: tmp_path / "m.mp3")
    monkeypatch.setattr(longo.midia, "_gain_musica",
                        lambda arq, alvo_db=-30.0, teto=2.0: 1.75)
    monkeypatch.setattr(longo.midia, "duracao", lambda p: 60.0)
    monkeypatch.setattr(longo.midia, "rodar",
                        lambda cmd, *a, **k: comandos.append(cmd))
    monkeypatch.setattr(
        longo.midia, "prepend_vinheta",
        lambda origem, destino, pasta, **k: {
            "vinheta_mundo": True, "vinheta": "vinheta-a.mp4",
            "vinheta_s": 4.467, "duracao_s": 64.467})
    tomadas = [{"video": str(tmp_path / "a.mp4")}]
    longo._montar(tomadas, voz, tmp_path / "v.mp4", tmp_path, "doc", teto=60)
    filtro = comandos[0][comandos[0].index("-filter_complex") + 1]
    assert "volume=1.750" in filtro and "volume=0.45" not in filtro


def test_trechos_cortam_na_virgula_e_no_ponto():
    """Dono 28/12: longo corrido — vírgula também é respiro."""
    from novo import midia
    trechos = midia._trechos(
        "Ela entrou no hospital, viu a paciente, e ninguém sabia o "
        "nome dela. Mas as células, vivas, seguiram pelo mundo!")
    assert trechos[0].endswith(",")
    assert any(t.endswith(".") for t in trechos)
    assert midia.PAUSAS_LONGO_S[","] < midia.PAUSAS_LONGO_S["."]
    assert midia.PAUSAS_LONGO_S["."] >= 0.6


def test_gracinha_baixa_na_pontuacao_e_presenca_na_cena():
    linha = [
        {"inicio": 0.0, "fim": 2.0, "texto": "Ela entrou, viu tudo,"},
        {"inicio": 2.3, "fim": 4.0, "texto": "e ninguém sabia."},
        {"inicio": 4.7, "fim": 6.5, "texto": "Mas seguiu viva!"}]
    eventos = longo._eventos_dramaticos(linha, [4.35], 10.0)
    pops = [e for e in eventos if e["tipo"] == "pop"]
    assert pops and all(e["ganho"] <= 0.3 for e in pops)
    cena = [e for e in eventos if abs(e["em"] - 4.35) < 0.01]
    assert cena and cena[0]["ganho"] > pops[0]["ganho"]


def test_tela_preteia_no_corte_e_mexe_na_cena():
    linha = [
        {"inicio": 0.0, "fim": 2.0, "texto": "Primeira frase."},
        {"inicio": 2.7, "fim": 4.5, "texto": "Segunda frase."}]
    filtros = longo._pretear(linha, [5.3], 10.0)
    assert any("eq=brightness" in f for f in filtros)
    assert any("eval=frame" in f for f in filtros)
    assert "crop=1280:720" in longo._mexer([5.3])


def test_legenda_longo_pt_ancorada(tmp_path):
    linha = [{"inicio": 0.0, "fim": 3.0,
              "texto": "As células dela seguiram vivas pelo mundo."}]
    ass = longo._legenda_longo(linha, 10.0, tmp_path)
    texto = ass.read_text(encoding="utf-8")
    assert "PlayResX: 1280" in texto and "células" in texto


def test_perguntas_frequentes_na_tela_preta(tmp_path):
    """Dono 28/12 05:08: tela preta com pergunta, frequente."""
    linha = []
    for i in range(24):
        inicio = i * 10.0
        texto = ("Quem era ela?" if i == 5 else
                 f"Frase numero {i} da historia.")
        linha.append({"inicio": inicio, "fim": inicio + 8.0,
                      "texto": texto, "cena": i // 4})
    perguntas = longo._perguntas_tela_preta(
        linha, [40.0, 80.0, 120.0, 160.0, 200.0], 240.0)
    assert len(perguntas) >= 8
    assert all(q["texto"].endswith("?") for q in perguntas)
    assert all(0.8 <= q["fim"] - q["inicio"] <= 1.2
               for q in perguntas)
    intervalos = [b["inicio"] - a["inicio"] for a, b in
                  zip(perguntas, perguntas[1:])]
    assert intervalos and min(intervalos) >= 14.0
    ass = longo._legenda_longo(linha, 240.0, tmp_path, perguntas)
    texto = ass.read_text(encoding="utf-8")
    assert "Style: Pergunta" in texto and ",Pergunta," in texto
    filtros = longo._pretear(linha, [40.0], 240.0, perguntas)
    assert "1.00*max(0" in filtros[0]  # preto de verdade no cartão
    assert longo.FORMATO_VERSAO >= 3


def test_montagem_longa_filtra_cama_e_efeito_mais_que_curto(
        tmp_path, monkeypatch):
    """Henrietta 28/12: sem_chiado reprovava 5x. Cama do longo leva
    lowpass duplo 1400 (curto: simples 1800) e o whoosh da pontuação
    — que varre até 3,2 kHz bem na pausa medida — também é filtrado.
    Deslize contínuo entra mesmo sem fronteira de cena."""
    voz = tmp_path / "voz-total.wav"; voz.write_bytes(b"")
    comandos = []
    monkeypatch.setattr(longo.midia, "_trilha", lambda serie: "epica")
    monkeypatch.setattr(longo.midia, "_musica",
                        lambda pasta, trilha, teto=180: tmp_path / "m.mp3")
    monkeypatch.setattr(longo.midia, "duracao", lambda p: 60.0)
    monkeypatch.setattr(longo.midia, "rodar",
                        lambda cmd, *a, **k: comandos.append(cmd))
    monkeypatch.setattr(
        longo.midia, "prepend_vinheta",
        lambda origem, destino, pasta, **k: {
            "vinheta_mundo": True, "vinheta": "vinheta-a.mp4",
            "vinheta_s": 4.467, "duracao_s": 64.467})
    tomadas = [{"video": str(tmp_path / "a.mp4")}]
    longo._montar(tomadas, voz, tmp_path / "v.mp4", tmp_path, "doc",
                  teto=60)
    filtro = comandos[0][comandos[0].index("-filter_complex") + 1]
    assert "lowpass=f=1400,lowpass=f=1400[mus]" in filtro
    assert "lowpass=f=1600,lowpass=f=1600[fx]" in filtro
    assert "sin(2*PI*t/7)" in filtro  # deslize contínuo anti-freeze
    assert "sin(2*PI*t/7)" in longo._mexer([])


def test_longo_cena_parada_e_chiado_aprovam_na_trava(
        tmp_path, monkeypatch):
    """Regressão Henrietta (28/12): cena de foto parada + cama de
    gravação antiga chiada + whoosh em cada pausa reprovavam
    sem_congelamento e sem_chiado 5x, sem afrouxar limiar nenhum.
    A montagem de verdade tem que passar nas duas travas, com a
    música ainda audível no stem (>-40 dB)."""
    import shutil
    import subprocess

    if not shutil.which("ffmpeg"):
        pytest.skip("sem ffmpeg no ambiente")
    from novo import midia

    def rodar(cmd):
        subprocess.run(cmd, check=True, capture_output=True, timeout=300)

    # Cena parada: foto de laboratório segurada 14s.
    rodar(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
           "testsrc2=size=1280x720:rate=1:duration=1", "-frames:v", "1",
           str(tmp_path / "foto.jpg")])
    cena = tmp_path / "cena.mp4"
    rodar(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", "14",
           "-i", str(tmp_path / "foto.jpg"), "-vf", "fps=30,scale=1280:720",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-pix_fmt", "yuv420p", str(cena)])
    # Voz com pausa dramática longa a cada frase (2,2s fala, 0,8s respiro).
    voz = tmp_path / "voz.wav"
    rodar(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
           "sine=frequency=250:duration=14:sample_rate=48000",
           "-af", "volume='0.18*lt(mod(t,3),2.2)':eval=frame",
           "-ac", "1", str(voz)])
    # Cama 78 rpm: tom grave sob chiado branco forte.
    musica = tmp_path / "musica.wav"
    rodar(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
           "sine=frequency=330:duration=14:sample_rate=48000",
           "-f", "lavfi", "-i", "anoisesrc=d=14:c=white:a=0.5:r=48000",
           "-filter_complex",
           # Chiado de 78 rpm nao e branco ate 24 kHz: a gravacao
           # antiga ja nasce limitada, o chiado mora em 2-8 kHz.
           "[0:a]volume=0.30[m];"
           "[1:a]highpass=f=1800,lowpass=f=8000,volume=0.50[n];"
           "[m][n]amix=inputs=2:normalize=0[a]",
           "-map", "[a]", "-ac", "2", str(musica)])
    monkeypatch.setattr(longo.midia, "_trilha", lambda serie: "epica")
    monkeypatch.setattr(longo.midia, "_musica",
                        lambda pasta, trilha, teto=180: musica)
    monkeypatch.setattr(longo.midia, "_registrar_uso",
                        lambda trilha: None)
    # Frase longa unica: legenda fica parada segundos (era o trecho
    # que congelava), respiro da voz segue a cada 3s no audio.
    trechos = ["Ela entrou no hospital e ninguem sabia o nome dela."]
    tomadas = [{"video": str(cena), "pergunta": "",
                "voz": {"duracao_s": 14.0, "trechos_texto": trechos,
                        "frases_tempo": [
                            {"inicio": 0.0, "fim": 13.5}]}}]
    montagem = longo._montar(tomadas, voz, tmp_path / "video.mp4",
                             tmp_path, "documentario", teto=300)
    chiado = midia._medir_chiado(montagem["arquivo"], montagem["stem"])
    assert chiado["aprovado"] is True, chiado
    congelamento = midia._congelamento(montagem["arquivo"])
    assert congelamento["aprovado"] is True, congelamento
    assert chiado["fracao_pausas"] <= midia.CHIADO_LIMIAR_PAUSAS
    assert chiado["stem_db"] > -40  # cama filtrada, mas audível


def test_mini_roteiro_termos_sao_palavras_da_busca():
    """Rosalind 29/12: termos=frase inteira nunca casava, cena 5/6
    somou 0s com fonte 401 fora do tema."""
    mini = longo._mini_roteiro(
        {"busca": ["students science classroom dna poster"]}, 3)
    assert "science" in mini["termos"] and "dna" not in mini["termos"]
    assert all(" " not in t for t in mini["termos"])


def test_archive_mp4_acima_do_teto_pula_sem_baixar(monkeypatch, tmp_path):
    """Rosalind 29/12 cena 6: menor mp4 >600MB morria no download."""
    from novo import fontes
    monkeypatch.setattr(fontes, "_get_json", lambda url, teto=30: {
        "metadata": {"title": "laboratory"},
        "files": [{"name": "grande.mp4", "size": 700 * 1024 * 1024}]})
    chamado = []
    monkeypatch.setattr(fontes.disco, "baixar",
                        lambda *a, **k: chamado.append(a))
    class Reg:
        def gravar(self, *a): pass
    try:
        fontes._baixar_archive(
            {"identifier": "grande", "licenca": "cc"}, tmp_path, Reg())
        raise AssertionError("devia pular fonte acima do teto")
    except RuntimeError as exc:
        assert "sem mp4 aproveitavel" in str(exc)
    assert not chamado
