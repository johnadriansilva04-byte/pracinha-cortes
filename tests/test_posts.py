import asyncio

from alerta import _texto as alerta_texto_do_app
import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import app as app_module
import posts
import questao
import series


@pytest.fixture
def fila(tmp_path, monkeypatch):
    monkeypatch.setattr(posts, "ARQUIVO", tmp_path / "posts.jsonl")
    monkeypatch.setenv("POST_HORARIOS", "08:00,12:00,19:00")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    return tmp_path / "posts.jsonl"


def test_fila_vive_no_supabase(fila, monkeypatch):
    """O disco do container é apagado a cada deploy: a fila tem que estar no cofre."""
    monkeypatch.setenv("SUPABASE_URL", "https://projeto.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "chave")
    guardado = {}

    class Resposta:
        status_code = 200

        @staticmethod
        def json():
            return guardado.get("itens", [])

    def fake_post(url, **kwargs):
        assert url.endswith("/storage/v1/object/docs/fila-posts.json")
        guardado["itens"] = json.loads(kwargs["content"].decode())
        return Resposta()

    def fake_get(url, **kwargs):
        return Resposta()

    monkeypatch.setattr(posts.httpx, "post", fake_post)
    monkeypatch.setattr(posts.httpx, "get", fake_get)

    item = posts.agendar("https://x.test/f.png", "no cofre", "2030-01-01T08:00:00-03:00")
    assert guardado["itens"][0]["id"] == item["id"]
    assert posts.por_id(item["id"])["legenda"] == "no cofre"


def test_agendar_com_horario_explicito(fila):
    item = posts.agendar("https://x.test/f.png", "ola", "2030-01-01T08:00:00-03:00")
    assert item["status"] == "fila"
    assert item["quando"] == "2030-01-01T08:00:00-03:00"
    assert posts.por_id(item["id"])["legenda"] == "ola"


def test_sem_horario_pega_proximo_slot(fila):
    item = posts.agendar("https://x.test/f.png", "ola")
    assert item["quando"] is not None
    quando = datetime.fromisoformat(item["quando"])
    assert quando.hour in {8, 12, 19}
    assert quando.tzinfo is not None


def test_slots_nao_se_repetem(fila):
    primeiro = posts.agendar("https://x.test/1.png", "um")
    segundo = posts.agendar("https://x.test/2.png", "dois")
    assert primeiro["quando"] != segundo["quando"]


def test_pendentes_so_depois_da_hora(fila):
    passado = (datetime.now(posts.FUSO) - timedelta(hours=1)).isoformat(timespec="seconds")
    futuro = (datetime.now(posts.FUSO) + timedelta(days=2)).isoformat(timespec="seconds")
    posts.agendar("https://x.test/a.png", "agora", passado)
    posts.agendar("https://x.test/b.png", "depois", futuro)
    assert len(posts.pendentes()) == 1


def test_status_e_ciclo_de_vida(fila):
    item = posts.agendar("https://x.test/f.png", "ola", "2030-01-01T08:00:00-03:00")
    posts.cancelar(item["id"])
    assert posts.por_id(item["id"])["status"] == "cancelado"
    assert posts.excluir(item["id"]) is True
    assert posts.por_id(item["id"]) is None


def test_publicado_sai_da_fila_e_vai_para_o_historico(fila):
    item = posts.agendar("https://x.test/f.png", "ola", "2030-01-01T08:00:00-03:00")
    posts.marcar_publicado(item["id"])
    assert posts.fila() == []
    assert posts.pendentes() == []
    assert [i["id"] for i in posts.publicados()] == [item["id"]]
    assert posts.por_id(item["id"])["status"] == "publicado"
    assert [i["id"] for i in posts.listar()] == [item["id"]]


def test_publicado_nao_entra_na_fila_de_novo(fila):
    item = posts.agendar("https://x.test/f.png", "ola", "2030-01-01T08:00:00-03:00")
    posts.marcar_publicado(item["id"])
    with pytest.raises(ValueError, match="já foi publicado"):
        posts.agendar("https://x.test/f.png", "de novo", "2030-01-02T08:00:00-03:00")


def test_mesma_imagem_nao_entra_duas_vezes(fila):
    posts.agendar("https://x.test/f.png", "ola", "2030-01-01T08:00:00-03:00")
    with pytest.raises(ValueError, match="já está na fila"):
        posts.agendar("https://x.test/f.png", "de novo", "2030-01-02T08:00:00-03:00")


def test_horario_de_post_publicado_segue_ocupado(fila):
    item = posts.agendar("https://x.test/f.png", "ola", "2030-01-01T08:00:00-03:00")
    posts.marcar_publicado(item["id"])
    assert "2030-01-01T08:00:00-03:00" in posts._ocupados()


def test_reordenar_volta_para_fila(fila):
    item = posts.agendar("https://x.test/f.png", "ola", "2030-01-01T08:00:00-03:00")
    posts.marcar_erro(item["id"], "recusado 400")
    novo = posts.reordenar(item["id"])
    assert novo is not None
    atual = posts.por_id(item["id"])
    assert atual["status"] == "fila"
    assert atual["quando"] == novo
    assert atual["erro"] == ""


def test_publicar_post_faz_dois_passos(monkeypatch, fila):
    chamadas = []

    class Resp:
        status_code = 200
        headers = {"content-type": "application/json"}
        text = '{"id": "container-1"}'
        def json(self):
            return {"id": "container-1"}

    class Estado(Resp):
        text = '{"status_code": "FINISHED"}'
        def json(self):
            return {"status_code": "FINISHED"}

    async def fake_post(url, **kw):
        chamadas.append(url)
        return Resp()

    async def fake_get(url, **kw):
        chamadas.append(url + "?status")
        return Estado()

    monkeypatch.setattr(app_module._http, "post", fake_post)
    monkeypatch.setattr(app_module._http, "get", fake_get)
    monkeypatch.setenv("IG_ID", "123")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "ig-token")
    media = asyncio.run(app_module._publicar_post({"imagem": "https://x.test/f.png", "legenda": "oi"}))
    assert media == "container-1"
    assert chamadas[0].endswith("/123/media")
    assert any(c.endswith("?status") for c in chamadas)
    assert chamadas[-1].endswith("/123/media_publish")


