"""A suíte inteira escreve estado em temporário, nunca no repositório.

testes/ (legado) não tem fixture própria: sem isto, um teste escrevia
filmes-usados.json no repositório e sujava o git a cada execução.
"""
import os
import tempfile

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="pracinha-teste-"))
os.environ.setdefault("BUSCA_DESLIGADA", "1")
