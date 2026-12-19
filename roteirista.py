"""O roteirista: recebe o dossiê do pesquisador e entrega o vídeo pronto.

O pesquisador acha o fato, a fonte e a contradição; ele não escreve para o
público. Quem escreve é este módulo: gancho, história, prova e fecho, no tamanho
do vídeo, com a mesma qualidade em qualquer série.

Roteiro pela metade não passa. Se o modelo entregar texto sem fato, sem fonte ou
sem fecho, o roteirista aponta o que faltou, pede de novo e, no limite, monta o
roteiro com os fatos do próprio dossiê.
"""

import asyncio
import re

PROIBIDAS = (
    "nesse vídeo",
    "neste vídeo",
    "no vídeo de hoje",
    "vamos falar",
    "hoje eu vou",
    "vou te contar",
    "cena",
    "abertura",
    "introdução",
    "desenvolvimento",
    "conclusão",
    "domínio público",
    "acervo",
    "inteligência artificial",
    "como você pode ver",
)

DOCUMENTOS = re.compile(
    r"certid[ãa]o|boletim|laudo|contrato|nota fiscal|artigo|portaria|of[íi]cio|processo|"
    r"decreto|lei|protocolo|senten[çc]a|despacho|parecer|edital|registro|"
    r"filme|document[áa]rio|imagem|fotografia|jornal|revista|relat[óo]rio|ata|c[âa]mera|"
    r"entrevista|testemunho|cat[áa]logo|manual",
    re.IGNORECASE,
)

ESTRUTURA = (
    "Formato do roteiro, nesta ordem e sem rotular nada:\n"
    "1. gancho: a frase mais forte do roteiro, no máximo 12 palavras, pergunta "
    "ou fato chocante com número quando houver; proibido começar com saudação, "
    "'Aqui é o Pracinha' ou nome da série — a frase forte é a primeira;\n"
    "2. o que aconteceu: quem, quando e onde, com o documento que prova;\n"
    "3. a virada: o detalhe que quase ninguém viu e que muda a leitura do caso;\n"
    "4. a prova: a fonte, dita em linguagem de conversa;\n"
    "5. o fecho: o que isso significa para quem está assistindo, em uma frase que "
    "faça a pessoa pensar ou responder.\n"
    "Um assunto só, explicado até o fim. Nada de listar vários casos pela metade."
)


async def _uma_vez(pedido: str) -> str:
    """Um pedido por loop: o cliente nasce e morre dentro do mesmo event loop.

    Percorre a cadeia de provedores do `modelo`: se um devolve erro
    (cota, timeout), tenta o próximo em vez de desistir na primeira perna.
    """
    import modelo

    ultimo: Exception | None = None
    for cliente, nome_modelo in modelo._todos():
        try:
            resposta = await cliente.chat.completions.create(
                model=nome_modelo,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Você é o roteirista do Pracinha. Recebe o dossiê do pesquisador e "
                            "entrega o vídeo pronto para publicação: uma história completa, com "
                            "fato, documento e fecho, que se entende sozinha, sem depender da "
                            "série nem de vídeo anterior. Fala de gente, frase curta, zero "
                            "jargão e zero enrolação. Não invente número, data, lei ou nome que "
                            "não esteja no dossiê. Se o assunto for o Método Pracinha, escolha "
                            "uma parte do método e explique essa parte até o fim."
                        ),
                    },
                    {"role": "user", "content": pedido},
                ],
                temperature=0.75,
            )
            texto = _limpar(resposta.choices[0].message.content or "")
            if texto:
                return texto
        except Exception as exc:
            ultimo = exc
            print(f"[roteirista] provedor falhou ({nome_modelo}): {exc}", flush=True)
        finally:
            await cliente.close()
    if ultimo:
        raise ultimo
    return ""


def _limpar(texto: str) -> str:
    texto = (texto or "").replace("**", "").replace("#", "")
    texto = re.sub(r"(?m)^\s*(?:\d+[\.\)]|[-•*])\s+", "", texto)
    return " ".join(texto.split()).strip().strip('"')


def _frases(texto: str) -> list[str]:
    return [f.strip() for f in re.split(r"(?<=[.!?])\s+", texto) if f.strip()]


