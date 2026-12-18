"""Painel do Pracinha: interface do dono, servida pelo próprio bot.

O laboratório não é embutido: a aba mostra os números e um cartão que abre o
motor de pesquisa em outra aba.
"""

import json
import os
from pathlib import Path

import httpx

import alerta
import pagamento
import pesquisa
from conversas import codigo
from painel_arte import FUNDO_VIVO, PAGINA

LAB_URL = "https://pracinha-lab.vercel.app"
TABELAS_LAB = ("documentos", "leituras", "sessoes", "esteiras", "contas")
ESTADO = Path(os.environ.get("DATA_DIR", str(Path(__file__).parent))) / "estado.json"


# ---------------------------------------------------------------------------
# A tela inicial: um cartão por assunto, nada mais. Cada cartão abre a sua
# própria tela (o resto vive lá dentro, nunca junto com outro assunto).
# ---------------------------------------------------------------------------
MODULOS = (
    ("central", "Comando", "pausar, retomar, testar", "accent", False),
    ("chamados", "Me responder", "gente esperando você", "warn", True),
    ("conversas", "Conversas", "quem falou, o que pediu", "cyan", False),
    ("posts", "Posts", "o que vai ao ar e quando", "accent", False),
    ("videos", "Meus vídeos", "cortes, envios, peças", "cyan", False),
    ("agenda", "Agenda", "horários livres e marcados", "accent", False),
    ("arco", "Arco do dia", "o fio da história de hoje", "cyan", False),
    ("eugenia", "Eugenia", "o processo, episódio a episódio", "magenta", False),
    ("tese", "Tese", "o caso e os relatos", "accent", False),
    ("presenca", "Presença", "conferência e ausência", "cyan", False),
    ("emergencia", "Emergência", "chaves e aviso público", "warn", True),
    ("raiox", "Raio-x", "números do dia", "accent", False),
    ("laboratorio", "Laboratório", "teste das peças", "cyan", False),
    ("guarda", "Guarda", "chaves e portas", "accent", False),
    ("simples", "Botão", "soltar e recolher", "warn", False),
    ("resumo", "Resumo", "o conjunto, num olhar", "cyan", False),
    ("mais", "Ver os outros", "a lista completa", "muted", False),
)

TONS = {"accent": "#2bff9e", "cyan": "#22d3ee", "warn": "#ffcc66", "magenta": "#ff2d95", "muted": "#6f9a95"}

ICONES = {
    "simples": '<path d="M12 3.5v3M12 17.5v3M4.5 12h3M16.5 12h3M7 7l2 2M15 15l2 2M17 7l-2 2M9 15l-2 2"/>',
    "central": '<path d="M4 7h16M4 12h10M4 17h7"/><circle cx="18" cy="12" r="2"/><circle cx="14" cy="17" r="2"/>',
    "resumo": '<path d="M4 19V9M10 19V5M16 19v-7M22 19H2"/>',
    "conversas": '<path d="M21 12a8 8 0 1 1-3.2-6.4"/><path d="M3 21l3-3"/><path d="M8 11h8M8 15h5"/>',
    "chamados": '<path d="M12 3a6 6 0 0 0-6 6v4l-2 4h16l-2-4V9a6 6 0 0 0-6-6z"/><path d="M10 21h4"/>',
    "raiox": '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4.5-4.5"/>',
    "laboratorio": '<path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 1.7 3h10.6A2 2 0 0 0 19 18l-5-9V3"/><path d="M7 15h10"/>',
    "posts": '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M3 15l5-5 4 4 3-3 6 6"/>',
    "agenda": '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M8 3v4M16 3v4M3 10h18"/>',
    "guarda": '<path d="M12 3l7 3v6c0 4.5-3 7.6-7 9-4-1.4-7-4.5-7-9V6z"/><path d="M9 12l2 2 4-4"/>',
    "tese": '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 12h6M9 16h4"/>',
    "arco": '<path d="M4 20V8a8 8 0 0 1 16 0v12"/><path d="M4 14h16"/>',
    "videos": '<rect x="3" y="6" width="13" height="12" rx="3"/><path d="M16 11l5-3v8l-5-3z"/>',
    "presenca": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "emergencia": '<path d="M12 3l9 16H3z"/><path d="M12 9v5M12 16.5v.5"/>',
    "eugenia": '<path d="M4 5h7v14H4z"/><path d="M13 5h7v14h-7z"/><path d="M7 9h1M7 13h1M16 9h1M16 13h1"/>',
    "mais": '<circle cx="6" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="18" cy="12" r="1.6"/>',
}


