"""A guarda do Pracinha: cada porta com segredo, e nada abre por falta de config.

O princípio é um só: sem segredo configurado, a porta fecha. Nunca abre.
"""

import os

MINIMO = 16
CURTO = 8
MINIMO_FORTE = 32

PORTAS = {
    "POSTS_SEGREDO": "chave do despertador /tique/posts, que dispara a grade",
    "PAINEL_SENHA": "senha do painel e do botão de emergência (PAINEL_CHAVE é o nome antigo)",
    "APP_SECRET": "assinatura dos webhooks da Meta e do cookie do painel",
    "MP_WEBHOOK_SECRET": "assinatura do webhook de pagamento",
    "PAINEL_SEGREDO": "assinatura do cookie do painel, separada do APP_SECRET da Meta",
    "KIT_SEGREDO": "assinatura do link de entrega do manual vendido",
}

# O aviso ao dono sai pelo primeiro canal que responder: Cloud API (WA_*),
# depois CallMeBot, depois webhook. WhatsApp é entrada e saída; o robô não responde por lá.
AVISOS = {
    "ALERTA_WHATSAPP": "sem isto o aviso vai para o número padrão",
}


def _valor(nome: str) -> str:
    return (os.environ.get(nome) or "").strip()


def senha_painel() -> str:
    """PAINEL_CHAVE é o nome antigo da mesma chave: continua valendo para não travar quem já tem."""
    return (
        _valor("PAINEL_SENHA")
        or _valor("PAINEL_CHAVE")
        or _valor("ADMIN_KEY")
        or _valor("META_VERIFY_TOKEN")
    )


def problemas() -> list[str]:
    """O que está aberto e precisa ser fechado hoje."""
    achados = []
    for nome, papel in PORTAS.items():
        valor = _valor(nome)
        if not valor:
            achados.append(f"{nome} não configurado: {papel} fica fechado até você definir")
        elif len(valor) < CURTO:
            achados.append(f"{nome} tem menos de {CURTO} caracteres: {papel}")
    if not senha_painel():
        achados.append("nenhuma senha de painel: o painel e o botão de emergência ficam bloqueados")
    if not (os.environ.get("CALLMEBOT_KEY") or os.environ.get("ALERTA_WEBHOOK")):
        achados.append("nenhum canal de aviso: configure CALLMEBOT_KEY")
    if _valor("APP_SECRET") and len(_valor("APP_SECRET")) < MINIMO_FORTE:
        achados.append("APP_SECRET curto: use 32 caracteres ou mais, é ele que assina o cookie do painel")
    if _valor("CORTES_URL") and not _valor("CORTES_CHAVE"):
        achados.append(
            "CORTES_URL definida sem CORTES_CHAVE: o motor de cortes recusa a chamada se a senha do painel "
            "for diferente — copie o CORTES_CHAVE do Render de cortes"
        )
    return achados


def avisos() -> list[str]:
    """O que funciona, mas pela metade."""
    achados = []
    for nome, papel in AVISOS.items():
        if not _valor(nome):
            achados.append(f"{nome} vazio: {papel}")
    if not _valor("CALLMEBOT_KEY"):
        achados.append("sem CALLMEBOT_KEY o aviso do zap não sai; configure a chave do CallMeBot")
    numero = "".join(c for c in (_valor("ALERTA_WHATSAPP") or "") if c.isdigit())
    if numero and not (12 <= len(numero) <= 13):
        achados.append("ALERTA_WHATSAPP fora do formato: use 55 + DDD + número, com 12 ou 13 dígitos")
    senha = _valor("PAINEL_SENHA")
    if senha and len(senha) < MINIMO:
        achados.append("PAINEL_SENHA com menos de 16 caracteres: dá para adivinhar, aumente quando puder")
    if not senha and _valor("META_VERIFY_TOKEN"):
        achados.append("a senha do painel está usando o META_VERIFY_TOKEN: defina PAINEL_SENHA própria")
    return achados


def ambiente() -> str:
    """Onde este processo está rodando: o Render ou uma máquina local."""
    if os.environ.get("RENDER") or os.environ.get("RENDER_SERVICE_ID"):
        return "render"
    return "local"


def relatorio() -> dict:
    achados = problemas()
    return {
        "ok": not achados,
        "ambiente": ambiente(),
        "problemas": achados,
        "avisos": avisos(),
        "portas": {nome: bool(_valor(nome)) for nome in PORTAS},
    }


def resumo() -> str:
    """Texto curto para o WhatsApp do dono."""
    dados = relatorio()
    if dados["ok"]:
        return f"Portas fechadas ({dados['ambiente']}): todo segredo configurado."
    return "Falta fechar: " + "; ".join(dados["problemas"][:4])
