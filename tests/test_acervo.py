import asyncio

import acervo


def test_limpar_remove_palavras_vazias():
    assert acervo._limpar("o que é a dor de peticionar?") == "dor peticionar"


def test_pontuar_exige_todas_as_palavras():
    linhas = [
        {"titulo": "a dor de peticionar", "trecho": "estudo de caso"},
        {"titulo": "lei do senador", "trecho": "outro assunto"},
    ]
    assert [l["titulo"] for l in acervo._pontuar(linhas, ["dor", "peticionar"], 3)] == ["a dor de peticionar"]


def test_pontuar_descarta_documento_sem_trecho():
    linhas = [{"titulo": "eugenia burocratica", "trecho": ""}]
    assert acervo._pontuar(linhas, ["eugenia"], 3) == []


def test_buscar_sem_configuracao_retorna_vazio(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    assert asyncio.run(acervo.buscar("eugenia")) == []


def test_como_contexto_monta_blocos():
    texto = acervo.como_contexto([{"titulo": "artigo", "trecho": "trecho"}])
    assert "artigo: trecho" in texto
