"""Joga uma série de posts na fila do painel do Pracinha.

Uso:
    SITE_URL=https://seu-site.onrender.com PAINEL_SENHA=sua-senha \
        python ferramentas/agendar_serie.py hackerlandia

Cada post é uma pasta dentro de conteudo/<serie>/ com:
    legenda.txt   — obrigatório, a legenda do post
    imagem.*      — opcional (jpg/png/webp); sem imagem o post entra
                    só se você passar --url ou editar depois

Opções:
    --dry-run     mostra o que faria sem enviar nada
    --limite N    publica só os N primeiros posts da série
    --ordem       respeita a ordem dos números das pastas (padrão: sim)
"""

import argparse
import json
import os
import sys
import urllib.request
import uuid
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RAIZ = Path(__file__).resolve().parent.parent
CONTEUDO = RAIZ / "conteudo"
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def _post_json(url: str, chave: str, corpo: dict) -> dict:
    req = urllib.request.Request(
        url + ("&" if "?" in url else "?") + "chave=" + chave,
        data=json.dumps(corpo).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode())


def _upload_imagem(site: str, chave: str, caminho: Path) -> str:
    borda = uuid.uuid4().hex
    corpo = (
        f"--{borda}\r\nContent-Disposition: form-data; name=\"arquivo\"; "
        f"filename=\"{caminho.name}\"\r\nContent-Type: image/jpeg\r\n\r\n"
    ).encode() + caminho.read_bytes() + f"\r\n--{borda}--\r\n".encode()
    req = urllib.request.Request(
        f"{site}/painel/posts/imagem?chave={chave}",
        data=corpo,
        headers={"Content-Type": f"multipart/form-data; boundary={borda}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        dados = json.loads(resp.read().decode())
    if not dados.get("ok"):
        raise RuntimeError(dados.get("detail") or "upload recusado")
    return dados["url"]


def posts_da_serie(serie: str, limite: int | None) -> list[dict]:
    base = CONTEUDO / serie
    if not base.is_dir():
        sys.exit(f"série não encontrada: {base}")
    achados = []
    for pasta in sorted(base.iterdir()):
        if not pasta.is_dir():
            continue
        legenda_arq = pasta / "legenda.txt"
        if not legenda_arq.exists():
            continue
        imagem = next((a for a in pasta.iterdir() if a.suffix.lower() in IMG_EXT), None)
        achados.append({
            "pasta": pasta.name,
            "legenda": legenda_arq.read_text(encoding="utf-8").strip(),
            "imagem": imagem,
        })
    if limite:
        achados = achados[:limite]
    return achados


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("serie", help="nome da pasta dentro de conteudo/")
    ap.add_argument("--limite", type=int, default=None)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    site = os.environ.get("SITE_URL", "").strip().rstrip("/")
    chave = os.environ.get("PAINEL_SENHA", "").strip()
    if not args.dry_run and not (site and chave):
        sys.exit("defina SITE_URL e PAINEL_SENHA (ou use --dry-run)")

    posts = posts_da_serie(args.serie, args.limite)
    if not posts:
        sys.exit("nenhum post com legenda.txt encontrado")

    print(f"{len(posts)} post(s) na série '{args.serie}'")
    for i, post in enumerate(posts, 1):
        tem_img = "com imagem" if post["imagem"] else "SEM imagem"
        print(f"  {i}. {post['pasta']} — {tem_img} — {post['legenda'][:60]}…")

    if args.dry_run:
        print("\n--dry-run: nada foi enviado.")
        return

    for post in posts:
        imagem_url = None
        if post["imagem"]:
            print(f"  subindo foto de {post['pasta']}…", end=" ", flush=True)
            imagem_url = _upload_imagem(site, chave, post["imagem"])
            print("ok")
        else:
            print(f"  {post['pasta']}: sem imagem — use --url ou cole no painel depois")
            continue
        r = _post_json(f"{site}/painel/posts", chave, {
            "imagem": imagem_url,
            "legenda": post["legenda"],
        })
        if r.get("ok"):
            print(f"    agendado para {r['post']['quando']} (id {r['post']['id']})")
        else:
            print(f"    FALHOU: {r.get('erro')}")


if __name__ == "__main__":
    main()
