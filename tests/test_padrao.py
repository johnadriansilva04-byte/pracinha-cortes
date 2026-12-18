import padrao

def test_padrao_ok():
    assert padrao.conferir({"pergunta": "Qual regra vai sair desta década?"}, "Comenta SIM", 30) == []

def test_sem_gancho_e_cta_duplo():
    p = padrao.conferir({}, "Comenta SIM. Comenta NÃO", 90)
    assert len(p) == 3
