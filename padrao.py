"""Padrão de construção de todo vídeo do Pracinha (marketing de retenção).

Igual na construção, diferente no conteúdo:
1. Gancho nos 2 primeiros segundos: a frase mais forte primeiro — pergunta
   ou fato chocante, com número quando houver. Sem saudação, sem "Aqui é
   o Pracinha" e sem nome da série falado antes do gancho.
2. Primeiro quadro já é filme/foto do episódio em movimento, com o gancho
   falado por cima. Nada de capa colorida, cartão de abertura nem arte
   gerada sobreposta em cena nenhuma. Capa do post é foto da caixa ou quadro bom do próprio vídeo,
   nunca arte gerada.
3. Nome da série pequenininho em cima; legenda pequenininha embaixo, área segura.
   Texto solto com contorno/sombra: NUNCA caixa, moldura, barrinha ou assinatura.
4. Uma mudança visual a cada poucos segundos (cena nova, filme novo).
5. Um CTA só, no fim: a pergunta específica do episódio e o pedido da
   palavra da série. Nada de frase pronta repetida em toda série.
6. Duração maior e enxuta: 35-50s, com cena de fato e de dica, sem
   silêncio nem enrolação.
7. Fecha com bordão + próxima edição (loop e retorno).
"""

import re

GANCHO_MAX_PALAVRAS = 14
DURACAO_MIN, DURACAO_MAX = 35, 50
SAUDACOES = ("aqui é o pracinha", "bom dia", "boa tarde", "boa noite",
             "boa madrugada", "salve", "fala pessoal", "olá")


def conferir(texto: dict, legenda: str = "", duracao: float = 0) -> list[str]:
    """Checklist do padrão: devolve os problemas; vazio = pode publicar."""
    problemas = []
    gancho = " ".join(str(texto.get("gancho") or texto.get("pergunta") or "").split())
    if not gancho:
        problemas.append("sem gancho")
    else:
        if gancho.lower().startswith(SAUDACOES):
            problemas.append("gancho começa com saudação: a frase forte vem primeiro")
        if len(gancho.split()) > GANCHO_MAX_PALAVRAS:
            problemas.append("gancho longo demais para 2 segundos")
        # se o roteiro tem número, o gancho tem que carregar o número ou a pergunta
        resto = " ".join(str(texto.get(c) or "") for c in ("fato", "dica"))
        if re.search(r"\d", resto) and not re.search(r"\d", gancho) and "?" not in gancho:
            problemas.append("gancho sem número nem pergunta, tendo número no roteiro")
    if legenda and legenda.count("Comenta") > 1:
        problemas.append("mais de um CTA na legenda")
    enlatadas = ("sim ou não", "você sabia que isso ainda pesa hoje",
                 "se você concorda, comenta", "quer ver o caso inteiro",
                 "compartilha com quem precisa ouvir")
    if any(frase in legenda.lower() for frase in enlatadas):
        problemas.append("frase pronta no fecho: pergunta tem que ser do episódio")
    if duracao and not (DURACAO_MIN <= duracao <= DURACAO_MAX):
        problemas.append(f"duração fora do padrão: {duracao:.0f}s")
    return problemas

# Qualidade de encode: vídeo sensacional não sai de CRF alto.
# CRF 20 + preset faster = imagem limpa sem estourar o cofre;
# voz em -14 LUFS, o padrão das redes, sem sussurro nem estouro.
CRF = 20
PRESET = "faster"
LUFS = -14
