"""O roteirista: o dossiê do pesquisador vira fala completa, e o worker entrega o dossiê."""

from pathlib import Path

import cinema
import coleta
import roteirista


BOM = (
    "Em 1938 o caminhão do INCE parava na escola com o projetor. "
    "A criançada via a aranha na tela antes de ver a aranha de verdade, "
    "e a lição entrava pelo olho, sem livro e sem quadro negro na sala. "
    "O filme era a aula que o Estado não tinha dinheiro para dar, "
    "feita por um instituto público e levada de cidade em cidade pelo país. "
    "O documento da época mostra a sessão registrada em ata, com data e assinatura. "
    "Se o país filmava a própria ciência, quem decide hoje o que o povo aprende?"
)


def test_texto_completo_passa():
    assert roteirista.validar(BOM, 42) == []


def test_curto_demais_nao_passa():
    problemas = roteirista.validar("Em 1938 o INCE levava filmes.", 45)
    assert any("curto demais" in p for p in problemas)


def test_sem_numero_nao_passa():
    texto = (
        "O caminhão do INCE parava na porta da escola com o projetor e a criançada "
        "via a aranha na tela antes de ver a aranha de verdade. O filme era a aula "
        "que o Estado não dava. Quem decide o que o país aprende? Responde aqui embaixo."
    )
    problemas = roteirista.validar(texto, 30)
    assert any("sem número" in p for p in problemas)


def test_sem_documento_nao_passa():
    texto = (
        "Em 1938 o caminhão parava na porta da escola com o projetor e a criançada "
        "via a aranha na tela antes de ver a aranha de verdade. Era a aula que o "
        "Estado não dava. Quem decide o que o país aprende? Responde aqui embaixo."
    )
    problemas = roteirista.validar(texto, 30)
    assert any("sem documento" in p for p in problemas)


def test_fecho_fraco_nao_passa():
    texto = BOM.replace("Se o país filmava a própria ciência, quem decide hoje o que o povo aprende?", "Acabou.")
    problemas = roteirista.validar(texto, 30)
    assert any("fecho" in p for p in problemas)


def test_sem_modelo_monta_com_os_fatos_do_dossie():
    dossie = cinema.dossie(cinema.FILMES[0], "cinema")
    pronto = roteirista.escrever(dossie, serie="cinema", segundos=45)

    assert pronto["origem"] == "reserva"
    assert pronto["fala"]
    assert "1938" in pronto["fala"]
    assert "INCE" in pronto["fala"]
    assert pronto["legenda"]


def test_dossie_do_cinema_leva_ano_e_instituicao():
    dossie = cinema.dossie(cinema.FILMES[0], "cinema")

    assert dossie["tema"].startswith("Aranhas")
    assert dossie["serie"] == "cinema"
    assert any("1938" in fato["fato"] for fato in dossie["fatos"])
    assert all(fato["fonte"] for fato in dossie["fatos"])


def test_worker_passa_o_dossie_para_a_narracao(monkeypatch):
    import worker_cortes

    filme = dict(cinema.FILMES[0])
    pedido = {
        "id": "abc123",
        "fonte": "cinema:modulo-19-aranhas-1938-ince-mudo",
        "serie": "cinema",
        "duracao": 45,
        "rotulo": filme["titulo"],
        "episodio": 1,
    }
    visto: dict = {}

    monkeypatch.setattr(worker_cortes.cinema, "filme_por_id", lambda serie, filme_id: filme)
    monkeypatch.setattr(worker_cortes.cinema, "dados_do_arquivo", lambda f: ("https://x.test/filme.mp4", 600.0))
    def cortar(origem, destino, *a, **k):
        Path(destino).write_bytes(b"bruto")
        return Path(destino)

    monkeypatch.setattr(coleta, "cortar_em_vertical", cortar)

    def narrar(f, corte, destino, segundos, fio="", fecho="", dossie=None):
        visto.update(dossie=dossie, segundos=segundos, fio=fio, fecho=fecho)
        Path(destino).write_bytes(b"narrado")
        return Path(destino)

    import editor

    monkeypatch.setattr(editor.narracao, "narrar", narrar)

    def aplicar(conteudo, serie, destino, titulo="", capa=None):
        Path(destino).write_bytes(b"final")
        return Path(destino)

    monkeypatch.setattr(editor.vinheta, "aplicar", aplicar)
    monkeypatch.setattr(worker_cortes.entrega, "subir", lambda dados, *a: "https://x.test/video.mp4")
    monkeypatch.setattr(worker_cortes.cortes, "concluir", lambda *a: visto.update(concluido=a))
    monkeypatch.setattr(worker_cortes.cinema, "marcar_episodio", lambda *a: None)

    resultado = worker_cortes._processar(pedido)

    assert resultado["ok"] is True
    assert visto["dossie"] == cinema.dossie(filme, "cinema")
    assert visto["dossie"]["fatos"]
    assert visto["segundos"] == 45
    assert visto["fio"] == cinema.fio("cinema", 1)
    assert visto["concluido"][1] == "https://x.test/video.mp4"
