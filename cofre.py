"""O JSON que mora no Supabase Storage: ler e gravar num lugar só.

Cada módulo repetia a mesma chamada HTTP, com o mesmo timeout e o mesmo
tratamento de erro. Aqui a regra é uma: sem nuvem configurada, o vazio do tipo
pedido (ou o `padrao` que o módulo já tinha em memória).

01/01/2027 — o 402 que derrubou a grade (30-31/12) tinha três causas
neste arquivo, corrigidas juntas:

1. `reserva_se_preciso` trocava o processo para a reserva sem conferir
   se ela estava semeada. Reserva nova/vazia lia tudo como "não existe":
   fila vazia, roteiros vazios e YouTube "sem autorização" com o token
   intacto no principal — e a reautorização do dono gravava na reserva
   vazia, não no principal. Agora a reserva só assume semeada e lida de
   volta (fila + publicados legíveis); não semeada, o processo FICA no
   principal e falha fechado (erro alto / espelho), nunca inventa vazio.
2. `ler` apagava o espelho local num 404/NoSuchKey. Leitura nunca apaga
   cópia: objeto ausente com espelho presente é sinal de loja errada
   (reserva não semeada), não de objeto deletado — devolve o espelho,
   que é o último estado verificado, e registra o erro.
3. Controle (fila, publicados, token, roteiros) e mídia (vídeos)
   dividiam o mesmo projeto: a cota que a mídia estoura derrubava o
   controle junto. `SUPABASE_CONTROLE_URL/KEY` (opcional) separa o
   controle num projeto que a mídia não enche; sem ele, tudo segue no
   par `SUPABASE_*` de sempre. A mídia continua em `SUPABASE_*`
   (posts.py/limpeza.py), o controle lê daqui e de novo/config.py.
"""

import hashlib
import json
import os
import time
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

_CLIENTE: httpx.Client | None = None
_TRAVA = threading.Lock()

# Objetos de controle que a semeadura copia e que provam reserva pronta.
# Fila e publicados são obrigatórios (existem em toda instalação viva);
# os demais entram quando existem no principal.
OBJETOS_CONTROLE = (
    "fila-posts.json",
    "posts-publicados.json",
    "youtube-token.json",
    "material-banido.json",
    "trava-bloqueios.json",
    "longo-roteiros.json",
)
OBJETOS_OBRIGATORIOS = OBJETOS_CONTROLE[:2]
MARCA_SEMEADURA = "cofre-semeado.json"

# Estado visível pro healthz/painel: qual loja o processo lê de verdade.
# Só rótulo do projeto (primeiro pedaço do host), nunca chave.
_ESTADO = {"controle": "", "midia": "", "reserva": "principal",
           "ultimo_erro": ""}


def _rotulo(url: str) -> str:
    host = (url or "").split("//")[-1].split("/")[0]
    return host.split(".")[0] if host else ""


def estado_cofre() -> dict:
    """Qual Supabase o processo usa (controle e mídia) e se a reserva
    foi assumida ou recusada. Sem segredo: só o rótulo do projeto."""
    return dict(_ESTADO,
                controle=_ESTADO["controle"] or _rotulo(chave_controle()[0]),
                midia=_ESTADO["midia"] or _rotulo(chave()[0]))


def _cliente() -> httpx.Client:
    """Cliente único: o painel lê uma dúzia de objetos por visita, e sem
    isto cada leitura abria uma conexão TLS nova."""
    global _CLIENTE
    if _CLIENTE is None:
        with _TRAVA:
            if _CLIENTE is None:
                _CLIENTE = httpx.Client(
                    timeout=15,
                    limits=httpx.Limits(max_connections=16,
                                        max_keepalive_connections=8),
                )
    return _CLIENTE


def chave() -> tuple[str, str]:
    """Endereço e chave do Supabase de MÍDIA (bucket público dos vídeos)."""
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    return url, (os.environ.get("SUPABASE_KEY") or "").strip()


