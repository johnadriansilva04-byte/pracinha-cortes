"""A guarda: porta sem segredo fecha, porta com segredo fraco é apontada."""

import guarda


def test_sem_nada_configurado_tudo_e_problema(monkeypatch):
    for nome in ("POSTS_SEGREDO", "PAINEL_SENHA", "ADMIN_KEY", "META_VERIFY_TOKEN", "APP_SECRET", "MP_WEBHOOK_SECRET"):
        monkeypatch.delenv(nome, raising=False)
    achados = guarda.problemas()
    assert any("POSTS_SEGREDO" in p for p in achados)
    assert any("senha de painel" in p for p in achados)
    assert guarda.relatorio()["ok"] is False


def test_segredo_curto_e_apontado(monkeypatch):
    monkeypatch.setenv("POSTS_SEGREDO", "curta")
    assert any("menos de 8" in p for p in guarda.problemas())


def test_tudo_configurado_fica_limpo(monkeypatch):
    monkeypatch.setenv("POSTS_SEGREDO", "a" * 24)
    monkeypatch.setenv("PAINEL_SENHA", "b" * 24)
    monkeypatch.setenv("APP_SECRET", "c" * 40)
    monkeypatch.setenv("MP_WEBHOOK_SECRET", "d" * 24)
    monkeypatch.setenv("PAINEL_SEGREDO", "e" * 40)
    monkeypatch.setenv("CALLMEBOT_KEY", "k" * 10)
    monkeypatch.setenv("KIT_SEGREDO", "f" * 40)
    monkeypatch.delenv("META_VERIFY_TOKEN", raising=False)
    assert guarda.problemas() == []
    assert guarda.relatorio()["ok"] is True


def test_senha_do_painel_herdada_do_verify_token_vira_aviso(monkeypatch):
    monkeypatch.setenv("META_VERIFY_TOKEN", "e" * 24)
    monkeypatch.delenv("PAINEL_SENHA", raising=False)
    monkeypatch.delenv("ADMIN_KEY", raising=False)
    assert any("META_VERIFY_TOKEN" in a for a in guarda.avisos())


def test_relatorio_diz_onde_esta_rodando(monkeypatch):
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("RENDER_SERVICE_ID", raising=False)
    assert guarda.relatorio()["ambiente"] == "local"
    monkeypatch.setenv("RENDER", "true")
    assert guarda.relatorio()["ambiente"] == "render"


def test_aviso_no_zap_ja_vale_pelo_callmebot(monkeypatch):
    monkeypatch.setenv("CALLMEBOT_KEY", "k" * 10)
    monkeypatch.setenv("KIT_SEGREDO", "f" * 40)
    assert not any("CALLMEBOT_KEY" in a for a in guarda.avisos())


def test_sem_nenhum_canal_de_aviso_e_problema(monkeypatch):
    for nome in ("CALLMEBOT_KEY", "ALERTA_WEBHOOK"):
        monkeypatch.delenv(nome, raising=False)
    assert any("canal de aviso" in p for p in guarda.problemas())


def test_painel_chave_vale_como_nome_antigo_da_senha(monkeypatch):
    monkeypatch.delenv("PAINEL_SENHA", raising=False)
    monkeypatch.delenv("ADMIN_KEY", raising=False)
    monkeypatch.delenv("META_VERIFY_TOKEN", raising=False)
    monkeypatch.setenv("PAINEL_CHAVE", "chave-antiga-do-painel")
    assert guarda.senha_painel() == "chave-antiga-do-painel"


def test_url_de_cortes_sem_chave_avisa(monkeypatch):
    monkeypatch.setenv("CORTES_URL", "https://pracinha-cortes.onrender.com")
    monkeypatch.delenv("CORTES_CHAVE", raising=False)
    assert any("CORTES_CHAVE" in p for p in guarda.problemas())
