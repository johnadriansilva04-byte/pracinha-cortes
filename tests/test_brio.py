import brio


def setup_function():
    brio._estado.clear()


def test_reconhece_pedido_de_desafio():
    assert brio.pediu("me testa aí, quero ver meu brio")
    assert not brio.pediu("quero saber do método")


def test_primeira_rodada_manda_o_desafio():
    texto = brio.responder("u1")
    assert "Entra na água" in texto
    assert brio.ativo("u1")


def test_acerto_conta_ponto():
    brio.responder("u1")
    texto = brio.responder("u1", "é a sombra")
    assert "1 de 3" in texto


def test_tres_rodadas_fecham_com_veredito():
    brio.responder("u1")
    brio.responder("u1", "sombra")
    brio.responder("u1", "buraco")
    texto = brio.responder("u1", "pente")
    assert "Tem brio" in texto
    assert "burocracia" in texto
    assert not brio.ativo("u1")


def test_quem_erra_tudo_e_tosquinho():
    brio.responder("u2")
    brio.responder("u2", "não sei")
    brio.responder("u2", "não sei")
    texto = brio.responder("u2", "não sei")
    assert "0 de 3" in texto
    assert "tosquinho" in texto.lower() or "perdeu o brio" in texto.lower()
    assert not brio.ativo("u2")


def test_erro_revela_a_resposta_certa():
    brio.responder("u3")
    texto = brio.responder("u3", "não sei")
    assert "Sombra" in texto or "sombra" in texto


def test_veredito_oferece_o_curso_quando_configurado(monkeypatch):
    monkeypatch.setenv("HACKERS_LINK", "https://hackersdobem.org.br")
    brio.responder("u4")
    brio.responder("u4", "sombra")
    brio.responder("u4", "buraco")
    texto = brio.responder("u4", "pente")
    assert "hackersdobem.org.br" in texto


def test_veredito_sem_link_convida_para_a_burocracia(monkeypatch):
    monkeypatch.delenv("HACKERS_LINK", raising=False)
    brio.responder("u5")
    brio.responder("u5", "sombra")
    brio.responder("u5", "buraco")
    texto = brio.responder("u5", "pente")
    assert "burocracia" in texto