def chave_controle() -> tuple[str, str]:
    """Supabase de CONTROLE (fila/token/roteiros). `SUPABASE_CONTROLE_*`
    quando configurado — projeto separado que a mídia não enche —,
    senão o mesmo par da mídia, como sempre foi."""
    url = (os.environ.get("SUPABASE_CONTROLE_URL") or "").strip().rstrip("/")
    key = (os.environ.get("SUPABASE_CONTROLE_KEY") or "").strip()
    if url and key:
        return url, key
    return chave()


def _bucket_controle() -> str:
    return (os.environ.get("POSTS_BUCKET") or "docs").strip() or "docs"


def _cabecalhos(key: str) -> dict:
    return {"apikey": key, "Authorization": f"Bearer {key}"}


def _ping(url: str, key: str, bucket: str, timeout: float):
    """Status do ping na superfície real do cofre, ou None se nem
    respondeu. Objeto inexistente de propósito: projeto saudável
    responde 400/404; restrito por cota responde 402 até nisso (a
    listagem de buckets responde 200 mesmo restrito)."""
    try:
        resposta = httpx.get(
            f"{url}/storage/v1/object/{bucket}/__ping__",
            headers=_cabecalhos(key), timeout=min(timeout, 10))
        return resposta.status_code
    except Exception:
        return None


def _fora_do_ar(status) -> bool:
    """402 (cota/restrição) ou 5xx/sem resposta: candidato a reserva.
    401/403 é chave errada — trocar de loja mascara o erro de
    configuração, então NÃO é candidato: falha fechado no principal."""
    return status is None or status == 402 or status >= 500


def _ler_objeto_bruto(url: str, key: str, bucket: str, objeto: str,
                     timeout: float = 10):
    """(status, dados|None) de um objeto, sem espelho nem retry."""
    try:
        resposta = httpx.get(
            f"{url}/storage/v1/object/{bucket}/{objeto}",
            headers=_cabecalhos(key),
            params={"t": uuid.uuid4().hex}, timeout=min(timeout, 15))
    except Exception:
        return None, None
    if resposta.status_code != 200:
        return resposta.status_code, None
    try:
        return 200, resposta.json()
    except Exception:
        return 200, None


def reserva_semeada(rurl: str, rkey: str, timeout: float = 10):
    """(pronta, detalhe): a reserva só está pronta se fila e publicados
    EXISTEM e leem como lista lá dentro. Objeto ausente (reserva nova,
    bucket nem criado) é não-semeada — lista vazia gravada é semeada,
    ausência não é. Detalhe traz contagens, nunca conteúdo/token."""
    bucket = _bucket_controle()
    detalhe = {}
    for objeto in OBJETOS_OBRIGATORIOS:
        status, dados = _ler_objeto_bruto(rurl, rkey, bucket, objeto,
                                          timeout)
        if status != 200 or not isinstance(dados, list):
            return False, {"motivo": f"{objeto} ilegivel na reserva "
                                     f"(HTTP {status})"}
        detalhe[objeto] = len(dados)
    return True, detalhe


