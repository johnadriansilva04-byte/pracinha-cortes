"""A janela do slot e a proteção da mídia: o que impede post repetido e post sem imagem."""

from datetime import datetime

import arco
import nuvem


def test_slot_só_roda_na_janela_da_hora():
    agora = datetime(2026, 12, 16, 12, 10, tzinfo=arco.FUSO)
    assert arco.na_janela("12:00", agora)
    assert not arco.na_janela("15:00", agora)
    assert not arco.na_janela("12:00", agora.replace(hour=13))
    assert not arco.na_janela("hora errada", agora)


def test_limpeza_da_nuvem_poupa_midia_da_fila(monkeypatch):
    apagados = []

    monkeypatch.setattr(nuvem, "LIMITE_MB", 1.0)
    monkeypatch.setattr(nuvem, "FOLGA", 1.0)
    monkeypatch.setattr(nuvem, "uso_mb", lambda cofre=None: 1.0)
    monkeypatch.setattr(
        nuvem,
        "listar",
        lambda cofre=None: [
            {"name": "vai-publicar.png", "metadata": {"size": 600 * 1024}},
            {"name": "velho.png", "metadata": {"size": 600 * 1024}},
        ],
    )
    monkeypatch.setattr(nuvem, "apagar", lambda nomes, cofre=None: apagados.append(nomes) or True)

    nuvem.abrir_espaco(0.5, protegidos={"vai-publicar.png"})
    assert apagados == [["velho.png"]]
