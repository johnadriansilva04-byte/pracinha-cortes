"""Imagem do motor acoplada na palavra (ordem do dono 26/12/2026).

Filme engaja e continua, mas nos cortes de cena entra imagem gerada
contextualizando exatamente o que a fala diz naquele trecho — copo de
cabeça pra baixo quando a fala diz copo de cabeça pra baixo.
"""
from novo import midia

ROTEIRO = {
    "tema": "Copo virado que não derrama",
    "roteiro": (
        "Um copo cheio de água pode ficar de cabeça para baixo sem "
        "derramar, e o truque não é cola. Você enche o copo até a "
        "borda, cobre com papel firme, segura e vira rápido sobre a "
        "pia. A pressão do ar empurrando o papel por baixo fica maior "
        "que o peso da água tentando cair, então o papel gruda na boca "
        "do copo. Se entrar bolha de ar, o equilíbrio quebra e molha "
        "tudo. É a atmosfera invisível segurando a água na sua frente. "
        "Qual parte desse experimento você testaria primeiro na "
        "cozinha? Comenta a palavra EXPERIMENTO que eu te mando o "
        "resto no direct."),
    "cenas": [
        {"visual": "acao", "descricao":
         "imagem grande de pessoa segurando copo cheio coberto com papel"},
        {"visual": "detalhe", "descricao":
         "imagem grande do copo virado de cabeça para baixo com papel "
         "grudado na boca e água parada dentro"},
        {"visual": "detalhe", "descricao":
         "imagem grande de bolha de ar entrando no copo e quebrando o "
         "equilíbrio sobre a pia"},
    ],
}


def _voz():
    frases = midia._frases(ROTEIRO["roteiro"])
    tempos, t = [], 0.0
    for frase in frases:
        dur = len(frase.split()) / 3.1
        tempos.append({"inicio": t, "fim": t + dur})
        t += dur + 0.32
    return {"duracao_s": t, "frases_tempo": tempos, "aprovado": True}


def test_cada_cena_casa_com_a_frase_do_assunto():
    trechos = midia.trechos_imagem(ROTEIRO, _voz())
    por_descricao = {t["descricao"]: t for t in trechos}
    bolha = next(t for d, t in por_descricao.items() if "bolha" in d)
    assert "bolha de ar" in bolha["frase"]
    virado = next(t for d, t in por_descricao.items() if "virado" in d)
    assert "cabeça para baixo" in virado["frase"] or "boca do copo" in virado["frase"]


def test_abertura_e_fecho_ficam_filme_e_imagem_nao_domina():
    voz = _voz()
    trechos = midia.trechos_imagem(ROTEIRO, voz)
    total = voz["duracao_s"] + 0.8
    assert trechos
    assert all(t["inicio"] >= 2.2 for t in trechos)
    assert all(t["fim"] <= total - 2.0 for t in trechos)
    assert sum(t["fim"] - t["inicio"] for t in trechos) <= total * 0.45
    # Sem sobreposição, em ordem de tempo.
    assert trechos == sorted(trechos, key=lambda t: t["inicio"])


def test_sem_cenas_nao_inventa_imagem():
    assert midia.trechos_imagem({"roteiro": ROTEIRO["roteiro"]}, _voz()) == []


def test_falha_de_imagem_segue_filme_sem_derrubar(tmp_path):
    corte = {"arquivo": "filme.mp4", "trechos": [1], "aprovado": True}

    def gerar(descricao):
        raise RuntimeError("api fora")

    resultado = midia.acoplar_imagens(corte, ROTEIRO, _voz(), tmp_path,
                                      gerar=gerar)
    assert resultado["arquivo"] == "filme.mp4"
    assert resultado["imagens"] == []
    assert resultado["imagens_falhas"]


def test_cena_do_pracinha_nao_pede_personagem_ao_gerador():
    trecho = {"descricao": "personagem Pracinha oficial acordando",
              "prompt": "official Pracinha mascot, cute robot face, "
                        "no other character, waking up at glowing screens"}
    prompt, oficial = midia._prompt_cena(trecho)
    assert oficial
    assert "mascot" not in prompt and "no person" in prompt
    assert "control room" in prompt
    assert midia._MARCA_PRACINHA.exists()
