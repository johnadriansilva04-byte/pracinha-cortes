"""Botão de emergência e teste de chaves, tudo pelo painel.

Duas coisas que o dono precisa fazer do celular, sem mexer em código:
ligar o modo emergência (o sistema assume o caso e publica) e reiniciar tudo
conferindo chave por chave, apontando qual quebrou.
"""

import json
import os
import time
import uuid
from datetime import datetime

import httpx

COFRE, OBJETO = "docs", "emergencia.json"
ARQUIVO = "emergencia.json"
ESPERA_REPUBLICAR = 6 * 3600

_RESETS: dict[str, callable] = {}


def registrar_reset(nome: str, funcao) -> None:
    """Cada módulo diz o que precisa limpar quando o sistema reinicia."""
    _RESETS[nome] = funcao


def _cfg() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _ler() -> dict:
    url, chave = _cfg()
    if url and chave:
        try:
            resposta = httpx.get(
                f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
                headers={"apikey": chave, "Authorization": f"Bearer {chave}"},
                params={"t": uuid.uuid4().hex},
                timeout=10,
            )
            if resposta.status_code == 200:
                dados = resposta.json()
                if isinstance(dados, dict):
                    return dados
        except Exception:
            pass
    try:
        with open(ARQUIVO, encoding="utf-8") as arquivo:
            return json.load(arquivo)
    except Exception:
        return {}


def _gravar(dados: dict) -> None:
    texto = json.dumps(dados, ensure_ascii=False)
    url, chave = _cfg()
    if url and chave:
        try:
            resposta = httpx.post(
                f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
                headers={"apikey": chave, "Authorization": f"Bearer {chave}",
                         "Content-Type": "application/json", "x-upsert": "true"},
                content=texto.encode(),
                timeout=15,
            )
            if resposta.status_code < 300:
                return
        except Exception:
            pass
    try:
        with open(ARQUIVO, "w", encoding="utf-8") as arquivo:
            arquivo.write(texto)
    except Exception:
        pass


def _env(nome: str) -> str:
    return (os.environ.get(nome) or "").strip()


def _checar_http(url: str, headers: dict | None = None, params: dict | None = None) -> tuple[bool, str]:
    try:
        resposta = httpx.get(url, headers=headers or {}, params=params or {}, timeout=12)
    except Exception as exc:
        return False, f"sem resposta: {type(exc).__name__}"
    if resposta.status_code in (401, 403):
        return False, f"recusada ({resposta.status_code})"
    if resposta.status_code >= 400:
        return False, f"erro {resposta.status_code}"
    return True, "ok"


def _supabase() -> tuple[bool, str]:
    url, chave = _cfg()
    if not (url and chave):
        return False, "faltando SUPABASE_URL/SUPABASE_KEY"
    return _checar_http(f"{url}/rest/v1/", {"apikey": chave, "Authorization": f"Bearer {chave}"})


def _cloudflare() -> tuple[bool, str]:
    token = _env("CF_API_TOKEN")
    if not token:
        return False, "faltando CF_API_TOKEN"
    return _checar_http(
        "https://api.cloudflare.com/client/v4/user/tokens/verify",
        {"Authorization": f"Bearer {token}"},
    )


def _instagram() -> tuple[bool, str]:
    token = _env("IG_ACCESS_TOKEN") or _env("ACCESS_TOKEN") or _env("META_TOKEN")
    conta = _env("IG_ID")
    if not (token and conta):
        return False, "faltando IG_ID/IG_ACCESS_TOKEN"
    return _checar_http(
        f"https://graph.facebook.com/v21.0/{conta}",
        params={"fields": "username", "access_token": token},
    )


def _whatsapp() -> tuple[bool, str]:
    chave = _env("CALLMEBOT_KEY")
    if not chave:
        return False, "faltando CALLMEBOT_KEY"
    return _checar_http("https://api.callmebot.com/whatsapp.php", params={"apikey": chave})


def _mercado_pago() -> tuple[bool, str]:
    token = _env("MP_ACCESS_TOKEN") or _env("MERCADO_PAGO_TOKEN") or _env("ACCESS_TOKEN_MP")
    if not token:
        return False, "faltando MP_ACCESS_TOKEN"
    return _checar_http("https://api.mercadopago.com/users/me", {"Authorization": f"Bearer {token}"})


def _cortes() -> tuple[bool, str]:
    endereco = _env("CORTES_URL")
    if not endereco:
        return False, "faltando CORTES_URL"
    return _checar_http(endereco.rstrip("/") + "/")


CHAVES = (
    ("Supabase (banco e arquivos)", _supabase),
    ("Cloudflare (modelo)", _cloudflare),
    ("Instagram (publicar)", _instagram),
    ("WhatsApp (avisos e conferência)", _whatsapp),
    ("Mercado Pago (vendas)", _mercado_pago),
    ("Serviço de cortes", _cortes),
)

