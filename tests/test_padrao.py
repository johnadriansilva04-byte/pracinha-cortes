import padrao


def test_padrao_ok():
    assert padrao.conferir({"pergunta": "Qual regra vai sair desta década?"}, "Comenta SIM", 40) == []


def test_sem_gancho_e_cta_duplo():
    p = padrao.conferir({}, "Comenta SIM. Comenta NÃO", 90)
    assert len(p) == 3


def test_duracao_maior_e_o_padrao():
    # 25s era o vídeo curto que o dono reclamou; alvo agora é 35-50s
    assert padrao.conferir({"pergunta": "E aí?"}, "", 25)
    assert padrao.conferir({"pergunta": "E aí?"}, "", 42) == []


def test_gancho_sem_saudacao_e_com_numero():
    p = padrao.conferir(
        {"pergunta": "Aqui é o Pracinha. Hoje tem história.",
         "fato": "Morreram 100 milhões de pessoas."}, "", 40)
    assert any("saudação" in x for x in p)
    p = padrao.conferir(
        {"pergunta": "Uma guerra longa demais sempre termina em regra nova.",
         "fato": "Morreram 100 milhões de pessoas."}, "", 40)
    assert any("número" in x for x in p)