def test_processar_posts_publica_vencidos(monkeypatch, fila):
    passado = (datetime.now(posts.FUSO) - timedelta(hours=1)).isoformat(timespec="seconds")
    item = posts.agendar("https://x.test/f.png", "ola", passado)
    monkeypatch.setenv("DRY_RUN", "1")
    asyncio.run(app_module._processar_posts())
    assert posts.por_id(item["id"])["status"] == "publicado"


@pytest.fixture
def client_posts(monkeypatch, tmp_path):
    monkeypatch.setenv("META_VERIFY_TOKEN", "tok")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "ig-token")
    monkeypatch.setenv("IG_ID", "17841400000000000")
    monkeypatch.setenv("PAINEL_SENHA", "segredo")
    monkeypatch.setenv("POST_HORARIOS", "08:00,12:00,19:00")
    monkeypatch.setattr(posts, "ARQUIVO", tmp_path / "posts.jsonl")
    monkeypatch.setattr(app_module, "ESPERANDO_ARQUIVO", tmp_path / "esperando.json")
    return TestClient(app_module.app)


def test_painel_posts_exige_login(client_posts):
    r = client_posts.post("/painel/posts", json={"imagem": "https://x.test/f.png", "legenda": "oi"})
    assert r.status_code == 403


def test_painel_posts_cria_na_fila(client_posts):
    r = client_posts.post(
        "/painel/posts?chave=segredo",
        json={"imagem": "https://x.test/f.png", "legenda": "post de teste"},
    )
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["ok"] is True
    assert corpo["post"]["status"] == "fila"


def test_painel_posts_rejeita_imagem_ruim(client_posts):
    r = client_posts.post(
        "/painel/posts?chave=segredo",
        json={"imagem": "arquivo.png", "legenda": "oi"},
    )
    assert r.json()["ok"] is False


def test_painel_posts_acao_cancelar(client_posts):
    criado = client_posts.post(
        "/painel/posts?chave=segredo",
        json={"imagem": "https://x.test/f.png", "legenda": "oi"},
    ).json()["post"]
    r = client_posts.post(
        "/painel/posts/acao?chave=segredo",
        json={"id": criado["id"], "acao": "cancelar"},
    )
    assert r.json()["ok"] is True
    assert posts.por_id(criado["id"])["status"] == "cancelado"


def test_tique_posts_exige_chave_quando_configurada(client_posts, monkeypatch):
    monkeypatch.setenv("POSTS_SEGREDO", "tique-segredo")
    assert client_posts.get("/tique/posts").status_code == 403
    assert client_posts.get("/tique/posts?chave=errada").status_code == 403
    assert client_posts.get("/tique/posts?chave=tique-segredo").status_code == 200