def _icone(aba: str) -> str:
    traco = ICONES.get(aba, ICONES["resumo"])
    return (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
        'stroke-linecap="round" stroke-linejoin="round">' + traco + "</svg>"
    )


def _deck() -> str:
    """Tela inicial: operação primeiro, módulos depois. Pouco botão, tudo à vista."""
    principais = ("posts", "videos", "chamados", "conversas", "central", "mais")
    cartoes = []
    for aba, titulo, dica, tom, tem_alerta in MODULOS:
        if aba not in principais:
            continue
        cartoes.append(
            f'<a class="atalho" data-aba="{aba}" href="#{aba}" style="--tom:{TONS[tom]}">'
            f'<span class="ico">{_icone(aba)}</span><b>{titulo}</b><small>{dica}</small></a>'
        )
    return (
        '<div class="inicio">'
        '<section class="hero" id="operacao"><div class="esqueleto"></div></section>'
        '<nav class="atalhos" aria-label="atalhos">' + "".join(cartoes) + "</nav>"
        "</div>"
    )


def _modulos_json() -> str:
    return json.dumps(
        [[aba, titulo, dica, tom, alerta] for aba, titulo, dica, tom, alerta in MODULOS],
        ensure_ascii=False,
    )


def _chaves() -> tuple[str, dict] | None:
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_KEY")
    if not (url and key):
        return None
    return url.rstrip("/"), {"apikey": key, "Authorization": f"Bearer {key}"}


async def _linhas(tabela: str, params: dict) -> list[dict] | None:
    chaves = _chaves()
    if chaves is None:
        return []
    url, headers = chaves
    try:
        async with httpx.AsyncClient(timeout=8) as http:
            resposta = await http.get(f"{url}/rest/v1/{tabela}", params=params, headers=headers)
        return resposta.json() if resposta.status_code < 400 else None
    except Exception as exc:
        print(f"[painel] {tabela} indisponivel: {exc}", flush=True)
        return None


async def _contar(tabela: str) -> int | None:
    chaves = _chaves()
    if chaves is None:
        return None
    url, headers = chaves
    try:
        async with httpx.AsyncClient(timeout=8) as http:
            resposta = await http.get(
                f"{url}/rest/v1/{tabela}",
                params={"select": "id", "limit": "1"},
                headers={**headers, "Prefer": "count=exact", "Range-Unit": "items", "Range": "0-0"},
            )
    except Exception:
        return None
    if resposta.status_code >= 400:
        return None
    faixa = resposta.headers.get("content-range", "")
    return int(faixa.split("/")[-1]) if "/" in faixa else None


