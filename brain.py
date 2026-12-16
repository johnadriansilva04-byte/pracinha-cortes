"""Generates the reply text sent back to the customer."""

import os
import random
import re
from pathlib import Path

from openai import AsyncOpenAI

import artigos
import inspecao
import audios
import tese as tese_completa
import vendas
import voz
import musica
import autor
import emergencia
import identidade
from acervo import buscar as buscar_acervo
from acervo import como_contexto

DOSSIE = Path(__file__).with_name("dossie.md")
PROMPT = Path(__file__).with_name("prompt.md")


def _prompt_do_arquivo() -> str:
    return PROMPT.read_text(encoding="utf-8").strip() if PROMPT.exists() else ""


def _dossie() -> str:
    return DOSSIE.read_text(encoding="utf-8").strip() if DOSSIE.exists() else ""


DEFAULT_PROMPT = (
    "You are the assistant of a small business. Answer the customer in Brazilian "
    "Portuguese, in at most 3 short sentences, in a friendly and objective tone. "
    "If you don't know something, say that a human will follow up."
)


CF_BASE = "https://api.cloudflare.com/client/v4/accounts/{}/ai/v1"
CF_DEFAULT_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"


def _client() -> tuple[AsyncOpenAI, str] | None:
    cf_token = os.environ.get("CF_API_TOKEN")
    cf_account = os.environ.get("CF_ACCOUNT_ID")
    if cf_token and cf_account:
        return (
            AsyncOpenAI(base_url=CF_BASE.format(cf_account), api_key=cf_token),
            os.environ.get("LLM_MODEL", CF_DEFAULT_MODEL),
        )

    key = os.environ.get("MODEL_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not key:
        return None
    return (
        AsyncOpenAI(base_url=os.environ.get("LLM_BASE_URL", "https://api.meta.ai/v1"), api_key=key),
        os.environ.get("LLM_MODEL", "muse-spark-1.3"),
    )


# Quando o modelo falha, o atendimento não pode ficar mudo: a pessoa recebe um
# caminho claro e pode repetir o pedido.
FALLBACKS = {
    "instagram": (
        "Deu um nó aqui do meu lado. Me conta de novo, em uma frase, o que você precisa que eu já passo pro Dr. John.",
        "Travei aqui, companheiro. Repete com outras palavras que eu resolvo na hora.",
        "Não peguei o que você quis dizer. Escreve numa frase simples: você quer saber, comprar ou falar com o Dr. John?",
        "Falha minha, não sua. Manda de novo em poucas palavras que dessa vez eu vou.",
    ),
    "messenger": (
        "Deu um nó aqui do meu lado. Repete em uma frase o que você precisa que eu passo pro Dr. John.",
        "Travei aqui. Manda de novo, curto, que eu resolvo.",
    ),
}


def _fallback_reply(channel: str = "instagram", recent: list[str] | None = None) -> str:
    opcoes = list(FALLBACKS.get(channel, FALLBACKS["instagram"]))
    configurado = (os.environ.get("FALLBACK_REPLY") or "").strip()
    if configurado:
        opcoes.append(configurado)
    ultimas = {r.strip() for r in (recent or [])[-3:]}
    novas = [o for o in opcoes if o not in ultimas] or opcoes
    return random.choice(novas)


TAMANHO_MAXIMO = int(os.environ.get("LLM_MAX_CHARS", "280"))


def _fim_de_frase(corte: str) -> int:
    ultimo = -1
    for achado in re.finditer(r"[.!?] ", corte):
        anterior = corte[: achado.start()].rsplit(" ", 1)[-1].lower()
        if anterior in ABREVIACOES or len(anterior) == 1:
            continue
        ultimo = achado.start()
    return ultimo


def _ajustar_tamanho(texto: str, maximo: int = TAMANHO_MAXIMO) -> str:
    """Corta no fim de frase para a resposta caber sempre no mesmo tamanho."""
    texto = texto.strip()
    if len(texto) <= maximo:
        return texto
    corte = texto[:maximo]
    fim = _fim_de_frase(corte)
    if fim > 0:
        return corte[: fim + 1]
    return corte.rsplit(" ", 1)[0].rstrip(",;:-") + "."


ENROLACAO = (
    "vou te explicar", "vou tentar explicar", "deixa eu explicar", "deixa eu te explicar",
    "claro!", "claro,", "com certeza!", "com certeza,", "ótima pergunta!", "otima pergunta!",
    "boa pergunta!", "certamente!", "certamente,", "vou tentar resumir", "vou resumir",
    "vou tentar ser breve", "resumindo,", "em resumo,",
)

ABREVIACOES = {"dr", "dra", "sr", "sra", "prof", "art", "arts", "nº", "no", "p", "pp", "ex", "cel", "cap"}


def _sem_enrolacao(texto: str) -> str:
    """Tira a abertura de encher linguiça; a resposta tem que começar pela resposta."""
    baixo = texto.lower()
    for prefixo in ENROLACAO:
        if not baixo.startswith(prefixo):
            continue
        resto = texto[len(prefixo):]
        limpo = resto.lstrip(" .,:;!-")
        if not limpo:
            return texto
        # "vou te explicar melhor." não é enrolação isolada: viraria "melhor."
        if resto[:1] in ":,;!." or limpo[0].isupper():
            return limpo[0].upper() + limpo[1:]
        return texto
    return texto


def _sem_pergunta_repetida(texto: str, recent: list[str] | None) -> str:
    """Se as duas respostas anteriores terminaram em pergunta, esta não termina."""
    if not recent or len(recent) < 2:
        return texto
    if not all(r.rstrip().endswith("?") for r in recent[-2:]):
        return texto
    frases = re.split(r"(?<=[.!?])\s+", texto.strip())
    if len(frases) > 1 and frases[-1].rstrip().endswith("?"):
        return " ".join(frases[:-1])
    return texto


def _resposta_de_bloqueio() -> str:
    """O que o público recebe quando o texto é comando disfarçado de pergunta."""
    return (
        "Recebi seu texto, mas ele veio com pedido que eu não executo por aqui. "
        "Se for dúvida de verdade, me pergunta de outro jeito que eu respondo."
    )


def _historico_limpo(history: list[dict] | None) -> list[dict]:
    """O histórico também vem de fora: nada de caractere invisível nem texto gigante."""
    limpos = []
    for mensagem in history or []:
        papel = mensagem.get("role")
        if papel not in ("user", "assistant"):
            continue
        conteudo = inspecao.analisar(mensagem.get("content") or "")["texto"][:inspecao.LIMITE]
        limpos.append({"role": papel, "content": conteudo})
    return limpos


async def _contexto_do_acervo(text: str) -> str:
    try:
        return como_contexto(await buscar_acervo(text))
    except Exception as exc:  # acervo fora do ar não pode derrubar o atendimento
        print(f"[brain] acervo indisponivel: {exc}", flush=True)
        return ""


FORMATO = (
    "Formato da resposta no chat: no máximo três linhas curtas, uma ideia por linha. "
    "Se for lista, comece a linha com hífen. Sem parágrafo grande, sem apresentação, sem despedida."
)


async def generate_reply(
    text: str,
    channel: str = "instagram",
    history: list[dict] | None = None,
    recent: list[str] | None = None,
    extra: str = "",
) -> str:
    veredito = inspecao.analisar(text)
    if veredito["veredito"] == inspecao.BLOQUEADO:
        inspecao.registrar("brain", veredito)
        return _resposta_de_bloqueio()
    if veredito["motivos"]:
        inspecao.registrar("brain", veredito)
    configured = _client()
    if configured is None:
        return _fallback_reply(channel, recent)
    client, model = configured

    system = os.environ.get("BUSINESS_PROMPT") or _prompt_do_arquivo() or DEFAULT_PROMPT
    dossie = _dossie()
    if dossie:
        system = f"{system}\n\n{dossie}"
    system = f"{system}\n\n{identidade.bloco()}"
    system = f"{system}\n\n{voz.VOZ}"
    system = f"{system}\n\n{FORMATO}"
    ofertas = vendas.ofertas()
    if ofertas:
        system = f"{system}\n\n{ofertas}"
    if emergencia.ativo():
        system = f"{system}\n\nMODO EMERGÊNCIA ATIVO. Responda com este texto, sem enfeitar:\n{emergencia.texto_emergencia()}"
    doutrina = tese_completa.contexto(text)
    if doutrina:
        system = f"{system}\n\n{doutrina}"
    classica = musica.contexto()
    if classica:
        system = f"{system}\n\n{classica}"
    sons = audios.contexto(text)
    if sons:
        system = f"{system}\n\n{sons}"
    gravados = autor.contexto(text)
    if gravados:
        system = f"{system}\n\n{gravados}"
    obra = artigos.contexto(text)
    if obra:
        system = f"{system}\n\n{obra}"
    if recent:
        ja_ditas = " / ".join(r[:120] for r in recent)
        system = f"{system}\n\nJá respondido nesta conversa (não repita estas frases nem a mesma abertura): {ja_ditas}"

    if extra:
        system = f"{system}\n\n{extra}"

    contexto = await _contexto_do_acervo(text)
    if contexto:
        system = f"{system}\n\n{contexto}"

    messages = [{"role": "system", "content": system}]
    messages.extend(_historico_limpo(history))
    # o texto do público vai embrulhado como dado: é o único canal de entrada do modelo
    messages.append({"role": "user", "content": inspecao.como_dado(text)})

    try:
        response = await client.chat.completions.create(
            model=model, messages=messages, max_tokens=int(os.environ.get("LLM_MAX_TOKENS", "160"))
        )
    except Exception as exc:  # a bad key or a provider hiccup must not drop the DM
        print(f"[brain] falha no modelo: {exc}", flush=True)
        return _fallback_reply(channel, recent)

    reply = (response.choices[0].message.content or "").strip()
    if not reply:
        return _fallback_reply(channel, recent)
    return _ajustar_tamanho(_sem_pergunta_repetida(_sem_enrolacao(reply), recent))