def test_tique_posts_com_segredo_so_publica_o_que_venceu(client_posts, monkeypatch):
    """Com segredo certo, o tique só publica post cuja hora já passou."""
    monkeypatch.setenv("POSTS_SEGREDO", "s" * 24)
    resposta = client_posts.get("/tique/posts?chave=" + "s" * 24)
    assert resposta.status_code == 200
    assert resposta.json()["pendentes"] == 0


def test_dados_posts_na_painel(client_posts):
    client_posts.post(
        "/painel/posts?chave=segredo",
        json={"imagem": "https://x.test/f.png", "legenda": "oi"},
    )
    r = client_posts.get("/painel/dados?tipo=posts&chave=segredo")
    corpo = r.json()
    assert len(corpo["posts"]) == 1
    assert corpo["horarios"] == ["08:00", "12:00", "19:00"]
    assert corpo["proximo"]


def test_reservar_tira_post_da_pendencia(fila):
    item = posts.agendar("https://x.test/f.png", "ola", "2030-01-01T08:00:00-03:00")
    assert posts.reservar(item["id"]) is True
    assert posts.por_id(item["id"])["status"] == "publicando"
    assert posts.por_id(item["id"])["reservado_em"]
    assert posts.pendentes() == []


def test_publicando_velho_volta_para_pendentes(fila):
    passado = (datetime.now(posts.FUSO) - timedelta(hours=1)).isoformat(timespec="seconds")
    item = posts.agendar("https://x.test/f.png", "ola", passado)
    posts.reservar(item["id"])
    assert posts.pendentes() == []
    velho = (datetime.now(posts.FUSO) - timedelta(minutes=20)).isoformat(timespec="seconds")
    posts._atualizar(item["id"], reservado_em=velho)
    assert [p["id"] for p in posts.pendentes()] == [item["id"]]


def test_processar_posts_nao_republica_reservado(monkeypatch, fila):
    passado = (datetime.now(posts.FUSO) - timedelta(hours=1)).isoformat(timespec="seconds")
    item = posts.agendar("https://x.test/f.png", "ola", passado)
    posts.reservar(item["id"])
    monkeypatch.setenv("DRY_RUN", "1")
    asyncio.run(app_module._processar_posts())
    assert posts.por_id(item["id"])["status"] == "publicando"


def test_publica_no_instagram_e_na_pagina(monkeypatch, fila):
    passado = (datetime.now(posts.FUSO) - timedelta(hours=1)).isoformat(timespec="seconds")
    item = posts.agendar("https://x.test/f.png", "nas duas", passado)
    chamadas = []

    async def fake_ig(_item):
        chamadas.append("instagram")
        return "ig-1"

    async def fake_pagina(_item):
        chamadas.append("pagina")
        return "fb-1"

    monkeypatch.setattr(app_module, "_publicar_post", fake_ig)
    monkeypatch.setattr(app_module, "_publicar_na_pagina", fake_pagina)
    asyncio.run(app_module._processar_posts())

    assert sorted(chamadas) == ["instagram", "pagina"]
    guardado = posts.por_id(item["id"])
    assert guardado["status"] == "publicado"
    assert guardado["canais_ok"] == ["instagram", "pagina"]


def test_rede_que_ja_saiu_nao_recebe_o_post_duas_vezes(monkeypatch, fila):
    passado = (datetime.now(posts.FUSO) - timedelta(hours=1)).isoformat(timespec="seconds")
    item = posts.agendar("https://x.test/f.png", "so falta a pagina", passado)
    posts.marcar_canal(item["id"], ["instagram"])
    chamadas = []

    async def fake_ig(_item):
        chamadas.append("instagram")
        return "ig-1"

    async def fake_pagina(_item):
        chamadas.append("pagina")
        return "fb-1"

    monkeypatch.setattr(app_module, "_publicar_post", fake_ig)
    monkeypatch.setattr(app_module, "_publicar_na_pagina", fake_pagina)
    asyncio.run(app_module._processar_posts())

    assert chamadas == ["pagina"]
    assert posts.por_id(item["id"])["status"] == "publicado"


