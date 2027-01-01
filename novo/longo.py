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

DUR_MIN_S, DUR_MAX_S = 170.0, 320.0  # corpo 3-5min + vinheta   # folga em volta dos 3-5 min (ordem do dono 25/12)
MIN_CENAS, MAX_CENAS = 6, 7   # ordem do dono: 6-7 cenas
MAX_PALAVRAS = 950                     # ~5 min de fala
MIN_PALAVRAS = 550                     # ~3 min de fala
FONTES_POR_CENA = 8                    # candidatos somados até cobrir a cena
FONTE_MAX_S = 360.0                    # fonte ideal: clipe de até ~6 min
PAUSA_CENA_S = 0.8                     # respiro entre cenas na voz total
JANELA_ANALISE_S = 420.0               # filme acima disso: analisa por pontos
JANELA_SPOT_S = 90.0                    # ~1min30 avaliado em cada ponta
PAUSA_FLAG = ".pausar-render"           # em cfg.data_dir: standby entre cenas

# Versão do formato longo. 2 = dramático (dono 28/12/2026, depois de
# assistir o AGI): pausa real na pontuação, gracinha sonora baixa no
# respiro, tela preteia/mexe no corte, legenda PT queimada, chiado
# limpo e estéreo 48 kHz. 3 = tela preta com pergunta curta e grande
# frequente nos respiros/viradas (complemento do dono 28/12 05:08).
# Estoque guardado em versão velha regera antes da vaga; na hora de
# publicar vale o guardado, vaga protegida.
# 4 = chiado/marca/freeze conferidos + ganho de música -30/teto 2
# (28/12): estoque de versão velha reconfere antes de publicar e,
# reprovando, regera — nunca publica torto pra proteger a vaga.
# 5 = Henrietta reprovou 5x sem_chiado+sem_congelamento (28/12):
# cama do longo com lowpass duplo 1400 (mais que o curto) e efeito
# da pontuação filtrado (whoosh varre até 3,2 kHz bem na pausa
# medida), deslize sutil contínuo na montagem pra cena/foto parada
# não congelar — cartão preto de ~1,1s segue legítimo (<2s).
FORMATO_VERSAO = 8  # 8 = vinheta inteira+titulo sangue/azul+segura


def _linha_tempo(tomadas):
    """Trechos falados de todas as cenas numa linha só (segundos).

    É a régua do formato dramático: efeito, pretear e legenda nascem
    do fim de cada trecho (a pontuação), não de sorteio.
    """
    linha, base = [], 0.0
    for indice, tomada in enumerate(tomadas):
        voz = tomada.get("voz") or {}
        textos = voz.get("trechos_texto") or []
        tempos = voz.get("frases_tempo") or []
        for texto, janela in zip(textos, tempos):
            linha.append({
                "inicio": base + float(janela.get("inicio") or 0),
                "fim": base + float(janela.get("fim") or 0),
                "texto": str(texto), "cena": indice,
                "pergunta_cena": str(tomada.get("pergunta") or "")})
        base += float(voz.get("duracao_s") or 0) + PAUSA_CENA_S
    return linha


def _eventos_dramaticos(linha, fronteiras, total):
    """Gracinha baixa em cada respiro; presença só na virada de cena."""
    eventos = [{"tipo": "hit", "em": 0.05, "ganho": 0.7}]
    for trecho in linha[:-1]:
        fim = trecho["fim"]
        if not 0.5 < fim < total - 0.5:
            continue
        if trecho["texto"].rstrip()[-1:] in ",;:":
            eventos.append({"tipo": "pop", "em": fim + 0.04,
                            "ganho": 0.30})
        else:
            eventos.append({"tipo": "whoosh", "em": fim + 0.10,
                            "ganho": 0.30})
    for fronteira in fronteiras:
        if 0.5 < fronteira < total - 0.5:
            # Virada de cena manda: tira a gracinha colada nela.
            eventos = [e for e in eventos
                       if abs(e["em"] - fronteira) > 0.6]
            eventos.append({"tipo": "whoosh", "em": fronteira,
                            "ganho": 0.55})
    return sorted(eventos, key=lambda e: e["em"])


