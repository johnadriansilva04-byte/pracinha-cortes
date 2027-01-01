"""Legenda ancorada no áudio, trilha por série e erro de pedido (422)."""
import json

import pytest

from novo import erros, midia


def _segundos(texto):
    h, m, s = texto.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def _dialogos(arquivo):
    linhas = []
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        if not linha.startswith("Dialogue: 0,"):
            continue
        campos = linha.split(",", 9)
        if campos[3] != "Legenda":
            continue
        linhas.append((_segundos(campos[1]), _segundos(campos[2]), campos[9]))
    return linhas


def test_blocos_ancorados_ficam_dentro_da_janela_da_frase():
    frases = ["Curta.", "Uma segunda frase bem maior com muitas palavras aqui."]
    tempos = [{"inicio": 0.0, "fim": 2.0}, {"inicio": 2.4, "fim": 8.0}]

    blocos = midia._blocos_ancorados(frases, tempos)

    primeiros = [b for b in blocos if b[0] < 2.4]
    segundos = [b for b in blocos if b[0] >= 2.4]
    assert primeiros and all(0.0 <= t0 and t1 <= 2.0 for t0, t1, _ in primeiros)
    assert segundos and all(2.4 <= t0 and t1 <= 8.0 for t0, t1, _ in segundos)


def test_bloco_da_segunda_frase_comeca_na_janela_real_e_nao_pela_contagem():
    # Pelo método antigo (proporcional ao total de palavras), a segunda
    # frase começaria em 8 * 2/11 = 1,45s: antes até de a frase ser falada.
    frases = ["Curta.", "Uma segunda frase bem maior com muitas palavras aqui."]
    tempos = [{"inicio": 0.0, "fim": 2.0}, {"inicio": 2.4, "fim": 8.0}]

    blocos = midia._blocos_ancorados(frases, tempos)

    assert round(blocos[1][0], 2) == 2.4


def test_legenda_usa_a_janela_da_frase_quando_a_voz_traz_os_tempos(tmp_path):
    roteiro = {"roteiro": "Um. Dois tres quatro cinco seis. Sete oito nove dez onze doze."}
    tempos = [{"inicio": 0.0, "fim": 1.2},
              {"inicio": 1.5, "fim": 4.0},
              {"inicio": 4.4, "fim": 8.0}]
    voz = {"aprovado": True, "duracao_s": 8.0, "frases_tempo": tempos}

    saida = midia.legenda(roteiro, voz, "PRACINHA", tmp_path / "legenda.ass")

    assert saida["ancorada"] is True
    falas = _dialogos(tmp_path / "legenda.ass")
    assert falas
    assert falas[0][0] <= 1.25
    assert falas[-1][1] <= 8.06
    assert all(b[0] >= a[0] for a, b in zip(falas, falas[1:]))


def test_legenda_sem_tempos_cai_na_proporcional(tmp_path):
    roteiro = {"roteiro": " ".join(f"p{i}" for i in range(10)) + "."}
    voz = {"aprovado": True, "duracao_s": 6.0}

    saida = midia.legenda(roteiro, voz, "PRACINHA", tmp_path / "legenda.ass")

    assert saida["ancorada"] is False
    assert saida["trechos"] == 2


def test_legenda_com_frases_desalinhadas_nao_ancora(tmp_path):
    roteiro = {"roteiro": "Um. Dois. Tres."}
    voz = {"aprovado": True, "duracao_s": 4.0,
           "frases_tempo": [{"inicio": 0.0, "fim": 1.0}]}

    saida = midia.legenda(roteiro, voz, "PRACINHA", tmp_path / "legenda.ass")

    assert saida["ancorada"] is False


def test_trilha_respeita_o_mapa_por_serie(monkeypatch):
    mapa = {"cinema": {"titulo": "A", "licenca": "cc0", "url": "https://x/a.mp3"}}
    monkeypatch.setenv("MUSICAS_SERIE", json.dumps(mapa))

    assert midia._trilha("cinema")["url"] == "https://x/a.mp3"
    assert midia._trilha("outra") in midia.CATALOGO


def test_acervo_nao_repete_ate_esgotar(monkeypatch):
    """Todo vídeo saía com a mesma música: o acervo tinha uma faixa só."""
    monkeypatch.delenv("MUSICAS_SERIE", raising=False)

    tocadas = []
    for _ in range(len(midia._acervo())):
        faixa = midia._trilha("")
        tocadas.append(faixa["url"])
        midia._registrar_uso(faixa)

    assert len(set(tocadas)) == len(midia._acervo())
    assert len(midia._ultimas()) == len(tocadas)


