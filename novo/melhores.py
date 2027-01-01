"""Achar as melhores partes do filme, cena a cena.

O corte antigo pegava um início fixo (44s) sem olhar o filme: nasceu
trânsito americano num episódio sobre o Brasil e tela de créditos num
da Voz das Máquinas. Aqui cada janela do filme é medida antes de
entrar: movimento, nitidez, contraste, rosto/ação (proxy de pele +
movimento), sem quadro sólido e sem cartão/créditos de texto.

Só stdlib + ffmpeg (o motor não tem numpy/opencv nas dependências).
Amostra quadros pequenos em rgb24 e pontua em Python puro.

Tema: o roteiro pode declarar `trecho` {inicio_s, fim_s} quando a
pesquisa sabe onde o tema mora no filme (ex.: a parte do Brasil vem
depois do cartão de 1930) e `cenas` [{visual: acao|rosto|paisagem|
detalhe}] pra casar cada parte do roteiro com o tipo de imagem.
Sem trecho aprovado o bastante, reprova alto: filme fora do tema
não enfileira em silêncio.
"""
import math
import subprocess

LARG, ALT = 160, 120
PASSO_S = 2.0          # um quadro amostrado a cada 2s
JANELA_S = 6.0         # janela candidata de 6s
# Tetos/pisos medidos em filme de arquivo em preto e branco.
MIN_DESVIO = 14.0      # contraste: abaixo disso é quadro lavado/sólido
MIN_MOVIMENTO = 1.2    # média |diff| entre quadros: abaixo é congelado
MAX_MOVIMENTO = 42.0   # acima é tremida/corte brusco o tempo todo


