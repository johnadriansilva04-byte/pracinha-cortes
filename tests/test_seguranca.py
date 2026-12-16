import seguranca


def test_reconhece_pedido_de_raio_x():
    assert seguranca.pediu("quero o raio-x de segurança")
    assert seguranca.pediu("me testa aí")
    assert not seguranca.pediu("quanto custa o kit")


def test_quem_comenta_quero_recebe_o_link():
    assert seguranca.pediu_link("QUERO")
    assert seguranca.pediu_link("quero o link")
    assert seguranca.pediu_link("manda o link do curso")
    assert seguranca.pediu_link("isso é o hackers do bem?")


def test_pedido_de_compra_nao_e_pedido_de_curso():
    assert not seguranca.pediu_link("quero comprar o kit")
    assert not seguranca.pediu_link("quanto custa a auditoria")


def test_leitura_de_sim_e_nao():
    assert seguranca.resposta_sim_nao("sim") is True
    assert seguranca.resposta_sim_nao("Sim, uso") is True
    assert seguranca.resposta_sim_nao("não") is False
    assert seguranca.resposta_sim_nao("nunca") is False
    assert seguranca.resposta_sim_nao("sei lá") is None
    assert seguranca.resposta_sim_nao("quanto custa") is None


def test_sortear_nao_repete_a_mesma_pergunta():
    primeira = seguranca.sortear("u1")
    segunda = seguranca.sortear("u1")
    assert primeira["id"] != segunda["id"]


def test_risco_depende_da_pergunta():
    senha = seguranca.por_id("senha_repetida")
    dois_fatores = seguranca.por_id("sem_2fa")
    assert seguranca.risco(senha, True) is True
    assert seguranca.risco(senha, False) is False
    assert seguranca.risco(dois_fatores, False) is True
    assert seguranca.risco(dois_fatores, True) is False


def test_explicacao_traz_o_convite_do_curso(monkeypatch):
    monkeypatch.setenv("HACKERS_LINK", "https://hackersdobem.org.br")
    texto = seguranca.explicacao(seguranca.por_id("senha_repetida"), True)
    assert "hackersdobem.org.br" in texto
