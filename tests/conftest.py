"""Testes do motor: sem rede, sem Supabase, sem modelo de verdade."""

import pytest

SERVICOS_REAIS = (
    "SUPABASE_URL",
    "SUPABASE_KEY",
    "MODEL_API_KEY",
    "OPENAI_API_KEY",
    "CORTES_CHAVE",
    "PAINEL_SENHA",
)


@pytest.fixture(autouse=True)
def sem_servicos_reais(monkeypatch):
    for nome in SERVICOS_REAIS:
        monkeypatch.delenv(nome, raising=False)
    for nome in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(nome, raising=False)
    # busca de filme por assunto fala com o archive.org: suíte não tem rede
    monkeypatch.setenv("BUSCA_DESLIGADA", "1")
    monkeypatch.delenv("PIPER_MODEL", raising=False)


@pytest.fixture(autouse=True)
def voz_subtitulo_sem_rede(monkeypatch):
    # Subtítulo da vinheta é narrado na mesma voz; na suíte, sem
    # rede/modelo, entra um tom no lugar (a fala real é conferida
    # no vídeo nascido na máquina).
    import subprocess
    from novo import midia

    def falsa(texto, destino, modelo, teto=180):
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
             "sine=frequency=440:duration=1.2:sample_rate=44100",
             "-ac", "1", str(destino)], check=True, capture_output=True)
        return {"arquivo": str(destino), "texto": texto,
                "aprovado": True}

    monkeypatch.setattr(midia, "narrar_subtitulo", falsa)


@pytest.fixture(autouse=True)
def estado_em_temporario(tmp_path, monkeypatch):
    # estado do motor (rodízio de trilha, filmes) fora do repositório
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