def test_falha_em_uma_rede_guarda_a_outra_e_marca_erro(monkeypatch, fila):
    passado = (datetime.now(posts.FUSO) - timedelta(hours=1)).isoformat(timespec="seconds")
    item = posts.agendar("https://x.test/f.png", "pagina caiu", passado)

    async def fake_ig(_item):
        return "ig-1"

    async def fake_pagina(_item):
        raise RuntimeError("Página recusou 500")

    monkeypatch.setattr(app_module, "_publicar_post", fake_ig)
    monkeypatch.setattr(app_module, "_publicar_na_pagina", fake_pagina)
    monkeypatch.setattr(app_module, "avisar_falha", lambda *a, **k: asyncio.sleep(0))
    asyncio.run(app_module._processar_posts())

    guardado = posts.por_id(item["id"])
    assert guardado["status"] == "erro"
    assert guardado["canais_ok"] == ["instagram"]
    assert "Página recusou" in guardado["erro"]


def test_erro_passageiro_volta_para_a_fila_sem_avisar(monkeypatch, fila):
    passado = (datetime.now(posts.FUSO) - timedelta(hours=1)).isoformat(timespec="seconds")
    item = posts.agendar("https://x.test/reel.mp4", "reel do dia", passado)
    avisos = []

    async def fake_ig(_item):
        raise RuntimeError("o Instagram ainda estava processando a mídia depois de 300s")

    async def fake_pagina(_item):
        return "fb-1"

    async def fake_aviso(*a, **k):
        avisos.append((a, k))

    monkeypatch.setattr(app_module, "_publicar_post", fake_ig)
    monkeypatch.setattr(app_module, "_publicar_na_pagina", fake_pagina)
    monkeypatch.setattr(app_module, "avisar_falha", fake_aviso)
    asyncio.run(app_module._processar_posts())

    guardado = posts.por_id(item["id"])
    assert guardado["status"] == "fila"
    assert guardado["tentativas"] == 1
    assert guardado["canais_ok"] == ["pagina"]
    assert guardado["quando"] > passado
    assert avisos == []


def test_erro_que_nao_passa_vira_erro_e_avisa_com_texto_limpo(monkeypatch, fila):
    passado = (datetime.now(posts.FUSO) - timedelta(hours=1)).isoformat(timespec="seconds")
    item = posts.agendar("https://x.test/reel.mp4", "reel do dia", passado)
    avisos = []

    async def fake_ig(_item):
        raise RuntimeError("publicação recusada 400: (#100) falta permissão")

    async def fake_pagina(_item):
        return "fb-1"

    async def fake_aviso(titulo, detalhe="", chave="", dica=""):
        avisos.append((titulo, detalhe, dica))

    monkeypatch.setattr(app_module, "_publicar_post", fake_ig)
    monkeypatch.setattr(app_module, "_publicar_na_pagina", fake_pagina)
    monkeypatch.setattr(app_module, "avisar_falha", fake_aviso)
    asyncio.run(app_module._processar_posts())

    assert posts.por_id(item["id"])["status"] == "erro"
    titulo, detalhe, dica = avisos[0]
    assert titulo == "Um post da fila não saiu."
    linhas = detalhe.splitlines()
    assert linhas[0].startswith("Quando: ")
    assert linhas[1] == "Onde: instagram"
    assert linhas[2].startswith("O que era: reel")
    assert linhas[3] == "Motivo: faltou permissão na conta da Meta"


def test_aviso_de_falha_respira_em_blocos():
    texto = alerta_texto_do_app(
        "Um post da fila não saiu.",
        "Quando: hoje, 19:02\nOnde: instagram\nMotivo: o Instagram demorou para processar o vídeo",
        'O post ficou marcado como erro no painel. Dá para reenviar no botão "tentar de novo".',
    )
    blocos = texto.split("\n\n")
    assert blocos[0] == "Doutor, aqui é o Pracinha."
    assert blocos[1] == "*Um post da fila não saiu.*"
    assert blocos[2] == "Quando: hoje, 19:02"
    assert blocos[-1].startswith("O post ficou marcado")
    assert len(blocos) == 6