# Fundo vivo: a mesma cara do comercial, atrás do painel.
def vitrine_do_painel() -> dict:
    """O que o painel mostra na aba de vídeos: espaço, fila numerada e por série."""
    import inventario
    import lotes
    import nuvem
    import posts
    import series

    espaco = nuvem.resumo()
    itens = inventario.listar()
    resumo = inventario.resumo()
    livres = float(espaco.get("livre_mb") or 0)
    cabem = int(livres // 6) if livres > 0 else 0

    publicados = posts.publicados()
    na_fila = posts.fila()
    meta = int(os.environ.get("EPISODIOS_POR_SERIE") or getattr(series, "EPISODIOS", 10) or 10)
    esteira = {c["serie"]: c for c in lotes.resumo()["por_serie"]}
    por_serie = []
    for posicao, nome in enumerate(series.ORDEM, 1):
        prontos = len([p for p in publicados if str(p.get("serie") or "") == nome])
        esperando = len([p for p in na_fila if str(p.get("serie") or "") == nome])
        por_serie.append(
            {
                "numero": posicao,
                "rotulo": f"série {posicao}",
                "serie": nome,
                "publicados": prontos,
                "na_fila": esperando,
                "total": prontos + esperando,
                "meta": meta,
                "reserva": (esteira.get(nome) or {}).get("reserva", 0),
                "reserva_episodios": (esteira.get(nome) or {}).get("reserva_episodios", 0),
                "montando": (esteira.get(nome) or {}).get("montando", 0),
                "restam": max(0, meta - prontos - esperando),
                "acabando": max(0, meta - prontos - esperando) <= 2,
                "so_um": (prontos + esperando) == 1,
            }
        )

    fila = [
        {"numero": i.get("numero"), "situacao": i.get("situacao"), "nome": i.get("nome")}
        for i in sorted(itens, key=lambda x: str(x.get("numero")), reverse=True)
    ][:40]

    return {
        "espaco": espaco,
        "resumo": resumo,
        "cabem": cabem,
        "fila": fila,
        "series": por_serie,
        "roteiros": _roteiros_por_serie(),
        "tem_link": bool(os.environ.get("VITRINE_LINK")),
        "motor": bool((os.environ.get("CORTES_URL") or "").strip()),
    }


def _roteiros_por_serie() -> list[dict]:
    """Quanto cada série ainda tem de roteiro pronto — o painel desenha em pizza."""
    try:
        import roteiros as roteiros_module

        resumo = roteiros_module.resumo()
    except Exception as exc:
        print(f"[painel] sem roteiros: {exc}", flush=True)
        return []
    linhas = []
    for serie, conta in sorted(resumo.items()):
        total = conta.get("total") or 0
        restam = conta.get("restam") or 0
        linhas.append({
            "serie": serie,
            "total": total,
            "restam": restam,
            "cheio": round(100 * restam / total) if total else 0,
        })
    return linhas


def pausado() -> bool:
    try:
        return bool(json.loads(ESTADO.read_text(encoding="utf-8")).get("pausado"))
    except (OSError, json.JSONDecodeError):
        return False


def alternar_pausa() -> bool:
    novo = not pausado()
    try:
        ESTADO.write_text(json.dumps({"pausado": novo}), encoding="utf-8")
    except OSError as exc:
        print(f"[painel] não consegui gravar o estado: {exc}", flush=True)
    return novo


async def conversas(limite: int = 400) -> list[dict]:
    linhas = await _linhas(
        "mensagens",
        {"select": "quando,plataforma,pessoa,direcao,texto", "order": "quando.desc", "limit": str(limite)},
    ) or []
    grupos: dict[str, dict] = {}
    for linha in linhas:
        chave = linha.get("pessoa") or "?"
        grupo = grupos.setdefault(
            chave,
            {
                "pessoa": chave,
                "plataforma": linha.get("plataforma") or "",
                "quando": linha.get("quando") or "",
                "previa": "",
                "direcao": linha.get("direcao") or "",
                "total": 0,
            },
        )
        grupo["total"] += 1
        if not grupo["previa"]:
            grupo["previa"] = (linha.get("texto") or "").strip()[:160]
    posicoes = {item["pessoa"]: item["posicao"] for item in await fila_de_gente()}
    for grupo in grupos.values():
        grupo["fila"] = posicoes.get(grupo["pessoa"])
    return sorted(grupos.values(), key=lambda grupo: grupo["quando"], reverse=True)


async def fila_de_gente() -> list[dict]:
    """Quem pediu para falar com o Dr. John e ainda não foi atendido, por ordem de chegada."""
    linhas = await _linhas(
        "leads",
        {
            "select": "contato,plataforma,motivo,texto,quando",
            "motivo": "in.(quer_falar,atendido)",
            "order": "quando.asc",
            "limit": "500",
        },
    ) or []
    pendentes: dict[str, dict] = {}
    for linha in linhas:
        contato = (linha.get("contato") or "").strip()
        if not contato:
            continue
        if linha.get("motivo") == "atendido":
            pendentes.pop(contato, None)
            continue
        pendentes[contato] = {
            "pessoa": codigo(contato),
            "contato": contato,
            "plataforma": linha.get("plataforma") or "",
            "texto": (linha.get("texto") or "")[:160],
            "quando": linha.get("quando") or "",
        }
    fila = sorted(pendentes.values(), key=lambda item: item["quando"])
    for posicao, item in enumerate(fila, start=1):
        item["posicao"] = posicao
    return fila


async def posicao_na_fila(pessoa: str) -> dict | None:
    for item in await fila_de_gente():
        if item["pessoa"] == pessoa:
            return item
    return None


async def conversa(pessoa: str, limite: int = 300) -> list[dict]:
    if not pessoa:
        return []
    linhas = await _linhas(
        "mensagens",
        {"select": "quando,direcao,texto,contato,plataforma", "pessoa": f"eq.{pessoa}", "order": "quando.asc", "limit": str(limite)},
    )
    return linhas or []


async def contato_de(pessoa: str) -> dict | None:
    linhas = await _linhas(
        "mensagens",
        {"select": "contato,plataforma", "pessoa": f"eq.{pessoa}", "order": "quando.desc", "limit": "1"},
    ) or []
    if not linhas or not linhas[0].get("contato"):
        return None
    return linhas[0]


async def raio_x() -> list[dict]:
    linhas = await _linhas("pesquisa", {"select": "quando,pessoa,pergunta,resposta,risco", "order": "quando.asc"})
    return pesquisa.ler() if linhas is None else linhas


async def laboratorio() -> dict[str, int | None]:
    return {tabela: await _contar(tabela) for tabela in TABELAS_LAB}


async def resumo() -> dict:
    lista = await conversas()
    mensagens = await _contar("mensagens")
    leads = await _contar("leads")
    compras = await _contar("compras")
    linhas_compras = await _linhas("compras", {"select": "valor", "limit": "1000"}) or []
    receita = 0.0
    for linha in linhas_compras:
        try:
            receita += float(linha.get("valor") or 0)
        except (TypeError, ValueError):
            continue
    inscritos = len(await _linhas("leads", {"select": "contato", "motivo": "eq.inscricao", "limit": "1000"}) or [])
    respostas = await raio_x()
    return {
        "bot": "pausado" if pausado() else "ativo",
        "pagamento": pagamento.configurado(),
        "banco": _chaves() is not None,
        "tabelas_ok": leads is not None and compras is not None,
        "mensagens": mensagens,
        "pessoas": len(lista),
        "ultima": lista[0]["quando"] if lista else "",
        "leads": leads,
        "inscritos": inscritos,
        "compras": compras,
        "receita": round(receita, 2),
        "conversao": round(100 * compras / leads) if leads and compras else 0,
        "raio_x": len(respostas),
        "em_risco": sum(1 for linha in respostas if linha.get("risco")),
        "termometro": pesquisa.termometro(respostas)["estado"],
        "ultimas": lista[:5],
        "laboratorio": await laboratorio(),
        "alerta": alerta.configurado(),
        "fila": await fila_de_gente(),
        "manual_no_supabase": bool((os.environ.get("SUPABASE_URL") or "").strip()),
    }


async def raio_x_resumido() -> dict:
    registros = await raio_x()
    return {
        "total": len(registros),
        "em_risco": sum(1 for linha in registros if linha.get("risco")),
        "termometro": pesquisa.termometro(registros)["estado"],
        "perguntas": pesquisa.resumo(registros),
    }



def _esc(texto: object) -> str:
    import html

    return html.escape(str(texto or ""), quote=True)


def _quando_curto(texto: object) -> str:
    limpo = str(texto or "")
    if len(limpo) < 16:
        return "a definir"
    return f"{limpo[8:10]}/{limpo[5:7]} {limpo[11:16]}"


def _mb(bytes_: int) -> str:
    return f"{bytes_ / 1024 / 1024:.1f} MB" if bytes_ else "—"


def _combustivel(combustivel: dict) -> str:
    """Quanto conteúdo existe e por quanto tempo ele cobre a grade."""
    posts = int(combustivel.get("posts") or 0)
    slots = max(1, int(combustivel.get("slots") or 5))
    horas = posts * float(combustivel.get("segundos") or 30) / 3600
    dias = posts / slots
    series = combustivel.get("series") or []
    fichas = "".join(
        f'<span class="serie-chip"><b>{_esc(nome)}</b> {int(dados.get("prontos") or 0)}/{int(dados.get("total") or 10)}</span>'
        for nome, dados in series
    )
    return f'''<section class="combustivel">
  <div class="tanque">
    <span class="rotulo">combustível</span>
    <strong>{posts}</strong>
    <small>peça(s) na fila</small>
  </div>
  <div class="tanque"><span class="rotulo">no ar por</span><strong>{horas:.1f}h</strong><small>{posts} × {int(combustivel.get("segundos") or 30)}s</small></div>
  <div class="tanque"><span class="rotulo">cobre</span><strong>{dias:.1f}</strong><small>dia(s) de grade</small></div>
  <div class="tanque"><span class="rotulo">cofre</span><strong>{float(combustivel.get("uso_mb") or 0):.0f} MB</strong><small>de 1024 MB</small></div>
  <div class="series">{fichas or '<span class="serie-chip">nenhuma série com episódio pronto</span>'}</div>
</section>'''


def fila_do_dono(itens: list[dict], uso_mb: float = 0.0, combustivel: dict | None = None) -> str:
    """A fila do dono: o que ele mandou, o que furou a fila e o que já está cortado."""
    def selo(item: dict) -> tuple[str, str]:
        situacao = item.get("situacao") or "na fila"
        if situacao == "cortado":
            return "cortado", "ok"
        if situacao == "erro":
            return "erro", "ruim"
        if situacao == "publicado":
            return "publicado", "ok"
        return "na fila", "espera"

    cartoes = []
    for item in itens:
        texto_selo, classe = selo(item)
        urgente = item.get("quando") == "agora"
        cortes = item.get("cortes") or []
        barra = min(100, round(100 * len(cortes) / 10)) if cortes else 0
        publicar = (
            f'''<form method="post" action="/painel/fila/publicar">
      <input type="hidden" name="id" value="{_esc(item.get("id") or "")}">
      <button type="submit">Publicar na grade</button>
    </form>'''
            if item.get("situacao") == "cortado" and cortes
            else ""
        )
        cartoes.append(
            f'''<article class="ficha {'urgente' if urgente else ''}">
  <header>
    <span class="serie">{_esc(item.get("serie") or "?")}</span>
    <span class="selo {classe}">{texto_selo}</span>
  </header>
  {"<p class='fura'>Furou a fila — publica primeiro</p>" if urgente else ""}
  <dl>
    <div><dt>roteiro</dt><dd>{_esc(item.get("roteiro") or "pronto")}</dd></div>
    <div><dt>tamanho</dt><dd>{_mb(int(item.get("tamanho") or 0))}</dd></div>
    <div><dt>chegou</dt><dd>{_esc((item.get("criado_em") or "")[11:16] or "—")}</dd></div>
    <div><dt>vai ao ar</dt><dd>{_quando_curto(item.get("publica_em"))}</dd></div>
    <div><dt>cortes</dt><dd>{len(cortes)} de 10</dd></div>
  </dl>
  <div class="barra"><i style="width:{barra}%"></i></div>
  {f'<p class="falha">{_esc(item.get("erro") or "")}</p>' if item.get("erro") else ""}
  <footer>
    <form method="post" action="/painel/fila/cortar">
      <input type="hidden" name="id" value="{_esc(item.get("id") or "")}">
      <button type="submit">Cortar agora</button>
    </form>
    {publicar}
    <form method="post" action="/painel/fila/apagar">
      <input type="hidden" name="id" value="{_esc(item.get("id") or "")}">
      <button type="submit" class="leve">Apagar bruto</button>
    </form>
  </footer>
</article>'''
        )

    corpo = "".join(cartoes) or (
        '<div class="vazio"><b>Nada na fila.</b>'
        "<p>Manda um vídeo no Telegram: oi, 1, 2, o vídeo, 2, e a série. Ele cai aqui.</p></div>"
    )
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Fila do dono · Pracinha</title>
<style>
:root{{--bg:#0a0d0b;--surface:#111613;--surface2:#171e1a;--line:#243029;--text:#eaf3ec;
--muted:#8fa096;--accent:#35d07f;--warn:#ffd166;--danger:#ff6b6b;--mono:ui-monospace,SFMono-Regular,Menlo,monospace}}
*{{box-sizing:border-box}}
body{{margin:0;background:radial-gradient(1200px 600px at 20% -10%,#12251a 0%,var(--bg) 55%);
color:var(--text);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;padding:28px 18px 60px}}
.cabeca{{max-width:1080px;margin:0 auto 22px;display:flex;align-items:baseline;gap:14px;flex-wrap:wrap}}
.cabeca h1{{font-size:26px;margin:0;letter-spacing:-.02em}}
.cabeca .sub{{color:var(--muted);font:12px/1 var(--mono);text-transform:uppercase;letter-spacing:.08em}}
.cabeca a{{margin-left:auto;color:var(--accent);text-decoration:none;font-size:13px}}
.grade{{max-width:1080px;margin:0 auto;display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(280px,1fr))}}
.ficha{{background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:16px;position:relative}}
.ficha.fura{{border-color:rgba(53,208,127,.45);background:linear-gradient(160deg,rgba(53,208,127,.12),rgba(53,208,127,.02))}}
.ficha header{{display:flex;align-items:center;justify-content:space-between;gap:10px}}
.serie{{font:700 17px/1 var(--mono);text-transform:uppercase;letter-spacing:.04em}}
.selo{{font:700 10px/1 var(--mono);text-transform:uppercase;letter-spacing:.08em;padding:5px 8px;border-radius:999px;
border:1px solid var(--line);color:var(--muted)}}
.selo.ok{{color:#062d18;background:var(--accent);border-color:var(--accent)}}
.selo.espera{{color:var(--warn);border-color:rgba(255,209,102,.4)}}
.selo.ruim{{color:#2a0509;background:var(--danger);border-color:var(--danger)}}
.fura-txt,.fura{{color:var(--accent);font:700 11px/1 var(--mono);text-transform:uppercase;letter-spacing:.08em;margin:10px 0 0}}
dl{{display:grid;grid-template-columns:1fr 1fr;gap:8px 12px;margin:14px 0 0}}
dt{{font:11px/1 var(--mono);text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}}
dd{{margin:4px 0 0;font:600 14px/1 var(--mono)}}
.barra{{height:6px;border-radius:999px;background:var(--surface2);overflow:hidden;margin-top:14px}}
.barra i{{display:block;height:100%;background:var(--accent);border-radius:999px;transition:width .3s}}
.falha{{color:var(--danger);font-size:12px;margin:10px 0 0}}
footer{{display:flex;gap:8px;margin-top:16px}}
form{{margin:0}}
button{{font:600 13px/1 inherit;padding:10px 12px;border-radius:10px;border:1px solid var(--accent);
background:var(--accent);color:#062d18;cursor:pointer}}
button.leve{{background:transparent;color:var(--muted);border-color:var(--line)}}
button:hover{{filter:brightness(1.08)}}
.vazio{{grid-column:1/-1;background:var(--surface);border:1px dashed var(--line);border-radius:16px;padding:26px;text-align:center;color:var(--muted)}}
.vazio b{{color:var(--text);display:block;margin-bottom:6px}}
.uso{{max-width:1080px;margin:0 auto 14px;color:var(--muted);font:12px/1 var(--mono)}}
.combustivel{{max-width:1080px;margin:0 auto 18px;display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));
background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:14px}}
.tanque{{display:flex;flex-direction:column;gap:3px}}
.tanque .rotulo{{font:10px/1 var(--mono);text-transform:uppercase;letter-spacing:.08em;color:var(--muted)}}
.tanque strong{{font:700 22px/1.1 var(--mono);letter-spacing:-.02em}}
.tanque small{{color:var(--muted);font-size:11px}}
.series{{grid-column:1/-1;display:flex;gap:8px;flex-wrap:wrap;border-top:1px solid var(--line);padding-top:10px}}
.serie-chip{{font:600 11px/1 var(--mono);padding:6px 9px;border-radius:999px;background:var(--surface2);
border:1px solid var(--line);color:var(--muted)}}
.serie-chip b{{color:var(--text)}}
</style></head>
<body>
<div class="cabeca">
  <h1>Fila do dono</h1>
  <span class="sub">{len(itens)} vídeo(s) · cofre {uso_mb:.1f} MB</span>
  <a href="/painel">voltar ao painel</a>
</div>
{_combustivel(combustivel or {})}
<div class="uso">Ordem de saída: "agora" primeiro, depois os seus por chegada. O bruto é apagado depois do corte.</div>
<div class="grade">{corpo}</div>
</body></html>"""


def operacao() -> dict:
    """A tela inicial em números: fila, próxima vaga, caixas e alertas."""
    import caixas
    import entrada
    import estoque
    import fotos as banco
    import posts

    plano = estoque.plano()
    ocupadas = {str(i.get("quando") or "")[:16]: i for i in posts.fila()}
    proximas = []
    for slot in estoque.proximos_slots(8):
        item = ocupadas.get(slot["quando"][:16])
        proximas.append({
            **slot,
            "pronto": bool(item),
            "legenda": str((item or {}).get("legenda") or "").split("\n")[0][:70],
        })
    pastas = []
    for pasta in caixas.pastas():
        serie = pasta["serie"]
        pastas.append({
            **pasta,
            "videos": len(caixas.da_serie(serie)),
            "fotos": len(banco.por_serie(serie)),
        })
    itens = entrada.todas()
    alertas = []
    erros = [i for i in itens if i.get("situacao") == "erro"]
    if erros:
        alertas.append({"nivel": "erro", "texto": f"{len(erros)} vídeo(s) seu(s) com erro de corte"})
    if plano["precisa_trabalhar"]:
        alertas.append({
            "nivel": "aviso",
            "texto": f"Estoque baixo: vaga das {plano['hora']} ({plano['serie']}) é a próxima a produzir",
        })
    try:
        import nuvem

        espaco = nuvem.resumo()
    except Exception:
        espaco = {}
    if float(espaco.get("uso_mb") or 0) >= 900:
        alertas.append({"nivel": "aviso", "texto": "Cofre do Supabase quase cheio"})
    fila = sorted(posts.fila(), key=lambda i: str(i.get("quando") or ""))
    return {
        "plano": plano,
        "proximas": proximas,
        "caixas": pastas,
        "alertas": alertas,
        "proximo_post": fila[0] if fila else None,
        "espaco": espaco,
        "pausado": pausado(),
    }


def pagina() -> str:
    return (
        PAGINA.replace("__DECK__", _deck())
        .replace("__MODULOS__", _modulos_json())
        .replace("__FUNDO__", "")
    )


def pagina_entrar(erro: bool = False) -> str:
    aviso = '<p class="erro">Senha errada. Tenta de novo.</p>' if erro else ""
    return """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#080c0d">
<title>Entrar · Painel do Pracinha</title>
<style>
:root{color-scheme:dark;--bg:#080c0d;--surface:#0f1517;--line:#1e282a;--text:#e9f1ee;--muted:#8ba19b;
--accent:#35d07f;--danger:#f0616d}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 ui-sans-serif,system-ui,-apple-system,sans-serif}
.entrar{max-width:360px;margin:12vh auto;padding:0 18px}
.cartao{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:22px}
h1{font-size:18px;margin:0 0 4px}
p{color:var(--muted);font-size:13px;margin:0 0 18px}
label{display:block;font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin-bottom:6px}
input{width:100%;background:var(--bg);border:1px solid var(--line);border-radius:10px;color:var(--text);
font:15px/1 ui-sans-serif;padding:12px}
input:focus{outline:none;border-color:var(--accent)}
button{width:100%;margin-top:14px;background:var(--accent);border:none;color:#04120a;font:700 14px/1 ui-sans-serif;
padding:13px;border-radius:10px;cursor:pointer}
.erro{color:var(--danger);font-size:12px;margin:10px 0 0}
@media (max-width:760px){
  nav#abas button:not([data-aba="simples"]){display:none}
  .so-pc{display:none}
}
.botao-grande{width:100%;padding:26px 18px;border-radius:20px;border:1px solid #f0616d;background:#1a0d10;
  color:#ff6b77;font:700 20px/1.2 ui-sans-serif,system-ui;letter-spacing:-.01em}
.botao-grande.calmo{border-color:#2f6b4d;background:#0c1613;color:#35d07f}
.botao-grande small{display:block;font:400 12px/1.4 ui-sans-serif;color:#8ba19b;margin-top:8px}
</style></head>
<body><div class="entrar"><form class="cartao" method="post" action="/entrar">
<h1>Painel do Pracinha</h1>
<p>Entre com a senha do painel.</p>
<label for="senha">senha</label>
<input id="senha" name="senha" type="password" autocomplete="current-password" autofocus>
<button type="submit">entrar</button>__AVISO__
</form></div>__FUNDO__</body></html>""".replace("__AVISO__", aviso).replace("__FUNDO__", FUNDO_VIVO)
