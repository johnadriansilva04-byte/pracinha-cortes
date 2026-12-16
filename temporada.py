"""Temporadas: cada série conta uma história em episódios numerados."""

import json
import os
import uuid

import httpx

import brain
import orientacoes
import series

COFRE, OBJETO = "docs", "questoes.json"

PLANO = """Você planeja a temporada da série "{kicker}" do perfil Viciados NO Sucesso.

A série está no episódio {proximo}. {historico}

Monte {quantos} episódios seguidos que contem UMA história só, na ordem: cada episódio
continua o anterior e prepara o seguinte. Nada de assunto solto de um episódio para outro.

Devolve SOMENTE um JSON, sem comentário:
{{"temporada": "nome curto da temporada", "historia": "uma frase com o fio da história",
  "episodios": [{{"gancho": "...", "fato": "...", "dica": "...", "pergunta": "..."}}]}}

pergunta: no máximo 110 caracteres, em português do Brasil, e SEMPRE citando o episódio,
assim: "Episódio 3: você confere o remetente antes de abrir o link?"

gancho: uma frase curta que abre a cena do episódio, sem citar o número.

fato: uma frase de até 120 caracteres com o dado concreto daquele episódio.

dica: uma frase de até 120 caracteres com a defesa prática daquele episódio.

Estilo: direto, seco, de batedor que já viu o inimigo de perto. Sem sensacionalismo,
sem ataque a pessoa, partido ou empresa. Sem emoji.

Quando a série for "ENGENHARIA SOCIAL", cada episódio pega um caso real conhecido e
INVERTE os personagens: quem aplicava o golpe vira quem recebe, e vice-versa; o parente
vira o estranho; o funcionário vira o cliente. O mecanismo do golpe não muda, só o ponto
de vista. O gancho sempre abre com a pergunta "já pensou se fosse você nesse lugar?"."""


def _chave() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _ler() -> dict:
    url, chave = _chave()
    if not (url and chave):
        return {}
    try:
        resposta = httpx.get(
            f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
            headers={"apikey": chave, "Authorization": f"Bearer {chave}"},
            params={"t": uuid.uuid4().hex},
            timeout=15,
        )
        if resposta.status_code == 200:
            dados = resposta.json()
            return dados if isinstance(dados, dict) else {}
    except Exception:
        pass
    return {}


def _gravar(dados: dict) -> None:
    url, chave = _chave()
    if not (url and chave):
        return
    try:
        httpx.post(
            f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
            headers={
                "apikey": chave,
                "Authorization": f"Bearer {chave}",
                "Content-Type": "application/json",
                "x-upsert": "true",
            },
            content=json.dumps(dados).encode(),
            timeout=15,
        )
    except Exception:
        pass


def proximo_episodio(serie: str) -> int:
    return int(_ler().get(f"episodios:{serie}") or 0) + 1


def total(serie: str) -> int:
    """Quantos episódios a temporada tem. Zero quer dizer temporada aberta, sem fim."""
    return int(_ler().get(f"total:{serie}") or 0)


def definir_total(serie: str, quantos: int) -> None:
    dados = _ler()
    dados[f"total:{serie}"] = int(quantos)
    _gravar(dados)


def acabou(serie: str) -> bool:
    limite = total(serie)
    return bool(limite) and proximo_episodio(serie) > limite


def guardados(serie: str) -> list[dict]:
    """Episódios já planejados e ainda não usados."""
    return list(_ler().get(f"temporada:{serie}") or [])


def guardar_resto(serie: str, episodios: list[dict]) -> None:
    dados = _ler()
    dados[f"temporada:{serie}"] = episodios[-50:]
    _gravar(dados)


def contar_episodio(serie: str, numero: int) -> None:
    dados = _ler()
    dados[f"episodios:{serie}"] = max(numero, int(dados.get(f"episodios:{serie}") or 0))
    _gravar(dados)


def _ler_json(bruto: str) -> dict:
    try:
        return json.loads(bruto[bruto.index("{") : bruto.rindex("}") + 1])
    except Exception:
        return {}


async def planejar(serie: str, quantos: int = 5) -> list[dict]:
    """Pede ao modelo a próxima leva de episódios, amarrada numa história só."""
    cliente = brain._client()
    if cliente is None:
        raise RuntimeError("sem modelo configurado (CF_API_TOKEN ou MODEL_API_KEY)")
    modelo, nome = cliente
    proximo = proximo_episodio(serie)
    feitos = _ler().get(f"ultimos:{serie}") or []
    historico = (
        f"Os últimos episódios foram: {'; '.join(feitos[-3:])}. Continue de onde parou."
        if feitos
        else "Esta é a primeira temporada: comece do começo."
    )
    pedido = PLANO.format(
        kicker=series.dados(serie)["kicker"], proximo=proximo, historico=historico, quantos=quantos
    )
    recado = orientacoes.ultima(serie)
    if recado:
        pedido = f"{pedido}\n\nORIENTAÇÃO DO DONO PARA ESTA SÉRIE: {recado}"
    resposta = await modelo.chat.completions.create(
        model=nome,
        temperature=0.8,
        max_tokens=1200,
        messages=[
            {"role": "system", "content": series.dados(serie)["instrucao"]},
            {"role": "user", "content": pedido},
        ],
    )
    dados = _ler_json(resposta.choices[0].message.content or "")
    episodios = []
    for indice, bruto in enumerate((dados.get("episodios") or [])[:quantos]):
        pergunta = " ".join(str(bruto.get("pergunta") or "").split())
        if not pergunta:
            continue
        episodios.append(
            {
                "ep": proximo + indice,
                "gancho": " ".join(str(bruto.get("gancho") or "").split()),
                "fato": " ".join(str(bruto.get("fato") or "").split()),
                "dica": " ".join(str(bruto.get("dica") or "").split()),
                "pergunta": pergunta,
                "temporada": dados.get("temporada") or "",
                "historia": dados.get("historia") or "",
            }
        )
    if not episodios:
        raise RuntimeError("o modelo não devolveu episódios")
    return episodios


def lembrar(serie: str, episodios: list[dict]) -> None:
    """Guarda o fio da história para a próxima temporada continuar de onde parou."""
    dados = _ler()
    feitos = list(dados.get(f"ultimos:{serie}") or [])
    feitos += [f"ep {e['ep']}: {e['pergunta'][:90]}" for e in episodios]
    dados[f"ultimos:{serie}"] = feitos[-10:]
    _gravar(dados)