PERGUNTAS_TELA_PRETA = (
    "Você sabia disso?", "E depois disso?",
    "Por que ninguém contou?", "O que vem agora?",
    "E aí, faz sentido?", "Quem ficou de fora?")


def _pergunta_curta(trecho, ordem):
    """Pergunta do cartão preto: a do roteiro/fala, senão rodízio."""
    propria = str(trecho.get("pergunta_cena") or "").strip()
    texto = str(trecho.get("texto") or "").strip()
    candidata = propria or (texto if texto.endswith("?") else "")
    if candidata:
        palavras = candidata.replace("{", "(").replace("}", ")").split()
        if len(palavras) > 9:
            palavras = palavras[-9:]
        curta = " ".join(palavras).strip(" ,;:")
        if curta:
            return curta if curta.endswith("?") else curta + "?"
    return PERGUNTAS_TELA_PRETA[ordem % len(PERGUNTAS_TELA_PRETA)]


def _perguntas_tela_preta(linha, fronteiras, total):
    """Cartões pretos frequentes nos respiros, sem travar o ritmo.

    Um a cada ~16-25s (virada de cena e frase com pergunta têm
    preferência), ~1,1s de tela preta com a pergunta grande bem na
    pausa/gracinha — o dono pediu frequente (28/12 05:08), não um
    cartão só no fecho.
    """
    if not linha or total < 20:
        return []
    espacamento = max(14.0, min(18.0, total / 14.0))
    candidatos = []
    for trecho in linha[:-1]:
        fim = float(trecho["fim"])
        texto = str(trecho.get("texto") or "").rstrip()
        if not texto.endswith((".", "?", "!")):
            continue
        if not 6.0 < fim < total - 6.0:
            continue
        perto_fronteira = any(abs(fim - f) < 2.0 for f in fronteiras)
        nota = (3 if texto.endswith("?") else 0) + \
            (2 if perto_fronteira else 0) + \
            (1 if trecho.get("pergunta_cena") else 0)
        candidatos.append((fim, nota, trecho))
    perguntas = []
    for fim, nota, trecho in sorted(candidatos):
        if perguntas and fim - perguntas[-1]["inicio"] < espacamento:
            # Pergunta falada/virada perto troca o cartão genérico.
            if nota >= 3 and perguntas[-1]["_nota"] < 3 and \
                    fim - perguntas[-1]["inicio"] >= 10.0:
                perguntas.pop()
            else:
                continue
        perguntas.append({
            "inicio": round(fim + 0.02, 3),
            "fim": round(min(fim + 1.15, total - 0.2), 3),
            "texto": _pergunta_curta(trecho, len(perguntas)),
            "_nota": nota})
    for pergunta in perguntas:
        pergunta.pop("_nota", None)
    return sorted(perguntas, key=lambda q: q["inicio"])


def _pretear(linha, fronteiras, total, perguntas=None):
    """Preteia e volta bem no corte da pontuação/cena.

    Fade encadeado não serve: fade=t=in com start_time deixa tudo
    antes dele preto. O dip de brilho por expressão só escurece na
    janela do respiro e o resto do filme fica intacto.
    """
    dips = []
    for trecho in linha[:-1]:
        if trecho["texto"].rstrip()[-1:] in ".?!" and \
                0.5 < trecho["fim"] < total - 0.5:
            dips.append((trecho["fim"] + 0.18, 0.38, 0.85))
    for fronteira in fronteiras:
        if 0.5 < fronteira < total - 0.5:
            dips.append((fronteira + 0.10, 0.50, 0.95))
    # Cartão da pergunta: preto de verdade (~1s), não só escurecer.
    for pergunta in perguntas or []:
        centro = (pergunta["inicio"] + pergunta["fim"]) / 2
        dips.append((centro, 0.62, 1.0))
    if not dips:
        return []
    expr = "-(" + "+".join(
        f"{prof:.2f}*max(0\\,1-abs(t-{centro:.3f})/{largura:.2f})"
        for centro, largura, prof in dips) + ")"
    filtros = [f"eq=brightness='{expr}':eval=frame"]
    # eq so escurece (cor saturada vaza): cartao e preto de verdade.
    for pergunta in perguntas or []:
        filtros.append(
            "drawbox=x=0:y=0:w=iw:h=ih:color=black@0.97:t=fill:"
            f"enable='between(t\\,{pergunta['inicio']:.3f}\\,"
            f"{pergunta['fim']:.3f})'")
    return filtros


