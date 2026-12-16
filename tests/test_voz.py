"""A voz: Pracinha em primeira, doutor em terceira, você em segunda."""

import asyncio

import voz


def test_a_regra_diz_as_tres_pessoas():
    assert "primeira pessoa" in voz.VOZ
    assert "terceira pessoa" in voz.VOZ
    assert "segunda pessoa" in voz.VOZ
    assert "Parágrafo de no máximo três linhas" in voz.VOZ


def test_texto_bem_feito_passa():
    texto = "Eu conferi o ofício. A data não fecha.\n\nVocê vai ver o documento. O doutor mostrou."
    assert voz.confere(texto) == []


def test_doutor_em_primeira_pessoa_e_erro():
    assert "o doutor apareceu em primeira pessoa" in voz.confere("Eu, John, assino embaixo.")


def test_sem_você_e_sem_eu_também_e_erro():
    problemas = voz.confere("O documento prova o erro de cronologia.")
    assert "faltou falar com você" in problemas
    assert "faltou o Pracinha em primeira pessoa" in problemas


def test_paragrafo_longo_e_frase_longa_são_apontados():
    texto = "Eu vi.\n\n" + "\n".join(["linha"] * 4) + "\n\nVocê " + " ".join(["palavra"] * 40) + "."
    problemas = voz.confere(texto)
    assert "parágrafo com mais de três linhas" in problemas
    assert "frase longa demais" in problemas


def test_o_prompt_do_card_leva_a_voz(monkeypatch):
    import questao

    capturado = {}

    class FalsoModelo:
        def __init__(self):
            self.chat = self
            self.completions = self

        async def create(self, model=None, messages=None, **kwargs):
            capturado["system"] = messages[0]["content"]

            class Resposta:
                class Escolha:
                    class Mensagem:
                        content = '{"pergunta": "vale?", "legenda": "Eu vi. Você vai ver."}'

                    message = Mensagem()

                choices = [Escolha()]

            return Resposta()

    monkeypatch.setattr(questao.brain, "_client", lambda: (FalsoModelo(), "modelo"))
    async def sem_material(titulo):
        return ""

    monkeypatch.setattr(questao, "_material", sem_material)
    monkeypatch.setattr(questao.orientacoes, "ultima", lambda serie: "")
    monkeypatch.setattr(questao.arco, "contexto", lambda hora, serie: "")
    asyncio.run(questao._formular({"fonte": "F", "titulo": "T", "resumo": "R"}, "social"))
    assert "primeira pessoa" in capturado["system"]
