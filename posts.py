"""Fila de posts do feed: o dono joga foto + legenda e o sistema publica sozinho.

Cada post guarda a imagem (URL pública), a legenda, o horário marcado e o status.
Quem não marca horário entra no próximo slot livre configurado em POST_HORARIOS.

A fila vive no bucket privado do Supabase, porque o disco do Render é apagado a
cada publicação. O arquivo local fica só como reserva quando o Supabase falha.
"""

import json
import os
import threading
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

DATA_DIR = Path(os.environ.get("DATA_DIR", str(Path(__file__).parent)))
ARQUIVO = DATA_DIR / "posts.jsonl"
PUBLICADOS = DATA_DIR / "publicados.jsonl"
COFRE = os.environ.get("POSTS_BUCKET", "docs")
OBJETO = os.environ.get("POSTS_OBJETO", "fila-posts.json")
OBJETO_PUBLICADOS = os.environ.get("POSTS_PUBLICADOS_OBJETO", "posts-publicados.json")

# Uma leitura-alteração-gravação por vez: sem isso, dois pedidos simultâneos
# (webhook, tique do cron e painel) apagam o post que o outro acabou de incluir.
_TRAVA = threading.Lock()

# Horários do dia no fuso de Brasília (UTC-3 fixo; o Brasil não tem horário de verão).
FUSO = timezone(timedelta(hours=-3))
HORARIOS_PADRAO = "07:00,09:00,12:00,15:00,18:00,21:00,00:00,02:00"


def _agora() -> datetime:
    return datetime.now(FUSO)


def _cofre() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return (url, chave) if url and chave else ("", "")


def _ler_local(arquivo: Path | None = None) -> list[dict]:
    arquivo = arquivo or ARQUIVO
    if not arquivo.exists():
        return []
    bruto = arquivo.read_text(encoding="utf-8").strip()
    if not bruto:
        return []
    try:
        dados = json.loads(bruto)
    except json.JSONDecodeError:
        dados = []
        for linha in bruto.splitlines():
            try:
                dados.append(json.loads(linha))
            except json.JSONDecodeError:
                continue
    return [item for item in dados if isinstance(item, dict)] if isinstance(dados, list) else []


def _ler_de(objeto: str, arquivo: Path) -> list[dict]:
    url, chave = _cofre()
    if url:
        try:
            resposta = httpx.get(
                f"{url}/storage/v1/object/{COFRE}/{objeto}",
                headers={"apikey": chave, "Authorization": f"Bearer {chave}"},
                # o Storage serve cópia velha do CDN; o parâmetro novo fura esse cache
                params={"t": uuid.uuid4().hex},
                timeout=15,
            )
            if resposta.status_code == 200:
                return list(resposta.json())
        except Exception as exc:
            print(f"[posts] não li {objeto} no Supabase: {exc}", flush=True)
    return _ler_local(arquivo)


def _ler() -> list[dict]:
    return _ler_de(OBJETO, ARQUIVO)


def _ler_publicados() -> list[dict]:
    return _ler_de(OBJETO_PUBLICADOS, PUBLICADOS)