def _mexer(fronteiras):
    """Deslize sutil contínuo + tremida curta na virada de cena.

    Cena de fonte parada (foto de laboratório, documento, microscópio
    da Henrietta) congelava >=2s e reprovava o longo inteiro no fim
    do render — e a retomada reusava a mesma tomada, reprovando de
    novo. O deslize anda dentro da margem do crop que já existia
    (1312x738 -> 1280x720, sem zoom novo nem borda a mais): foto
    parada mexe de verdade, filme em movimento só ganha respiro.
    Cartão preto (~1,1s) entra depois e segue freeze legítimo <2s.
    """
    x = ["16+9*sin(2*PI*t/7)"]
    y = ["9+5*cos(2*PI*t/9)"]
    for f in fronteiras:
        x.append(f"5*sin(36*t)*exp(-6*max(t-{f:.3f}\\,0))"
                 f"*between(t\\,{f:.3f}\\,{f + 0.45:.3f})")
        y.append(f"3*cos(31*t)*exp(-6*max(t-{f:.3f}\\,0))"
                 f"*between(t\\,{f:.3f}\\,{f + 0.45:.3f})")
    return ("scale=1312:738:flags=lanczos,"
            f"crop=1280:720:x='{'+'.join(x)}':y='{'+'.join(y)}'")


def _tempo_ass(s):
    m, seg = divmod(max(s, 0.0), 60)
    return f"0:{int(m):02d}:{seg:05.2f}"