def test_rodizio_pula_as_ultimas_e_nao_morre(monkeypatch):
    monkeypatch.delenv("MUSICAS_SERIE", raising=False)
    for faixa in midia._acervo():
        midia._registrar_uso(faixa)   # tudo já tocou

    escolhida = midia._trilha("")
    assert escolhida["url"] in {f["url"] for f in midia._acervo()}


def test_acervo_aceita_faixa_do_dono(monkeypatch):
    monkeypatch.delenv("MUSICAS_SERIE", raising=False)
    monkeypatch.setenv("MUSICAS_EXTRA", json.dumps(
        [{"titulo": "Minha", "licenca": "propria", "url": "https://x/minha.mp3"}]))

    urls = [f["url"] for f in midia._acervo()]
    assert "https://x/minha.mp3" in urls
    assert len(urls) == len(set(urls))


def test_pedido_invalido_responde_codigo_campo_e_acao():
    erro = erros.PedidoInvalido("ROTEIRO_INVALIDO", "curto demais",
                                campo="roteiro", acao="acrescente 3 palavras",
                                detalhes=["90 palavras fora de 85-125"])

    corpo = erro.corpo()

    assert corpo["ok"] is False
    assert corpo["codigo"] == "ROTEIRO_INVALIDO"
    assert corpo["campo"] == "roteiro"
    assert corpo["acao"] == "acrescente 3 palavras"
    assert corpo["detalhes"] == ["90 palavras fora de 85-125"]


def test_roteiro_curto_vira_pedido_invalido_e_nao_erro_500():
    with pytest.raises(erros.PedidoInvalido) as capturado:
        midia.aprovar_roteiro({"roteiro": "Curto demais?"})

    assert capturado.value.codigo == "ROTEIRO_INVALIDO"
    assert capturado.value.campo == "roteiro"


def test_roteiro_vazio_vira_pedido_invalido():
    with pytest.raises(erros.PedidoInvalido) as capturado:
        midia.aprovar_roteiro({})

    assert capturado.value.codigo == "ROTEIRO_VAZIO"


def test_legenda_tem_sombra_e_fade_para_nao_sumir_no_ceu_claro(tmp_path):
    roteiro = {"roteiro": "Um dois tres quatro cinco. Seis sete oito nove dez."}
    voz = {"aprovado": True, "duracao_s": 6.0}

    midia.legenda(roteiro, voz, "PRACINHA", tmp_path / "legenda.ass")

    texto = (tmp_path / "legenda.ass").read_text(encoding="utf-8")
    assert "ScaledBorderAndShadow: yes" in texto
    assert "&H96000000" in texto          # sombra preta 60%
    assert "MarginV" in texto and ",190" in texto
    assert "{\\fad(90,60)}" in texto


def _filtro_de_montagem(monkeypatch, tmp_path, serie=""):
    capturado = {}
    monkeypatch.setattr(midia, "rodar", lambda cmd, teto, etapa: capturado.update(cmd=cmd))
    monkeypatch.setattr(midia, "duracao", lambda arquivo: 40.8)
    monkeypatch.setattr(midia, "_musica", lambda pasta, trilha, teto=120: tmp_path / "m.mp3")
    monkeypatch.setattr(midia, "prepend_vinheta",
                        lambda origem, destino, pasta, **k: {
                            "vinheta_mundo": True, "vinheta": "vinheta-a.mp4",
                            "vinheta_s": 4.467, "duracao_s": 45.267})
    corte = {"arquivo": "c.mp4", "trechos": [{}], "aprovado": True}
    voz = {"arquivo": "v.wav", "duracao_s": 40.0, "aprovado": True}
    leg = {"arquivo": "l.ass", "aprovado": True}

    midia.montar(corte, voz, leg, tmp_path / "o.mp4", tmp_path, serie=serie)

    return capturado["cmd"][capturado["cmd"].index("-filter_complex") + 1]


def test_gancho_sem_zoom_nao_corta_borda(monkeypatch, tmp_path):
    # Dono reprovou (27/12): zoom no gancho cortava as bordas.
    filtro = _filtro_de_montagem(monkeypatch, tmp_path)

    assert "ZOOM" not in filtro
    assert "crop=720:1280" not in filtro
    assert "eq=saturation=1.12" in filtro


def test_subida_da_trilha_vem_depois_do_compressor(monkeypatch, tmp_path):
    # Antes do sidechain o compressor come a diferença e o CTA não sobe.
    filtro = _filtro_de_montagem(monkeypatch, tmp_path)

    compressor = filtro.index("sidechaincompress")
    subida = filtro.index("min(max((t-")
    assert compressor < subida
    assert "eval=frame" in filtro[subida:subida + 120]


def test_montagem_mistura_os_efeitos(monkeypatch, tmp_path):
    filtro = _filtro_de_montagem(monkeypatch, tmp_path)

    assert "[3:a]" in filtro
    assert "amix=inputs=3" in filtro