def validar(texto: str, segundos: int = 45) -> list[str]:
    """O que impede este texto de virar vídeo: devolve a lista, vazia quando passa."""
    problemas = []
    baixo = texto.lower()
    palavras = len(texto.split())
    if palavras < max(70, int(segundos * 1.9)):
        problemas.append(f"curto demais ({palavras} palavras): o vídeo ficaria pela metade")
    if palavras > int(segundos * 2.8):
        problemas.append(f"longo demais ({palavras} palavras): não cabe em {segundos} segundos")
    achadas = [p for p in PROIBIDAS if p in baixo]
    if achadas:
        problemas.append("linguagem de bastidor: " + ", ".join(achadas))
    if not re.search(r"\d", texto):
        problemas.append("sem número, data ou prazo: falta o concreto")
    if not DOCUMENTOS.search(texto):
        problemas.append("sem documento citado: falta a prova")
    frases = _frases(texto)
    if not frases:
        problemas.append("sem frase")
    else:
        primeira = frases[0]
        if primeira.lower().startswith(
                ("aqui é o pracinha", "bom dia", "boa tarde", "boa noite", "salve")):
            problemas.append("gancho começa com saudação: a frase forte vem primeiro")
        if len(primeira.split()) > 14:
            problemas.append("gancho longo demais para 2 segundos")
        if not (frases[-1].endswith("?") or len(frases[-1].split()) >= 6):
            problemas.append("fecho fraco: termine com pergunta ou lição")
    medias = [len(f.split()) for f in frases]
    if medias and sum(medias) / len(medias) > 22:
        problemas.append("frases longas demais para falar")
    if len(set(frases)) < len(frases):
        problemas.append("frase repetida")
    return problemas


def _de_reserva(dossie: dict, segundos: int) -> str:
    """Sem modelo: o dossiê emendado na ordem da estrutura, sem inventar nada."""
    fatos = [str(f.get("fato") or "").strip() for f in (dossie.get("fatos") or []) if f.get("fato")]
    fonte = ""
    for item in dossie.get("fatos") or []:
        if item.get("fonte"):
            fonte = str(item["fonte"]).strip()
            break
    partes = [
        fatos[0] if fatos else str(dossie.get("resumo") or ""),
        fatos[1] if len(fatos) > 1 else "",
        str(dossie.get("tese") or ""),
        f"A fonte é esta: {fonte}." if fonte else "",
        str(dossie.get("veredito") or ""),
        "Se o documento mostra isso, quem responde por ele?",
    ]
    limpas = []
    for parte in partes:
        for frase in _frases(parte.strip()):
            if len(frase.split()) > 18:
                corte = frase[:110].rsplit(",", 1)[0]
                frase = corte if len(corte.split()) >= 6 else " ".join(frase.split()[:18])
            if frase and frase[-1] not in ".!?":
                frase += "."
            if frase:
                limpas.append(frase)
    texto = " ".join(limpas)
    limite = int(segundos * 14)
    if len(texto) <= limite:
        return texto
    return texto[: limite - 1].rsplit(" ", 1)[0] + "."


def _pedido(dossie: dict, serie: str, segundos: int, problemas: list[str]) -> str:
    fatos = "\n".join(
        f"- {f.get('fato')} (fonte: {f.get('fonte') or 'sem fonte'})" for f in (dossie.get("fatos") or [])
    ) or "- sem fato listado"
    contra = "\n".join(f"- {c.get('argumento')} (fonte: {c.get('fonte') or ''})" for c in (dossie.get("contra") or []))
    correcao = ""
    if problemas:
        correcao = "\nO roteiro anterior foi recusado por: " + "; ".join(problemas) + ". Corrija exatamente isso.\n"
    return (
        f"Assunto: {dossie.get('tema') or 'o caso'}\n"
        f"Série: {serie or 'avulsa'}\n"
        f"Duração da fala: {segundos} segundos (cerca de {int(segundos * 2.2)} palavras).\n\n"
        f"Resumo do pesquisador: {dossie.get('resumo') or ''}\n"
        f"Fatos apurados:\n{fatos}\n"
        f"Tese: {dossie.get('tese') or ''}\n"
        f"Contradição: {contra or 'nenhuma registrada'}\n"
        f"Veredito: {dossie.get('veredito') or ''}\n\n"
        f"{ESTRUTURA}\n{correcao}"
        "Escreva um parágrafo único e corrido, em português do Brasil, para ser falado em voz alta. "
        "Só o texto da fala, sem título, sem marcação, sem numeração."
    )


def escrever(dossie: dict, serie: str = "", segundos: int = 45, tentativas: int = 2) -> dict:
    """Roteiro pronto: fala para o vídeo, legenda para o post e a origem do texto."""
    problemas: list[str] = []
    for _ in range(max(1, tentativas)):
        try:
            texto = asyncio.run(_uma_vez(_pedido(dossie, serie, segundos, problemas)))
        except Exception as exc:
            print(f"[roteirista] o modelo não escreveu: {exc}", flush=True)
            break
        if not texto:
            break
        problemas = validar(texto, segundos)
        if not problemas:
            return {"fala": texto, "legenda": legenda(texto), "origem": "modelo", "problemas": [], "pronto": True}
    fala = _de_reserva(dossie, segundos)
    faltas = validar(fala, segundos)
    return {
        "fala": fala,
        "legenda": legenda(fala),
        "origem": "reserva",
        "problemas": faltas or problemas,
        "pronto": not faltas,
    }


def legenda(texto: str, quantas: int = 3) -> list[str]:
    """As frases que vão escritas no post, tiradas do próprio roteiro."""
    frases = [f for f in _frases(texto) if len(f.split()) >= 4]
    if not frases:
        return []
    escolhidas = [frases[0]] + frases[-2:] if len(frases) > 2 else frases
    return [f[:120] for f in escolhidas[:quantas]]
