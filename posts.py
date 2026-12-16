"""Fila de posts do feed: o dono joga foto + legenda e o sistema publica sozinho.

Cada post guarda a imagem (URL pública), a legenda, o horário marcado e o status.
Quem não marca horário entra no próximo slot livre configurado em POST_HORARIOS.

A fila vive no bucket privado do Supabase, porque o disco do Render é apagado a
cada publicação. O arquivo local fica só como reserva quando o Supabase falha.
"""

import json
import os
import threading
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
HORARIOS_PADRAO = "02:00,07:00,12:00,18:00"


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


def proximo_horario_livre(depois_de: datetime | None = None) -> str | None:
    """Próximo slot configurado que ainda não tem post na fila."""
    base = depois_de or _agora()
    ocupados = _ocupados()
    for passo in range(0, 60):
        dia = (base + timedelta(days=passo)).replace(hour=0, minute=0, second=0, microsecond=0)
        for slot in _slots_do_dia(dia):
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
    """Legenda curta: o texto, o pedido da palavra, o convite e as etiquetas. Só isso."""
    if serie in ("ausencia", "emergencia"):
        return legenda
    try:
        import series as series_module

        blocos = [
            series_module.pedido_de_palavra(serie),
            _convite(serie),
            series_module.gancho_do_caso(serie),
            " ".join(series_module.hashtags(serie)),
        ]
    except Exception:
        blocos = []
    for bloco in blocos:
        if bloco and bloco.lower() not in (legenda or "").lower():
            legenda = f"{legenda.rstrip()}\n\n{bloco}"
    return legenda


def _convite(serie: str) -> str:
    """O convite para conferir o acervo, que é o que separa o Pracinha de um post qualquer."""
    if serie not in ("questao", "cinema", "brasil", "guerra", "eugenia"):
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
