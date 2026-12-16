import asyncio
import json
from types import SimpleNamespace

import pytest

import app as app_module
import desafios
import palavras
import questao
import series
import video
from test_automacao import client  # noqa: F401  (fixture compartilhada)


@pytest.fixture(autouse=True)
def desafios_limpos(monkeypatch):
    monkeypatch.setattr(desafios, "_MEMORIA", {})
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)


def test_reconhece_pedido_de_citacao_e_contestacao():
    assert desafios.pediu_citacao("pode me citar no próximo vídeo?")
    assert desafios.pediu_citacao("quero aparecer, fala meu nome")
    assert desafios.contestou("cadê a fonte disso?")
    assert desafios.contestou("isso está errado, discordo")
    assert not desafios.pediu_citacao("adorei o vídeo")
    assert not desafios.contestou("bom dia, tudo bem?")


def test_registrar_nao_duplica_e_marca_usado():
    assert desafios.registrar("joao", "isso está errado, cadê a fonte?")
    assert desafios.registrar("joao", "isso está errado, cadê a fonte?") is None
    assert len(desafios.pendentes()) == 1

    primeiro = desafios.proximo()
    desafios.marcar_usado(primeiro["id"], "https://video.test/1.mp4")
    assert desafios.pendentes() == []
    resumo = desafios.resumo()
    assert resumo["total"] == 1 and resumo["usados"][0]["status"] == "usado"


def test_comentario_que_desafia_entra_na_fila(monkeypatch):
    async def sem_resposta(*a, **k):
        return None

    async def resposta(texto, **k):
        return "anotado"

    monkeypatch.setattr(app_module, "reply_to_comment", sem_resposta)
    monkeypatch.setattr(app_module, "generate_reply", resposta)

    asyncio.run(
        app_module._handle_comment(
            {"id": "c1", "text": "tá errado, cadê a fonte?", "from": {"username": "maria"}}
        )
    )
    assert [d["autor"] for d in desafios.pendentes()] == ["maria"]


def test_replica_cita_o_nome_e_vai_atras_da_fonte(monkeypatch, tmp_path):
    desafios.registrar("joao", "o Pracinha inventou isso, cadê a fonte?", serie="guerra")

    class Modelo:
        async def create(self, **kwargs):
            corpo = {
                "salve": "Salve, joao, você disse que eu inventei.",
                "pergunta": "Você disse que eu inventei o número.",
                "fato": "O documento de 1944 registra 25 mil mortos.",
                "fonte": "Cinejornal do DIP, 1944.",
                "convite": "Se eu errei, comenta o link: eu leio e respondo.",
                "legenda": "@joao me contestou. Fui atrás da fonte.",
            }
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(corpo)))])

    cliente_falso = (SimpleNamespace(chat=SimpleNamespace(completions=Modelo())), "modelo-teste")
    monkeypatch.setattr(questao.brain, "_client", lambda: cliente_falso)
    async def sem_material(*a, **k):
        return ""

    monkeypatch.setattr(questao, "_material", sem_material)
    def grava_falso(dados, destino, *a, **k):
        destino.write_bytes(b"mp4")

    monkeypatch.setattr(video, "montar_replica", grava_falso)
    monkeypatch.setattr(questao, "_subir", lambda *a, **k: "https://video.test/replica.mp4")
    monkeypatch.setattr(questao.posts, "publicados", lambda: [])
    monkeypatch.setattr(questao.posts, "agendar", lambda url, legenda, **k: {"url": url, "legenda": legenda, "quando": k.get("quando")})
    monkeypatch.setattr(questao.posts, "proximo_horario_livre", lambda: "2026-12-16T20:00:00")

    resultado = asyncio.run(questao.do_replica())

    assert resultado["desafio"]["autor"] == "joao"
    assert "@joao" in resultado["post"]["legenda"]
    assert resultado["post"]["url"].endswith("replica.mp4")
    assert desafios.pendentes() == []


