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
import seguranca
from conversas import codigo

LAB_URL = "https://pracinha-lab.vercel.app"
TABELAS_LAB = ("documentos", "leituras", "sessoes", "esteiras", "contas")
ESTADO = Path(os.environ.get("DATA_DIR", str(Path(__file__).parent))) / "estado.json"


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


def pagina() -> str:
    return PAGINA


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
</style></head>
<body><div class="entrar"><form class="cartao" method="post" action="/entrar">
<h1>Painel do Pracinha</h1>
<p>Entre com a senha do painel.</p>
<label for="senha">senha</label>
<input id="senha" name="senha" type="password" autocomplete="current-password" autofocus>
<button type="submit">entrar</button>__AVISO__
</form></div></body></html>""".replace("__AVISO__", aviso)


PAGINA = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#080c0d">
<title>Painel do Pracinha</title>
<style>
:root{
  color-scheme: dark;
  --bg:#080c0d; --surface:#0f1517; --surface-2:#141c1e; --line:#1e282a;
  --text:#e9f1ee; --muted:#8ba19b; --accent:#35d07f; --accent-soft:rgba(53,208,127,.12);
  --warn:#f5b544; --danger:#f0616d; --radius:14px;
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{margin:0;background:var(--bg);color:var(--text)}
body{font:15px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;padding-bottom:env(safe-area-inset-bottom)}
a{color:var(--accent);text-decoration:none}
header{position:sticky;top:0;z-index:20;background:linear-gradient(180deg,rgba(8,12,13,.98),rgba(8,12,13,.86));
  backdrop-filter:blur(10px);border-bottom:1px solid var(--line);padding:14px 16px 0}
.linha-topo{display:flex;align-items:center;gap:12px}
.marca{width:34px;height:34px;border-radius:10px;display:grid;place-items:center;flex:0 0 auto;
  background:var(--accent-soft);border:1px solid rgba(53,208,127,.35);color:var(--accent);
  font:600 13px/1 var(--mono)}
h1{margin:0;font-size:16px;letter-spacing:-.01em}
.sub{margin:1px 0 0;font-size:12px;color:var(--muted)}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0 0}
.chip{display:inline-flex;align-items:center;gap:5px;font:500 11px/1 ui-sans-serif,system-ui;
  padding:6px 9px;border-radius:999px;border:1px solid var(--line);background:var(--surface);color:var(--muted)}
.chip b{color:var(--text);font-weight:600}
.chip .ponto{width:6px;height:6px;border-radius:50%;background:var(--muted)}
.chip.on .ponto{background:var(--accent);box-shadow:0 0 0 3px rgba(53,208,127,.15)}
.chip.off .ponto{background:var(--danger)}
#pausar{margin-left:auto;flex:0 0 auto;border:1px solid var(--line);background:var(--surface);
  color:var(--text);font:600 12px/1 ui-sans-serif;padding:9px 12px;border-radius:10px;cursor:pointer}
#pausar:hover{border-color:var(--accent);color:var(--accent)}
nav{display:flex;gap:4px;overflow-x:auto;margin:12px -16px 0;padding:0 16px;scrollbar-width:none}
nav::-webkit-scrollbar{display:none}
nav button{flex:0 0 auto;background:none;border:none;color:var(--muted);font:600 13px/1 ui-sans-serif;
  padding:11px 12px;border-bottom:2px solid transparent;cursor:pointer}
nav button[aria-selected="true"]{color:var(--text);border-bottom-color:var(--accent)}
main{padding:18px 16px 40px;max-width:1080px;margin:0 auto}
h2{font-size:12px;text-transform:uppercase;letter-spacing:.09em;color:var(--muted);margin:26px 0 10px;font-weight:600}
h2:first-child{margin-top:4px}
.grade{display:grid;gap:10px;grid-template-columns:repeat(2,minmax(0,1fr))}
@media(min-width:680px){.grade{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(min-width:960px){.grade{grid-template-columns:repeat(4,minmax(0,1fr))}}
.cartao{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:14px 15px}
.cartao .rotulo{display:block;font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
.cartao strong{display:block;font:600 26px/1.15 var(--mono);margin:8px 0 3px;letter-spacing:-.02em}
.cartao small{color:var(--muted);font-size:11.5px}
.cartao.destaque{background:linear-gradient(160deg,rgba(53,208,127,.14),rgba(53,208,127,.03));border-color:rgba(53,208,127,.3)}
.lista{display:flex;flex-direction:column;border:1px solid var(--line);border-radius:var(--radius);overflow:hidden;background:var(--surface)}
.item{display:flex;gap:11px;align-items:center;padding:12px 14px;border-bottom:1px solid var(--line);
  background:none;border-left:none;border-right:none;border-top:none;width:100%;text-align:left;color:inherit;
  font:inherit;cursor:pointer}
.item:last-child{border-bottom:none}
.item:hover{background:var(--surface-2)}
.item.fila{background:linear-gradient(90deg,rgba(240,97,109,.20),rgba(240,97,109,.05));
  border-left:3px solid var(--danger);box-shadow:inset 0 0 0 1px rgba(240,97,109,.25)}
.item.fila:hover{background:linear-gradient(90deg,rgba(240,97,109,.30),rgba(240,97,109,.10))}
.item.fila .avatar{background:rgba(240,97,109,.22);border-color:rgba(240,97,109,.5);color:#ffd7db}
.marca{display:inline-block;white-space:nowrap;font:700 9px/1 ui-sans-serif;letter-spacing:.09em;
  color:#ffd7db;background:var(--danger);padding:4px 6px;border-radius:5px;vertical-align:middle;margin-left:6px}
.selo-fila{background:var(--danger);color:#2a0509;border-color:var(--danger);font-weight:800}
.faixa-fila{display:flex;flex-wrap:wrap;align-items:center;gap:10px;padding:14px 16px;margin-bottom:14px;
  border-radius:var(--radius);background:linear-gradient(90deg,rgba(240,97,109,.20),rgba(240,97,109,.05));
  border:1px solid rgba(240,97,109,.45);border-left:3px solid var(--danger)}
.faixa-fila small{color:var(--muted);font-size:12px}
.faixa-fila button{margin-left:auto;width:auto;margin-top:0;background:var(--danger);color:#2a0509;
  border:none;font:700 12px/1 ui-sans-serif;padding:10px 14px;border-radius:9px;cursor:pointer}
.avatar{width:32px;height:32px;border-radius:9px;display:grid;place-items:center;flex:0 0 auto;
  background:var(--surface-2);border:1px solid var(--line);font:600 11px/1 var(--mono);color:var(--accent)}
.corpo{min-width:0;flex:1}
.corpo .nome{display:block;font:600 13px/1.3 var(--mono)}
.corpo .previa{display:block;color:var(--muted);font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.lado{text-align:right;flex:0 0 auto}
.lado .hora{font:500 11px/1 var(--mono);color:var(--muted)}
.selo{display:inline-block;margin-top:5px;font:600 10px/1 var(--mono);padding:4px 6px;border-radius:6px;
  background:var(--surface-2);color:var(--muted);border:1px solid var(--line)}
.busca{display:flex;gap:8px;margin-bottom:10px}
.busca input{flex:1;background:var(--surface);border:1px solid var(--line);border-radius:10px;
  color:var(--text);font:14px/1 ui-sans-serif;padding:11px 12px}
.busca input:focus{outline:none;border-color:var(--accent)}
.busca input::placeholder{color:var(--muted)}
.voltar{display:inline-flex;align-items:center;gap:6px;background:var(--surface);border:1px solid var(--line);
  color:var(--text);font:600 12px/1 ui-sans-serif;padding:9px 12px;border-radius:10px;cursor:pointer;margin-bottom:12px}
.bolhas{display:flex;flex-direction:column;gap:8px}
.bolha{max-width:86%;padding:10px 12px;border-radius:12px;font-size:14px;line-height:1.45;white-space:pre-wrap;
  word-break:break-word}
.bolha.entrada{align-self:flex-start;background:var(--surface-2);border:1px solid var(--line);border-bottom-left-radius:4px}
.bolha.saida{align-self:flex-end;background:var(--accent-soft);border:1px solid rgba(53,208,127,.28);border-bottom-right-radius:4px}
.bolha .hora{display:block;margin-top:4px;font:500 10px/1 var(--mono);color:var(--muted)}
.cta{display:flex;align-items:center;gap:14px;padding:18px;border-radius:var(--radius);
  border:1px solid rgba(53,208,127,.3);background:linear-gradient(150deg,rgba(53,208,127,.16),rgba(53,208,127,.02));
  color:var(--text)}
.cta:hover{border-color:var(--accent)}
.cta .icone{width:40px;height:40px;border-radius:11px;display:grid;place-items:center;flex:0 0 auto;
  background:rgba(53,208,127,.16);color:var(--accent);font:700 15px/1 var(--mono)}
.cta b{display:block;font-size:14px}
.cta span{font-size:12px;color:var(--muted)}
.cta .seta{margin-left:auto;color:var(--accent);font-size:18px}
.barra{height:6px;border-radius:999px;background:var(--surface-2);overflow:hidden;margin-top:8px}
.barra i{display:block;height:100%;background:var(--accent);border-radius:999px}
.barra i.risco{background:var(--warn)}
.aviso-cartao{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:16px 18px;
  background:var(--surface);border:1px solid var(--line);border-radius:var(--radius)}
.aviso-cartao small{display:block;color:var(--muted);font-size:12px;margin-top:3px}
.aviso-cartao button{background:var(--surface-2);border:1px solid var(--line);color:var(--text);
  font:600 12px/1 ui-sans-serif;padding:10px 14px;border-radius:9px;cursor:pointer;white-space:nowrap}
.aviso-cartao button:hover{border-color:rgba(53,208,127,.45);color:var(--accent)}
.compor{margin-top:16px;padding:12px;border:1px solid var(--line);border-radius:var(--radius);background:var(--surface)}
.rapidas{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px}
.rapidas button{background:var(--surface-2);border:1px solid var(--line);color:var(--muted);font:500 11px/1 ui-sans-serif;
  padding:7px 9px;border-radius:999px;cursor:pointer}
.rapidas button:hover{color:var(--accent);border-color:rgba(53,208,127,.4)}
.compor textarea{width:100%;background:var(--bg);border:1px solid var(--line);border-radius:10px;color:var(--text);
  font:14px/1.4 ui-sans-serif;padding:11px 12px;resize:vertical;min-height:62px}
.compor textarea:focus{outline:none;border-color:var(--accent)}
.compor-linha{display:flex;align-items:center;gap:10px;margin-top:8px}
.compor-linha span{flex:1;font-size:12px;color:var(--muted)}
#enviar{background:var(--accent);border:none;color:#04120a;font:700 12px/1 ui-sans-serif;padding:11px 16px;
  border-radius:10px;cursor:pointer}
#enviar:disabled{opacity:.5;cursor:default}
.sair{color:var(--muted);font:500 11px/1 ui-sans-serif;margin-left:8px;padding:9px 4px}
.sair:hover{color:var(--accent)}
.entrar{max-width:360px;margin:12vh auto;padding:0 18px}
.entrar .cartao{padding:22px}
.entrar h1{font-size:18px;margin:0 0 4px}
.entrar p{color:var(--muted);font-size:13px;margin:0 0 18px}
.entrar label{display:block;font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin-bottom:6px}
.entrar input{width:100%;background:var(--bg);border:1px solid var(--line);border-radius:10px;color:var(--text);
  font:15px/1 ui-sans-serif;padding:12px}
.entrar input:focus{outline:none;border-color:var(--accent)}
.entrar button{width:100%;margin-top:14px;background:var(--accent);border:none;color:#04120a;
  font:700 14px/1 ui-sans-serif;padding:13px;border-radius:10px;cursor:pointer}
.entrar .erro{color:var(--danger);font-size:12px;margin:10px 0 0}
.codigo{text-transform:none;letter-spacing:0;font-family:var(--mono);font-size:13px}
.vazio{padding:22px 14px;text-align:center;color:var(--muted);font-size:13px}
.acao{background:var(--surface-2);border:1px solid var(--line);color:var(--muted);font:600 10px/1 ui-sans-serif;
  padding:7px 9px;border-radius:8px;cursor:pointer;margin-top:4px}
.acao:hover{color:var(--accent);border-color:rgba(53,208,127,.4)}
.aviso{margin:0 0 14px;padding:12px 14px;border-radius:12px;border:1px solid rgba(245,181,68,.4);
  background:rgba(245,181,68,.08);color:#f7d79a;font-size:13px}
.aviso b{color:#ffe6b3}
.esqueleto{height:64px;border-radius:var(--radius);background:linear-gradient(90deg,var(--surface),var(--surface-2),var(--surface));
  background-size:200% 100%;animation:pulso 1.2s infinite}
@keyframes pulso{0%{background-position:0 0}100%{background-position:-200% 0}}
footer{color:var(--muted);font-size:11px;text-align:center;padding:26px 16px 34px}
</style>
</head>
<body>
<header>
  <div class="linha-topo">
    <div class="marca">P</div>
    <div>
      <h1>Painel do Pracinha</h1>
      <p class="sub" id="subtitulo">carregando…</p>
    </div>
    <a class="sair" href="/sair">sair</a>
    <button id="pausar" type="button">pausar bot</button>
  </div>
  <div class="chips" id="chips"></div>
  <nav id="abas" role="tablist">
    <button role="tab" data-aba="resumo" aria-selected="true">Resumo</button>
    <button role="tab" data-aba="conversas" aria-selected="false">Conversas</button>
    <button role="tab" data-aba="chamados" aria-selected="false">Me responder</button>
    <button role="tab" data-aba="raiox" aria-selected="false">Raio-x</button>
    <button role="tab" data-aba="laboratorio" aria-selected="false">Laboratório</button>
    <button role="tab" data-aba="posts" aria-selected="false">Posts</button>
  </nav>
</header>
<main id="tela"></main>
<footer>Pracinha · dados do próprio bot</footer>
<script>
const chave = new URLSearchParams(location.search).get('chave') || '';
const tela = document.getElementById('tela');
const esc = (t) => String(t ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const hora = (iso) => iso ? String(iso).slice(11,16) : '';
const dia = (iso) => iso ? String(iso).slice(8,10) + '/' + String(iso).slice(5,7) : '';
const num = (v) => (v === null || v === undefined) ? '—' : v;
const reais = (v) => 'R$ ' + Number(v || 0).toFixed(2).replace('.', ',');

async function dados(tipo, extra) {
  const p = new URLSearchParams(Object.assign({ chave, tipo }, extra || {}));
  const r = await fetch('/painel/dados?' + p.toString());
  if (!r.ok) throw new Error('falha ao carregar');
  return r.json();
}

function chips(s) {
  const partes = [
    '<span class="chip ' + (s.bot === 'ativo' ? 'on' : 'off') + '"><i class="ponto"></i>bot <b>' + s.bot + '</b></span>',
    '<span class="chip ' + (s.pagamento ? 'on' : 'off') + '"><i class="ponto"></i>pagamento <b>' + (s.pagamento ? 'ok' : 'off') + '</b></span>',
    '<span class="chip ' + (s.banco ? 'on' : 'off') + '"><i class="ponto"></i>banco <b>' + (s.banco ? 'ok' : 'off') + '</b></span>',
    s.ultima ? '<span class="chip"><i class="ponto"></i>última <b>' + dia(s.ultima) + ' ' + hora(s.ultima) + '</b></span>' : ''
  ];
  document.getElementById('chips').innerHTML = partes.join('');
  document.getElementById('subtitulo').textContent = s.pessoas
    ? s.pessoas + ' conversa(s) · ' + num(s.mensagens) + ' mensagens'
    : 'nenhuma conversa ainda';
  document.getElementById('pausar').textContent = s.bot === 'pausado' ? 'retomar bot' : 'pausar bot';
}

function cartao(rotulo, valor, detalhe, classe) {
  return '<div class="cartao ' + (classe || '') + '"><span class="rotulo">' + esc(rotulo) + '</span>' +
    '<strong>' + esc(valor) + '</strong><small>' + esc(detalhe) + '</small></div>';
}

function linhaConversa(c) {
  const querFalar = c.fila ? ' fila' : '';
  const selo = c.fila
    ? '<span class="selo selo-fila">' + c.fila + 'º quer falar</span>'
    : '<span class="selo">' + c.total + ' msg</span>';
  return '<button class="item' + querFalar + '" data-pessoa="' + esc(c.pessoa) + '">' +
    '<span class="avatar">' + esc(String(c.pessoa).slice(0, 2)) + '</span>' +
    '<span class="corpo"><span class="nome">' + esc(c.pessoa) +
      (c.fila ? ' <span class="marca">QUER FALAR COM VOCÊ</span>' : '') + '</span>' +
    '<span class="previa">' + (c.direcao === 'entrada' ? '← ' : '→ ') + esc(c.previa) + '</span></span>' +
    '<span class="lado"><span class="hora">' + dia(c.quando) + ' ' + hora(c.quando) + '</span>' +
    selo + '</span></button>';
}

function ligarItens(raiz) {
  raiz.querySelectorAll('[data-pessoa]').forEach(function (b) {
    b.onclick = function () { location.hash = 'conversa/' + encodeURIComponent(b.dataset.pessoa); };
  });
}

function blocoFila(fila) {
  if (!fila.length) return '';
  const itens = fila.map(function (p) {
    return '<button class="item fila" data-pessoa="' + esc(p.pessoa) + '">' +
      '<span class="avatar">' + p.posicao + '</span>' +
      '<span class="corpo"><span class="nome">' + esc(p.pessoa) + ' <span class="marca">QUER FALAR COM VOCÊ</span></span>' +
      '<span class="previa">' + (p.texto ? '“' + esc(p.texto) + '”' : 'pediu para falar com o senhor') + '</span></span>' +
      '<span class="lado"><span class="hora">' + dia(p.quando) + ' ' + hora(p.quando) + '</span>' +
      '<span class="selo selo-fila">' + p.posicao + 'º da fila</span></span></button>';
  }).join('');
  return '<h2>Querem falar com você (' + fila.length + ')</h2><div class="lista" id="fila">' + itens + '</div>';
}

async function telaResumo() {
  const s = await dados('resumo');
  chips(s);
  const aviso = s.tabelas_ok ? '' :
    '<p class="aviso"><b>Faltam as tabelas de lead e compra.</b> Enquanto isso os números de venda ficam zerados. ' +
    'O comando SQL está em <code>docs/APP_REVIEW.md</code>.</p>';
  const ultimas = s.ultimas.length
    ? s.ultimas.map(linhaConversa).join('')
    : '<p class="vazio">Nenhuma conversa registrada ainda.</p>';
  tela.innerHTML = aviso +
    '<h2>Funil</h2><div class="grade">' +
      cartao('pediram preço', num(s.leads), 'leads registrados') +
      cartao('compraram', num(s.compras), s.conversao + '% dos que pediram', s.compras ? 'destaque' : '') +
      cartao('receita', reais(s.receita), 'manual analítico', s.receita ? 'destaque' : '') +
      cartao('conversas', s.pessoas, num(s.mensagens) + ' mensagens') +
    '</div>' +
    '<h2>Raio-x</h2><div class="grade">' +
      cartao('respostas', s.raio_x, 'guardadas no banco') +
      cartao('em risco', s.em_risco, 'do total que respondeu') +
      cartao('termômetro', s.termometro, 'do cidadão') +
    '</div>' +
    blocoFila(s.fila || []) +
    '<h2>Últimas conversas</h2><div class="lista" id="ultimas">' + ultimas + '</div>' +
    '<h2>Avisos</h2>' +
    '<div class="cartao aviso-cartao"><div><b>' +
      (s.alerta ? 'aviso no WhatsApp ligado' : 'aviso no WhatsApp desligado') + '</b>' +
      '<small>' + (s.alerta
        ? 'se o bot falhar, você recebe a mensagem com o erro'
        : 'sem canal configurado: as falhas ficam só no log do Render') +
      '</small></div><button id="testar-aviso" type="button">mandar teste</button></div>' +
    '<h2>Manual do Método</h2>' +
    '<div class="cartao aviso-cartao"><div><b>' +
      (s.manual_no_supabase ? 'PDF guardado no Supabase' : 'PDF ainda no servidor') +
      '</b><small>é este arquivo que o cliente recebe depois de pagar</small></div>' +
      '<button id="ver-manual" type="button">abrir o manual</button></div>' +
    '<h2>Motor de pesquisa</h2>' +
    '<a class="cta" href="https://pracinha-lab.vercel.app" target="_blank" rel="noopener">' +
      '<span class="icone">A+</span><span><b>PracinhaLab — leitura documental</b>' +
      '<span>abrir o laboratório em outra aba</span></span><span class="seta">→</span></a>';
  ligarItens(tela);
  document.getElementById('ver-manual').onclick = async function () {
    this.disabled = true;
    const r = await fetch('/painel/link-do-manual?chave=' + encodeURIComponent(chave));
    const j = await r.json();
    this.disabled = false;
    if (j.link) window.open(j.link, '_blank', 'noopener');
  };
  document.getElementById('testar-aviso').onclick = async function () {
    this.disabled = true;
    this.textContent = 'mandando…';
    const r = await fetch('/painel/testar-alerta?chave=' + encodeURIComponent(chave), { method: 'POST' });
    const j = await r.json();
    this.disabled = false;
    this.textContent = j.ok ? 'enviado' : 'sem canal';
  };
}

let filtro = '';

async function telaConversas() {
  const resposta = await dados('conversas');
  const conversas = resposta.conversas || [];
  tela.innerHTML = '<div class="busca"><input id="busca" placeholder="filtrar por código ou mensagem" value="' +
    esc(filtro) + '"></div><div class="lista" id="lista"></div>';
  const lista = document.getElementById('lista');
  function desenhar() {
    const termo = filtro.trim().toLowerCase();
    const visiveis = termo
      ? conversas.filter(function (c) { return (c.pessoa + ' ' + c.previa).toLowerCase().indexOf(termo) >= 0; })
      : conversas;
    lista.innerHTML = visiveis.length ? visiveis.map(linhaConversa).join('') : '<p class="vazio">Nada encontrado.</p>';
    ligarItens(lista);
  }
  document.getElementById('busca').oninput = function (e) { filtro = e.target.value; desenhar(); };
  desenhar();
}

function linhaChamado(c) {
  return '<div class="cartao" style="margin-bottom:10px">' +
    '<div style="display:flex;justify-content:space-between;gap:8px;align-items:center">' +
      '<b>' + esc(c.pessoa) + '</b>' +
      '<span class="selo selo-fila">' + c.posicao + 'º na fila</span></div>' +
    '<p class="dica" style="margin:6px 0 0">' + esc(c.plataforma || '') + ' · ' + dia(c.quando) + ' ' + hora(c.quando) + '</p>' +
    (c.texto ? '<p style="margin:8px 0 0">“' + esc(c.texto) + '”</p>' : '') +
    '<div style="display:flex;gap:8px;margin-top:10px;flex-wrap:wrap">' +
      '<button class="acao" data-contato="' + esc(c.contato) + '" data-plataforma="' + esc(c.plataforma) + '">respondi</button>' +
      '<button class="acao" data-pessoa="' + esc(c.pessoa) + '">abrir conversa</button>' +
    '</div></div>';
}

async function telaChamados() {
  const resposta = await dados('chamados');
  const itens = resposta.chamados || [];
  const abertos = itens.filter(function (c) { return c.status === 'aberto'; });
  tela.innerHTML =
    '<h2>Quem quer falar com você (' + abertos.length + ')</h2>' +
    '<div class="cartao" style="margin-bottom:14px"><p class="dica" style="margin:0">' +
      'Sempre que o Pracinha avisa que alguém quer falar com o Dr. John, a pessoa entra aqui, em ordem de chegada. ' +
      'Marque <b>respondi</b> quando terminar — ela sai da fila.</p></div>' +
    '<div class="lista">' + (itens.length ? itens.map(linhaChamado).join('') : '<p class="vazio">Ninguém esperando resposta.</p>') + '</div>';
  tela.querySelectorAll('button[data-contato]').forEach(function (b) {
    b.onclick = async function () {
      b.disabled = true;
      await fetch('/painel/chamado?chave=' + encodeURIComponent(chave), {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ contato: b.dataset.contato, plataforma: b.dataset.plataforma })
      });
      desenhar();
    };
  });
  tela.querySelectorAll('button[data-pessoa]').forEach(function (b) {
    b.onclick = function () { location.hash = 'conversa/' + encodeURIComponent(b.dataset.pessoa); };
  });
}

async function telaConversa(pessoa) {
  const resposta = await dados('conversa', { pessoa: pessoa });
  const mensagens = resposta.mensagens || [];
  const bolhas = mensagens.length
    ? mensagens.map(function (m) {
        return '<div class="bolha ' + (m.direcao === 'entrada' ? 'entrada' : 'saida') + '">' + esc(m.texto) +
          '<span class="hora">' + dia(m.quando) + ' ' + hora(m.quando) + '</span></div>';
      }).join('')
    : '<p class="vazio">Sem mensagens.</p>';
  const temContato = mensagens.some(function (m) { return m.contato; });
  const compor = temContato
    ? '<div class="compor"><div class="rapidas">' +
        '<button data-texto="O link do manual está aqui: ">mandar link</button>' +
        '<button data-texto="Ficou alguma dúvida sobre o manual?">perguntar dúvida</button>' +
        '<button data-texto="O Dr. John vai te responder pessoalmente.">avisar o Dr. John</button>' +
      '</div><textarea id="resposta" placeholder="escrever para esta pessoa"></textarea>' +
      '<div class="compor-linha"><span id="status"></span>' +
      '<button id="enviar" type="button">enviar</button></div></div>'
    : '<p class="aviso">Esta conversa é antiga e não guardou o contato. As novas já permitem responder por aqui ' +
      '(precisa rodar o SQL que adiciona a coluna <code>contato</code>).</p>';
  const naFila = resposta.fila;
  const faixa = naFila
    ? '<div class="faixa-fila"><b>Esta pessoa quer falar com você.</b>' +
      '<small>' + (naFila.posicao) + 'º da fila · desde ' + dia(naFila.quando) + ' ' + hora(naFila.quando) + '</small>' +
      '<button id="atender" type="button">marcar como atendido</button></div>'
    : '';
  tela.innerHTML = '<button class="voltar" id="voltar">← conversas</button>' +
    '<h2 class="codigo">' + esc(pessoa) + '</h2>' + faixa +
    '<div class="bolhas">' + bolhas + '</div>' + compor;
  if (naFila) {
    document.getElementById('atender').onclick = async function () {
      this.disabled = true;
      this.textContent = 'marcando…';
      await fetch('/painel/atender?chave=' + encodeURIComponent(chave), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pessoa: pessoa })
      });
      desenhar();
    };
  }
  document.getElementById('voltar').onclick = function () { location.hash = 'conversas'; };
  if (!temContato) return;
  tela.querySelectorAll('.rapidas button').forEach(function (b) {
    b.onclick = function () { document.getElementById('resposta').value = b.dataset.texto; };
  });
  document.getElementById('enviar').onclick = async function () {
    const campo = document.getElementById('resposta');
    const status = document.getElementById('status');
    const texto = campo.value.trim();
    if (!texto) return;
    status.textContent = 'enviando…';
    this.disabled = true;
    try {
      const r = await fetch('/painel/responder?chave=' + encodeURIComponent(chave), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pessoa: pessoa, texto: texto })
      });
      const j = await r.json();
      if (j.ok) { desenhar(); return; }
      status.textContent = j.erro || 'não deu pra enviar';
    } catch (e) {
      status.textContent = 'não deu pra enviar';
    }
    document.getElementById('enviar').disabled = false;
  };
}

async function telaRaiox() {
  const s = await dados('raiox');
  const perguntas = (s.perguntas || []).map(function (p) {
    return '<div class="cartao" style="margin-bottom:10px">' +
      '<span class="rotulo">' + esc(p.pergunta) + '</span>' +
      '<strong>' + p.respostas + '<small> respostas · ' + p.riscos + ' em risco</small></strong>' +
      '<div class="barra"><i class="' + (p.riscos ? 'risco' : '') + '" style="width:' + Math.min(100, p.percentual) + '%"></i></div>' +
      '<small>' + p.percentual + '% responderam do jeito de risco</small></div>';
  }).join('');
  tela.innerHTML = '<div class="grade">' +
      cartao('respostas', s.total, 'guardadas no banco') +
      cartao('em risco', s.em_risco, 'do total') +
      cartao('termômetro', s.termometro, 'do cidadão') +
    '</div><h2>Por pergunta</h2>' +
    (perguntas || '<p class="vazio">Ninguém respondeu o raio-x ainda.</p>');
}

async function telaLaboratorio() {
  const s = await dados('resumo');
  const lab = s.laboratorio || {};
  const cartoes = Object.keys(lab).map(function (nome) { return cartao(nome, num(lab[nome]), 'registros'); }).join('');
  tela.innerHTML = '<h2>Números do laboratório</h2><div class="grade">' + cartoes + '</div>' +
    '<h2>Manual do Método</h2>' +
    '<div class="cartao aviso-cartao"><div><b>' +
      (s.manual_no_supabase ? 'PDF guardado no Supabase' : 'PDF ainda no servidor') +
      '</b><small>é este arquivo que o cliente recebe depois de pagar</small></div>' +
      '<button id="ver-manual" type="button">abrir o manual</button></div>' +
    '<h2>Motor de pesquisa</h2>' +
    '<a class="cta" href="https://pracinha-lab.vercel.app" target="_blank" rel="noopener">' +
      '<span class="icone">A+</span><span><b>Abrir o PracinhaLab</b>' +
      '<span>lê o documento e mostra o que não fecha</span></span><span class="seta">→</span></a>';
}

async function telaPosts() {
  const s = await dados('posts');
  const itens = s.posts || [];
  const linha = function (p) {
    const selo = p.status === 'fila' ? '<span class="selo">na fila · ' + dia(p.quando) + ' ' + hora(p.quando) + '</span>'
      : p.status === 'publicado' ? '<span class="selo" style="color:var(--accent);border-color:rgba(53,208,127,.4)">publicado · ' + dia(p.publicado_em) + ' ' + hora(p.publicado_em) + '</span>'
      : p.status === 'erro' ? '<span class="selo" style="color:var(--danger);border-color:rgba(240,97,109,.4)">erro: ' + esc(p.erro || '') + '</span>'
      : '<span class="selo">' + esc(p.status) + '</span>';
    const acoes = p.status === 'fila'
      ? '<button class="acao" data-acao="cancelar" data-id="' + p.id + '">tirar da fila</button>'
      : p.status === 'erro'
        ? '<button class="acao" data-acao="tentar" data-id="' + p.id + '">tentar de novo</button>'
        : '';
    const serie = p.serie ? '<span class="selo" style="margin-right:6px">' + esc(p.serie) + '</span>' : '';
    return '<div class="item"><span class="avatar">' + (p.imagem ? '<img src="' + esc(p.imagem) + '" style="width:32px;height:32px;object-fit:cover;border-radius:9px" onerror="this.remove()">' : 'P') + '</span>' +
      '<span class="corpo"><span class="nome">' + serie + esc((p.legenda || '').slice(0, 80)) + '</span>' +
      '<span class="previa">' + dia(p.quando) + ' ' + hora(p.quando) + (p.erro ? ' · ' + esc(p.erro).slice(0, 90) : '') + '</span></span>' +
      '<span class="lado">' + selo + (acoes ? '<br>' + acoes : '') + '</span></div>';
  };
  tela.innerHTML =
    '<div class="cartao" style="margin-bottom:14px"><span class="rotulo">Como funciona</span>' +
    '<p style="margin:8px 0 0;font-size:13px;color:var(--muted)">Você joga a foto e a legenda aqui. ' +
    'O sistema publica sozinho nos horários <b>' + esc((s.horarios || []).join(" · ")) + '</b> ' +
    '(horário de Brasília). Sem horário marcado, entra no próximo espaço livre — próximo: <b>' +
    (s.proximo ? dia(s.proximo) + ' ' + hora(s.proximo) : '—') + '</b>.</p></div>' +
    '<h2>Novo post</h2><div class="cartao" style="margin-bottom:14px">' +
    '<div class="compor"><input type="file" id="foto" accept="image/*" style="width:100%;color:var(--muted);font-size:13px">' +
    '<input id="foto-url" placeholder="ou cole a URL pública da imagem (https://…)" style="width:100%;margin-top:8px;background:var(--bg);border:1px solid var(--line);border-radius:10px;color:var(--text);font:14px/1 ui-sans-serif;padding:11px 12px">' +
    '<textarea id="legenda" placeholder="legenda do post" style="width:100%;margin-top:8px;background:var(--bg);border:1px solid var(--line);border-radius:10px;color:var(--text);font:14px/1.4 ui-sans-serif;padding:11px 12px;min-height:70px"></textarea>' +
    '<div class="compor-linha"><span id="status-post">foto + legenda; horário opcional abaixo</span>' +
    '<input id="quando" type="datetime-local" style="background:var(--bg);border:1px solid var(--line);border-radius:10px;color:var(--text);font:13px/1 ui-sans-serif;padding:9px">' +
    '<button id="enviar-post" type="button">jogar na fila</button></div></div>' +
    '<div class="compor-linha" style="margin-top:10px"><span style="color:var(--muted);font-size:13px">' +
    'séries automáticas: cada uma lê a notícia, escreve a pergunta e desenha o card no horário dela</span>' +
    (s.series || []).map(function (x) {
      return '<button class="gerar" type="button" data-serie="' + esc(x.id) + '" data-video="' + (x.video ? '1' : '0') + '">' +
        esc(x.kicker.toLowerCase()) + ' · ' + esc(x.horario) + '</button>' +
        '<button class="temporada" type="button" data-serie="' + esc(x.id) + '">5 episódios</button>';
    }).join('') + '</div></div>' +
    '<h2>Fila e histórico (' + itens.length + ')</h2><div class="lista">' +
    (itens.length ? itens.map(linha).join('') : '<p class="vazio">Nenhum post ainda. Joga o primeiro acima.</p>') + '</div>';
  const botao = document.getElementById('enviar-post');
  const status = document.getElementById('status-post');
  botao.onclick = async function () {
    const legenda = document.getElementById('legenda').value.trim();
    const arquivo = document.getElementById('foto').files[0];
    const urlDigitada = document.getElementById('foto-url').value.trim();
    const quando = document.getElementById('quando').value;
    if (!legenda) { status.textContent = 'escreve a legenda'; return; }
    botao.disabled = true;
    try {
      let imagem = urlDigitada;
      if (arquivo) {
        status.textContent = 'subindo a foto…';
        const fd = new FormData();
        fd.append('arquivo', arquivo);
        const up = await fetch('/painel/posts/imagem?chave=' + encodeURIComponent(chave), { method: 'POST', body: fd });
        const uj = await up.json();
        if (!uj.ok) { status.textContent = uj.detail || uj.erro || 'falha no upload'; botao.disabled = false; return; }
        imagem = uj.url;
      }
      status.textContent = 'jogando na fila…';
      const r = await fetch('/painel/posts?chave=' + encodeURIComponent(chave), {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ imagem: imagem, legenda: legenda, quando: quando || null })
      });
      const j = await r.json();
      if (j.ok) { desenhar(); return; }
      status.textContent = j.erro || 'não deu pra agendar';
    } catch (e) { status.textContent = 'falhou: ' + e.message; }
    botao.disabled = false;
  };
  tela.querySelectorAll('button.gerar').forEach(function (b) {
    const rotulo = b.textContent;
    b.onclick = async function () {
      b.disabled = true;
      b.textContent = 'montando…';
      try {
        const url = '/painel/questao?chave=' + encodeURIComponent(chave) + '&serie=' + encodeURIComponent(b.dataset.serie) +
          (b.dataset.video === '1' ? '&video=1' : '');
        const r = await fetch(url, { method: 'POST' });
        const j = await r.json();
        if (!j.ok) { status.textContent = j.erro || 'não deu pra montar'; b.disabled = false; b.textContent = rotulo; return; }
        status.textContent = j.recado || 'entrou na fila';
        setTimeout(function () { desenhar(); }, b.dataset.video === '1' ? 90000 : 2000);
        return;
      } catch (e) { status.textContent = 'falhou: ' + e.message; }
      b.disabled = false;
      b.textContent = rotulo;
    };
  });
  tela.querySelectorAll('button.temporada').forEach(function (b) {
    const rotulo = b.textContent;
    b.onclick = async function () {
      b.disabled = true;
      b.textContent = 'montando…';
      try {
        const r = await fetch('/painel/temporada?chave=' + encodeURIComponent(chave) + '&serie=' + encodeURIComponent(b.dataset.serie), { method: 'POST' });
        const j = await r.json();
        status.textContent = j.ok ? (j.recado || 'temporada na fila') : (j.erro || 'não deu');
        if (j.ok) setTimeout(function () { desenhar(); }, 120000);
      } catch (e) { status.textContent = 'falhou: ' + e.message; }
      b.disabled = false;
      b.textContent = rotulo;
    };
  });
  tela.querySelectorAll('.acao').forEach(function (b) {
    b.onclick = async function () {
      this.disabled = true;
      await fetch('/painel/posts/acao?chave=' + encodeURIComponent(chave), {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: this.dataset.id, acao: this.dataset.acao })
      });
      desenhar();
    };
  });
}

async function desenhar() {
  const alvo = location.hash.replace('#', '') || 'resumo';
  const partes = alvo.split('/');
  const aba = partes[0];
  const arg = partes.slice(1).join('/');
  const marcada = aba === 'conversa' ? 'conversas' : aba;
  document.querySelectorAll('nav button').forEach(function (b) {
    b.setAttribute('aria-selected', String(b.dataset.aba === marcada));
  });
  tela.innerHTML = '<div class="esqueleto"></div>';
  try {
    if (aba === 'conversa') return await telaConversa(decodeURIComponent(arg || ''));
    if (aba === 'conversas') return await telaConversas();
    if (aba === 'chamados') return await telaChamados();
    if (aba === 'raiox') return await telaRaiox();
    if (aba === 'laboratorio') return await telaLaboratorio();
    if (aba === 'posts') return await telaPosts();
    return await telaResumo();
  } catch (erro) {
    tela.innerHTML = '<p class="aviso">Não consegui carregar: ' + esc(erro.message) + '. Recarregue a página.</p>';
  }
}

document.querySelectorAll('nav button').forEach(function (b) {
  b.onclick = function () { location.hash = b.dataset.aba; };
});
document.getElementById('pausar').onclick = async function () {
  const r = await fetch('/painel/pausar?chave=' + encodeURIComponent(chave), { method: 'POST' });
  if (r.ok) desenhar();
};
window.addEventListener('hashchange', desenhar);
desenhar();
</script>
</body>
</html>
"""
