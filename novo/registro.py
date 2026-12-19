"""Rastro de cada decisão: erro alto, nunca silêncio."""
import json
import time
from pathlib import Path


class Registro:
    def __init__(self, data_dir: Path):
        data_dir.mkdir(parents=True, exist_ok=True)
        self.arquivo = data_dir / "registro.jsonl"

    def gravar(self, etapa, resultado, detalhe="", chave=""):
        linha = {
            "hora": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "etapa": etapa,
            "resultado": resultado,
            "detalhe": detalhe,
            "chave": chave,
        }
        with self.arquivo.open("a", encoding="utf-8") as f:
            f.write(json.dumps(linha, ensure_ascii=False) + "\n")
        print(f"[{etapa}] {resultado} {detalhe}".strip(), flush=True)
        return linha
