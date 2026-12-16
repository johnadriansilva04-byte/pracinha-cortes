"""Emergência: ligar, publicar, desligar, reiniciar e apontar a chave quebrada."""

import pytest

import emergencia


@pytest.fixture
def ambiente(monkeypatch, tmp_path):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    monkeypatch.setattr(emergencia, "ARQUIVO", str(tmp_path / "emergencia.json"))
    monkeypatch.setenv("CONTATO_EMERGENCIA", "Maria, 48 99999-0000")
    return tmp_path


def test_aviso_tem_contato_pedido_de_ajuda_e_limite(ambiente):
    texto = emergencia.texto_emergencia()
    assert "Maria, 48 99999-0000" in texto
    assert "hipótese não verificada" in texto
    assert "cada informação" in texto
    assert "não acusa ninguém" in texto


def test_ligar_e_desligar_emergencia(ambiente, monkeypatch):
    monkeypatch.setattr(emergencia, "publicar_agora", lambda: {"post": {"id": "1"}})
    assert emergencia.ativo() is False
    emergencia.ativar("teste")
    assert emergencia.ativo() is True
    assert emergencia.deve_publicar() is True
    emergencia.marcar_aviso()
    assert emergencia.deve_publicar() is False
    emergencia.desativar()
    assert emergencia.ativo() is False


def test_diagnostico_aponta_as_quebradas(ambiente, monkeypatch):
    def ok():
        return True, "ok"

    def falta():
        return False, "faltando TOKEN"

    monkeypatch.setattr(emergencia, "CHAVES", (("Banco", ok), ("Zap", falta)))
    relatorio = emergencia.diagnostico()
    assert "Zap" in relatorio["quebradas"]
    assert "Banco" not in relatorio["quebradas"]
    assert any(i["detalhe"] == "faltando TOKEN" for i in relatorio["chaves"])


def test_reiniciar_chama_os_resets(ambiente, monkeypatch):
    limpos = []
    monkeypatch.setattr(emergencia, "_RESETS", {"gerações": lambda: limpos.append("gerações")})
    monkeypatch.setattr(emergencia, "CHAVES", ())
    resultado = emergencia.reiniciar()
    assert limpos == ["gerações"]
    assert "gerações" in resultado["reiniciados"]


def test_painel_tem_o_botao_de_emergencia():
    import painel

    html = painel.pagina()
    assert "LIGAR EMERGÊNCIA E PUBLICAR" in html
    assert "testar chaves" in html
    assert "reiniciar sistema" in html


def test_servico_de_cortes_e_opcional_e_nao_entra_como_quebrado(ambiente):
    relatorio = emergencia.diagnostico(com_rede=False)
    cortes = next(i for i in relatorio["chaves"] if i["nome"] == "Serviço de cortes")
    assert cortes["opcional"] is True
    assert "Serviço de cortes" not in relatorio["quebradas"]