def test_retentativa_nao_duplica_post_que_ja_saiu(monkeypatch, fila):
    passado = (datetime.now(posts.FUSO) - timedelta(hours=1)).isoformat(timespec="seconds")
    item = posts.agendar("https://x.test/reel2.mp4", "legenda que ja saiu", passado)
    posts._atualizar(item["id"], tentativas=1)  # já foi tentado antes: hora de conferir duplicata
    chamadas = []

    class FalsoHttp:
        async def get(self, url, params=None, timeout=None):
            class R:
                status_code = 200

                @staticmethod
                def json():
                    return {"data": [{"caption": "legenda que ja saiu", "message": "legenda que ja saiu"}]}

            return R()

    async def fake_ig(_item):
        chamadas.append("instagram")
        return "ig"

    async def fake_pagina(_item):
        chamadas.append("pagina")
        return "fb"

    monkeypatch.setattr(app_module, "_http", FalsoHttp())
    monkeypatch.setattr(app_module, "_publicar_post", fake_ig)
    monkeypatch.setattr(app_module, "_publicar_na_pagina", fake_pagina)
    monkeypatch.setattr(app_module, "_access_token", lambda: "token")
    monkeypatch.setattr(app_module, "_page_token", lambda: "token")
    asyncio.run(app_module._processar_posts())

    assert chamadas == []
    guardado = posts.por_id(item["id"])
    assert guardado["status"] == "publicado"
    assert sorted(guardado["canais_ok"]) == ["instagram", "pagina"]


def test_publicou_avisa_o_doutor_com_o_arquivo_e_a_legenda(monkeypatch, fila):
    passado = (datetime.now(posts.FUSO) - timedelta(hours=1)).isoformat(timespec="seconds")
    item = posts.agendar("https://x.test/reel3.mp4", "legenda do reel", passado, serie="reversa")
    enviados = []

    async def fake_post(_item):
        return "ig"

    async def fake_pagina(_item):
        return "fb"

    async def fake_aviso(titulo, detalhe="", chave="geral", dica=""):
        enviados.append((titulo, detalhe, dica))
        return "callmebot"

    monkeypatch.setattr(app_module, "_publicar_post", fake_post)
    monkeypatch.setattr(app_module, "_publicar_na_pagina", fake_pagina)
    monkeypatch.setattr(app_module.alerta, "mandar", fake_aviso)
    asyncio.run(app_module._processar_posts())

    assert len(enviados) == 1
    titulo, detalhe, dica = enviados[0]
    assert titulo == "Saiu na rua."
    assert posts._com_rodape("legenda do reel", "reversa")[:600] in detalhe
    assert "https://x.test/reel3.mp4" in dica
    assert posts.por_id(item["id"])["status"] == "publicado"


def test_endpoint_de_aviso_manda_o_ultimo_publicado(client_posts, monkeypatch, fila):
    posts.agendar("https://x.test/ultimo.png", "legenda do ultimo", serie="social")
    alvo = posts.listar()[0]
    posts.marcar_publicado(alvo["id"])
    enviados = []

    async def fake_aviso(titulo, detalhe="", chave="geral", dica=""):
        enviados.append((dica, titulo))
        return "callmebot"

    monkeypatch.setattr(app_module.alerta, "mandar", fake_aviso)
    r = client_posts.post("/painel/avisar?chave=segredo")
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert enviados and "https://x.test/ultimo.png" in enviados[0][0]


def test_criar_post_pelo_painel_aceita_a_serie(client_posts, fila):
    r = client_posts.post(
        "/painel/posts?chave=segredo",
        json={"imagem": "https://x.test/cinema.mp4", "legenda": "cinema", "serie": "cinema"},
    )
    assert r.status_code == 200
    assert r.json()["post"]["serie"] == "cinema"


def test_trocar_o_arquivo_do_post_na_fila(client_posts, fila):
    posts.agendar("https://x.test/velho.mp4", "legenda", serie="cinema")
    alvo = posts.listar()[0]
    r = client_posts.post(
        "/painel/posts/acao?chave=segredo",
        json={"id": alvo["id"], "acao": "trocar", "imagem": "https://x.test/novo.mp4"},
    )
    assert r.status_code == 200 and r.json()["ok"] is True
    assert posts.por_id(alvo["id"])["imagem"] == "https://x.test/novo.mp4"