def test_eventos_do_reel_abrem_no_gancho_e_fecham_no_cta():
    voz = {"frases_tempo": [{"inicio": 0.0}, {"inicio": 5.0},
                            {"inicio": 9.0}]}

    eventos = midia._eventos_reel(voz, gancho=2.0, total=40.0)

    assert eventos[0] == {"tipo": "hit", "em": 0.05}
    assert {"tipo": "whoosh", "em": 2.0} in eventos
    assert {"tipo": "pop", "em": 5.0} in eventos
    assert {"tipo": "whoosh", "em": 37.0} in eventos


def test_catalogo_fica_em_cache_e_nao_baixa_de_novo(monkeypatch):
    chamadas = {"n": 0}

    def buscar():
        chamadas["n"] += 1
        return [{"id": "78_x"}]

    monkeypatch.delenv("BUSCA_DESLIGADA", raising=False)
    monkeypatch.setattr(midia, "_buscar_catalogo", buscar)

    midia._catalogo()
    midia._catalogo()

    assert chamadas["n"] == 1


def test_catalogo_sobrevive_com_a_rede_fora(monkeypatch):
    monkeypatch.delenv("BUSCA_DESLIGADA", raising=False)
    (midia._pasta_dados() / midia.CATALOGO_ARQUIVO).write_text(
        json.dumps({"baixado_em": 0, "itens": [{"id": "antigo"}]}),
        encoding="utf-8")

    def sem_rede():
        raise OSError("sem rede")

    monkeypatch.setattr(midia, "_buscar_catalogo", sem_rede)

    assert midia._catalogo() == [{"id": "antigo"}]


def test_resolver_guarda_a_url_e_nao_consulta_de_novo(monkeypatch):
    consultas = {"n": 0}

    def meta(url, teto=60):
        consultas["n"] += 1
        return {"files": [{"name": "a.mp3", "size": 500_000}]}

    monkeypatch.setattr(midia, "_get_json", meta)
    monkeypatch.setattr(midia, "_viva", lambda url: True)
    item = {"id": "78_x", "titulo": "X"}

    primeira = midia._resolver(item)
    segunda = midia._resolver(item)

    assert primeira["url"].endswith("/a.mp3")
    assert segunda["url"] == primeira["url"]
    assert consultas["n"] == 1


def test_sorteio_usa_a_pasta_do_dono(monkeypatch, tmp_path):
    pasta = tmp_path / "minhas"
    pasta.mkdir()
    (pasta / "uma.mp3").write_bytes(b"x" * 200_000)
    monkeypatch.setenv("MUSICAS_PASTA", str(pasta))

    faixa = midia._trilha("")

    assert faixa["url"].endswith("uma.mp3")


def test_musica_local_entra_sem_baixar(tmp_path):
    origem = tmp_path / "faixa.mp3"
    origem.write_bytes(b"a" * 200_000)

    destino = midia._musica(tmp_path, {"url": str(origem)})

    assert destino.exists() and destino.stat().st_size == 200_000


# ---------- ganho da trilha por faixa ----------

def test_ganho_normaliza_faixa_quieta(monkeypatch):
    """Faixa quieta precisa de ganho ACIMA de 1: era o caso reprovado."""
    from novo import midia

    monkeypatch.setattr(midia, "_media_db", lambda _a: -34.0)
    ganho = midia._gain_musica("x.mp3")

    assert ganho > 1.0
    assert abs(-34.0 + 20 * __import__("math").log10(ganho) - (-30.0)) < 0.01


def test_ganho_da_cama_nao_explode_o_chiado(monkeypatch):
    """Faixa muito baixa ganhava 4x e o chiado vinha junto: teto 2.0."""
    from novo import midia

    monkeypatch.setattr(midia, "_media_db", lambda _a: -52.0)
    assert midia._gain_musica("x.mp3") == 2.0


def test_ganho_abaixa_faixa_alta(monkeypatch):
    from novo import midia

    monkeypatch.setattr(midia, "_media_db", lambda _a: -20.0)
    assert abs(midia._gain_musica("x.mp3") - 10 ** (-10 / 20)) < 0.001


def test_ganho_sem_medicao_cai_no_padrao(monkeypatch):
    from novo import midia

    monkeypatch.setattr(midia, "_media_db", lambda _a: -99.0)
    assert midia._gain_musica("x.mp3") == 0.55

    def explode(_a):
        raise OSError("ffmpeg sumiu")

    monkeypatch.setattr(midia, "_media_db", explode)
    assert midia._gain_musica("x.mp3") == 0.55


def test_ganho_nao_explode_com_faixa_absurda(monkeypatch):
    from novo import midia

    monkeypatch.setattr(midia, "_media_db", lambda _a: -60.5)
    assert 0.12 <= midia._gain_musica("x.mp3") <= 2.0