def test_replica_sem_desafio_nao_gera_nada():
    assert asyncio.run(questao.do_replica()) is None


def test_abertura_do_video_tem_saudacao_identificacao_e_assunto():
    cenas = video.roteiro(
        {"gancho": "O celular vai te delatar.", "pergunta": "P?", "fato": "F.", "dica": "D."}, 1, serie="cinema"
    )
    assert cenas[0][0] == "Boa madrugada"
    assert cenas[0][1] == "Aqui é o Pracinha. O celular vai te delatar."


def test_grade_mostra_todos_os_horarios():
    texto = series.resposta_horarios()
    for ficha in series.grade():
        assert ficha["horario"].replace(":00", "h") in texto
    assert "padrão é real" in texto


def test_quer_saber_da_grade():
    assert palavras.quer_saber_da_grade("que horas você posta?")
    assert palavras.quer_saber_da_grade("qual a grade do perfil")
    assert not palavras.quer_saber_da_grade("quanto custa o manual?")


def test_intervalo_comercial_tem_horario_fixo_e_link(monkeypatch, tmp_path):
    import comercial
    import posts

    monkeypatch.setenv("OFFER_KIT_LINK", "https://pagar.test/kit")
    monkeypatch.setattr(posts, "ARQUIVO", tmp_path / "posts.jsonl")
    monkeypatch.setattr(posts, "PUBLICADOS", tmp_path / "publicados.jsonl")
    monkeypatch.setattr(questao, "_card", lambda *a, **k: b"png")
    monkeypatch.setattr(questao, "_subir", lambda *a, **k: "https://img.test/c.png")
    monkeypatch.setattr(questao, "_memoria", lambda: {})
    monkeypatch.setattr(questao, "_guardar_memoria", lambda dados: None)

    assert comercial.HORARIOS == ("12:00",)
    # peça de VPN com link do kit seria mentira: cada item leva o seu próprio link
    texto = comercial.legenda(comercial.peca(0))
    assert "https://pagar.test/kit" not in texto
    monkeypatch.setenv("OFFER_KIT_LINK", "https://pagar.test/kit")
    do_kit = comercial.legenda(comercial.peca(1))
    assert "https://pagar.test/kit" in do_kit
    assert "Intervalo comercial" in do_kit

    pronto = comercial.do_comercial("08:00", quando="2026-12-16T08:00:00")
    assert pronto and pronto["post"]["serie"] == "comercial"


def test_grade_anuncia_o_comercial():
    assert "Comercial fixo às 08h" in series.resposta_horarios()


def test_artigos_do_autor_sao_a_fonte_primaria(monkeypatch):
    import artigos
    import pesquisador

    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)

    titulos = [a["titulo"] for a in artigos.listar()]
    assert any("eugenia burocrática" in t for t in titulos)

    escolhido = artigos.para_tema("eugenia burocrática no Brasil")
    assert "eugenia" in escolhido[0]["titulo"].lower()
    bloco = artigos.contexto("eugenia burocrática")
    assert bloco.startswith("OBRA DO AUTOR")
    assert "zenodo.org" in bloco

    monkeypatch.setattr(pesquisador, "fontes", lambda tema: [])
    contexto = pesquisador.contexto("eugenia burocrática", validade=0)
    assert contexto.startswith("OBRA DO AUTOR")


def test_metodo_tem_onze_comandos_em_botoes():
    import metodo

    assert metodo.total() == 11
    for indice in range(metodo.paginas()):
        texto, botoes = metodo.pagina(indice)
        assert len(botoes) <= 3
        assert all(len(titulo) <= 20 for titulo, _ in botoes)
    texto, botoes = metodo.resposta(4)
    assert "Comando 4" in texto
    assert len(botoes) <= 3


def test_comercial_cita_o_metodo_e_a_soberania():
    import comercial

    texto = comercial.legenda(comercial.peca(1))
    assert "pesquisa automatizada" in texto
    assert "um Pracinha assim" in texto
    assert "Soberania intelectual" in texto