def reserva_se_preciso(timeout: float = 8) -> bool:
    """Principal fora do ar e reserva SEMEADA: assume a reserva.

    Roda no boot, antes de qualquer módulo ler o env. Sem reserva no
    env, não faz nada. Reserva não semeada NUNCA assume: o processo
    fica no principal, as leituras falham fechado (estrito levanta,
    espelho segura o último estado) e o healthz mostra a recusa —
    trocar pra loja vazia foi o que transformou um 402 em fila vazia
    + YouTube "sem autorização" em 31/12/2026.
    """
    rurl = (os.environ.get("SUPABASE_RESERVA_URL") or "").strip().rstrip("/")
    rkey = (os.environ.get("SUPABASE_RESERVA_KEY") or "").strip()
    if not (rurl and rkey):
        return False
    assumiu = False

    # --- controle (fila/token): só com semeadura provada ---
    curl, ckey = chave_controle()
    if curl and ckey and curl != rurl:
        status = _ping(curl, ckey, _bucket_controle(), timeout)
        if _fora_do_ar(status):
            pronta, detalhe = reserva_semeada(rurl, rkey, timeout)
            if pronta:
                os.environ["SUPABASE_CONTROLE_URL"] = rurl
                os.environ["SUPABASE_CONTROLE_KEY"] = rkey
                _ESTADO.update(controle=_rotulo(rurl), reserva="reserva")
                print(f"[cofre] controle principal fora (HTTP {status}), "
                      f"reserva semeada assumiu ({_rotulo(rurl)}): "
                      f"{detalhe}", flush=True)
                assumiu = True
            else:
                _ESTADO.update(reserva="reserva-recusada-nao-semeada",
                               ultimo_erro=detalhe.get("motivo", ""))
                print(f"[cofre] ERRO_ALTO principal fora (HTTP {status}) "
                      f"mas reserva NAO semeada ({detalhe.get('motivo')}); "
                      f"ficando no principal, falha fechada — semear com "
                      f"cofre.semear_reserva(confirmar=True) quando o "
                      f"principal voltar", flush=True)

    # --- mídia (vídeos): bucket público precisa existir na reserva ---
    murl, mkey = chave()
    if murl and mkey and murl != rurl:
        balde = (os.environ.get("POSTS_BUCKET_PUBLICO") or "posts").strip()
        status = _ping(murl, mkey, balde, timeout)
        if _fora_do_ar(status):
            # NoSuchBucket também é 400, então confirma listando.
            try:
                lista = httpx.post(
                    f"{rurl}/storage/v1/object/list/{balde}",
                    headers=_cabecalhos(rkey),
                    json={"prefix": "", "limit": 1}, timeout=min(timeout, 10))
                bucket_ok = lista.status_code == 200
            except Exception:
                bucket_ok = False
            if bucket_ok:
                os.environ["SUPABASE_URL"] = rurl
                os.environ["SUPABASE_KEY"] = rkey
                _ESTADO["midia"] = _rotulo(rurl)
                print(f"[cofre] midia principal fora (HTTP {status}), "
                      f"reserva assumiu ({_rotulo(rurl)})", flush=True)
                assumiu = True
            else:
                print(f"[cofre] ERRO_ALTO midia principal fora "
                      f"(HTTP {status}) e bucket {balde} nao existe na "
                      f"reserva; ficando no principal", flush=True)
    return assumiu


def semear_reserva(confirmar: bool = False, timeout: float = 15) -> dict:
    """Copia o controle do principal pra reserva e prova lendo de volta.

    Sem `confirmar`, só mostra o plano. Recusa se o principal não lê
    (semear de loja ilegível grava vazio por cima da reserva) e recusa
    sobrescrever reserva já semeada com fila maior que a do principal
    (sinal de que a reserva virou a loja viva). A marca
    `cofre-semeado.json` entra por último, com contagens e hora —
    nunca conteúdo, nunca token.
    """
    rurl = (os.environ.get("SUPABASE_RESERVA_URL") or "").strip().rstrip("/")
    rkey = (os.environ.get("SUPABASE_RESERVA_KEY") or "").strip()
    if not (rurl and rkey):
        return {"ok": False, "motivo": "SUPABASE_RESERVA_* nao configurado"}
    curl, ckey = chave_controle()
    if not (curl and ckey) or curl == rurl:
        return {"ok": False, "motivo": "controle ja e a reserva ou ausente"}
    bucket = _bucket_controle()
    origem = {}
    for objeto in OBJETOS_CONTROLE:
        status, dados = _ler_objeto_bruto(curl, ckey, bucket, objeto,
                                          timeout)
        if objeto in OBJETOS_OBRIGATORIOS and (
                status != 200 or not isinstance(dados, list)):
            return {"ok": False,
                    "motivo": f"principal ilegivel ({objeto} HTTP {status}); "
                              f"nao semeio de loja que nao le"}
        if status == 200 and dados is not None:
            origem[objeto] = dados
    pronta, detalhe = reserva_semeada(rurl, rkey, timeout)
    plano = {"ok": True, "confirmado": bool(confirmar),
             "objetos": {o: (len(d) if isinstance(d, list) else "dict")
                         for o, d in origem.items()},
             "reserva_ja_semeada": pronta, "reserva": detalhe}
    if pronta and detalhe.get("fila-posts.json", 0) > len(
            origem.get("fila-posts.json") or []):
        return dict(plano, ok=False,
                    motivo="reserva tem fila maior que o principal; "
                           "ela pode ser a loja viva — nao sobrescrevo")
    if not confirmar:
        return plano
    for objeto, dados in origem.items():
        resposta = httpx.post(
            f"{rurl}/storage/v1/object/{bucket}/{objeto}",
            headers={**_cabecalhos(rkey),
                     "Content-Type": "application/json",
                     "x-upsert": "true"},
            content=json.dumps(dados, ensure_ascii=False).encode(),
            timeout=timeout)
        if resposta.status_code >= 300:
            return dict(plano, ok=False,
                        motivo=f"reserva recusou {objeto} "
                               f"HTTP {resposta.status_code}")
    marca = {"quando": datetime.now(timezone.utc).isoformat(),
             "origem": _rotulo(curl), "objetos": plano["objetos"]}
    httpx.post(f"{rurl}/storage/v1/object/{bucket}/{MARCA_SEMEADURA}",
               headers={**_cabecalhos(rkey),
                        "Content-Type": "application/json",
                        "x-upsert": "true"},
               content=json.dumps(marca).encode(), timeout=timeout)
    pronta, detalhe = reserva_semeada(rurl, rkey, timeout)
    return dict(plano, ok=pronta, reserva=detalhe,
                motivo="" if pronta else "semeou mas nao leu de volta")