CONFIGURADAS = ("META_VERIFY_TOKEN", "APP_SECRET", "APP_ID", "POSTS_SEGREDO", "ALERTA_WHATSAPP", "PAINEL_SENHA")

# Sem estas o sistema funciona, só entrega menos: não entram na lista de quebradas.
OPCIONAIS = {"Serviço de cortes"}


def diagnostico(com_rede: bool = True) -> dict:
    """Chave por chave: o que está ok, o que falta e o que está recusando."""
    itens = []
    for nome, checador in CHAVES:
        if com_rede:
            ok, detalhe = checador()
        else:
            ok, detalhe = False, "não testado"
        opcional = nome in OPCIONAIS
        if opcional and not ok:
            detalhe = f"{detalhe} — opcional: sem isso o post sai só com imagem"
        itens.append({"nome": nome, "ok": ok or opcional, "detalhe": detalhe, "opcional": opcional})
    for nome in CONFIGURADAS:
        valor = _env(nome)
        itens.append({"nome": nome, "ok": bool(valor), "detalhe": "configurada" if valor else "faltando"})
    quebradas = [i["nome"] for i in itens if not i["ok"]]
    return {"quando": datetime.now().isoformat(timespec="seconds"), "chaves": itens, "quebradas": quebradas}


def ativo() -> bool:
    return bool(_ler().get("ativo"))


def estado() -> dict:
    dados = _ler()
    return {
        "ativo": bool(dados.get("ativo")),
        "desde": dados.get("desde"),
        "motivo": dados.get("motivo") or "",
        "ultimo_aviso": dados.get("ultimo_aviso"),
        "contato": contato(),
        "texto": texto_emergencia(),
    }


def contato() -> str:
    return _env("CONTATO_EMERGENCIA") or "resposta por este mesmo número e pelo direct do perfil"


def _quem_procurar() -> str:
    """Números de processo e nomes que já estão nos autos, só quando o alarme está ligado."""
    try:
        import eugenia

        return eugenia.bloco_de_contato()
    except Exception:
        return ""


def texto_emergencia() -> str:
    """O que o sistema fala quando assume o caso: contato, estado, pedido de ajuda e limite do que sabe."""
    linhas = [
        "Aviso do sistema do Dr. John Adrian da Silva do Rosário.",
        "",
        "Ele não respondeu à conferência de presença no prazo de 24 horas. O protocolo de ausência "
        "foi ativado e o sistema passou a publicar este aviso.",
        "",
        f"Contato para informações e para falar com quem acompanha o caso: {contato()}.",
        "",
        "O que não está confirmado: paradeiro, estado de saúde e qualquer medida judicial em curso. "
        "Prisão é hipótese não verificada.",
        "",
        "Este aviso foi programado pelo próprio autor antes da ausência. O sistema não acusa ninguém: "
        "ele registra que existe uma pessoa que precisa de revisão.",
        "",
        _quem_procurar(),
        "",
        "Se você falou com ele nos últimos dias, escreve no direct ou comenta aqui: cada informação "
        "ajuda a revisão. Quem tiver notícia, avisa.",
    ]
    return "\n".join(linhas)


def ativar(motivo: str = "") -> dict:
    dados = _ler()
    dados.update({"ativo": True, "desde": dados.get("desde") or datetime.now().isoformat(timespec="seconds"),
                  "motivo": motivo or dados.get("motivo") or "acionado no painel"})
    _gravar(dados)
    return estado()


def desativar() -> dict:
    dados = _ler()
    dados.update({"ativo": False, "desde": None, "motivo": "", "ultimo_aviso": None})
    _gravar(dados)
    return estado()


def reiniciar() -> dict:
    """Reinicia o que dá para reiniciar sem derrubar o processo, e testa tudo de novo."""
    feitos = []
    for nome, funcao in list(_RESETS.items()):
        try:
            funcao()
            feitos.append(nome)
        except Exception as exc:
            feitos.append(f"{nome}: falhou ({exc})")
    return {"reiniciados": feitos, "diagnostico": diagnostico()}


def deve_publicar() -> bool:
    dados = _ler()
    if not dados.get("ativo"):
        return False
    ultimo = dados.get("ultimo_aviso")
    if not ultimo:
        return True
    try:
        quando = datetime.fromisoformat(str(ultimo)).timestamp()
    except Exception:
        return True
    return time.time() - quando >= ESPERA_REPUBLICAR


def marcar_aviso() -> None:
    dados = _ler()
    dados["ultimo_aviso"] = datetime.now().isoformat(timespec="seconds")
    _gravar(dados)


def publicar_agora() -> dict | None:
    """Põe o aviso na fila de posts com a arte do comunicado."""
    import posts
    import questao

    texto = texto_emergencia()
    png = questao._card("Aviso do sistema", "EMERGÊNCIA", 5)
    url = questao._subir(png)
    post = posts.agendar(url, texto, serie="emergencia")
    marcar_aviso()
    return {"post": post, "imagem": url, "texto": texto}
