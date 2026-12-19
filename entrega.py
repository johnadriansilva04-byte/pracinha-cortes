"""Entrega do motor: o vídeo pronto sobe para o Supabase e o bot pega de lá.

O motor não agenda, não publica e não fala com ninguém: ele devolve o
endereço público do arquivo pronto e o Pracinha faz o resto.
"""

import hashlib
import os

import httpx


def subir(dados: bytes, extensao: str = "mp4", tipo: str = "video/mp4") -> str:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (
        os.environ.get("SUPABASE_SERVICE_KEY")
        or os.environ.get("SUPABASE_KEY")
        or os.environ.get("SUPABASE_ANON_KEY")
        or ""
    ).strip()
    if not (url and chave):
        raise RuntimeError("Supabase não configurado no motor")
    try:
        import nuvem

        nuvem.abrir_espaco(len(dados) / (1024 * 1024))
    except Exception as exc:
        print(f"[entrega] não abri espaço no cofre: {exc}", flush=True)
    # nome deriva do conteúdo (Lei 1): retry após timeout cai no mesmo
    # endereço e sobe por cima, em vez de criar arquivo novo que o bot
    # não reconhece como o mesmo episódio
    nome = f"motor-{hashlib.sha256(dados).hexdigest()[:24]}.{extensao}"
    for tentativa in (1, 2):  # soluço do Supabase não mata render pronto
        try:
            resposta = httpx.post(
                f"{url}/storage/v1/object/posts/{nome}",
                headers={"apikey": chave, "Authorization": f"Bearer {chave}", "Content-Type": tipo, "x-upsert": "true"},
                content=dados,
                timeout=120,
            )
        except Exception as exc:
            print(f"[entrega] upload tentativa {tentativa} falhou: {exc}", flush=True)
            if tentativa == 2:
                raise
            continue
        if resposta.status_code < 300:
            break
        print(f"[entrega] upload tentativa {tentativa}: HTTP {resposta.status_code}", flush=True)
        if tentativa == 2:
            raise RuntimeError(f"upload falhou {resposta.status_code}: {resposta.text[:150]}")
    return f"{url}/storage/v1/object/public/posts/{nome}"