# --- espelho local + pendente por objeto ---
# O espelho é o último estado verificado. "Pendente" é marcador por
# objeto (não um relógio global): gravar que a nuvem recusou marca;
# ler com pendente devolve o local e tenta sincronizar; nuvem com
# conteúdo diferente do pendente é conflito — a nuvem confirmada
# vence e o local vai pra .conflito-*, preservado, nunca apagado.

def _espelho(cofre: str, objeto: str) -> "Path":
    base = Path(os.environ.get("DATA_DIR")
                or Path(__file__).resolve().parent / "dados")
    c = cofre.replace("..", "_").strip("/")
    o = objeto.replace(chr(92), "/").replace("..", "_").lstrip("/")
    return base / "cofre-espelho" / c / o


def _gravar_espelho(cofre: str, objeto: str, dados) -> bool:
    try:
        alvo = _espelho(cofre, objeto)
        alvo.parent.mkdir(parents=True, exist_ok=True)
        tmp = alvo.with_name(alvo.name + ".tmp")
        tmp.write_text(json.dumps(dados, ensure_ascii=False),
                       encoding="utf-8")
        tmp.replace(alvo)
        return True
    except Exception:
        return False


def _ler_espelho(cofre: str, objeto: str, tipo: type):
    try:
        alvo = _espelho(cofre, objeto)
        if not alvo.exists():
            return None
        dados = json.loads(alvo.read_text(encoding="utf-8"))
        return dados if isinstance(dados, tipo) else None
    except Exception:
        return None


def _pendente(cofre: str, objeto: str) -> Path:
    alvo = _espelho(cofre, objeto)
    return alvo.with_name(alvo.name + ".pendente")


def _marcar_pendente(cofre: str, objeto: str, dados) -> None:
    try:
        alvo = _pendente(cofre, objeto)
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text(json.dumps({
            "quando": datetime.now(timezone.utc).isoformat(),
            "sha256": hashlib.sha256(json.dumps(
                dados, ensure_ascii=False, sort_keys=True
            ).encode()).hexdigest(),
        }), encoding="utf-8")
    except Exception:
        pass


def _limpar_pendente(cofre: str, objeto: str) -> None:
    try:
        _pendente(cofre, objeto).unlink(missing_ok=True)
    except Exception:
        pass