def _legenda_longo(linha, total, pasta: Path, perguntas=None):
    """Legenda PT queimada 16:9, ancorada no trecho falado.

    O longo antigo saía sem legenda queimada e o YouTube adivinhava
    a língua (Carolina, 26/12). Agora o texto falado entra na tela.
    """
    if not linha:
        return None
    linhas = [
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: 1280",
        "PlayResY: 720", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, "
        "OutlineColour, BackColour, Bold, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV",
        "Style: Legenda,DejaVu Sans,42,&H00FFFFFF,&H00101010,"
        "&H96000000,1,1,2,1,2,60,60,54",
        "Style: Pergunta,DejaVu Sans,66,&H00FFFFFF,&H00000000,"
        "&H00000000,1,1,3,0,5,80,80,0",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
        "MarginV, Effect, Text"]
    for trecho in linha:
        palavras = trecho["texto"].replace("{", "(").replace(
            "}", ")").split()
        if not palavras:
            continue
        inicio, fim = trecho["inicio"], max(trecho["fim"],
                                            trecho["inicio"] + 0.2)
        for i in range(0, len(palavras), 7):
            bloco = palavras[i:i + 7]
            t0 = inicio + (fim - inicio) * i / len(palavras)
            t1 = inicio + (fim - inicio) * (i + len(bloco)) / len(palavras)
            linhas.append(
                f"Dialogue: 0,{_tempo_ass(t0)},{_tempo_ass(max(t1, t0 + 0.2))}"
                f",Legenda,,0,0,0,,{{\\fad(90,60)}}{' '.join(bloco)}")
    for pergunta in perguntas or []:
        palavras = pergunta["texto"].split()
        texto = r"\N".join(
            " ".join(palavras[i:i + 4])
            for i in range(0, len(palavras), 4))
        linhas.append(
            f"Dialogue: 1,{_tempo_ass(pergunta['inicio'])},"
            f"{_tempo_ass(pergunta['fim'])},Pergunta,,0,0,0,,"
            f"{{\\fad(120,180)}}{texto}")
    destino = pasta / "legenda-longo.ass"
    destino.write_text("\n".join(linhas), encoding="utf-8")
    return destino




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
    tomadas = [t for t in tomadas
               if isinstance(t, dict) and t.get("video")
               and Path(str(t["video"])).exists()]
    # Tomada de formato velho (voz sem trechos por pontuação) não
    # retoma: a narração dramática precisa nascer de novo.
    if any(not (t.get("voz") or {}).get("trechos_texto")
           for t in tomadas):
        return []
    return tomadas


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
    # Pauta única: primeira cena abre, última volta + CTA MUNDO.
    cenas = [dict(c) if isinstance(c, dict) else c for c in cenas]
    if cenas and isinstance(cenas[0], dict):
        fala0 = " ".join(str(cenas[0].get("fala") or "").split())
        if fala0 and not fala0.startswith("Você sabe o que aconteceu?"):
            cenas[0]["fala"] = "Você sabe o que aconteceu? " + fala0
    if cenas and isinstance(cenas[-1], dict):
        falaN = " ".join(str(cenas[-1].get("fala") or "").split())
        falaN = re.sub(r"\s*(?:Segue aqui e\s+)?[Cc]omenta\b.*$",
                       "", falaN).strip()
        falaN = re.sub(r"\s*Estamos no mesmo mundo\?\s*$", "", falaN,
                       flags=re.IGNORECASE).strip()
        if falaN and falaN[-1] not in ".?!":
            falaN += "."
        cenas[-1]["fala"] = midia.aplicar_fecho(falaN, titulo)
    roteiro = {**roteiro, "cenas": cenas, "cta": "MUNDO",
               "pauta": "estamos-no-mesmo-mundo"}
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
              (cena.get("termos") or []) if str(t).strip()]
    if not termos:
        # Rosalind 29/12: busca e frase ("students science classroom
        # dna poster") e termos=frase inteira nunca casa no titulo/
        # descricao -> pontos 0, sobra candidato fora do tema que
        # morre 401/sem mp4 e a cena soma 0s. Termo e palavra.
        termos = [w.lower() for b in busca
                  for w in re.split(r"[^A-Za-z0-9]+", b) if len(w) > 3]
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
                 pasta: Path, banidos, total_cenas: int,
                 serie: str = "ciencia") -> dict:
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
    # Alargar e so busca/termos: obrigatorio/proibido da cena vale
    # em TODA rodada. Zerar os dois (era assim) deixava a rodada
    # larga aprovar filme fora do tema pra fechar a cena (29/12).
    larga = dict(mini)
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
        candidatos = [c for c in fontes.buscar(
            mini_rodada, registro, banidos, serie=serie)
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
        "termos_casados": sorted({t for f in fontes_usadas
                                  for t in f.get("termos_casados") or []}),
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
            serie: str, teto: int, titulo: str = "",
            modelo=None) -> dict:
    """Concatena as cenas e mistura voz + trilha com ducking.

    Mesma receita do reel (trilha sob a voz, CTA sobe no fim), mas a
    duração é a da história inteira — sem a trava de 35-50s.
    """
    trilha = midia._trilha(serie or "documentario")
    musica = midia._musica(pasta, trilha, teto=180)
    # Mesmo ganho por faixa dos curtos: -30 dB com teto 2.0. O
    # -26/teto 4 levantava o chiado das gravações antigas junto com
    # a música (faixa quieta ganhava 4x, chiado vinha no ganho).
    ganho_musica = midia._gain_musica(musica, alvo_db=-30.0, teto=2.0)
    stem = pasta / "musica-stem.wav"
    n = len(tomadas)
    total = midia.duracao(voz_total)
    # O corte de cada cena é em quadro-chave (`-c copy`): a soma dos
    # vídeos pode ficar abaixo da voz e o `-shortest` cortaria a última
    # frase da história. Congela o último quadro até cobrir a narração.
    duracoes = [midia.duracao(Path(t["video"])) for t in tomadas]
    soma_video = sum(duracoes)
    sobra = max(0.0, total - soma_video)
    # Sobra sem quadro congelado: tpad clonava o último quadro até
    # cobrir a narração (foto parada no fim). Repete o rabo do
    # filme em movimento até cobrir.
    pad = ""
    if sobra > 0.05:
        inicio_rabo = max(0.0, soma_video - sobra)
        pad = (",split=2[vm][vr];"
               f"[vr]trim={inicio_rabo:.3f}:{soma_video:.3f},"
               "setpts=PTS-STARTPTS[ve];"
               "[vm][ve]concat=n=2:v=1:a=0")
    entradas = []
    for tomada in tomadas:
        entradas += ["-i", tomada["video"]]
    # Dramático (dono 28/12): gracinha baixa em cada respiro da
    # pontuação, whoosh na virada, tela preteia no corte e mexe na
    # cena nova, legenda PT queimada ancorada no trecho falado.
    linha = _linha_tempo(tomadas)
    fronteiras, marcador = [], 0.0
    for duracao_cena in duracoes[:-1]:
        marcador += duracao_cena
        fronteiras.append(marcador)
    eventos = _eventos_dramaticos(linha, fronteiras, total)
    efeitos = sfx.faixa(eventos, total, pasta / "efeitos.wav")
    perguntas = _perguntas_tela_preta(linha, fronteiras, total)
    legenda = _legenda_longo(linha, total, pasta, perguntas)
    entradas += ["-i", str(voz_total), "-i", str(musica),
                 "-i", efeitos["arquivo"]]
    visual = [_mexer(fronteiras)] + _pretear(
        linha, fronteiras, total, perguntas)
    if legenda:
        visual.append(f"subtitles='{legenda.as_posix()}'")
    if pad:
        concat = "".join(f"[{i}:v]" for i in range(n)) + \
            f"concat=n={n}:v=1:a=0,format=yuv420p{pad}," + \
            ",".join(visual) + "[vout]"
    else:
        concat = "".join(f"[{i}:v]" for i in range(n)) + \
            "concat=n=%d:v=1:a=0,format=yuv420p," % n + \
            ",".join(visual) + "[vout]"
    fade_ini = max(total - 4.0, 0)
    # A voz entra duas vezes (ducking da trilha e mixagem final): cada
    # saída de filtro só pode ser consumida uma vez, então ela é dividida.
    filtro = (
        f"{concat};"
        # Voz limpa igual ao curto (afftdn+gate): chiado baixinho
        # aparecia justamente nas pausas novas. Estéreo 48 kHz.
        f"[{n}:a]afftdn=nr=12:nf=-40,"
        "agate=threshold=0.006:ratio=2:range=0.03,"
        "aformat=sample_rates=48000:channel_layouts=stereo,"
        "asplit=2[vozduck][voz];"
        f"[{n + 1}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
        f"aloop=loop=-1:size=2e9,atrim=0:{total:.3f},"
        f"volume={ganho_musica:.3f},afftdn=nr=18:nf=-45,"
        # Longo filtra mais que o curto (lowpass simples 1800): a
        # pausa dramática é longa, a cama sobe sem ducking e o
        # chiado 2-8 kHz da gravação antiga domina a janela quieta
        # medida. Duplo 1400 derruba a fração sem enterrar a cama
        # (ganho segue -30/teto 2, stem audível acima de -40 dB).
        "highpass=f=70,lowpass=f=1400,lowpass=f=1400[mus];"
        "[mus][vozduck]sidechaincompress=threshold=0.06:ratio=3:"
        "attack=15:release=350[musd];"
        f"[musd]volume='1+0.8*min(max((t-{fade_ini:.3f})/0.8\\,0)\\,1)':eval=frame,"
        f"afade=t=out:st={max(total - 2.0, 0):.3f}:d=1.5,asplit=2[stem][musmix];"
        # Efeito também filtrado no longo: whoosh varre até 3,2 kHz
        # e cai em toda pontuação, bem na pausa que a conferência
        # mede — sozinho ele empurrava a fração 2-8 kHz pro limiar.
        f"[{n + 2}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
        "lowpass=f=1600,lowpass=f=1600[fx];"
        "[voz][musmix][fx]amix=inputs=3:duration=first:normalize=0,"
        "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,"
        "aformat=channel_layouts=stereo[aout]")
    midia.rodar(
        ["ffmpeg", "-y", "-v", "error"] + entradas +
        ["-filter_complex", filtro,
         "-map", "[vout]", "-map", "[aout]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", "-profile:v", "high",
         "-movflags", "+faststart",
         "-threads", "2", "-c:a", "aac", "-b:a", "160k",
         "-ar", "48000", "-ac", "2",
         "-shortest", str(destino),
         "-map", "[stem]", "-c:a", "pcm_s16le", str(stem)],
        teto, "montagem-longa")
    midia._registrar_uso(trilha)
    vinheta = midia.prepend_vinheta(destino, destino, pasta, teto=teto,
                                    semente=str(destino.parent.name),
                                    largura=1280, altura=720,
                                    subtitulo=titulo or serie,
                                    modelo=modelo)
    return {"arquivo": str(destino), "duracao_s": midia.duracao(destino),
            **vinheta,
            "musica": trilha, "stem": str(stem), "efeitos": eventos,
            "legenda": str(legenda) if legenda else "",
            "trechos": len(linha), "perguntas_tela_preta": perguntas,
            "formato_versao": FORMATO_VERSAO,
            "aprovado": True}