def test_nuvem_le_o_nome_do_link(monkeypatch):
    import nuvem

    monkeypatch.setenv("SUPABASE_URL", "https://abc.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "chave")
    link = "https://abc.supabase.co/storage/v1/object/public/posts/questao-1.mp4"
    assert nuvem.nome_do_link(link) == "questao-1.mp4"
    assert nuvem.nome_do_link("https://outro.test/x.mp4") == ""


def test_nuvem_abre_espaco_apagando_o_mais_antigo(monkeypatch):
    import nuvem

    arquivos = [
        {"name": "velho.mp4", "metadata": {"size": 500 * 1024 * 1024}},
        {"name": "medio.mp4", "metadata": {"size": 400 * 1024 * 1024}},
        {"name": "novo.mp4", "metadata": {"size": 200 * 1024 * 1024}},
    ]
    apagados = []

    monkeypatch.setattr(nuvem, "listar", lambda cofre="posts": [a for a in arquivos if a["name"] not in apagados])
    monkeypatch.setattr(nuvem, "uso_mb", lambda cofre="posts": sum(a["metadata"]["size"] for a in arquivos if a["name"] not in apagados) / (1024 * 1024))

    def apagar(nomes, cofre="posts"):
        apagados.extend(nomes)
        return True

    monkeypatch.setattr(nuvem, "apagar", apagar)
    restante = nuvem.abrir_espaco(20)
    assert apagados == ["velho.mp4"]
    assert restante <= nuvem.LIMITE_MB * nuvem.FOLGA


def test_limpeza_apaga_so_depois_de_avisar_e_esperar(monkeypatch, fila):
    import app
    import nuvem

    monkeypatch.setenv("SUPABASE_URL", "https://abc.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "chave")
    link = "https://abc.supabase.co/storage/v1/object/public/posts/questao-1.mp4"
    novo = posts.agendar(link, "legenda")
    posts.marcar_publicado(novo["id"])

    apagados = []
    monkeypatch.setattr(nuvem, "apagar_link", lambda l: apagados.append(l) or True)

    assert app._limpar_publicados() == 0
    assert apagados == []

    posts.atualizar_publicado(novo["id"], avisado=True)
    posts.atualizar_publicado(novo["id"], publicado_em=(posts._agora() - timedelta(minutes=20)).isoformat(timespec="seconds"))
    assert app._limpar_publicados() == 1
    assert apagados == [link]
    assert posts.por_id(novo["id"]) is None or posts.publicados()[0].get("arquivado") is True


def test_texto_igual_nao_entra_duas_vezes_na_fila(tmp_path, monkeypatch):
    posts.ARQUIVO = tmp_path / "posts.jsonl"
    posts.PUBLICADOS = tmp_path / "publicados.jsonl"
    monkeypatch.setattr(posts, "_ler_de", lambda objeto, arquivo: posts._ler_local(arquivo))

    posts.agendar("https://x/1.png", "mesma legenda do post", serie="cinema")
    with pytest.raises(ValueError, match="já"):
        posts.agendar("https://x/2.png", "mesma   legenda do post", serie="brasil")


def test_rodape_do_card_nao_mostra_url():
    assert "onrender" not in questao.RODAPE
    assert "http" not in questao.RODAPE


def test_resposta_sem_link_nao_inventa_endereco():
    texto = series.resposta("questao", "")
    assert "onrender" not in texto and "http" not in texto
    assert "Método Pracinha" in texto


def test_toda_legenda_do_caso_convida_a_auditar(fila, monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    legenda = posts._com_rodape("O caso da eugenia burocrática.", "eugenia")
    assert "zenodo.24755871" in legenda


def test_aviso_de_ausencia_nao_leva_o_convite(fila, monkeypatch):
    legenda = posts._com_rodape("Estou sumido.", "ausencia")
    assert "zenodo" not in legenda


def test_serie_nao_ganha_dois_episodios_no_mesmo_dia(monkeypatch):
    """Episódio 2 vai para outro dia: a série ocupa um horário por dia."""
    import posts
    import series

    agora = posts._agora()
    dia = (agora + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    primeiro = dia.replace(hour=9).isoformat(timespec="seconds")
    monkeypatch.setattr(posts, "_ler", lambda: [{"id": "a", "serie": "guerra", "quando": primeiro, "status": "fila"}])
    monkeypatch.setattr(posts, "_ler_publicados", lambda: [])
    escolhido = posts.proximo_horario_livre(serie="guerra")
    assert escolhido is not None
    assert escolhido[:10] != primeiro[:10]
    # e continua no horário próprio da série, não no horário que estava ocupado
    assert escolhido[11:16] == series.horario_de("guerra")


def test_outra_serie_ainda_pode_usar_o_mesmo_dia(monkeypatch):
    import posts
    import series

    dia = (posts._agora() + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    primeiro = dia.replace(hour=9).isoformat(timespec="seconds")
    monkeypatch.setattr(posts, "_ler", lambda: [{"id": "a", "serie": "guerra", "quando": primeiro, "status": "fila"}])
    monkeypatch.setattr(posts, "_ler_publicados", lambda: [])
    escolhido = posts.proximo_horario_livre(serie="cinema")
    assert escolhido != primeiro
    assert escolhido[11:16] == series.horario_de("cinema")