def _e_nao_existe(resposta) -> bool:
    """O Supabase devolve 400 (não 404) pra objeto inexistente:
    {"statusCode":"404","code":"NoSuchKey"}. Isso é ausência normal,
    não erro — não merece linha de log a cada leitura."""
    if resposta.status_code != 400:
        return False
    try:
        corpo = resposta.json()
    except Exception:
        return False
    return str(corpo.get("code") or "") in ("NoSuchKey", "NoSuchBucket") \
        or str(corpo.get("statusCode")) == "404"


_ESPERAS = (0.4, 1.2)


def _pedir(metodo: str, url: str, tentativas: int, timeout: float, **kw):
    """Uma chamada ao cofre, com margem pra soluço de rede.

    28/12/2026: handshake SSL estourando e EOF no meio da leitura
    (`youtube-token.json`, depois `longo-roteiros.json`) derrubavam a
    volta inteira e acordavam o dono, com o cofre íntegro — na volta
    seguinte lia normal. Soluço transitório se resolve aqui, com
    retry curto, em vez de virar erro. Timeout por tentativa limitado
    a 10s pra 3 tentativas não travarem o loop mais que a chamada
    única antiga (30s). HTTP 5xx também repete; 4xx é resposta, não
    soluço (402 de cota não se resolve em 1s de retry). Gravar é
    upsert do mesmo conteúdo: repetir é idempotente.
    """
    por_tentativa = min(timeout, 10) if tentativas > 1 else timeout
    ultimo = None
    for i in range(tentativas):
        try:
            resposta = getattr(_cliente(), metodo)(
                url, timeout=por_tentativa, **kw)
        except Exception as exc:
            ultimo = exc
        else:
            if resposta.status_code < 500 or i == tentativas - 1:
                return resposta
            ultimo = RuntimeError(f"HTTP {resposta.status_code}")
        if i < tentativas - 1:
            time.sleep(_ESPERAS[min(i, len(_ESPERAS) - 1)])
    raise ultimo


def ler(cofre: str, objeto: str, tipo: type = dict, padrao=None,
        timeout: float = 30, estrito: bool = False):
    """O JSON do objeto, ou `padrao` quando a nuvem não responde.

    `estrito=True` é pra quem grava de volta o que leu (estoque de
    roteiros, token): cofre configurado mas ilegível E sem espelho
    levanta `cofre ilegivel` em vez de devolver vazio — vazio falso
    fazia o healthz dizer "sem roteiro"/"youtube sem autorização" com
    o estoque intacto no cofre (26/12/2026, DNS do Supabase fora), e
    um adicionar() sobre a leitura vazia apagava o estoque inteiro
    na gravação. Com espelho, devolve o último estado verificado
    (falha fechada nele, nunca em vazio inventado). Objeto ausente
    sem espelho é vazio normal; ausente COM espelho é loja errada —
    devolve o espelho e registra, sem apagar nada.
    """
    vazio = padrao if padrao is not None else tipo()
    url, chave_ = chave_controle()
    esp = _ler_espelho(cofre, objeto, tipo)
    if not (url and chave_):
        return esp if esp is not None else vazio
    pendente = esp is not None and _pendente(cofre, objeto).exists()
    try:
        resposta = _pedir(
            "get", f"{url}/storage/v1/object/{cofre}/{objeto}",
            tentativas=3 if estrito else 1, timeout=timeout,
            headers=_cabecalhos(chave_),
            params={"t": uuid.uuid4().hex},
        )
        if resposta.status_code == 200:
            dados = resposta.json()
            if isinstance(dados, tipo):
                if pendente and dados != esp:
                    # Escrita local nunca confirmada x nuvem confirmada
                    # (outro processo gravou depois): a nuvem vence, o
                    # local fica preservado em .conflito-* pra auditoria.
                    try:
                        alvo = _espelho(cofre, objeto)
                        alvo.replace(alvo.with_name(
                            alvo.name + ".conflito-"
                            + datetime.now().strftime("%Y%m%d%H%M%S")))
                    except Exception:
                        pass
                    _limpar_pendente(cofre, objeto)
                    print(f"[cofre] ERRO_ALTO {objeto}: pendente local "
                          f"diverge da nuvem; nuvem vence, local em "
                          f".conflito-*", flush=True)
                elif pendente:
                    _limpar_pendente(cofre, objeto)
                _gravar_espelho(cofre, objeto, dados)
                return dados
            print(f"[cofre] {objeto}: tipo inesperado", flush=True)
            if esp is not None:
                return esp
            if estrito:
                raise RuntimeError(
                    f"cofre ilegivel ({objeto}), nao uso copia local: "
                    f"tipo inesperado {type(dados).__name__}")
        elif resposta.status_code == 404 or _e_nao_existe(resposta):
            if esp is not None:
                # Loja errada/reserva não semeada: NUNCA apagar o
                # espelho nem devolver vazio por cima dele.
                _ESTADO["ultimo_erro"] = (
                    f"{objeto} ausente em {_rotulo(url)} mas espelho "
                    f"existe (loja errada?)")
                print(f"[cofre] ERRO_ALTO {_ESTADO['ultimo_erro']}; "
                      f"usando espelho", flush=True)
                if pendente:
                    gravar(cofre, objeto, esp)  # semeia o objeto
                return esp
            return vazio
        else:
            print(f"[cofre] ler {objeto}: HTTP {resposta.status_code}",
                  flush=True)
            _ESTADO["ultimo_erro"] = (
                f"ler {objeto} HTTP {resposta.status_code}")
            if esp is not None:
                print(f"[cofre] {objeto}: nuvem falhou, espelho local",
                      flush=True)
                return esp
            if estrito:
                raise RuntimeError(
                    f"cofre ilegivel ({objeto}), nao uso copia local: "
                    f"HTTP {resposta.status_code}")
    except RuntimeError:
        raise
    except Exception as exc:
        print(f"[cofre] ler {objeto} falhou: {type(exc).__name__} {exc}",
              flush=True)
        if esp is not None:
            print(f"[cofre] {objeto}: nuvem falhou, espelho local",
                  flush=True)
            return esp
        if estrito:
            raise RuntimeError(
                f"cofre ilegivel ({objeto}), nao uso copia local: {exc}")
    return vazio


