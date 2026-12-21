"""Cada série pede uma palavra no post, e a palavra abre o fluxo que termina em venda."""

import app
import palavras
import posts
import series


def test_toda_serie_tem_palavra_propria():
    vistas = [series.palavra(nome) for nome in series.SERIES]

    assert all(vistas), vistas
    assert len(vistas) == len(set(vistas)), vistas


def test_legenda_de_qualquer_serie_pede_a_palavra():
    legenda = posts._com_rodape("Episódio 3 do arquivo.", "cinema")

    assert "Comenta a palavra ARQUIVO" in legenda
    assert legenda.startswith("Episódio 3 do arquivo.")


def test_palavra_no_comentario_abre_o_fluxo_da_serie():
    assert palavras.fluxo("TRINCHEIRA") == "serie:guerra"
    assert palavras.fluxo("quero ver o arquivo") == "serie:cinema"
    assert palavras.fluxo("bom dia, tudo bem?") is None


def test_fluxo_da_serie_entrega_conteudo_e_termina_na_oferta(monkeypatch):
    monkeypatch.delenv("OFFER_KIT_LINK", raising=False)

    texto, botoes, _ = app._primeira_da_serie("guerra")

    assert "TRINCHEIRA" in texto
    assert series.SERIES["guerra"]["bordao"] in texto
    assert "R$ 49,99" in texto
    assert [titulo for titulo, _ in botoes] == ["Guia grátis"]


def test_fluxo_da_serie_manda_botao_do_manual_quando_ha_link(monkeypatch):
    monkeypatch.setenv("OFFER_KIT_LINK", "https://exemplo/pagar")

    texto, botoes, _ = app._primeira_da_serie("social")

    assert ("Ver o manual", "https://exemplo/pagar") in botoes
    assert ("Guia grátis", "https://app.pracinha.online/guia/social.pdf") in botoes
    assert "https://exemplo/pagar" in texto


def test_resposta_publica_do_comentario_cobre_serie_e_fluxo_antigo():
    assert app._publico_do_fluxo("serie:cinema") == palavras.PUBLICO_DE_SERIE["cinema"]
    assert app._publico_do_fluxo("metodo") == palavras.PUBLICO["metodo"]
