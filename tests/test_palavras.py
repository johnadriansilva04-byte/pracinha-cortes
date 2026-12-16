import palavras


def test_brio_tanto_faz_abre_o_brio():
    assert palavras.fluxo("brio") == "brio"
    assert palavras.fluxo("BRIOOOO") == "brio"
    assert palavras.fluxo("BRIO TANTO FAZ") == "brio"


def test_palavras_do_video_levam_ao_fluxo_certo():
    assert palavras.fluxo("segurança") == "seguranca"
    assert palavras.fluxo("quero", comentario=True) == "curso"
    assert palavras.fluxo("quero") is None
    assert palavras.fluxo("quero saber do manual") == "metodo"
    assert palavras.fluxo("curso") == "curso"
    assert palavras.fluxo("método") == "metodo"
    assert palavras.fluxo("pesquisa") == "pesquisa"


def test_conversa_comum_nao_abre_fluxo():
    assert palavras.fluxo("bom dia, tudo bem?") is None
    assert palavras.fluxo("qual é o seu nome") is None


def test_toda_palavra_tem_resposta_publica():
    for nome, _ in palavras.GATILHOS:
        assert nome in palavras.PUBLICO
