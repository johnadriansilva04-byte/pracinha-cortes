"""A cara do Pracinha: um monitorzinho bravo que muda de cor conforme o estresse.

O nível não é decorativo: sai do estado real do sistema. Presença ausente, gente
esperando resposta e emergência ligada pesam. Quanto mais coisa pendente, mais
vermelha fica a cara.
"""

from __future__ import annotations

CALMO = "calmo"
ATENTO = "atento"
TENSO = "tenso"
FERVENDO = "fervendo"

CORES = {
    CALMO: "#35d07f",
    ATENTO: "#f5b544",
    TENSO: "#f28c3a",
    FERVENDO: "#f0616d",
}

RECADOS = {
    CALMO: "tudo em ordem por aqui, mano",
    ATENTO: "tem coisa esperando, mas dá conta",
    TENSO: "tá acumulando, doutor",
    FERVENDO: "tô fervendo, precisa de você agora",
}

LIMITES = ((75, FERVENDO), (50, TENSO), (25, ATENTO), (0, CALMO))


def _faixa(nivel: int) -> str:
    for piso, estado in LIMITES:
        if nivel >= piso:
            return estado
    return CALMO


def medir(pendencias: int = 0, ausente: bool = False, sem_resposta: bool = False,
          emergencia: bool = False, atraso: bool = False) -> dict:
    """Nível de 0 a 100 a partir do que está acontecendo de verdade."""
    nivel = 0
    motivos = []
    if ausente:
        nivel += 50
        motivos.append("presença ausente")
    elif sem_resposta:
        nivel += 25
        motivos.append("presença sem resposta")
    if emergencia:
        nivel += 30
        motivos.append("emergência ligada")
    if pendencias:
        nivel += min(20, 5 * int(pendencias))
        motivos.append(f"{int(pendencias)} esperando resposta")
    if atraso:
        nivel += 10
        motivos.append("verificação atrasada")
    nivel = max(0, min(100, nivel))
    estado = _faixa(nivel)
    return {
        "nivel": nivel,
        "estado": estado,
        "cor": CORES[estado],
        "recado": RECADOS[estado],
        "motivos": motivos,
    }


def do_sistema(pendencias: int = 0) -> dict:
    """Lê presença e emergência; a fila de gente vem de quem já a consultou."""
    import emergencia
    import presenca

    try:
        presenca_atual = presenca.estado().get("estado")
    except Exception:
        presenca_atual = ""
    return medir(
        pendencias=pendencias,
        ausente=presenca_atual == presenca.AUSENTE,
        sem_resposta=presenca_atual == presenca.SEM_RESPOSTA,
        emergencia=bool(emergencia.ativo()),
    )


def svg(cor: str = CORES[CALMO], estado: str = CALMO, tamanho: int = 72) -> str:
    """A cara em SVG: monitor, sobrancelha brava e boca de grade."""
    olho = "#f0616d" if estado == FERVENDO else cor
    raiva = 10 if estado in (TENSO, FERVENDO) else 5
    return f"""<svg viewBox="0 0 64 64" width="{tamanho}" height="{tamanho}" role="img" aria-label="Pracinha {estado}">
<rect x="4" y="7" width="56" height="42" rx="7" fill="#0f1517" stroke="{cor}" stroke-width="2.5"/>
<path d="M11 {19 - raiva} l10 4" stroke="{cor}" stroke-width="3" stroke-linecap="round"/>
<path d="M53 {19 - raiva} l-10 4" stroke="{cor}" stroke-width="3" stroke-linecap="round"/>
<rect x="15" y="25" width="9" height="7" rx="2" fill="{olho}"/>
<rect x="40" y="25" width="9" height="7" rx="2" fill="{olho}"/>
<path d="M20 40h24" stroke="{cor}" stroke-width="2.5" stroke-linecap="round"/>
<path d="M24 40v4M32 40v4M40 40v4" stroke="{cor}" stroke-width="2" stroke-linecap="round"/>
<path d="M32 7V2" stroke="{cor}" stroke-width="2.5" stroke-linecap="round"/>
<circle cx="32" cy="2.5" r="2.5" fill="{cor}"/>
<path d="M18 49v5M46 49v5" stroke="{cor}" stroke-width="2.5" stroke-linecap="round"/>
</svg>"""