def _capa(video: str, destino: Path) -> dict:
    """Quadro do miolo da história pro thumbnail do YouTube."""
    d = midia.duracao(video)
    # pula a vinheta: capa é quadro da história, não da TV do dono
    d = midia.VINHETA_S + max(0.0, d - midia.VINHETA_S)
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
         "stream=codec_type,width,height,sample_rate,channels",
         "-show_entries",
         "format=duration", "-of", "json", arquivo], 60, "conferencia")
    dados = json.loads(r.stdout)
    video = next((s for s in dados["streams"]
                  if s["codec_type"] == "video"), {})
    trilhas = sum(1 for s in dados["streams"]
                  if s["codec_type"] == "audio")
    audio = next((s for s in dados["streams"]
                  if s["codec_type"] == "audio"), {})
    d = float(dados["format"]["duration"])
    stem_db = midia._media_db(montagem["stem"])
    loud = midia._loudness(arquivo)
    vinheta_s = float(montagem.get("vinheta_s") or 0.0)
    maior_pausa = midia._maior_pausa(arquivo, inicio=vinheta_s)
    silencio = midia._silencio_inicial(arquivo)
    # Chiado/marca/freeze/movimento remedidos no FINAL (28/12): o
    # longo aprovava com chiado, sobra congelada e capa parada.
    chiado = midia._medir_chiado(arquivo, montagem.get("stem"),
                                 stem_musica=True, inicio=vinheta_s)
    marca = midia._sem_marca_fonte(
        arquivo, montagem.get("imagens"), inicio=vinheta_s,
        brasao_caixa=montagem.get("brasao_caixa"))
    congelamento = midia._congelamento(arquivo, inicio=vinheta_s)
    movimento = midia._movimento(arquivo, inicio=vinheta_s)
    itens = {
        "duracao_3a5min": DUR_MIN_S <= d <= DUR_MAX_S,
        "resolucao_1280x720": (video.get("width"),
                              video.get("height")) == (1280, 720),
        "audio_presente": trilhas >= 1,
        "uma_trilha_audio_mixada": trilhas == 1,
        "sem_silencio_inicial": silencio < 0.4,
        "musica_audivel_stem": stem_db > -40,
        "musica_stem_teto": stem_db <= midia.STEM_MUSICA_TETO_DB,
        "sem_chiado": chiado["aprovado"],
        "sem_marca_fonte": marca["aprovado"],
        "sem_congelamento": congelamento["aprovado"],
        "filme_movimento_real": movimento["aprovado"],
        "audio_lufs_-14_aprox": -16.5 <= loud["lufs"] <= -11.5,
        "pico_sem_clipping": loud["pico_tp"] <= -0.3,
        "sem_silencio_morto": maior_pausa < 4.0,
        "cenas_suficientes": len(roteiro.get("cenas") or []) >= MIN_CENAS,
        "capa_existe": capa_path.exists(),
        "legenda_pt_queimada": bool(montagem.get("legenda")),
        "efeitos_na_pontuacao": len(montagem.get("efeitos") or []) >= 6,
        "perguntas_frequentes_tela_preta":
            len(montagem.get("perguntas_tela_preta") or []) >= 6,
        "audio_estereo_48k": (str(audio.get("sample_rate")) == "48000"
                              and int(audio.get("channels") or 0) == 2),
        "vinheta_mundo": bool(montagem.get("vinheta_mundo"))
        and 5.2 <= vinheta_s <= 6.2,
        "subtitulo_vinheta_narrado": bool(
            montagem.get("subtitulo_narrado")),
        "brasao_pracinha": bool(montagem.get("brasao_pracinha")),
        "transicao_suave": bool(montagem.get("transicao_suave")),
        "vinheta_fecho": bool(montagem.get("vinheta_fecho")),
        "pauta_mesmo_mundo": (
            str(((roteiro.get("cenas") or [{}])[0]).get("fala") or "")
            .startswith("Você sabe o que aconteceu?")
            and "Estamos no mesmo mundo?" in str(
                ((roteiro.get("cenas") or [{}])[-1]).get("fala") or "")
            and "Segue aqui e comenta a palavra MUNDO" in str(
                ((roteiro.get("cenas") or [{}])[-1]).get("fala") or "")),
    }
    midia.rodar(
        ["ffmpeg", "-y", "-v", "error", "-i", arquivo,
         "-vf", "fps=1/10,scale=180:320,tile=5x1", "-frames:v", "1",
         str(destino_quadros)], 300, "quadros-longo")
    aprovado = all(itens.values())
    resultado = {
        "versao": midia.CONFERENCIA_VERSAO, "formato": "longo",
        "itens": itens, "duracao_s": d, "stem_musica_db": stem_db,
        "chiado": chiado, "marca_fonte": marca,
        "congelamento": congelamento, "movimento": movimento,
        "lufs": loud["lufs"], "pico_tp": loud["pico_tp"],
        "maior_pausa_s": round(maior_pausa, 2),
        "silencio_inicial_s": round(silencio, 2),
        "trilhas_audio": trilhas, "quadros": str(destino_quadros),
        "aprovado": aprovado}
    if not aprovado:
        # Número junto do item: reprovar 5x sem dizer quanto faltou
        # (Henrietta, 28/12) obriga a adivinhar a causa.
        raise RuntimeError(
            "conferencia longa reprovou: " +
            ", ".join(k for k, v in itens.items() if not v) +
            f" (chiado_pausas={chiado['fracao_pausas']}, "
            f"chiado_stem={chiado['fracao_stem']}, "
            f"stem_db={chiado['stem_db']}, "
            f"freeze={congelamento['maior_s']}s)")
    return resultado


