import json

import pagamento
import vendas


def test_detecta_intencao_de_compra():
    assert vendas.detecta_intencao("quanto custa o kit?")
    assert vendas.detecta_intencao("quero contratar a auditoria")


def test_pergunta_comum_nao_e_compra():
    assert not vendas.detecta_intencao("o que é eugenia burocrática?")


def test_sem_preco_configurado_nao_inventa_valor(monkeypatch):
    for chave in ("OFFER_KIT_PRECO", "OFFER_AUDITORIA_PRECO", "OFFER_BOT_PRECO"):
        monkeypatch.delenv(chave, raising=False)
    monkeypatch.setattr(pagamento, "preco", lambda: 0.0)
    bloco = vendas.bloco_oferta()
    assert "não invente preço" in bloco.lower()


def test_preco_do_manual_vem_da_cobranca(monkeypatch):
    monkeypatch.delenv("OFFER_KIT_PRECO", raising=False)
    monkeypatch.setenv("KIT_PRECO_VALOR", "49,99")
    assert "R$ 49,99" in vendas.bloco_oferta()


def test_com_preco_configurado_usa_o_valor(monkeypatch):
    monkeypatch.setenv("OFFER_KIT_PRECO", "R$ 47")
    bloco = vendas.bloco_oferta()
    assert "R$ 47" in bloco


def test_registrar_lead_grava_linha(tmp_path, monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    arquivo = tmp_path / "leads.jsonl"
    monkeypatch.setattr(vendas, "LEADS", arquivo)
    vendas.registrar_lead("instagram", "123", "quanto custa?", "intencao_compra")
    linha = json.loads(arquivo.read_text(encoding="utf-8").splitlines()[0])
    assert linha["contato"] == "123"
    assert linha["motivo"] == "intencao_compra"
