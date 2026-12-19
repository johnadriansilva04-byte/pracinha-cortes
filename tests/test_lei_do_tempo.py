"""Lei do dono: tempo em toda requisição, estourou pula pra próxima."""

import ast
import pathlib

RAIZ = pathlib.Path(__file__).resolve().parent.parent


def test_modelo_tem_teto_e_sem_retry_escondido():
    arvore = ast.parse((RAIZ / "modelo.py").read_text(encoding="utf-8"))
    for chamada in ast.walk(arvore):
        if isinstance(chamada, ast.Call) and ast.unparse(chamada.func).endswith("AsyncOpenAI"):
            chaves = {k.arg for k in chamada.keywords}
            assert "timeout" in chaves, f"modelo.py:{chamada.lineno} LLM sem teto"
            assert "max_retries" in chaves


def test_cortar_blocos_chama_ffmpeg():
    fonte = (RAIZ / "coleta.py").read_text(encoding="utf-8")
    assert '_rodar(["ffmpeg", "-y", "-ss",' in fonte


def test_cofre_nao_engole_erro_calado(capsys, monkeypatch):
    import cofre

    monkeypatch.setenv("SUPABASE_URL", "https://exemplo.invalid")
    monkeypatch.setenv("SUPABASE_KEY", "chave-de-teste")

    def explodir(*a, **k):
        raise TimeoutError("pendurou")

    monkeypatch.setattr(cofre.httpx, "get", explodir)
    assert cofre.ler("docs", "fila.json") == {}
    assert "[cofre]" in capsys.readouterr().out
