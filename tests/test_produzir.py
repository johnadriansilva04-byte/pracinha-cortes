"""Regressao conferencia fora do loop de candidatos (01/01/2027).

Candidato torto reprovado na conferencia matava o episodio; o
retry do bot baixava o mesmo filme (busca deterministica) ate
queimar as tentativas e perder a vaga. Agora reprovou, pula pro
proximo candidato na mesma producao e gera limpo.
"""
from pathlib import Path

from novo import fontes, midia
from novo.produzir import Motor


def _roteiro():
    texto = ("Você sabe o que aconteceu? "
             + "O Brasil guarda historias que o cinema registrou. " * 10
             + "Voce ja viu esse filme? Estamos no mesmo mundo? "
               "Segue aqui e comenta a palavra MUNDO que eu te "
               "mando o resto no direct.")
    return {"tema": "Teste", "roteiro": texto, "busca": ["brazil"],
            "termos": ["brazil"], "cta": "MUNDO",
            "cenas": [{"visual": "acao", "descricao": "rua"}]}


def test_conferencia_reprovada_pula_pro_proximo_candidato(
        monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    motor = Motor()
    monkeypatch.setattr(fontes, "carregar_banidos",
                        lambda cfg, reg: [])
    monkeypatch.setattr(
        fontes, "buscar",
        lambda rot, reg, banidos=(), serie="": [
            {"identifier": "torto"}, {"identifier": "limpo"}])
    monkeypatch.setattr(
        fontes, "baixar",
        lambda cand, pasta, reg, roteiro=None: {
            "identificador": cand["identifier"], "licenca": "pd",
            "arquivo": "f.mp4", "duracao_s": 100.0, "aprovado": True})
    monkeypatch.setattr(
        midia, "cortar",
        lambda filme, destino, **k: {
            "arquivo": str(destino), "duracao_s": 44.0,
            "trechos": [{}], "aprovado": True})
    monkeypatch.setattr(
        midia, "narrar",
        lambda rot, destino, modelo: {
            "arquivo": str(destino), "duracao_s": 40.0,
            "aprovado": True})
    monkeypatch.setattr(
        midia, "legenda",
        lambda rot, voz, nome, destino: {
            "arquivo": str(destino), "aprovado": True})
    monkeypatch.setattr(midia, "acoplar_imagens",
                        lambda corte, rot, voz, pasta, cfg=None: corte)
    monkeypatch.setattr(
        midia, "montar",
        lambda corte, voz, leg, destino, pasta, **k: {
            "arquivo": str(destino), "duracao_s": 40.8,
            "trechos_aprovados": True, "aprovado": True})
    monkeypatch.setattr(
        midia, "capa",
        lambda corte, mont, destino: {
            "arquivo": str(destino), "aprovado": True})
    tentados = []

    def conferir(rot, filme, mont, cap, quadros):
        tentados.append(filme["identificador"])
        if filme["identificador"] == "torto":
            raise RuntimeError(
                "conferencia reprovou: filme_do_tema, sem_cartao_texto")
        return {"aprovado": True, "itens": {}}

    monkeypatch.setattr(midia, "conferir", conferir)
    monkeypatch.setattr(
        motor, "_subir",
        lambda arq, nome, tipo: f"https://x.test/{nome}")
    ep = motor.produzir(
        {"serie": "brasil", "nome": "BRASIL",
         "quando": "2027-01-02T19:30:00-03:00"},
        "brasil-2027-01-02-1930", _roteiro())
    assert tentados == ["torto", "limpo"]
    assert ep["filme"] == "limpo"
    assert ep["conferencia"]["aprovado"] is True
    assert Path(tmp_path, "episodios", "brasil-2027-01-02-1930",
                "conferencia.json").exists()


def test_trial_reel_marca_atravessa_motor(monkeypatch, tmp_path):
    """Motor produz igual e devolve trial_reel pro bot publicar teste."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    motor = Motor()
    monkeypatch.setattr(fontes, "carregar_banidos", lambda cfg, reg: [])
    monkeypatch.setattr(fontes, "buscar", lambda *a, **k: [
        {"identifier": "limpo"}])
    monkeypatch.setattr(fontes, "baixar", lambda cand, pasta, reg, roteiro=None: {
        "identificador": "limpo", "licenca": "pd", "arquivo": "f.mp4",
        "duracao_s": 100.0, "aprovado": True})
    monkeypatch.setattr(midia, "cortar", lambda filme, destino, **k: {
        "arquivo": str(destino), "duracao_s": 44.0, "trechos": [{}],
        "aprovado": True})
    monkeypatch.setattr(midia, "narrar", lambda rot, destino, modelo: {
        "arquivo": str(destino), "duracao_s": 40.0, "aprovado": True})
    monkeypatch.setattr(midia, "legenda", lambda rot, voz, nome, destino: {
        "arquivo": str(destino), "aprovado": True})
    monkeypatch.setattr(midia, "acoplar_imagens",
                        lambda corte, rot, voz, pasta, cfg=None: corte)
    monkeypatch.setattr(midia, "montar", lambda corte, voz, leg, destino,
                        pasta, **k: {"arquivo": str(destino),
                                     "duracao_s": 40.8, "aprovado": True})
    monkeypatch.setattr(midia, "capa", lambda corte, mont, destino: {
        "arquivo": str(destino), "aprovado": True})
    monkeypatch.setattr(midia, "conferir",
                        lambda *a: {"aprovado": True, "itens": {}})
    monkeypatch.setattr(motor, "_subir",
                        lambda arq, nome, tipo: f"https://x.test/{nome}")
    ep = motor.produzir(
        {"serie": "mundo", "nome": "MUNDO",
         "quando": "2027-01-03T11:30:00-03:00", "trial_reel": True,
         "trial_graduation_strategy": "SS_PERFORMANCE"},
        "mundo-2027-01-03-1130", _roteiro())
    assert ep["trial_reel"] is True
    assert ep["trial_graduation_strategy"] == "SS_PERFORMANCE"
