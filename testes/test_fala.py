from novo import fala

def test_nao_soletra_sigla_numero_estrangeira():
    casos = {
        "A FEB e a DPU em 1945, 25 mil homens": "Força Expedicionária",
        "Comenta a palavra RIO no direct": "privado",
        "timeout e retry da IA": "tempo esgotado",
        "camera em dominio publico as 5h32": "câmera",
        "BR-230 e 14-bis": "duzentos e trinta",
    }
    for bruto, esperado in casos.items():
        falado = fala.normalizar(bruto, cta="RIO")
        assert esperado in falado, falado
        assert fala.problemas(falado) == [], falado
    assert "mil novecentos e quarenta e cinco" in fala.normalizar("1945")
    assert fala.normalizar("1ª parte").startswith("primeira")
