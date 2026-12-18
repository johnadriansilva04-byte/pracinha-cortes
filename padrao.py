"""Padrão de construção de todo vídeo do Pracinha (marketing de retenção).

Igual na construção, diferente no conteúdo:
1. Gancho nos 2 primeiros segundos: frase mais forte primeiro, sem saudação longa.
2. Movimento desde o primeiro quadro: filme ou foto com zoom, nunca tela parada.
3. Nome da série pequenininho em cima; legenda pequenininha embaixo, área segura.
4. Capa é foto ou quadro bom do vídeo, nunca arte escrita.
5. Uma mudança visual a cada poucos segundos (cena nova, filme novo).
6. Um CTA só, no fim: comentar a palavra / sim ou não. Nunca três pedidos.
7. Duração enxuta: 20-45s, sem silêncio nem enrolação.
8. Fecha com bordão + próxima edição (loop e retorno).
"""

GANCHO_MAX_PALAVRAS = 14
DURACAO_MIN, DURACAO_MAX = 15, 60


def conferir(texto: dict, legenda: str = "", duracao: float = 0) -> list[str]:
    """Checklist do padrão: devolve os problemas; vazio = pode publicar."""
    problemas = []
    pergunta = " ".join(str(texto.get("pergunta") or "").split())
    if not pergunta:
        problemas.append("sem gancho")
    elif len(pergunta.split()) > GANCHO_MAX_PALAVRAS * 2:
        problemas.append("gancho longo demais para 2 segundos")
    if legenda and legenda.count("Comenta") > 1:
        problemas.append("mais de um CTA na legenda")
    if duracao and not (DURACAO_MIN <= duracao <= DURACAO_MAX):
        problemas.append(f"duração fora do padrão: {duracao:.0f}s")
    return problemas

# Qualidade de encode: vídeo sensacional não sai de CRF alto.
# CRF 18 + preset faster = imagem limpa sem estourar o cofre;
# voz em -14 LUFS, o padrão das redes, sem sussurro nem estouro.
CRF = 20
PRESET = "faster"
LUFS = -14
