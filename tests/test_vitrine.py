import vitrine


def test_plano_cobre_o_video_inteiro_em_cortes_curtos():
    plano = vitrine.plano(225)
    assert sum(c["segundos"] for c in plano) == 225
    assert all(c["segundos"] in (15, 30) for c in plano)
    assert [c["segundos"] for c in plano[:4]] == [30, 15, 30, 15]


def test_video_curto_nao_gera_corte_de_menos_de_15s():
    assert vitrine.plano(40) == [{"inicio": 0.0, "segundos": 30}]
    assert vitrine.plano(10) == []


def test_chamada_entrega_a_palavra(monkeypatch):
    monkeypatch.setenv("VITRINE_PALAVRA", "achadinho")
    assert "ACHADINHO" in vitrine.chamada()


def test_roteiro_de_30s_tem_a_entrada_e_a_saida(monkeypatch):
    monkeypatch.setattr(vitrine, "LOJA_PADRAO", "")
    texto = vitrine.roteiro(30)
    assert texto.startswith("Salve")
    assert "Pracinha" in texto
    assert vitrine.palavra() in texto
    assert "o que você ach" in texto


def test_roteiro_de_15s_entrega_a_palavra_do_mesmo_jeito(monkeypatch):
    monkeypatch.setattr(vitrine, "LOJA_PADRAO", "")
    texto = vitrine.roteiro(15)
    assert vitrine.palavra() in texto
    assert texto.startswith("Salve")
    assert "Pracinha" in texto


def test_capa_e_png_de_retrato():
    dados = vitrine.capa("BLUSA")
    assert dados.startswith(b"\x89PNG")
    from PIL import Image
    import io

    assert Image.open(io.BytesIO(dados)).size == (720, 1280)


def test_legenda_nao_carrega_link_e_nao_cita_preco(monkeypatch):
    monkeypatch.setenv("VITRINE_LINK", "https://s.shopee.com.br/exemplo")
    texto = vitrine.legenda("blusa")
    # link só no direct: a legenda pede a palavra, o aviso de afiliado vai junto do link
    assert "https://s.shopee.com.br/exemplo" not in texto
    assert "R$" not in texto
    assert vitrine.palavra("blusa") in texto


def test_varias_vitrines_escolhem_pela_categoria(monkeypatch):
    import json

    monkeypatch.setenv(
        "VITRINE_JSON",
        json.dumps(
            [
                {"nome": "moda", "palavra": "blusa", "link": "https://s.shopee.com.br/moda",
                 "categorias": ["blusa", "vestido"]},
                {"nome": "casa", "palavra": "casa", "link": "https://s.shopee.com.br/casa",
                 "categorias": ["casa", "cozinha"]},
            ]
        ),
    )
    assert vitrine.link("blusa") == "https://s.shopee.com.br/moda"
    assert vitrine.palavra("cozinha") == "CASA"
    assert "CASA" in vitrine.chamada(0, "casa")
    assert vitrine.escolher("bicicleta")["nome"] == "moda"
    assert "https://s.shopee.com.br/casa" not in vitrine.legenda("casa")
    assert any("https://s.shopee.com.br/casa" in str(b) for linha in vitrine.botoes("casa") for b in linha)


def test_vitrine_json_quebrado_nao_derruba_o_bot(monkeypatch):
    monkeypatch.setenv("VITRINE_JSON", "{isso não é json")
    monkeypatch.setenv("VITRINE_PALAVRA", "achadinho")
    assert len(vitrine.vitrines()) == 1
    assert vitrine.palavra() == "ACHADINHO"


def test_direct_manda_botao_e_nao_link_solto(monkeypatch):
    monkeypatch.setenv("VITRINE_LINK", "https://collshp.com/pracinhafeb?view=storefront")
    texto = vitrine.resposta()
    assert "http" not in texto
    assert "botão" in texto
    assert "garimpeiro" in texto
    assert "Link de afiliado" in texto
    assert vitrine.botoes() == [("Ver a vitrine", "https://collshp.com/pracinhafeb?view=storefront")]


def test_sem_link_nao_manda_botao_vazio(monkeypatch):
    monkeypatch.delenv("VITRINE_LINK", raising=False)
    monkeypatch.delenv("VITRINE_JSON", raising=False)
    monkeypatch.setattr(vitrine, "LOJA_PADRAO", "")
    assert vitrine.botoes() == []


def test_sem_link_o_direct_nao_promete_o_que_nao_tem(monkeypatch):
    monkeypatch.delenv("VITRINE_LINK", raising=False)
    monkeypatch.delenv("VITRINE_JSON", raising=False)
    monkeypatch.setattr(vitrine, "LOJA_PADRAO", "")
    texto = vitrine.resposta()
    assert "http" not in texto
    assert "me chama" in texto.lower() or "me chama" in texto.lower()


def test_a_ideia_do_doutor_vira_um_pedaco_por_corte():
    ideia = "Mostro a blusa branca. Depois a calça jeans. Fecho com o vestido."
    assert vitrine.frases(ideia) == ["Mostro a blusa branca.", "Depois a calça jeans.", "Fecho com o vestido."]
    assert "calça jeans" in vitrine.roteiro(15, 1, "blusa", ideia)
    assert "vestido" in vitrine.roteiro(30, 5, "blusa", ideia)
    assert "Fecho com o vestido." in vitrine.legenda("blusa", ideia, 2)


def test_sem_ideia_o_pracinha_fala_sozinho():
    texto = vitrine.roteiro(30, 0, "blusa")
    assert texto.startswith("Salve")
    assert vitrine.CORPO in texto
    assert vitrine.frases("") == []


def test_entrada_e_saida_sao_sempre_as_mesmas(monkeypatch):
    monkeypatch.setattr(vitrine, "LOJA_PADRAO", "")
    for indice in range(6):
        texto = vitrine.roteiro(30, indice, "blusa", "Mostro a blusa.")
        assert "Pracinha" in texto
        assert texto.startswith("Salve")
        assert "VITRINE" in texto
        assert texto.count("Pracinha") <= 2  # saudação e bordão, não um festival


def test_ultimo_corte_chama_para_comprar(monkeypatch):
    monkeypatch.setattr(vitrine, "LOJA_PADRAO", "")
    texto = vitrine.roteiro(30, 0, "blusa", "Mostro a blusa.", venda=True)
    assert "comprar" in texto or "levar" in texto
    assert "o que você ach" not in texto


def test_legenda_nao_leva_link_da_loja():
    texto = vitrine.legenda("", "", 0, venda=True)
    assert "collshp.com" not in texto
    assert "http" not in texto
    assert vitrine.palavra() in texto


def test_roteiro_cobre_o_video_inteiro():
    curto = vitrine.roteiro(15, 0, "", "", venda=True)
    longo = vitrine.roteiro(60, 0, "", "", venda=True)
    assert len(longo.split()) > len(curto.split()) * 3
    assert longo.count("Salve") == 1
