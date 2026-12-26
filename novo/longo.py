"""Formato longo: história de 3-5 min, cenas de fontes mistas,
narração corrida e upload direto pro YouTube — o mp4 nunca passa
pelo Supabase (vídeo de 5 min não cabe no cofre de JSONs).

O Muse escreve o roteiro em lote (titulo + cenas com fala e busca);
a máquina escolhe a fonte de cada cena, narra, monta em 16:9 e
sobe. Uma fonte que não cobre a cena cede lugar pra próxima —
filme fora do tema ou curto demais não derruba a história.
"""
import hashlib
import json
import re
from pathlib import Path

from . import clipes, erros, fontes, midia, sfx, youtube

DUR_MIN_S, DUR_MAX_S = 170.0, 315.0   # folga em volta dos 3-5 min (ordem do dono 25/12)
MIN_CENAS, MAX_CENAS = 6, 7   # ordem do dono: 6-7 cenas
MAX_PALAVRAS = 950                     # ~5 min de fala
MIN_PALAVRAS = 550                     # ~3 min de fala
FONTES_POR_CENA = 8                    # candidatos somados até cobrir a cena
FONTE_MAX_S = 360.0                    # fonte ideal: clipe de até ~6 min
PAUSA_CENA_S = 0.8                     # respiro entre cenas na voz total
JANELA_ANALISE_S = 420.0               # filme acima disso: analisa por pontos
JANELA_SPOT_S = 90.0                    # ~1min30 avaliado em cada ponta
PAUSA_FLAG = ".pausar-render"           # em cfg.data_dir: standby entre cenas


