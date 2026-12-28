"""Efeitos sonoros sintetizados na hora: transição, texto e gancho.

Nenhum arquivo de áudio entra no repositório e nenhuma licença de
biblioteca de efeitos precisa ser paga: quem entra num corte leva um
whoosh, quem aparece com texto leva um pop, quem abre o vídeo leva um
hit grave. É o que separa "slideshow com voz" de vídeo editado.

Tudo sai em um único WAV com os eventos já posicionados — o ffmpeg
recebe uma entrada a mais e não precisa saber de tempo nenhum.
"""
from __future__ import annotations

import math
import random
import wave
from array import array
from pathlib import Path

TAXA = 48000
PICO = 0.5          # cada efeito chega a -6 dBFS antes do volume final
# Onde cada efeito é mais forte, em segundos: o evento é posicionado
# para que ESSE instante caia no corte/texto, não o começo do arquivo.
ATAQUE = {"whoosh": 0.22, "pop": 0.004, "hit": 0.006}
VOLUME = {"whoosh": 0.8, "pop": 0.5, "hit": 1.0}


def _normalizar(amostras, pico=PICO):
    maior = max((abs(v) for v in amostras), default=0.0)
    if maior <= 0:
        return amostras
    fator = pico / maior
    return [v * fator for v in amostras]


def whoosh(segundos: float = 0.5, rng: random.Random | None = None):
    """Ar passando: ruído num filtro de banda que sobe e volta a descer."""
    rng = rng or random.Random()
    n = max(1, int(segundos * TAXA))
    baixo_f, alto_f = rng.uniform(280, 420), rng.uniform(2200, 3200)
    pico_em = ATAQUE["whoosh"] / segundos
    passa_baixo = passa_banda = 0.0
    amortecimento = 0.55
    saida = []
    for i in range(n):
        p = i / n
        varredura = (p / pico_em if p < pico_em
                     else 1 - (p - pico_em) / (1 - pico_em) * 0.85)
        fc = baixo_f + (alto_f - baixo_f) * varredura * varredura
        f = 2 * math.sin(math.pi * fc / TAXA)
        ruido = rng.uniform(-1.0, 1.0)
        passa_baixo += f * passa_banda
        agudo = ruido - passa_baixo - amortecimento * passa_banda
        passa_banda += f * agudo
        env = (math.sin(0.5 * math.pi * p / pico_em) ** 2 if p < pico_em
               else math.exp(-4.5 * (p - pico_em) / (1 - pico_em)))
        saida.append(passa_banda * env)
    return _normalizar(saida)


def pop(segundos: float = 0.09, rng: random.Random | None = None):
    """Bolha curta para texto que entra: seno caindo rápido com clique."""
    rng = rng or random.Random()
    n = max(1, int(segundos * TAXA))
    f0, f1 = rng.uniform(1250, 1500), rng.uniform(330, 420)
    fase, saida = 0.0, []
    for i in range(n):
        t = i / TAXA
        fc = f1 + (f0 - f1) * math.exp(-t / 0.012)
        fase += 2 * math.pi * fc / TAXA
        env = math.exp(-t / 0.022)
        clique = rng.uniform(-0.3, 0.3) * math.exp(-t / 0.0015)
        saida.append(math.sin(fase) * env + clique)
    return _normalizar(saida, PICO * 0.8)


def hit(segundos: float = 0.65, rng: random.Random | None = None):
    """Impacto grave de abertura: sub-grave caindo sob um sopro escuro."""
    rng = rng or random.Random()
    n = max(1, int(segundos * TAXA))
    f0, f1 = rng.uniform(110, 130), rng.uniform(38, 46)
    fase, saida = 0.0, []
    for i in range(n):
        t = i / TAXA
        fc = f1 + (f0 - f1) * math.exp(-t / 0.08)
        fase += 2 * math.pi * fc / TAXA
        corpo = math.sin(fase) * math.exp(-t / 0.18)
        sopro = rng.uniform(-1.0, 1.0) * math.exp(-t / 0.035) * 0.25
        saida.append(corpo + sopro)
    return _normalizar(saida)


_SINTETIZADORES = {"whoosh": whoosh, "pop": pop, "hit": hit}


def faixa(eventos, duracao_s: float, destino: Path,
          taxa: int = TAXA) -> dict:
    """Um WAV com todos os eventos no lugar certo e silêncio no resto.

    `eventos` = [{"tipo": "whoosh", "em": 1.2}, ...], onde `em` é o
    instante em que o ataque do efeito precisa cair.
    """
    destino = Path(destino)
    n = max(1, int(duracao_s * taxa))
    mistura = array("f", bytes(4 * n))
    usados = []
    for evento in eventos or []:
        tipo = str(evento.get("tipo") or "")
        sintetizar = _SINTETIZADORES.get(tipo)
        if sintetizar is None:
            continue
        amostras = sintetizar(rng=random.Random(str(evento.get("em")) + tipo))
        # Ganho por evento: gracinha de pontuação entra bem baixinha,
        # virada de cena pode ter presença (dono 28/12).
        ganho = VOLUME[tipo] * float(evento.get("ganho") or 1.0)
        inicio = int((float(evento.get("em") or 0) - ATAQUE[tipo]) * taxa)
        if inicio >= n:
            continue
        for i, valor in enumerate(amostras):
            pos = inicio + i
            if pos < 0 or pos >= n:
                continue
            mistura[pos] += valor * ganho
        usados.append({"tipo": tipo,
                       "em": round(float(evento.get("em") or 0), 2),
                       "ganho": round(float(evento.get("ganho") or 1.0), 2)})
    maior = max((abs(v) for v in mistura), default=0.0)
    if maior > 0.89:
        for i, valor in enumerate(mistura):
            mistura[i] = valor * 0.89 / maior
    with wave.open(str(destino), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(array("h", (int(max(-1.0, min(1.0, v)) * 32767)
                                 for v in mistura)).tobytes())
    return {"arquivo": str(destino), "duracao_s": n / taxa,
            "eventos": usados, "aprovado": True}
