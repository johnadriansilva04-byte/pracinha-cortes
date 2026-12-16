import assunto
import brio
import comercial
import pagamento
import series
import vendas


def test_uma_mensagem_um_assunto():
    assert assunto.classificar("quero testar o brio") == ("brio", "novo")
    assert assunto.classificar("quanto custa o kit?") == ("venda", "OFFER_KIT")
    assert assunto.classificar("quanto custa a auditoria") == ("venda", "OFFER_AUDITORIA")
    assert assunto.classificar("quero receber os posts")[0] == "inscricao"
    assert assunto.classificar("quero falar com o doutor")[0] == "pessoa"
    assert assunto.classificar("oi, tudo bem?")[0] == "saudacao"


def test_palavra_da_serie_abre_a_serie_e_nao_a_venda():
    assert assunto.classificar("trincheira") == ("serie", "guerra")
    assert assunto.classificar("o que é eugenia?") == ("serie", "eugenia")


def test_no_meio_do_teste_do_brio_nada_mais_entra():
    sender = "curioso"
    brio.responder(sender, None)
    # "futuro" é resposta do desafio e também palavra da série questao: o teste vence
    assert assunto.classificar("futuro", sender=sender) == ("brio", "ativo")
    brio.encerrar(sender)


def test_me_testa_e_do_brio_nao_da_seguranca():
    assert assunto.classificar("me testa aí")[0] == "brio"


def test_pergunta_de_gente_vence_a_venda():
    assert assunto.classificar("quero falar com o doutor sobre o manual")[0] == "pessoa"


def test_auditoria_nao_ganha_link_de_pagamento_do_kit():
    assert vendas.item_para_link("quanto custa a auditoria") == ""
    assert vendas.item_para_link("quanto custa o kit?") == "OFFER_KIT"


def test_item_sem_preco_nao_entra_na_lista(monkeypatch):
    monkeypatch.setattr(pagamento, "preco", lambda: 0.0)
    for chave in ("OFFER_KIT_PRECO", "OFFER_AUDITORIA_PRECO", "OFFER_BOT_PRECO", "MANUAL_LINK", "OFFER_KIT_LINK"):
        monkeypatch.delenv(chave, raising=False)
    assert vendas.ofertas() == ""
    assert not vendas.pronta("OFFER_AUDITORIA")


def test_peca_comercial_nao_herda_o_link_do_kit(monkeypatch):
    monkeypatch.setenv("OFFER_KIT_LINK", "https://checkout.test/kit")
    monkeypatch.delenv("OFFER_VPN_LINK", raising=False)
    texto = comercial.legenda(comercial.peca(0))
    assert "checkout.test/kit" not in texto


def test_peca_comercial_sem_oferta_pronta_cai_no_kit(monkeypatch):
    monkeypatch.setattr(pagamento, "preco", lambda: 49.99)
    assert comercial.peca(1)["chave"] == "OFFER_KIT"


def test_serie_usa_o_preco_do_checkout(monkeypatch):
    monkeypatch.setenv("KIT_PRECO_VALOR", "37")
    texto = series.oferta("guerra", "https://exemplo.test/manual")
    assert "R$ 37,00" in texto
    assert "49,99" not in texto


def test_serie_sem_preco_nao_cita_valor(monkeypatch):
    monkeypatch.setattr(pagamento, "preco", lambda: 0.0)
    texto = series.oferta("guerra", "")
    assert "R$" not in texto