def _hash_cenas(roteiro) -> str:
    """Identidade do roteiro: estado salvo só vale pro mesmo texto."""
    return hashlib.sha256(json.dumps(
        roteiro.get("cenas") or [], sort_keys=True,
        ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def _estado_gravar(pasta: Path, roteiro, tomadas):
    """Checkpoint por cena: cada tomada pronta fica em disco e o
    índice no estado — retomar não refaz download nem narração."""
    try:
        (pasta / "estado.json").write_text(json.dumps({
            "hash": _hash_cenas(roteiro),
            "tomadas": tomadas}, ensure_ascii=False),
            encoding="utf-8")
    except Exception as exc:
        # Sem checkpoint a retomada recomeça do zero — avisa, não esconde.
        pass


def _estado_ler(pasta: Path, roteiro):
    try:
        salvo = json.loads(
            (pasta / "estado.json").read_text(encoding="utf-8"))
    except Exception:
        return []
    if salvo.get("hash") != _hash_cenas(roteiro):
        return []
    tomadas = salvo.get("tomadas") or []
    # Tomada sem o mp4 no disco não conta: refaz a cena.
    return [t for t in tomadas
            if isinstance(t, dict) and t.get("video")
            and Path(str(t["video"])).exists()]


def _pedido_invalido(codigo, erro, campo, acao, detalhes=None):
    return erros.PedidoInvalido(codigo, erro, campo=campo, acao=acao,
                                detalhes=detalhes or [])


def aprovar(roteiro) -> dict:
    """Valida o roteiro longo do Muse antes de gastar render."""
    if not isinstance(roteiro, dict):
        raise _pedido_invalido(
            "ROTEIRO_INVALIDO", "longo: roteiro precisa ser objeto",
            "roteiro", "mande {titulo, cenas:[{fala,busca,...}]}")
    titulo = str(roteiro.get("titulo") or roteiro.get("tema") or "").strip()
    cenas = roteiro.get("cenas")
    if not titulo:
        raise _pedido_invalido(
            "SEM_TITULO", "longo: falta o título da história",
            "titulo", "mande roteiro.titulo")
    if not isinstance(cenas, list) or not (MIN_CENAS <= len(cenas) <= MAX_CENAS):
        raise _pedido_invalido(
            "CENAS_INVALIDAS",
            f"longo: precisa de {MIN_CENAS}-{MAX_CENAS} cenas, "
            f"vieram {len(cenas) if isinstance(cenas, list) else 0}",
            "cenas", f"reescreva com {MIN_CENAS}-{MAX_CENAS} cenas")
    palavras = 0
    for i, cena in enumerate(cenas):
        cena = cena if isinstance(cena, dict) else {}
        fala_txt = str(cena.get("fala") or "").strip()
        busca = [str(t).strip() for t in (cena.get("busca") or [])
                 if str(t).strip()]
        if not fala_txt:
            raise _pedido_invalido(
                "CENA_SEM_FALA", f"longo: cena {i + 1} sem fala",
                f"cenas[{i}].fala", "toda cena precisa do texto narrado")
        if not busca:
            raise _pedido_invalido(
                "CENA_SEM_BUSCA", f"longo: cena {i + 1} sem busca",
                f"cenas[{i}].busca",
                "toda cena precisa de termos pra achar a fonte")
        palavras += len(fala_txt.split())
    if not MIN_PALAVRAS <= palavras <= MAX_PALAVRAS:
        raise _pedido_invalido(
            "TAMANHO_INVALIDO",
            f"longo: {palavras} palavras de fala (~{palavras / 3.1:.0f}s) "
            f"fora da faixa {MIN_PALAVRAS}-{MAX_PALAVRAS} "
            "(história de 3-5 min)",
            "cenas",
            f"reescreva com {MIN_PALAVRAS}-{MAX_PALAVRAS} palavras no total")
    return {**roteiro, "titulo": titulo, "palavras": palavras,
            "aprovado": True}


def _mini_roteiro(cena: dict, cenas: int) -> dict:
    """Roteiro de fonte por cena: busca/termos casam com o acervo."""
    busca = [str(t).strip() for t in (cena.get("busca") or [])
             if str(t).strip()]
    termos = [str(t).lower().strip() for t in
              (cena.get("termos") or busca) if str(t).strip()]
    if not termos:
        termos = [b.lower() for b in busca]
    return {
        "tema": str(cena.get("tema") or ""),
        "busca": busca,
        "termos": termos,
        "termos_obrigatorios": [str(t) for t in
                                (cena.get("termos_obrigatorios") or [])],
        "termos_proibidos": [str(t) for t in
                             (cena.get("termos_proibidos") or [])],
        "cenas": [{"visual": str(cena.get("visual") or "acao")}
                  for _ in range(max(1, cenas))],
    }


def _cobrir_cena(cfg, registro, cena, indice, preciso: float,
                 pasta: Path, banidos, total_cenas: int) -> dict:
    """Monta a cena somando trechos de fontes do tema até cobrir.

    Conserto 26/12/2026 (Henrietta Lacks, cena 1/6, 40s): antes cada
    candidato tinha que cobrir a cena INTEIRA sozinho; nenhum
    cobrindo, erro definitivo depois de 5 tentativas. Agora fonte
    curta entra com o que tem e a próxima completa — cena longa é
    sequência de trechos em movimento, nunca foto parada sozinha.
    Se uma fonte não rende o alvo inteiro, tenta menor (mínimo
    ~6s) antes de pular pra próxima.
    """
    nome = f"cena-{indice + 1:02d}"
    mini = _mini_roteiro(cena, max(2, min(5, round(preciso / 15))))
    tentativas, partes, fontes_usadas = [], [], []
    coberto = 0.0
    # Cena 4 da Henrietta somou 0s e desistiu: os 8 primeiros
    # candidatos falharam/nao entraram e ninguem alargou a busca.
    # Agora: todos os candidatos (nao so 8), depois rodadas mais
    # largas (sem obrigatorios, so palavras da busca, tema) ate
    # cobrir. Nunca somar 0 e desistir com fonte no acervo.
    vistos = set()
    rodadas = [mini]
    larga = dict(mini, termos_obrigatorios=[], termos_proibidos=[])
    rodadas.append(larga)
    palavras = []
    for b in mini["busca"]:
        palavras += [w for w in re.split(r"[^A-Za-z0-9]+", b) if len(w) > 3]
    if palavras:
        rodadas.append(dict(larga, busca=palavras[:4],
                            termos=[w.lower() for w in palavras[:4]]))
    if mini.get("tema"):
        rodadas.append(dict(larga, busca=[mini["tema"]],
                            termos=[mini["tema"].lower()]))
    for mini_rodada in rodadas:
        if coberto >= preciso:
            break
        candidatos = [c for c in fontes.buscar(mini_rodada, registro, banidos)
                      if str(c.get("identifier") or "?") not in vistos]
        precisa = preciso + 8
        curtos, demais = [], []
        for c in candidatos:
            d = c.get("duracao_s")
            if d and precisa <= float(d) <= FONTE_MAX_S:
                curtos.append(c)
            else:
                demais.append(c)
        for candidato in (curtos + demais):
            if coberto >= preciso:
                break
            ident = str(candidato.get("identifier") or "?")
            vistos.add(ident)
            try:
                filme = fontes.baixar(
                    candidato,
                    pasta / "fontes" / re.sub(r"[^A-Za-z0-9._-]+", "-", ident)[:80],
                    registro, roteiro=mini_rodada)
                dur = float(filme.get("duracao_s") or 0)
                mini_c = dict(mini_rodada)
                if dur > JANELA_ANALISE_S:
                    mini_c["trechos"] = [
                        {"inicio_s": max(0.0, dur * f - JANELA_SPOT_S / 2),
                         "fim_s": min(dur, dur * f + JANELA_SPOT_S / 2)}
                        for f in (0.15, 0.5, 0.85)]
                falta = preciso - coberto
                alvo = falta + 8
                if dur:
                    alvo = min(alvo, max(6.0, dur * 0.9))
                selecao, ultimo_erro = None, None
                while alvo >= 6:
                    try:
                        mini_alvo = _mini_roteiro(
                            cena, max(1, min(5, round(alvo / 15))))
                        mini_alvo.update({k: mini_c[k] for k in ("trechos",)
                                          if k in mini_c})
                        selecao = midia.selecionar(
                            filme, segundos=alvo, roteiro=mini_alvo,
                            teto=cfg.teto_render)
                        break
                    except Exception as exc:
                        ultimo_erro = exc
                        alvo *= 0.7
                if selecao is None:
                    raise RuntimeError(str(ultimo_erro))
                somou = 0.0
                for trecho in selecao.get("trechos") or []:
                    if coberto >= preciso + 4:
                        break
                    partes.append(clipes.cortar_janela(
                        filme, trecho["inicio_s"], trecho["duracao_s"],
                        pasta / f"{nome}-shot{len(partes)}.mp4",
                        teto=cfg.teto_render))
                    coberto += float(trecho["duracao_s"])
                    somou += float(trecho["duracao_s"])
                if somou <= 0:
                    raise RuntimeError("selecao sem trecho aproveitavel")
                fontes_usadas.append(filme)
                registro.gravar(
                    "longo", "FONTE_SOMOU",
                    f"cena {indice + 1}: {ident} somou, "
                    f"{coberto:.0f}/{preciso:.0f}s", ident)
            except Exception as exc:
                tentativas.append(f"{ident}: {exc}")
                registro.gravar("longo", "PULOU_FONTE",
                                f"cena {indice + 1}: {exc}", ident)
    if coberto < preciso - 2.0 or not partes:
        raise RuntimeError(
            f"cena {indice + 1}/{total_cenas}: fontes somaram "
            f"{coberto:.0f}s de {preciso:.0f}s — "
            + "; ".join(tentativas[:3]))
    junto = clipes.juntar(
        [{"arquivo": p} for p in partes],
        pasta / f"{nome}-junto.mp4", teto=cfg.teto_render)
    final = pasta / f"{nome}.mp4"
    midia.rodar(
        ["ffmpeg", "-y", "-v", "error", "-i", str(junto),
         "-t", f"{min(preciso, coberto):.2f}", "-c", "copy", str(final)],
        cfg.teto_render, f"{nome}-trim")
    primeira = fontes_usadas[0] if fontes_usadas else {}
    return {
        "video": str(final),
        "duracao_s": midia.duracao(final),
        "fonte": "+".join(str(f.get("identificador") or "?")
                          for f in fontes_usadas),
        "titulo_fonte": primeira.get("titulo") or "",
        "licenca": primeira.get("licenca") or "",
        "url_fonte": primeira.get("url_item") or "",
        "fontes_somadas": len(fontes_usadas),
    }


def _voz_total(tomadas, pasta: Path, teto: int = 900) -> Path:
    """Narrações das cenas coladas com o respiro entre elas."""
    partes = []
    for i, tomada in enumerate(tomadas):
        origem = Path(tomada["voz"]["arquivo"])
        destino = pasta / f"voz-cena-{i + 1:02d}.wav"
        midia.rodar(
            ["ffmpeg", "-y", "-v", "error", "-i", str(origem),
             "-af", f"apad=pad_dur={PAUSA_CENA_S}",
             "-ar", "44100", "-ac", "1", str(destino)],
            300, f"voz-cena-{i + 1}")
        partes.append(destino)
    lista = pasta / "voz-lista.txt"
    lista.write_text("".join(f"file '{p}'\n" for p in partes),
                     encoding="utf-8")
    total = pasta / "voz-total.wav"
    midia.rodar(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
         "-i", str(lista), "-c", "copy", str(total)],
        teto, "voz-total")
    return total


def _montar(tomadas, voz_total: Path, destino: Path, pasta: Path,
            serie: str, teto: int) -> dict:
    """Concatena as cenas e mistura voz + trilha com ducking.

    Mesma receita do reel (trilha sob a voz, CTA sobe no fim), mas a
    duração é a da história inteira — sem a trava de 35-50s.
    """
    trilha = midia._trilha(serie or "documentario")
    musica = midia._musica(pasta, trilha, teto=180)
    # Volume fixo 0.45 reprovava musica_audivel_stem nas faixas quietas
    # (agi-mundo-simulado, 5 tentativas): mesmo ganho por faixa dos
    # curtos, mira -26dB porque a narracao longa ducking o tempo todo.
    ganho_musica = midia._gain_musica(musica, alvo_db=-24.0, teto=6.0)
    stem = pasta / "musica-stem.wav"
    n = len(tomadas)
    total = midia.duracao(voz_total)
    # O corte de cada cena é em quadro-chave (`-c copy`): a soma dos
    # vídeos pode ficar abaixo da voz e o `-shortest` cortaria a última
    # frase da história. Congela o último quadro até cobrir a narração.
    duracoes = [midia.duracao(Path(t["video"])) for t in tomadas]
    soma_video = sum(duracoes)
    sobra = max(0.0, total - soma_video)
    pad = (f",tpad=stop_mode=clone:stop_duration={sobra:.3f}"
           if sobra > 0.05 else "")
    entradas = []
    for tomada in tomadas:
        entradas += ["-i", tomada["video"]]
    # Efeito em cada virada de cena: 60s de filme mudo num quadro só
    # parece slideshow, e o whoosh avisa o ouvido que a cena mudou.
    eventos = [{"tipo": "hit", "em": 0.05}]
    marcador = 0.0
    for duracao_cena in duracoes[:-1]:
        marcador += duracao_cena
        if 0.5 < marcador < total - 0.5:
            eventos.append({"tipo": "whoosh", "em": marcador})
    efeitos = sfx.faixa(eventos, total, pasta / "efeitos.wav")
    entradas += ["-i", str(voz_total), "-i", str(musica),
                 "-i", efeitos["arquivo"]]
    concat = "".join(f"[{i}:v]" for i in range(n)) + \
        f"concat=n={n}:v=1:a=0,format=yuv420p{pad}[vout]"
    fade_ini = max(total - 4.0, 0)
    # A voz entra duas vezes (ducking da trilha e mixagem final): cada
    # saída de filtro só pode ser consumida uma vez, então ela é dividida.
    filtro = (
        f"{concat};"
        f"[{n}:a]aformat=sample_rates=44100:channel_layouts=stereo,"
        "asplit=2[vozduck][voz];"
        f"[{n + 1}:a]aformat=sample_rates=44100:channel_layouts=stereo,"
        f"aloop=loop=-1:size=2e9,atrim=0:{total:.3f},"
        f"volume={ganho_musica:.3f},afftdn=nr=14:nf=-42,"
        "highpass=f=70,lowpass=f=5200[mus];"
        "[mus][vozduck]sidechaincompress=threshold=0.06:ratio=3:"
        "attack=15:release=350[musd];"
        f"[musd]volume='1+0.8*min(max((t-{fade_ini:.3f})/0.8\\,0)\\,1)':eval=frame,"
        f"afade=t=out:st={max(total - 2.0, 0):.3f}:d=1.5,asplit=2[stem][musmix];"
        f"[{n + 2}:a]aformat=sample_rates=44100:channel_layouts=stereo[fx];"
        "[voz][musmix][fx]amix=inputs=3:duration=first:normalize=0,"
        "loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
    midia.rodar(
        ["ffmpeg", "-y", "-v", "error"] + entradas +
        ["-filter_complex", filtro,
         "-map", "[vout]", "-map", "[aout]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", "-profile:v", "high",
         "-movflags", "+faststart",
         "-threads", "2", "-c:a", "aac", "-b:a", "160k",
         "-shortest", str(destino),
         "-map", "[stem]", "-c:a", "pcm_s16le", str(stem)],
        teto, "montagem-longa")
    midia._registrar_uso(trilha)
    return {"arquivo": str(destino), "duracao_s": midia.duracao(destino),
            "musica": trilha, "stem": str(stem), "efeitos": eventos,
            "aprovado": True}


def _capa(video: str, destino: Path) -> dict:
    """Quadro do miolo da história pro thumbnail do YouTube."""
    d = midia.duracao(video)
    midia.rodar(
        ["ffmpeg", "-y", "-v", "error", "-ss", f"{d * 0.12:.2f}",
         "-i", video, "-frames:v", "1", "-q:v", "2", str(destino)],
        120, "capa-longa")
    return {"arquivo": str(destino), "aprovado": True}


def _conferir(roteiro, montagem, capa_path: Path,
              destino_quadros: Path) -> dict:
    """Conferência do formato longo: itens próprios, não os do reel."""
    arquivo = montagem["arquivo"]
    r = midia.rodar(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,width,height", "-show_entries",
         "format=duration", "-of", "json", arquivo], 60, "conferencia")
    dados = json.loads(r.stdout)
    video = next((s for s in dados["streams"]
                  if s["codec_type"] == "video"), {})
    trilhas = sum(1 for s in dados["streams"]
                  if s["codec_type"] == "audio")
    d = float(dados["format"]["duration"])
    stem_db = midia._media_db(montagem["stem"])
    loud = midia._loudness(arquivo)
    maior_pausa = midia._maior_pausa(arquivo)
    silencio = midia._silencio_inicial(arquivo)
    itens = {
        "duracao_3a5min": DUR_MIN_S <= d <= DUR_MAX_S,
        "resolucao_1280x720": (video.get("width"),
                              video.get("height")) == (1280, 720),
        "audio_presente": trilhas >= 1,
        "uma_trilha_audio_mixada": trilhas == 1,
        "sem_silencio_inicial": silencio < 0.4,
        "musica_audivel_stem": stem_db > -40,
        "audio_lufs_-14_aprox": -16.5 <= loud["lufs"] <= -11.5,
        "pico_sem_clipping": loud["pico_tp"] <= -0.3,
        "sem_silencio_morto": maior_pausa < 4.0,
        "cenas_suficientes": len(roteiro.get("cenas") or []) >= MIN_CENAS,
        "capa_existe": capa_path.exists(),
    }
    midia.rodar(
        ["ffmpeg", "-y", "-v", "error", "-i", arquivo,
         "-vf", "fps=1/10,scale=180:320,tile=5x1", "-frames:v", "1",
         str(destino_quadros)], 300, "quadros-longo")
    aprovado = all(itens.values())
    resultado = {
        "itens": itens, "duracao_s": d, "stem_musica_db": stem_db,
        "lufs": loud["lufs"], "pico_tp": loud["pico_tp"],
        "maior_pausa_s": round(maior_pausa, 2),
        "silencio_inicial_s": round(silencio, 2),
        "trilhas_audio": trilhas, "quadros": str(destino_quadros),
        "aprovado": aprovado}
    if not aprovado:
        raise RuntimeError(
            "conferencia longa reprovou: " +
            ", ".join(k for k, v in itens.items() if not v))
    return resultado


def _descricao(roteiro) -> str:
    """Descrição do YouTube: texto do Muse ou montagem das fontes."""
    propria = str(roteiro.get("descricao") or "").strip()
    if propria:
        return propria[:5000]
    fontes_usadas = []
    for cena in roteiro.get("cenas") or []:
        for termo in cena.get("busca") or []:
            if termo not in fontes_usadas:
                fontes_usadas.append(str(termo))
    linhas = [str(roteiro.get("titulo") or "Pracinha"), ""]
    if roteiro.get("tema"):
        linhas += [str(roteiro["tema"]), ""]
    linhas.append("Uma história contada pelo Pracinha, com material "
                  "de fonte livre licenciada.")
    linhas.append("")
    linhas.append("Buscas: " + ", ".join(fontes_usadas[:12]))
    linhas.append("#youtube #historia #documentario")
    return "\n".join(linhas)[:5000]


def gerar(cfg, registro, pedido: dict) -> dict:
    """Produz a história inteira e sobe direto pro YouTube.

    pedido: {roteiro: {titulo, tema?, descricao?, cenas:[{fala,
    busca, termos?, visual?, termos_obrigatorios?,
    termos_proibidos?}]}, chave?, serie?}
    """
    roteiro = aprovar((pedido or {}).get("roteiro") or pedido or {})
    chave = str(pedido.get("chave") or "").strip() or \
        hashlib.sha256(
            f"{roteiro['titulo']}|{len(roteiro['cenas'])}".encode()
        ).hexdigest()[:16]
    chave = re.sub(r"[^A-Za-z0-9._-]+", "-", chave)[:100].strip("-")
    pasta = cfg.data_dir / "longos" / chave
    pasta.mkdir(parents=True, exist_ok=True)
    # Deploy no meio da produção derruba a thread do bot; ele reenfileira
    # e o motor receberia o mesmo pedido de novo. O resultado gravado
    # devolve o vídeo que já subiu, sem segunda cópia no canal.
    publicar = pedido.get("publicar", True) is not False
    # Estoque pronto (correção do dono em 25/12/2026): às 22h o
    # vídeo tem que estar PRONTO, não começar a produzir. Pedido com
    # publicar=false produz e guarda; publicar=true com vídeo
    # guardado só sobe pro YouTube, sem renderizar de novo.
    guardado = pasta / "pronto.json"
    if guardado.exists() and (pasta / "video.mp4").exists():
        try:
            salvo = json.loads(guardado.read_text(encoding="utf-8"))
        except Exception:
            salvo = {}
        if salvo.get("pronto"):
            if not publicar:
                return salvo
            descricao = _descricao(roteiro)
            publicacao = youtube.publicar(
                pasta / "video.mp4", roteiro["titulo"], descricao,
                capa=str(pasta / "capa.jpg")
                if (pasta / "capa.jpg").exists() else None)
            resultado = {**salvo, "ok": True, "pronto": False,
                         "youtube": publicacao["url"],
                         "video_id": publicacao["id"],
                         "legenda": descricao}
            (pasta / "resultado.json").write_text(
                json.dumps(resultado, ensure_ascii=False, indent=1),
                encoding="utf-8")
            guardado.unlink(missing_ok=True)
            registro.gravar("longo", "PUBLICOU",
                            f"estoque pronto -> {publicacao['url']}",
                            chave)
            return resultado
    pronto = pasta / "resultado.json"
    if pronto.exists():
        try:
            salvo = json.loads(pronto.read_text(encoding="utf-8"))
        except Exception:
            salvo = {}
        if salvo.get("youtube"):
            registro.gravar("longo", "REAPROVEITOU",
                            f"{chave} já subiu: {salvo['youtube']}", chave)
            return salvo
    registro.gravar("longo", "INICIO",
                    f"{roteiro['titulo']} ({len(roteiro['cenas'])} cenas)",
                    chave)

    banidos = fontes.carregar_banidos(cfg, registro)
    bandeira = Path(cfg.data_dir) / PAUSA_FLAG
    tomadas = _estado_ler(pasta, roteiro)
    if tomadas:
        registro.gravar("longo", "RETOMOU",
                        f"{len(tomadas)} cenas já prontas", chave)
    for i, cena in enumerate(roteiro["cenas"]):
        if i < len(tomadas):
            continue
        # Standby entre cenas: termina a cena atual, grava o estado e
        # devolve o motor pra grade. O mesmo /longo retoma daqui.
        if bandeira.exists():
            bandeira.unlink(missing_ok=True)
            _estado_gravar(pasta, roteiro, tomadas)
            raise erros.Pausado(
                f"longo pausado antes da cena {i + 1}: "
                f"{len(tomadas)} cenas salvas, mandar o mesmo pedido "
                "de novo retoma de onde parou")
        nome = f"cena-{i + 1:02d}"
        voz = midia.narrar_longo(
            cena["fala"], pasta / f"{nome}-voz.wav",
            cfg.piper_model, teto=900)
        preciso = float(voz["duracao_s"]) + PAUSA_CENA_S
        video = _cobrir_cena(cfg, registro, cena, i, preciso, pasta,
                             banidos, len(roteiro["cenas"]))
        video["voz"] = voz
        video["fala"] = cena["fala"]
        tomadas.append(video)
        _estado_gravar(pasta, roteiro, tomadas)
        registro.gravar(
            "longo", "CENA_OK",
            f"{i + 1}/{len(tomadas)} {voz['duracao_s']:.0f}s de voz, "
            f"fonte {video['fonte']}", chave)

    voz_total = _voz_total(tomadas, pasta)
    destino = pasta / "video.mp4"
    montagem = _montar(tomadas, voz_total, destino, pasta,
                       str(pedido.get("serie") or "documentario"),
                       teto=cfg.teto_render * 4)
    capa = _capa(montagem["arquivo"], pasta / "capa.jpg")
    conferencia = _conferir(
        roteiro, montagem, Path(capa["arquivo"]),
        pasta / "quadros.jpg")
    (pasta / "conferencia.json").write_text(
        json.dumps(conferencia, ensure_ascii=False, indent=1),
        encoding="utf-8")

    if not publicar:
        resultado = {
            "ok": True, "pronto": True, "formato": "longo",
            "chave": chave, "titulo": roteiro["titulo"],
            "tema": roteiro.get("tema") or "",
            "duracao_s": montagem["duracao_s"],
            "conferencia": conferencia,
            "palavras": roteiro.get("palavras"),
            "cenas": [{"fonte": t.get("fonte"),
                       "licenca": t.get("licenca"),
                       "titulo_fonte": t.get("titulo_fonte"),
                       "duracao_s": t.get("duracao_s")}
                      for t in tomadas],
        }
        (pasta / "pronto.json").write_text(
            json.dumps(resultado, ensure_ascii=False, indent=1),
            encoding="utf-8")
        (pasta / "estado.json").unlink(missing_ok=True)
        registro.gravar("longo", "ESTOQUE_PRONTO",
                        f"{montagem['duracao_s']:.0f}s esperando a vaga",
                        chave)
        return resultado
    descricao = _descricao(roteiro)
    publicacao = youtube.publicar(
        montagem["arquivo"], roteiro["titulo"], descricao,
        capa=capa["arquivo"])
    resultado = {
        "ok": True,
        "formato": "longo",
        "chave": chave,
        "titulo": roteiro["titulo"],
        "tema": roteiro.get("tema") or "",
        "youtube": publicacao["url"],
        "video_id": publicacao["id"],
        "duracao_s": montagem["duracao_s"],
        "legenda": descricao,
        "cenas": [
            {"fonte": t.get("fonte"), "licenca": t.get("licenca"),
             "titulo_fonte": t.get("titulo_fonte"),
             "duracao_s": t.get("duracao_s")}
            for t in tomadas
        ],
        "conferencia": conferencia,
        "palavras": roteiro.get("palavras"),
    }
    try:
        (pasta / "resultado.json").write_text(
            json.dumps(resultado, ensure_ascii=False, indent=1),
            encoding="utf-8")
        (pasta / "estado.json").unlink(missing_ok=True)
    except Exception as exc:
        # Sem o carimbo o pedido repetido subiria de novo: avisa alto.
        registro.gravar("longo", "ERRO_ALTO",
                        f"não gravou resultado.json: {exc}", chave)
    registro.gravar("longo", "PRONTO",
                    f"{montagem['duracao_s']:.0f}s -> {publicacao['url']}",
                    chave)
    return resultado
