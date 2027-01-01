"""Configuração do motor novo: MESMAS variáveis que já existem.

Fontes de vídeo (novo/fontes.py): archive.org sempre; bancos de
stock entram se a chave existir — PEXELS_KEY (pexels.com/api),
PIXABAY_KEY (pixabay.com/api/docs) e YOUTUBE_KEY (YouTube Data API
v3, só vídeos Creative Commons). As três são grátis. Sem chave, a
fonte não entra e o archive segue sozinho.
"""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _int(nome, padrao):
    try:
        return int(os.environ.get(nome, "") or padrao)
    except ValueError:
        return padrao


class Config:
    def __init__(self):
        self.data_dir = Path(os.environ.get("DATA_DIR") or RAIZ / "dados")
        self.port = _int("PORT", 8000)
        self.supabase_url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
        self.supabase_key = (os.environ.get("SUPABASE_SERVICE_KEY")
                             or os.environ.get("SUPABASE_KEY")
                             or os.environ.get("SUPABASE_ANON_KEY") or "").strip()
        self.posts_bucket_publico = os.environ.get("POSTS_BUCKET_PUBLICO", "posts")
        self.cortes_chave = (os.environ.get("CORTES_CHAVE") or "").strip()
        self.piper_model = os.environ.get("PIPER_MODEL", "")
        self.teto_render = _int("PRACINHA_TETO_RENDER_SEG", 300)
        self.teto_trabalho = _int("PRACINHA_TETO_TRABALHO_SEG", 1800)

    @property
    def cofre_ligado(self):
        return bool(self.supabase_url and self.supabase_key)
