"""Enquadramento sem cortar borda (reclamação do dono 27/12).

Vídeo saía muito em cima, cortando as bordas, com zoom e a foto toda
cortada. O assunto tem que entrar INTEIRO e centrado, sobre fundo
desfocado da própria imagem — nunca scale increase+crop no assunto.
"""
from novo import clipes, comercial


def test_assunto_inteiro_centrado_sem_crop_de_cobertura():
    f = clipes.filtro_enquadrar("0:v", "vout")
    # assunto: decrease (cabe inteiro), nunca increase+crop
    assert "force_original_aspect_ratio=decrease" in f
    assert f.count("force_original_aspect_ratio=increase") == 1  # só o fundo
    assert "overlay=(W-w)/2:(H-h)/2" in f  # centrado, não "muito em cima"
    assert "gblur" in f  # fundo desfocado preenche sem cortar


def test_foto_parada_desliza_sem_zoom_e_com_margem():
    f = clipes.filtro_enquadrar("0:v", "vout", movimento=True)
    assert "eval=frame" in f
    assert "691" in f or "692" in f  # 96% de 720: margem pra deslizar
    assert "scale=w=" not in f  # nada de zoom animado


def test_comercial_sem_zoom_que_corta_produto():
    assert not hasattr(comercial, "ZOOM")
