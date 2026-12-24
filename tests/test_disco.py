"""Download com teto e pasta com orçamento: o disco não pode encher."""
import os
import time

import pytest

from novo import disco


class Resposta:
    def __init__(self, pedacos):
        self.pedacos = list(pedacos)

    def read(self, tamanho):
        return self.pedacos.pop(0) if self.pedacos else b""

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def servir(monkeypatch, *pedacos):
    monkeypatch.setattr(disco.urllib.request, "urlopen",
                        lambda *a, **k: Resposta(pedacos))


def test_baixa_e_nao_deixa_arquivo_pela_metade(tmp_path, monkeypatch):
    servir(monkeypatch, b"abc", b"de")
    destino = tmp_path / "video.mp4"

    disco.baixar("https://x.test/v.mp4", destino)

    assert destino.read_bytes() == b"abcde"
    assert not list(tmp_path.glob("*.part"))


def test_passa_do_teto_apaga_o_parcial_e_nao_cria_o_arquivo(tmp_path, monkeypatch):
    servir(monkeypatch, b"x" * 600, b"y" * 600)
    destino = tmp_path / "grande.mp4"

    with pytest.raises(RuntimeError, match="passa de"):
        disco.baixar("https://x.test/g.mp4", destino, teto=1000)

    assert not destino.exists()
    assert not list(tmp_path.glob("*.part"))


def test_rede_cai_no_meio_e_o_parcial_some(tmp_path, monkeypatch):
    class Quebrada(Resposta):
        def read(self, tamanho):
            raise OSError("conexão caiu")

    monkeypatch.setattr(disco.urllib.request, "urlopen", lambda *a, **k: Quebrada([]))
    destino = tmp_path / "video.mp4"

    with pytest.raises(OSError):
        disco.baixar("https://x.test/v.mp4", destino)

    assert not destino.exists()
    assert not list(tmp_path.glob("*.part"))


def test_download_vazio_e_erro(tmp_path, monkeypatch):
    servir(monkeypatch)

    with pytest.raises(RuntimeError, match="vazio"):
        disco.baixar("https://x.test/v.mp4", tmp_path / "v.mp4")


def test_podar_apaga_os_mais_antigos_primeiro(tmp_path):
    antigo, meio, novo = (tmp_path / n for n in ("a.bin", "b.bin", "c.bin"))
    for arquivo, quando in ((antigo, 1_000), (meio, 2_000), (novo, 3_000)):
        arquivo.write_bytes(b"x" * 400)
        os.utime(arquivo, (quando, quando))

    saiu = disco.podar(tmp_path, teto_bytes=700)

    assert saiu == 2
    assert not antigo.exists() and not meio.exists()
    assert novo.exists()


def test_podar_pasta_que_cabe_nao_apaga_nada(tmp_path):
    (tmp_path / "a.bin").write_bytes(b"x" * 100)

    assert disco.podar(tmp_path, teto_bytes=10_000) == 0
    assert (tmp_path / "a.bin").exists()


def test_podar_nunca_apaga_download_em_andamento(tmp_path):
    parcial = tmp_path / "v.mp4.part"
    parcial.write_bytes(b"x" * 5000)

    disco.podar(tmp_path, teto_bytes=0)

    assert parcial.exists()


def test_cache_verdadeiro_poda_antes_de_gravar(tmp_path, monkeypatch):
    velho = tmp_path / "velho.mp4"
    velho.write_bytes(b"x" * 5000)
    os.utime(velho, (time.time() - 10_000, time.time() - 10_000))
    monkeypatch.setattr(disco, "CACHE_GB", 0)  # orçamento zero: limpa tudo
    servir(monkeypatch, b"novo")

    disco.baixar("https://x.test/n.mp4", tmp_path / "novo.mp4", cache=True)

    assert not velho.exists()
    assert (tmp_path / "novo.mp4").read_bytes() == b"novo"