def gravar(cofre: str, objeto: str, dados, timeout: float = 30) -> bool:
    """Sobe o JSON. `True` SÓ quando a nuvem confirmou.

    O espelho local é escrito sempre, antes da nuvem; se a nuvem
    recusar (402 fora do ar), marca pendente por objeto e devolve
    `False` — antes devolvia True pelo espelho e quem gravou (ex.:
    reautorização do YouTube) achava que tinha salvo na loja que o
    processo lê, quando tinha salvo só no disco. O próximo `ler`
    com a nuvem de volta sincroniza ou acusa conflito, sem apagar.
    """
    local_ok = _gravar_espelho(cofre, objeto, dados)
    url, chave_ = chave_controle()
    if not (url and chave_):
        if local_ok:
            _marcar_pendente(cofre, objeto, dados)
        return False
    try:
        resposta = _pedir(
            "post", f"{url}/storage/v1/object/{cofre}/{objeto}",
            tentativas=3, timeout=timeout,
            headers={**_cabecalhos(chave_),
                     "Content-Type": "application/json",
                     "x-upsert": "true"},
            content=json.dumps(dados, ensure_ascii=False).encode(),
        )
        if resposta.status_code < 300:
            _limpar_pendente(cofre, objeto)
            return True
        print(f"[cofre] gravar {objeto}: HTTP {resposta.status_code}",
              flush=True)
        _ESTADO["ultimo_erro"] = (
            f"gravar {objeto} HTTP {resposta.status_code}")
    except Exception as exc:
        print(f"[cofre] gravar {objeto} falhou: {type(exc).__name__} {exc}",
              flush=True)
    if local_ok:
        _marcar_pendente(cofre, objeto, dados)
        print(f"[cofre] {objeto}: so no espelho (pendente), nuvem nao "
              f"confirmou", flush=True)
    else:
        print(f"[cofre] gravar {objeto}: nem nuvem nem espelho", flush=True)
    return False