def _gravar_em(objeto: str, arquivo: Path, itens: list[dict]) -> None:
    try:
        arquivo.write_text(json.dumps(itens, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        print(f"[posts] sem arquivo local: {exc}", flush=True)
    url, chave = _cofre()
    if not url:
        return
    try:
        resposta = httpx.post(
            f"{url}/storage/v1/object/{COFRE}/{objeto}",
            content=json.dumps(itens, ensure_ascii=False).encode(),
            headers={
                "apikey": chave,
                "Authorization": f"Bearer {chave}",
                "Content-Type": "application/json",
                "x-upsert": "true",
            },
            timeout=20,
        )
        if resposta.status_code >= 300:
            print(f"[posts] Supabase recusou {objeto} {resposta.status_code}: {resposta.text[:150]}", flush=True)
    except Exception as exc:
        print(f"[posts] não gravei {objeto} no Supabase: {exc}", flush=True)


def _gravar(itens: list[dict]) -> None:
    _gravar_em(OBJETO, ARQUIVO, itens)


def _gravar_publicados(itens: list[dict]) -> None:
    _gravar_em(OBJETO_PUBLICADOS, PUBLICADOS, itens)


def _salvar(itens: list[dict]) -> None:
    _gravar(itens)


def horarios() -> list[str]:
    bruto = os.environ.get("POST_HORARIOS", HORARIOS_PADRAO)
    return [h.strip() for h in bruto.split(",") if h.strip()]


def _slots_do_dia(dia: datetime) -> list[datetime]:
    slots = []
    for hora in horarios():
        try:
            h, m = (int(p) for p in hora.split(":"))
        except (ValueError, TypeError):
            continue
        slots.append(dia.replace(hour=h, minute=m, second=0, microsecond=0))
    return sorted(slots)


def _ocupados() -> set[str]:
    """Horários já tomados: o que está na fila e o que já saiu."""
    ativos = {i["quando"] for i in _ler() if i.get("status") == "fila"}
    saidos = {i["quando"] for i in _ler_publicados() if i.get("quando")}
    return ativos | saidos


def _hora_da_serie(serie: str) -> str:
    """A hora fixa da série, se ela tiver uma."""
    if not _sem_espaco(serie):
        return ""
    try:
        import grade

        hora = grade.hora_da_serie(serie)
        if hora:
            return hora
    except Exception as exc:
        print(f"[posts] grade sem hora para {serie}: {exc}", flush=True)
    try:
        import series as series_module

        return series_module.horario_de(serie)
    except Exception as exc:
        print(f"[posts] série sem hora fixa: {exc}", flush=True)
        return ""


def _slots_da_serie(dia: datetime, serie: str) -> list[datetime]:
    """Série com hora fixa só concorre no próprio horário."""
    hora = _hora_da_serie(serie)
    if not hora:
        return _slots_do_dia(dia)
    try:
        partes = [int(p) for p in hora.split(":")[:2]]
    except ValueError:
        return _slots_do_dia(dia)
    return [dia.replace(hour=partes[0], minute=partes[1] if len(partes) > 1 else 0)]


def _dias_da_serie(serie: str) -> set[str]:
    """Um episódio por dia: o dia que já tem post desta série fica fechado para ela."""
    alvo = _sem_espaco(serie)
    if not alvo:
        return set()
    dias = set()
    for item in _ler() + _ler_publicados():
        if _sem_espaco(str(item.get("serie") or "")) != alvo:
            continue
        quando = str(item.get("quando") or "")
        if len(quando) >= 10:
            dias.add(quando[:10])
    return dias


def proximo_horario_livre(
    depois_de: datetime | None = None,
    reservados: set[str] | None = None,
    serie: str = "",
    dias_tomados: set[str] | None = None,
) -> str | None:
    """Próximo slot livre do dia, respeitando um episódio por dia da mesma série."""
    base = depois_de or _agora()
    ocupados = _ocupados() | {str(r) for r in (reservados or set())}
    dias_tomados = _dias_da_serie(serie) | {str(d) for d in (dias_tomados or set())}
    for passo in range(0, 60):
        dia = (base + timedelta(days=passo)).replace(hour=0, minute=0, second=0, microsecond=0)
        if dia.date().isoformat() in dias_tomados:
            continue
        for slot in _slots_da_serie(dia, serie):
            if slot <= base:
                continue
            iso = slot.isoformat(timespec="seconds")
            if iso not in ocupados:
                return iso
    return None


def publicados() -> list[dict]:
    """O que já saiu: fica separado da fila para nunca ser publicado de novo."""
    return sorted(_ler_publicados(), key=lambda i: i.get("publicado_em") or i.get("quando") or "", reverse=True)


def listar() -> list[dict]:
    vistos, itens = set(), []
    for item in _ler_publicados() + _ler():
        if item.get("id") in vistos:
            continue
        vistos.add(item.get("id"))
        itens.append(item)
    return sorted(itens, key=lambda i: i.get("quando") or "", reverse=True)


def fila_de_hoje() -> list[dict]:
    """Só o que sai hoje: o que está marcado para amanhã é estoque, não fila do dia."""
    hoje = _agora().date().isoformat()
    return [i for i in fila() if str(i.get("quando") or "")[:10] == hoje]


def proximo() -> dict | None:
    """O próximo item com horário marcado — é o vídeo que vai ao ar."""
    itens = [i for i in fila() if i.get("quando")]
    return min(itens, key=lambda i: str(i.get("quando"))) if itens else None


def fila() -> list[dict]:
    return sorted(
        (i for i in _ler() if i.get("status") == "fila"),
        key=lambda i: i.get("quando") or "",
    )


def _instante(texto: str, fuso) -> datetime | None:
    """Horário gravado pode vir com outro fuso: comparar como texto erra a conta."""
    try:
        quando = datetime.fromisoformat(str(texto))
    except ValueError:
        return None
    return quando.replace(tzinfo=fuso) if quando.tzinfo is None else quando.astimezone(fuso)


def pendentes(agora: datetime | None = None) -> list[dict]:
    base = agora or _agora()
    fuso = base.tzinfo
    prontos = []
    for item in fila():
        instante = _instante(item.get("quando") or "", fuso) if item.get("quando") else None
        if instante and instante <= base:
            prontos.append(item)
    travados = base - timedelta(minutes=15)
    for item in _ler():
        if item.get("status") != "publicando":
            continue
        reservado = _instante(item.get("reservado_em") or "", fuso) if item.get("reservado_em") else None
        if reservado and reservado <= travados:
            prontos.append(item)
    return prontos


def reservar(post_id: str) -> bool:
    """Marca o post como em publicação para dois pedidos não publicarem o mesmo."""
    with _TRAVA:
        alvo = None
        itens = _ler()
        for item in itens:
            if item.get("id") == post_id:
                alvo = item
                break
        if alvo is None or alvo.get("status") not in {"fila", "publicando"}:
            return False
        alvo.update(status="publicando", reservado_em=_agora().isoformat(timespec="seconds"))
        _salvar(itens)
        return True


def por_id(post_id: str) -> dict | None:
    for item in _ler() + _ler_publicados():
        if item.get("id") == post_id:
            return item
    return None


def _com_rodape(legenda: str, serie: str) -> str:
    """Legenda curta: o texto, o convite ao acervo, o pedido da palavra e as etiquetas."""
    # peça da vitrine já fecha com a palavra, o link e o aviso de afiliado
    if serie in ("ausencia", "emergencia", "comercial"):
        return legenda
    try:
        import series as series_module

        # o convite traz o endereço do acervo: é o que permite conferir a peça
        pedido = series_module.pedido_de_palavra(serie) or ""
        if not pedido or _sem_espaco(pedido) in _sem_espaco(legenda):
            # o pedido já veio no corpo do reel: a chamada do dia entra no lugar, sem repetir
            pedido = series_module.chamada_do_dia(serie, _agora().date().isoformat())
        blocos = [_convite(serie, legenda), pedido, " ".join(series_module.hashtags(serie))]
    except Exception:
        blocos = []
    for bloco in blocos:
        if bloco and bloco.lower() not in (legenda or "").lower():
            legenda = f"{legenda.rstrip()}\n\n{bloco}"
    return legenda


MARCAS_DO_CASO = (
    "eugenia", "eugenica", "anpp", "precatoria", "jfpr", "mpf", "dossie",
    "auditoria", "9000673", "9000424", "processo inteiro",
)


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn").lower()


def _convite(serie: str, legenda: str = "") -> str:
    """O convite para conferir o acervo, só quando a peça é do caso.

    O link do dossiê no fim de todo post virava promessa vazia: quem assistia a um
    filme sobre orquídea era mandado a um processo que não tinha nada a ver.
    """
    if serie != "eugenia" and not any(marca in _sem_acento(legenda) for marca in MARCAS_DO_CASO):
        return ""
    try:
        import eugenia

        return eugenia.pedido_de_auditoria()
    except Exception:
        return ""


def _sem_espaco(texto: str) -> str:
    return " ".join((texto or "").split()).lower()


def agendar(
    imagem: str, legenda: str, quando: str | None = None, serie: str = "", capa: str = ""
) -> dict:
    """Entra na fila. Sem horário, pega o próximo slot livre."""
    with _TRAVA:
        item = _agendar(imagem, legenda, quando, serie)
        if capa and item.get("id") and item.get("capa") != capa:
            item["capa"] = capa
            _gravar([i if i.get("id") != item["id"] else item for i in _ler()])
        return item


def _agendar(imagem: str, legenda: str, quando: str | None, serie: str = "") -> dict:
    corpo = _sem_espaco(legenda)[:160]
    if serie:
        legenda = _com_rodape(legenda, serie)
    if quando:
        instante = _instante(quando, _agora().tzinfo)
        quando = instante.isoformat(timespec="seconds") if instante else quando
    # Post já publicado (ou já na fila) não volta: a série não repete conteúdo.
    repetido = [i for i in _ler() + _ler_publicados() if i.get("imagem") == imagem]
    if not repetido and serie not in ("emergencia",) and corpo:
        recente = _agora() - timedelta(hours=24)
        for item in _ler() + _ler_publicados():
            # o rodapé muda de série para série; o corpo do texto é que não pode repetir
            if not _sem_espaco(item.get("legenda") or "").startswith(corpo):
                continue
            quando = _instante(item.get("quando") or item.get("publicado_em") or "", _agora().tzinfo)
            if quando and quando >= recente:
                repetido = [item]
                break
    if repetido:
        estado = "já foi publicado" if repetido[0].get("status") == "publicado" else "já está na fila"
        raise ValueError(f"essa imagem {estado}")
    instante = _instante(quando, _agora().tzinfo) if quando else None
    if quando and instante and instante > _agora():
        # episódio futuro só entra no horário fixo da série, em dia que ela ainda não tem
        hora = _hora_da_serie(serie)
        while (
            quando in _ocupados()
            or quando[:10] in _dias_da_serie(serie)
            or (hora and quando[11:16] != hora)
        ):
            seguinte = proximo_horario_livre(
                depois_de=_instante(quando, _agora().tzinfo), serie=serie
            )
            if seguinte is None or seguinte == quando:
                break
            quando = seguinte
    if not quando:
        quando = proximo_horario_livre()
        if quando is None:
            raise ValueError("nenhum horário livre nos próximos 60 dias")
    item = {
        "id": uuid.uuid4().hex[:12],
        "imagem": imagem,
        "legenda": legenda,
        "serie": serie,
        "quando": quando,
        "status": "fila",
        "erro": "",
        "publicado_em": "",
        "criado_em": _agora().isoformat(timespec="seconds"),
    }
    itens = _ler()
    itens.append(item)
    _salvar(itens)
    return item


def _atualizar(post_id: str, **campos) -> bool:
    with _TRAVA:
        return _atualizar_sem_trava(post_id, **campos)


def _atualizar_sem_trava(post_id: str, **campos) -> bool:
    itens = _ler()
    for atual in itens:
        if atual.get("id") == post_id:
            atual.update(campos)
            _salvar(itens)
            return True
    return False


def atualizar_publicado(post_id: str, **campos) -> bool:
    """Mexe no histórico do que já saiu (usado para marcar arquivo apagado/avisado)."""
    with _TRAVA:
        itens = _ler_publicados()
        for atual in itens:
            if atual.get("id") == post_id:
                atual.update(campos)
                _gravar_publicados(itens)
                return True
    return False


def cancelar(post_id: str) -> bool:
    return _atualizar(post_id, status="cancelado")


def excluir(post_id: str) -> bool:
    with _TRAVA:
        itens = _ler()
        restantes = [i for i in itens if i.get("id") != post_id]
        if len(restantes) != len(itens):
            _salvar(restantes)
            return True
        saidos = _ler_publicados()
        ficam = [i for i in saidos if i.get("id") != post_id]
        if len(ficam) != len(saidos):
            _gravar_publicados(ficam)
            return True
        return False


def marcar_canal(post_id: str, canais: list[str]) -> None:
    _atualizar(post_id, canais_ok=canais)


def marcar_publicado(post_id: str) -> None:
    """Sai da fila e entra na lista de publicados, para não sair de novo."""
    with _TRAVA:
        itens = _ler()
        alvo = next((i for i in itens if i.get("id") == post_id), None)
        if alvo is None:
            return
        alvo.update(status="publicado", publicado_em=_agora().isoformat(timespec="seconds"), erro="")
        _gravar([i for i in itens if i.get("id") != post_id])
        historico = [i for i in _ler_publicados() if i.get("id") != post_id]
        historico.append(alvo)
        _gravar_publicados(historico[-500:])
        # o teto do dia conta o que saiu, não o que entrou na fila
        try:
            import autonomia

            autonomia.registrar("videos" if (alvo.get("imagem") or "").endswith(".mp4") else "posts")
        except Exception:
            pass


def marcar_erro(post_id: str, erro: str) -> None:
    _atualizar(post_id, status="erro", erro=erro[:300])


def reordenar(post_id: str) -> str | None:
    """Empurra um post de erro de volta para o próximo slot livre."""
    with _TRAVA:
        novo = proximo_horario_livre()
        if novo is None:
            return None
        _atualizar_sem_trava(post_id, status="fila", quando=novo, erro="")
        return novo


def subir_bytes(objeto: str, dados: bytes, tipo: str = "application/octet-stream") -> str:
    """Sobe um arquivo binário no cofre e devolve o caminho lógico."""
    url, chave = _cofre()
    if not url:
        return ""
    try:
        resposta = httpx.post(
            f"{url}/storage/v1/object/{COFRE}/{objeto}",
            content=dados,
            headers={
                "apikey": chave,
                "Authorization": f"Bearer {chave}",
                "Content-Type": tipo,
                "x-upsert": "true",
            },
            timeout=60,
        )
        if resposta.status_code >= 300:
            print(f"[cofre] upload recusado: {resposta.status_code} {resposta.text[:160]}", flush=True)
            return ""
    except Exception as exc:
        print(f"[cofre] falha no upload: {exc}", flush=True)
        return ""
    return objeto


def baixar_bytes(objeto: str) -> bytes | None:
    """Traz de volta o que está no cofre."""
    url, chave = _cofre()
    if not url:
        return None
    try:
        resposta = httpx.get(
            f"{url}/storage/v1/object/{COFRE}/{objeto}",
            headers={"apikey": chave, "Authorization": f"Bearer {chave}"},
            timeout=300,
        )
        if resposta.status_code >= 300:
            print(f"[cofre] download recusado: {resposta.status_code}", flush=True)
            return None
        return resposta.content
    except Exception as exc:
        print(f"[cofre] falha no download: {exc}", flush=True)
        return None


def apagar_bytes(objeto: str) -> bool:
    """Tira do cofre o que já foi copiado para outro lugar."""
    url, chave = _cofre()
    if not url:
        return False
    try:
        resposta = httpx.request(
            "DELETE",
            f"{url}/storage/v1/object/{COFRE}/{objeto}",
            headers={"apikey": chave, "Authorization": f"Bearer {chave}"},
            json={"prefixes": [objeto]},
            timeout=60,
        )
        return resposta.status_code < 300
    except Exception as exc:
        print(f"[cofre] falha ao apagar: {exc}", flush=True)
        return False


def url_publica(objeto: str) -> str:
    """O Instagram não busca link assinado: mídia de post mora no balde público.

    Copia o arquivo do cofre privado para o balde público e devolve o link direto.
    """
    caminho = str(objeto or "").strip().lstrip("/")
    if not caminho:
        return ""
    if caminho.startswith("http"):
        return caminho
    url, chave = _cofre()
    if not url:
        return ""
    balde = os.environ.get("POSTS_BUCKET_PUBLICO", "posts")
    tipo = "video/mp4" if caminho.lower().endswith((".mp4", ".mov", ".m4v")) else "image/jpeg"
    cabecalhos = {"apikey": chave, "Authorization": f"Bearer {chave}"}
    try:
        baixado = httpx.get(f"{url}/storage/v1/object/{COFRE}/{caminho}", headers=cabecalhos, timeout=180)
        if baixado.status_code >= 300:
            print(f"[posts] não baixei {caminho}: {baixado.status_code}", flush=True)
            return ""
        subido = httpx.post(
            f"{url}/storage/v1/object/{balde}/{caminho}",
            content=baixado.content,
            headers={**cabecalhos, "Content-Type": tipo, "x-upsert": "true"},
            timeout=300,
        )
        if subido.status_code >= 300:
            print(f"[posts] não subi {caminho}: {subido.status_code} {subido.text[:120]}", flush=True)
            return ""
        return f"{url}/storage/v1/object/public/{balde}/{caminho}"
    except Exception as exc:
        print(f"[posts] cópia para o balde público falhou: {exc}", flush=True)
        return ""


def link_temporario(objeto: str, horas: int = 3) -> str:
    """Link assinado para o cofre privado: o Instagram busca na hora de publicar."""
    caminho = str(objeto or "").strip()
    if not caminho:
        return ""
    if caminho.startswith("http"):
        return caminho
    url, chave = _cofre()
    if not url:
        return ""
    try:
        resposta = httpx.post(
            f"{url}/storage/v1/object/sign/{COFRE}/{caminho.lstrip('/')}",
            headers={"apikey": chave, "Authorization": f"Bearer {chave}"},
            json={"expiresIn": int(horas * 3600)},
            timeout=60,
        )
        if resposta.status_code >= 300:
            print(f"[cofre] sem link assinado ({resposta.status_code}): {resposta.text[:120]}", flush=True)
            return ""
        assinado = (resposta.json() or {}).get("signedURL") or ""
        return f"{url}/storage/v1{assinado}" if assinado.startswith("/") else assinado
    except Exception as exc:
        print(f"[cofre] falha no link assinado: {exc}", flush=True)
        return ""
