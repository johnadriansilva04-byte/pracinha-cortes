import sys
from datetime import date
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from novo import kids_pacote as k

def roteiro():
    return {"id":"teste","titulo":"T","capitulos":[
        {"titulo":f"Cap {i}","tema":f"tema {i}","narrativa":"n","guia":"g","cena":"kid hero in kitchen"}
        for i in range(1,31)]}

def test_arco_30_dias_um_por_vez():
    p=k.montar_arco(roteiro(), date(2027,1,6))
    assert p["totalDias"]==30 and len(p["dias"])==30
    assert all(d["estado"]=="roteiro" for d in p["dias"])
    assert k.dias_para_produzir(p, date(2027,1,6))==[1,2,3,4]

def test_cta_adulto_sem_repetir_trinca():
    trincas={(c["gancho"],c["meio"],c["fecho"]) for c in map(k.cta_adulto,range(1,31))}
    assert len(trincas)==30
    assert all(k.cta_adulto(d)["publico"]=="adulto" for d in range(1,31))

def test_pagina_formato_app_com_pintura():
    p=k.montar_arco(roteiro(), date(2027,1,6))
    for d in p["dias"]:
        kinds=[a["kind"] for a in d["pagina"]["activities"]]
        assert "paint" in kinds and d["pagina"]["coloringPage"]["src"] is None
        assert "coloring page" in d["prompts"]["contorno"]

def test_metrica_ajusta_proximo_roteiro():
    p=k.montar_arco(roteiro(), date(2027,1,6))
    k.registrar_metrica_e_ajuste(p,1,{"views":500,"kids":12},"gancho nostalgia puxou mais")
    assert p["dias"][1]["capitulo"]["ajusteDoDiaAnterior"]
