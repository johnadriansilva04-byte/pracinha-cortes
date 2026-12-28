"""Pracinha em Ação x Horário Kids: uma história, 30 dias, viva.

Desenho do dono (28/12/2026):
- NÃO produzir os 30 dias de uma vez. Produz-se o ROTEIRO do arco
  inteiro (30 dias de uma história só) e fabrica-se um dia por vez,
  manipulando/ajustando gancho e ideia conforme a resposta do
  público. Ao final dos 30 dias o produto é magnífico, não rascunho:
  cada dia nasceu conferido e o arco foi corrigido no caminho.
- Ciclo diário: roteiro do dia -> motor gera cenas + contorno pra
  pintar -> pacote JSON do dia entra no app -> métrica (views,
  comentários KIDS, retenção, conclusão no app) -> ajuste do gancho/
  ideia do dia seguinte, registrado no diário do arco.
- Estoque é de roteiro, não de episódio pronto: arco de 30 dias
  escrito, buffer de produção de poucos dias à frente, nunca os 30
  renderizados de uma vez. Próxima versão/história só depois.
- CTA Kids é pra ADULTO: gancho de nostalgia ('você lembra como era
  bom?', 'sabe o nome desse desenho?'), meio ('já imaginou teu filho
  consumindo isso no século XXI?'), fecho CTA pro aplicativo.
  Variar as formas sem repetir a combinação.
- App consome JSON no formato de src/content/types.ts do
  pracinha-kids (Story/StoryPage/atividades quiz/find/sequence/
  paint). Imagem de cena e contorno de pintura são URLs públicas
  geradas pelo motor; sem URL, src=None e o app mostra o espaço.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta
from pathlib import Path

DIAS_ARCO = 30
BUFFER_DIAS = 3  # dias fabricados à frente; o resto é só roteiro

# --- Funil adulto: gancho nostalgia / meio filho / fecho app -------
# Combinações giram por dia sem repetir a trinca dentro do arco.
GANCHOS = [
    "Você lembra como era bom esses desenhos?",
    "Você sabe o nome desse desenho?",
    "Quem aí acordava cedo só pra não perder esse desenho?",
    "Isso aqui passava antes da escola. Você lembra?",
    "Teu desenho favorito de infância tinha essa cara?",
    "Quantos anos você tinha quando viu isso pela primeira vez?",
]
MEIOS = [
    "Já imaginou teu filho consumindo esse tipo de conteúdo agora, no século XXI?",
    "E se teu filho aprendesse brincando do mesmo jeito que você aprendeu assistindo?",
    "Imagina essa nostalgia virando brincadeira de verdade na mão do teu filho.",
    "O desenho que te criou pode ensinar teu filho hoje — pintando, achando, respondendo.",
    "Em vez de só assistir, teu filho entra na história e aprende fazendo.",
]
FECHOS = [
    "Comenta KIDS que eu te mando o aplicativo do Pracinha pra ele brincar.",
    "Comenta KIDS e eu te passo o Pracinha em Ação no direct.",
    "Quer o app pra teu filho? Comenta KIDS.",
    "Comenta KIDS que o link do aplicativo vai pro teu direct.",
]


def cta_adulto(dia: int) -> dict:
    """Trinca gancho/meio/fecho do dia (1..30), sem repetir trinca."""
    i = dia - 1
    return {
        "gancho": GANCHOS[i % len(GANCHOS)],
        "meio": MEIOS[(i // len(GANCHOS) + i) % len(MEIOS)],
        "fecho": FECHOS[(i * 3 + 1) % len(FECHOS)],
        "palavra": "KIDS",
        "publico": "adulto",
    }


def prompt_cena(descricao: str) -> str:
    """Prompt de cena infantil do app (não é o estilo foto do vídeo)."""
    return (f"{descricao}. children's storybook illustration, warm colors, "
            "big simple shapes, friendly Brazilian kid hero guide, "
            "no text, no letters, no watermark, no logo")


def prompt_contorno(descricao: str) -> str:
    """Prompt da imagem pra pintar: contorno preto grosso, fundo branco."""
    return (f"{descricao}. black and white coloring page for kids, "
            "thick clean black outlines only, white background, "
            "no shading, no gray, no text, no letters, no watermark")


def contorno_de_imagem(origem: Path, destino: Path) -> Path:
    """Converte uma cena gerada em folha de colorir (contorno).

    Caminho barato e determinístico quando o gerador entrega cena
    colorida: cinza -> bordas -> limiar. O app pinta por cima.
    """
    from PIL import Image, ImageFilter, ImageOps

    img = Image.open(origem).convert("L")
    img = ImageOps.autocontrast(img)
    bordas = img.filter(ImageFilter.FIND_EDGES)
    bordas = ImageOps.invert(bordas).point(lambda p: 0 if p < 180 else 255)
    destino.parent.mkdir(parents=True, exist_ok=True)
    bordas.convert("RGB").save(destino, "PNG")
    return destino


def _atividade(dia: int, tipo: str, tema: str) -> dict:
    base = {"id": f"dia{dia:02d}-{tipo}", "required": True}
    if tipo == "quiz":
        return {**base, "kind": "quiz", "title": "Descoberta do dia",
                "instruction": f"O que o Pracinha descobriu sobre {tema}?",
                "options": [{"id": "certa", "label": "Aprender com calma e cuidado"},
                            {"id": "errada", "label": "Fazer tudo correndo"}],
                "correctOptionId": "certa",
                "successMessage": "Isso! Aprender com calma é o caminho."}
    if tipo == "find":
        itens = [("estrela", "Estrela", "star", 20, 25),
                 ("gota", "Gota", "droplets", 70, 30),
                 ("folha", "Folha", "leaf", 45, 65),
                 ("folha2", "Folha", "leaf", 82, 78)]
        return {**base, "kind": "find", "title": "Ache o escondido",
                "instruction": "Toque nas duas folhas escondidas na cena.",
                "items": [{"id": i, "label": l, "icon": ic, "x": x, "y": y}
                          for i, l, ic, x, y in itens],
                "targetIds": ["folha", "folha2"],
                "successMessage": "Você achou as duas folhas!"}
    if tipo == "sequence":
        passos = [("olhar", "Olhar com atenção"), ("tentar", "Tentar fazer"),
                  ("conferir", "Conferir se deu certo"), ("guardar", "Guardar no lugar")]
        return {**base, "kind": "sequence", "title": "Cada coisa na ordem",
                "instruction": "Toque nos passos na ordem certa.",
                "items": [{"id": i, "label": l} for i, l in passos],
                "displayOrder": ["conferir", "guardar", "olhar", "tentar"],
                "correctOrder": [i for i, _ in passos],
                "successMessage": "Muito bem! Cada passo no seu lugar."}
    return {**base, "kind": "paint", "title": "Pinte a cena do dia",
            "instruction": "Escolha uma cor e pinte o desenho com o dedo.",
            "successMessage": "Que cores! Ficou lindo."}


def pagina_do_dia(dia: int, capitulo: dict, midias: dict | None = None) -> dict:
    """Uma página do app = um dia do arco, no formato do pracinha-kids."""
    midias = midias or {}
    tema = capitulo.get("tema") or capitulo.get("titulo") or f"dia {dia}"
    tipos = ["quiz", "find", "paint", "sequence"]
    return {
        "id": f"dia-{dia:02d}",
        "title": capitulo.get("titulo") or f"Dia {dia}",
        "narrative": capitulo.get("narrativa") or "",
        "guideMessage": capitulo.get("guia") or "Vamos descobrir juntos?",
        "illustration": {
            "id": f"cena-dia{dia:02d}", "kind": "illustration",
            "src": midias.get("cena_url"),
            "alt": f"Cena do dia {dia}: {tema}",
        },
        # Contorno pra pintar viaja junto; o app usa na atividade paint.
        "coloringPage": {
            "id": f"contorno-dia{dia:02d}", "kind": "illustration",
            "src": midias.get("contorno_url"),
            "alt": f"Desenho pra pintar do dia {dia}: {tema}",
        },
        "activities": [_atividade(dia, tipos[dia % 4], tema),
                       _atividade(dia, "paint", tema)] if tipos[dia % 4] != "paint"
                      else [_atividade(dia, "paint", tema),
                            _atividade(dia, "quiz", tema)],
        "ctaAdulto": cta_adulto(dia),
    }


def montar_arco(roteiro: dict, inicio: date) -> dict:
    """Arco de 30 dias: roteiro inteiro, fabricação um dia por vez.

    roteiro: {id, titulo, descricao, tema, capitulos: [30 x
    {titulo, tema, narrativa, guia, cena}]}. Devolve o pacote que o
    app consome, com estado por dia: 'roteiro' (só texto, ajustável),
    'produzido' (motor já gerou mídia) — quem produz marca depois.
    """
    capitulos = roteiro.get("capitulos") or []
    if len(capitulos) != DIAS_ARCO:
        raise ValueError(f"arco precisa de {DIAS_ARCO} capítulos, "
                         f"veio {len(capitulos)}")
    dias = []
    for i, cap in enumerate(capitulos, start=1):
        dias.append({
            "dia": i,
            "desbloqueiaEm": (inicio + timedelta(days=i - 1)).isoformat(),
            "estado": "roteiro",
            "capitulo": cap,
            "pagina": pagina_do_dia(i, cap),
            "prompts": {"cena": prompt_cena(cap.get("cena") or cap.get("tema") or ""),
                        "contorno": prompt_contorno(cap.get("cena") or cap.get("tema") or "")},
            "metrica": None,   # preenchido no ciclo diário
            "ajuste": None,    # gancho/ideia mexidos conforme resposta
        })
    chave = hashlib.sha256(
        f"{roteiro.get('id')}:{inicio.isoformat()}".encode()).hexdigest()[:12]
    return {
        "versao": 1,
        "chave": f"kids-arco-{chave}",   # Lei 1: conferir antes de repetir
        "historia": {"id": roteiro.get("id") or "pracinha-em-acao",
                     "title": roteiro.get("titulo") or "Pracinha em Ação",
                     "description": roteiro.get("descricao") or "",
                     "theme": roteiro.get("tema") or ""},
        "inicio": inicio.isoformat(),
        "totalDias": DIAS_ARCO,
        "bufferDias": BUFFER_DIAS,
        "ciclo": ("roteiro do dia -> motor gera cena+contorno -> app "
                  "desbloqueia -> métrica -> ajuste do dia seguinte"),
        "dias": dias,
    }


def dias_para_produzir(pacote: dict, hoje: date) -> list[int]:
    """Só o buffer à frente fabrica; o resto segue roteiro ajustável."""
    out = []
    for d in pacote["dias"]:
        desbloqueio = date.fromisoformat(d["desbloqueiaEm"])
        if d["estado"] == "roteiro" and desbloqueio <= hoje + timedelta(days=BUFFER_DIAS):
            out.append(d["dia"])
    return out


def registrar_metrica_e_ajuste(pacote: dict, dia: int, metrica: dict,
                               ajuste: str = "") -> dict:
    """Fecha o ciclo do dia e deixa o ajuste pro próximo roteiro."""
    alvo = next(d for d in pacote["dias"] if d["dia"] == dia)
    alvo["metrica"] = metrica
    if ajuste:
        alvo["ajuste"] = ajuste
        proximo = next((d for d in pacote["dias"] if d["dia"] == dia + 1), None)
        if proximo and proximo["estado"] == "roteiro":
            proximo["capitulo"]["ajusteDoDiaAnterior"] = ajuste
    return pacote


def salvar(pacote: dict, destino: Path) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(pacote, ensure_ascii=False, indent=1),
                       encoding="utf-8")
    return destino
