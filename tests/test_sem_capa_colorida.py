"""Trava do dono: capa colorida repetida nunca mais, em caminho nenhum.

Primeiro quadro é filme/foto do episódio em movimento, com o gancho
falado. Capa entregue é foto da caixa ou quadro bom do próprio vídeo.
Se arte gerada voltar à abertura, à sobreposição ou à capa, isto falha.
"""

from pathlib import Path

import coleta
import editor
import montagem
import video
import vitrine
import worker_cortes

RAIZ = Path(__file__).resolve().parent.parent
FLUXO_DO_MOTOR = (
    "editor.py", "video.py", "montagem.py", "vitrine.py", "worker_cortes.py",
    "coleta.py", "entrega.py", "narracao.py", "padrao.py", "cortes.py",
    "musica.py", "top.py",
)
PROIBIDOS = (
    "import vinheta", "vinheta.aplicar", "vinheta.quadro", "vinheta.gerar",
    "import fundo", "psicodelico", "capa_animada", "com_capa",
    "gerar_com_foto", "quadro_antigo", "chuva", "_assinatura(",
)


def test_modulos_da_capa_colorida_nao_existem_mais():
    assert not (RAIZ / "vinheta.py").exists()
    assert not (RAIZ / "fundo.py").exists()


def test_nenhum_caminho_do_motor_gera_ou_anexa_capa_colorida():
    for nome in FLUXO_DO_MOTOR:
        fonte = (RAIZ / nome).read_text(encoding="utf-8")
        for proibido in PROIBIDOS:
            assert proibido not in fonte, f"{nome} voltou a ter {proibido!r}"
    assert not hasattr(vitrine, "capa")
    assert not hasattr(vitrine, "capa_animada")
    assert not hasattr(montagem, "com_capa")


def test_editor_entrega_o_narrado_sem_sobrepor_arte(monkeypatch, tmp_path):
    def narrar(filme, bruto, destino, segundos, **opcoes):
        Path(destino).write_bytes(b"filme-narrado")
        return Path(destino)

    monkeypatch.setattr(editor.narracao, "narrar", narrar)
    foto = tmp_path / "capa.jpg"
    foto.write_bytes(b"foto-da-caixa")
    final = editor.finalizar_corte(
        {"titulo": "Guerra"}, tmp_path / "bruto.mp4", tmp_path, 45, "guerra", capa=foto
    )
    assert final == tmp_path / "corte-narrado.mp4"
    assert final.read_bytes() == b"filme-narrado"
    assert not (tmp_path / "corte-com-vinheta.mp4").exists()


def test_bloco_do_dono_sai_como_entrou_sem_texto(tmp_path):
    bloco = tmp_path / "bloco.mp4"
    bloco.write_bytes(b"video-do-dono-sem-capa")
    foto = tmp_path / "capa.jpg"
    foto.write_bytes(b"foto-da-caixa")
    final = editor.finalizar_dono(bloco, "", "guerra", capa=foto)
    assert final == bloco
    assert final.read_bytes() == b"video-do-dono-sem-capa"


def test_montagem_nao_prepende_capa(monkeypatch, tmp_path):
    corpo = tmp_path / "corpo.mp4"
    corpo.write_bytes(b"corpo-em-movimento")
    monkeypatch.setattr(montagem, "com_narracao", lambda v, texto, destino: v)
    foto = tmp_path / "capa.jpg"
    foto.write_bytes(b"foto-da-caixa")
    final = montagem.montar_corte(corpo, "blusa", 30, tmp_path / "final.mp4", capa=foto)
    assert final.read_bytes() == b"corpo-em-movimento"


def test_cena_sem_filme_e_fundo_neutro_nao_arte():
    a = video._cena("Guerra", "O que o filme mostra?", "Pracinha", 0, 1)
    b = video._cena("Guerra", "O que o filme mostra?", "Pracinha", 0, 99)
    assert a == b  # semente não inventa arte nova


def test_capa_entregue_e_a_foto_byte_a_byte(monkeypatch, tmp_path):
    subidos = []
    monkeypatch.setattr(
        worker_cortes.entrega, "subir",
        lambda dados, *a: subidos.append(dados) or "https://x.test/capa.jpg",
    )
    foto = tmp_path / "capa.jpg"
    foto.write_bytes(b"quadro-bom-do-video")
    assert worker_cortes._subir_capa(foto) == "https://x.test/capa.jpg"
    assert subidos == [b"quadro-bom-do-video"]
    assert worker_cortes._subir_capa(None) == ""
    assert subidos == [b"quadro-bom-do-video"]


def test_arte_gerada_antiga_nao_volta_como_foto_da_caixa(monkeypatch, tmp_path):
    import posts

    registros = [
        {"arquivo": "caixa-dos-baixados/guerra/fotos/arte.jpg", "serie": "guerra",
         "caixa": "caixa-dos-baixados", "origem": "vinheta"},
        {"arquivo": "caixa-do-dono/guerra/fotos/foto.jpg", "serie": "guerra",
         "caixa": "caixa-do-dono", "origem": "dono"},
    ]
    monkeypatch.setattr(coleta, "_fotos_registradas", lambda: registros)
    monkeypatch.setattr(posts, "baixar_bytes", lambda objeto: objeto.encode())
    capa = coleta.capa_para("guerra", tmp_path)
    assert capa.read_bytes() == b"caixa-do-dono/guerra/fotos/foto.jpg"