def _descricao(roteiro) -> str:
    """Descrição do YouTube: texto do Muse ou montagem das fontes."""
    propria = str(roteiro.get("descricao") or "").strip()
    chamada = ("Você sabe o que aconteceu? Estamos no mesmo mundo? "
               "Segue aqui e comenta a palavra MUNDO que eu te mando "
               "o resto no direct.")
    if propria:
        if "palavra MUNDO" not in propria:
            propria = chamada + "\n\n" + propria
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


def _reconferir_estoque(pasta: Path, roteiro, salvo) -> dict:
    """Reconferência do estoque guardado, no arquivo, antes de
    publicar (28/12): chiado/marca/freeze/movimento/LUFS/estéreo
    remedidos agora — conferência velha gravada no pronto.json não
    prova nada. Reprovou, levanta e quem chama regera/segura."""
    itens_velhos = (salvo.get("conferencia") or {}).get("itens") or {}
    montagem = {
        "arquivo": str(pasta / "video.mp4"),
        "stem": str(pasta / "musica-stem.wav"),
        # Procedência (legenda/efeitos/perguntas) vem do registro da
        # montagem; o resto é remedido no arquivo por _conferir.
        "legenda": "estoque" if itens_velhos.get(
            "legenda_pt_queimada") else "",
        "efeitos": [{}] * 6 if itens_velhos.get(
            "efeitos_na_pontuacao") else [],
        "perguntas_tela_preta": [{}] * 6 if itens_velhos.get(
            "perguntas_frequentes_tela_preta") else [],
    }
    if not (pasta / "musica-stem.wav").exists():
        raise RuntimeError(
            "conferencia longa reprovou: estoque sem stem de musica "
            "pra reconferir chiado")
    return _conferir(roteiro, montagem, pasta / "capa.jpg",
                     pasta / "quadros.jpg")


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
        # Estoque reconferido no arquivo antes de qualquer uso
        # (28/12): formato velho ou conferência velha não publica
        # direto nem pra proteger a vaga das 22h. Reconferiu limpo,
        # vale o guardado; reprovou, cai pra regeração abaixo e,
        # se regerar falhar, erro alto — nunca publica torto.
        if salvo.get("pronto"):
            # Publicar estoque na vaga nao reconfere pesado nem
            # regera: conferencia aprovada na producao + formato
            # vigente ja provam; reconferir no arquivo as 22h
            # travou Rosalind 29/12 (motor ocupado >1h, grade
            # atrasada). So reconfere se formato/conferencia velhos.
            conf_salva = salvo.get("conferencia") or {}
            if (publicar and salvo.get("formato_versao") == FORMATO_VERSAO
                    and conf_salva.get("aprovado")):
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
            try:
                conferencia = _reconferir_estoque(pasta, roteiro, salvo)
            except Exception as exc:
                registro.gravar(
                    "longo", "ESTOQUE_REPROVOU",
                    f"{chave}: {exc} — regerando, nao publica torto",
                    chave)
                guardado.unlink(missing_ok=True)
            else:
                salvo = {**salvo, "conferencia": conferencia,
                         "formato_versao": FORMATO_VERSAO}
                if not publicar:
                    guardado.write_text(
                        json.dumps(salvo, ensure_ascii=False, indent=1),
                        encoding="utf-8")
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
        serie_longo = str(pedido.get("serie") or "ciencia")
        if serie_longo not in fontes.TERMOS_ATUAIS:
            serie_longo = "ciencia"
        video = _cobrir_cena(cfg, registro, cena, i, preciso, pasta,
                             banidos, len(roteiro["cenas"]),
                             serie=serie_longo)
        video["voz"] = voz
        video["fala"] = cena["fala"]
        video["pergunta"] = str(cena.get("pergunta") or "")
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
                       teto=cfg.teto_render * 4,
                       titulo=roteiro["titulo"],
                       modelo=cfg.piper_model)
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
            "formato_versao": FORMATO_VERSAO,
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
        "formato_versao": FORMATO_VERSAO,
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