# ---------- encode que o Instagram aceita ----------

def test_reels_saem_yuv420p_com_moov_na_frente():
    """Sem yuv420p o Instagram reencoda; sem faststart o upload engasga.
    Conferido de verdade num encode: h264 (High) yuv420p, moov antes
    do mdat. Aqui só garanto que a flag não sai do comando."""
    import pathlib

    raiz = pathlib.Path(__file__).resolve().parents[1]
    for nome in ("novo/midia.py", "novo/comercial.py", "novo/longo.py"):
        fonte = (raiz / nome).read_text(encoding="utf-8")
        assert '"-pix_fmt", "yuv420p"' in fonte, nome
        assert '"-movflags", "+faststart"' in fonte, nome


def test_voz_entra_sem_chiado_e_com_gate(monkeypatch, tmp_path):
    """Chiado atrás da voz era o piso do TTS; afftdn e gate fecham."""
    filtro = _filtro_de_montagem(monkeypatch, tmp_path)
    voz = filtro[filtro.index("[1:a]"):filtro.index("[2:a]")]

    assert "afftdn" in voz
    assert "agate" in voz


def test_cama_antiga_entra_com_chiado_filtrado(monkeypatch, tmp_path):
    """Acervo é 78 rpm: chiado entre 2 e 8 kHz sai antes do ducking."""
    filtro = _filtro_de_montagem(monkeypatch, tmp_path)
    cama = filtro[filtro.index("[2:a]"):filtro.index("[3:a]")]

    assert "afftdn" in cama
    assert "lowpass=f=5200" in cama
    assert "highpass=f=70" in cama


def test_janela_de_duracao_e_uma_so(monkeypatch, tmp_path):
    """Voz aceitava 30-46s e a montagem exigia 35-50s: voz de 32s morria."""
    assert (midia.CORPO_MIN_S, midia.CORPO_MAX_S) == (30.0, 46.0)
    assert midia.DUR_MIN_S == (30.0 + midia.VINHETA_S
                               + midia.SUBTITULO_SEGURA_S
                               + midia.VINHETA_FECHO_S
                               - 2 * midia.TRANSICAO_VINHETA_S
                               - midia.TRANSICAO_S)

    monkeypatch.setattr(midia, "rodar", lambda cmd, teto, etapa: None)
    monkeypatch.setattr(midia, "duracao", lambda arquivo: 40.8)
    monkeypatch.setattr(midia, "_musica", lambda pasta, trilha, teto=120: tmp_path / "m.mp3")
    monkeypatch.setattr(midia, "prepend_vinheta",
                        lambda origem, destino, pasta, **k: {
                            "vinheta_mundo": True, "vinheta": "vinheta-a.mp4",
                            "vinheta_s": 4.467, "duracao_s": 45.267})
    corte = {"arquivo": "c.mp4", "trechos": [{}], "aprovado": True}
    leg = {"arquivo": "l.ass", "aprovado": True}

    curto = {"arquivo": "v.wav", "duracao_s": 30.5, "aprovado": True}
    midia.montar(corte, curto, leg, tmp_path / "a.mp4", tmp_path)

    longe = {"arquivo": "v.wav", "duracao_s": 28.0, "aprovado": True}
    import pytest
    with pytest.raises(RuntimeError, match="corpo .* fora de 30-46s"):
        midia.montar(corte, longe, leg, tmp_path / "b.mp4", tmp_path)


def test_voz_edge_repete_a_frase_quando_a_conexao_cai(monkeypatch, tmp_path):
    # 27/12: longo Henrietta morreu com "close code 1006" do edge;
    # uma frase caída não pode derrubar a cena inteira.
    tentativas = []

    class R:
        def __init__(self, rc, err=""):
            self.returncode = rc
            self.stderr = err

    def falso_run(cmd, **kw):
        tentativas.append(cmd)
        destino = cmd[cmd.index("--write-media") + 1]
        if len(tentativas) < 3:
            return R(1, "close code 1006")
        with open(destino, "wb") as f:
            f.write(b"mp3")
        return R(0)

    monkeypatch.setattr(midia.subprocess, "run", falso_run)
    monkeypatch.setattr(midia.time, "sleep", lambda s: None)
    mp3 = tmp_path / "frase.mp3"
    midia._edge_frase("Uma frase qualquer.", mp3, 60)
    assert len(tentativas) == 3
    assert mp3.stat().st_size > 0


def test_montagem_sai_estereo_48k(monkeypatch, tmp_path):
    filtro = _filtro_de_montagem(monkeypatch, tmp_path)
    assert "aresample=48000,aformat=channel_layouts=stereo[aout]" in filtro
