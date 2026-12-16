import json

import inscricao
import vendas


def test_reconhece_quem_quer_entrar_na_lista():
    assert inscricao.quer_entrar("quero me inscrever na lista")
    assert inscricao.quer_entrar("me cadastra aí pra receber os posts")
    assert not inscricao.quer_entrar("quanto custa o manual?")


def test_sem_telefone_o_bot_pede_os_dados_e_nao_grava(tmp_path, monkeypatch):
    arquivo = tmp_path / "leads.jsonl"
    monkeypatch.setattr(vendas, "LEADS", arquivo)

    recado = inscricao.guardar("instagram", "abc", "quero receber os posts")

    assert "WhatsApp com DDD" in recado
    assert not arquivo.exists()


def test_com_nome_e_telefone_a_inscricao_vai_para_o_supabase(tmp_path, monkeypatch):
    arquivo = tmp_path / "leads.jsonl"
    monkeypatch.setattr(vendas, "LEADS", arquivo)

    recado = inscricao.guardar("instagram", "abc", "José da Silva, 48 99999-1234, quero o manual")

    assert "entrou na lista" in recado
    assert "José" in recado
    linha = json.loads(arquivo.read_text(encoding="utf-8").splitlines()[-1])
    assert linha["motivo"] == "inscricao"
    assert linha["whatsapp"] == "48999991234"
    assert linha["contato"] == "abc"


def test_telefone_com_parenteses_e_espacos_tambem_entra(tmp_path, monkeypatch):
    arquivo = tmp_path / "leads.jsonl"
    monkeypatch.setattr(vendas, "LEADS", arquivo)

    inscricao.guardar("whatsapp", "5511", "Maria, (11) 98888-7777")

    linha = json.loads(arquivo.read_text(encoding="utf-8").splitlines()[-1])
    assert linha["whatsapp"] == "11988887777"


def test_o_preco_do_kit_vem_da_variavel_que_ja_existe(monkeypatch):
    monkeypatch.setenv("KIT_PRECO_VALOR", "49,99")
    monkeypatch.setenv("MANUAL_LINK", "https://exemplo.test/manual")
    texto = vendas.ofertas()
    assert "R$ 49,99" in texto
    assert "https://exemplo.test/manual" in texto
    assert texto.count("- ") == 1


def test_sem_preco_configurado_o_chat_nao_inventa_valor(monkeypatch):
    monkeypatch.setenv("KIT_PRECO_VALOR", "0")
    assert vendas.ofertas() == ""
    assert "não tem preço autorizado" in vendas.bloco_oferta()
