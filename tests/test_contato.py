import contato


def test_cumprimento_puro_e_reconhecido():
    for texto in ("opa", "Oi", "bom dia", "e aí, tudo bem?", "salve", "Opa, tudo bem"):
        assert contato.saudacao(texto), texto


def test_mensagem_com_pedido_nao_e_so_cumprimento():
    for texto in ("oi, quero comprar o kit", "opa, quanto custa?", "bom dia, como faço pra contratar"):
        assert not contato.saudacao(texto), texto


def test_cumprimento_responde_como_gente_comum():
    resposta = contato.resposta_saudacao()
    assert "como posso ajudar" in resposta.lower()
    assert "pracinha" not in resposta.lower()
    assert "companheiro" not in resposta.lower()


def test_pergunta_quem_esta_falando():
    assert contato.pergunta_quem_e("quem é você?")
    assert contato.pergunta_quem_e("com quem estou falando")
    assert contato.pergunta_quem_e("é o Pracinha?")
    assert not contato.pergunta_quem_e("quanto custa o kit")


def test_pergunta_se_e_bot():
    assert contato.pergunta_se_e_bot("você é um robô?")
    assert contato.pergunta_se_e_bot("isso é um bot?")
    assert not contato.pergunta_se_e_bot("bom dia")


def test_identidade_so_aparece_quando_perguntam():
    resposta = contato.resposta_identidade()
    assert "Pracinha" in resposta
    assert contato.pergunta_quem_e("quem é você")