def _quadros(arquivo, inicio, fim, teto=240):
    """Quadros amostrados (rgb24 pequeno) com o segundo de cada um."""
    cmd = ["ffmpeg", "-v", "error", "-ss", str(inicio), "-i", str(arquivo)]
    if fim:
        cmd += ["-t", str(max(fim - inicio, 1))]
    cmd += ["-vf", f"fps=1/{PASSO_S:g},eq=brightness=0.10:contrast=1.08,scale={LARG}:{ALT}",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    r = subprocess.run(cmd, capture_output=True, timeout=teto)
    if r.returncode != 0:
        raise RuntimeError(f"melhores: ffmpeg falhou: "
                           f"{r.stderr.decode(errors='replace')[-300:]}")
    tamanho = LARG * ALT * 3
    dados = r.stdout
    return [(inicio + i * PASSO_S, dados[i * tamanho:(i + 1) * tamanho])
            for i in range(len(dados) // tamanho)]


def medir(quadro, anterior=None):
    """Métricas de um quadro rgb24 LARGxALT. Função pura, testável."""
    n = LARG * ALT
    cinza = bytearray(n)
    pele = 0
    for i in range(n):
        r, g, b = quadro[3 * i], quadro[3 * i + 1], quadro[3 * i + 2]
        cinza[i] = (r * 3 + g * 6 + b) // 10
        # Proxy de rosto/pele (regra YCbCr clássica, sem opencv).
        if r > 95 and g > 40 and b > 20 and r > g and r > b \
                and abs(r - g) > 15 and max(r, g, b) - min(r, g, b) > 15:
            pele += 1
    media = sum(cinza) / n
    desvio = (sum((v - media) ** 2 for v in cinza) / n) ** 0.5
    # Nitidez: energia de borda (diferença pro vizinho da direita/baixo).
    borda = 0
    for y in range(ALT - 1):
        linha = y * LARG
        for x in range(LARG - 1):
            v = cinza[linha + x]
            borda += abs(v - cinza[linha + x + 1]) + abs(v - cinza[linha + LARG + x])
    nitidez = borda / (2 * (LARG - 1) * (ALT - 1))
    # Cartão/créditos: histograma bimodal (fundo + texto) e bordas
    # concentradas em poucas linhas horizontais (linhas de texto).
    hist = [0] * 16
    for v in cinza:
        hist[v // 16] += 1
    bimodal = sum(sorted(hist, reverse=True)[:2]) / n
    linhas_texto = 0
    for y in range(ALT):
        linha = y * LARG
        fortes = sum(1 for x in range(LARG - 1)
                     if abs(cinza[linha + x] - cinza[linha + x + 1]) > 60)
        if fortes > LARG * 0.18:
            linhas_texto += 1
    movimento = None
    if anterior is not None:
        movimento = sum(abs(a - b) for a, b in zip(cinza, anterior)) / n
    solido = desvio < MIN_DESVIO
    # Texto de cartão/crédito: fundo quase único + linhas de texto.
    # Cena real de arquivo é bimodal às vezes, mas sem linhas retas
    # de texto ocupando o quadro.
    cartao = (bimodal > 0.78 and linhas_texto >= 6) or linhas_texto >= 18
    return {
        "media": media, "desvio": desvio, "nitidez": nitidez,
        "movimento": movimento, "pele": pele / n,
        "bimodal": bimodal, "linhas_texto": linhas_texto,
        "solido": solido, "cartao": cartao, "_cinza": bytes(cinza),
    }


def _pontos(m, visual="acao"):
    """Nota da janela conforme o tipo de cena que o roteiro pede."""
    mov = m["movimento"] or 0.0
    nota = (min(m["desvio"], 55) * 0.5 + min(m["nitidez"], 18) * 2.2
            + min(mov, 14) * 1.2)
    # Desvio altissimo = metade preta, metade ceu estourado.
    nota -= max(0.0, m["desvio"] - 70) * 0.8
    nota -= max(0.0, 55 - m.get("media", 90)) * 0.5
    if visual == "rosto":
        nota += min(m["pele"], 0.25) * 220
    elif visual == "paisagem":
        nota += max(0.0, 10 - mov) * 1.2 + min(m["desvio"], 60) * 0.3
    elif visual == "detalhe":
        nota += min(m["nitidez"], 18) * 1.6
    else:  # acao
        nota += min(mov, 22) * 1.4 + min(m["pele"], 0.15) * 80
    return nota


def analisar(arquivo, duracao_s, roteiro=None, teto=240, janela_s=JANELA_S):
    """Janelas candidatas pontuadas; janela ruim nem entra na lista.

    `trecho` único ou `trechos` (lista de {inicio_s, fim_s}) limitam a
    análise — o formato longo usa a lista pra avaliar o começo, o meio
    e o fim de um filme comprido sem decodificar tudo."""
    roteiro = roteiro or {}
    trecho = roteiro.get("trecho") or {}
    trechos = roteiro.get("trechos") or ([trecho] if trecho else [])
    if not trechos:
        trechos = [{"inicio_s": 0, "fim_s": duracao_s}]
    medidas_blocos = []
    for t in trechos:
        inicio = float(t.get("inicio_s") or 0)
        fim = min(float(t.get("fim_s") or duracao_s), duracao_s)
        if fim - inicio < janela_s:
            continue
        medidas, anterior = [], None
        for segundo, quadro in _quadros(arquivo, inicio, fim, teto=teto):
            m = medir(quadro, anterior)
            anterior = m.pop("_cinza")
            m["segundo"] = segundo
            medidas.append(m)
        medidas_blocos.append(medidas)
    if not medidas_blocos:
        raise RuntimeError(
            "melhores: trecho do tema curto demais "
            f"(menos de {janela_s:.0f}s aproveitáveis)")
    # Teto, nao round: janela medida menor que o trecho pedido
    # esticava o corte pra fora do medido e caia em cartao/creditos
    # na borda (cena de 8,8s medida em 8s, 01/01/2027).
    por_janela = max(2, math.ceil(janela_s / PASSO_S))
    janelas = []
    for medidas in medidas_blocos:
        for i in range(0, max(len(medidas) - por_janela + 1, 0)):
            grupo = medidas[i:i + por_janela]
            ruins = sum(1 for m in grupo if m["solido"] or m["cartao"])
            movs = [m["movimento"] for m in grupo
                    if m["movimento"] is not None]
            mov = sum(movs) / len(movs) if movs else 0.0
            if ruins > 0 or not MIN_MOVIMENTO <= mov <= MAX_MOVIMENTO:
                continue
            media = {k: sum(m[k] for m in grupo) / len(grupo)
                     for k in ("desvio", "nitidez", "pele", "media")}
            # Escuro demais ou estourado: selva preta nao e cena boa.
            if not 38 <= media["media"] <= 218:
                continue
            media["movimento"] = mov
            janelas.append({
                "inicio_s": grupo[0]["segundo"],
                "fim_s": grupo[0]["segundo"] + por_janela * PASSO_S,
                "desvio": round(media["desvio"], 1),
                "media": round(media["media"], 1),
                "nitidez": round(media["nitidez"], 1),
                "movimento": round(mov, 1),
                "pele": round(media["pele"], 3),
                "_media": media,
            })
    if not janelas:
        raise RuntimeError(
            "melhores: nenhuma janela aprovada (solido/cartao/congelado) "
            "nos trechos pedidos - filme fora do tema ou ruim")
    return janelas


def selecionar(arquivo, duracao_s, segundos, roteiro=None, teto=240):
    """Melhores trechos somando `segundos`, um por cena do roteiro.

    Sem `cenas`, divide em trechos de ~8s. Cada cena pega a melhor
    janela do seu tipo visual sem repetir trecho; ordem final é a
    ordem das cenas do roteiro. Reprova alto se faltar trecho bom.
    """
    roteiro = roteiro or {}
    cenas = roteiro.get("cenas") or []
    n = len(cenas) if cenas else max(3, round(segundos / 8))
    por_cena = segundos / n
    # Janela do tamanho exato da cena: nada de esticar pra fora do
    # trecho medido e cair em cartao/cena errada na borda.
    janelas = analisar(arquivo, duracao_s, roteiro, teto=teto,
                       janela_s=por_cena)
    usados, trechos = [], []
    for i in range(n):
        visual = (cenas[i].get("visual") if i < len(cenas) else None) or "acao"
        livres = [j for j in janelas
                  if j["inicio_s"] + por_cena <= duracao_s + 0.01
                  and all(j["fim_s"] <= u[0] or j["inicio_s"] >= u[1]
                          for u in usados)]
        if not livres:
            raise RuntimeError(
                f"melhores: faltou trecho bom pra cena {i + 1}/{n} "
                f"({visual}) - filme nao cobre o roteiro")
        melhor = max(livres, key=lambda j: _pontos(j["_media"], visual))
        # Trecho comeca onde a janela foi medida, nunca deslocado
        # pra tras/fora do medido: deslocar caia em trecho nao
        # conferido (cartao/creditos) que a analise nao viu.
        ini = melhor["inicio_s"]
        usados.append((ini, ini + por_cena))
        trechos.append({
            "inicio_s": round(ini, 2), "duracao_s": round(por_cena, 2),
            "visual": visual, "nota": round(_pontos(melhor["_media"], visual), 1),
            "desvio": melhor["desvio"], "nitidez": melhor["nitidez"],
            "movimento": melhor["movimento"], "pele": melhor["pele"],
        })
    return {"trechos": trechos, "janelas_aprovadas": len(janelas),
            "aprovado": True}
