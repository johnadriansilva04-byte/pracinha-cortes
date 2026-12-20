"""Motor novo: fontes -> corta e junta -> audiovisual -> entrega.

Recebe vaga + roteiro aprovado do bot, produz o episódio conferido
item a item e sobe vídeo e capa pro balde público do cofre. Nome do
arquivo deriva da chave do episódio (Lei 1): retry cai no mesmo
endereço e sobe por cima, nunca duplica.
"""
import hashlib
import json
import urllib.request
from pathlib import Path

from . import fontes, midia
from .config import Config
from .registro import Registro


class Motor:
    def __init__(self, cfg=None):
        self.cfg = cfg or Config()
        self.registro = Registro(self.cfg.data_dir)

    def _subir(self, arquivo: Path, nome: str, tipo: str):
        if not self.cfg.cofre_ligado:
            raise RuntimeError("Supabase não configurado no motor "
                               "(SUPABASE_URL/SUPABASE_KEY)")
        dados = arquivo.read_bytes()
        url = (f"{self.cfg.supabase_url}/storage/v1/object/"
               f"{self.cfg.posts_bucket_publico}/{nome}")
        ultimo = None
        for tentativa in (1, 2):
            req = urllib.request.Request(
                url, data=dados, method="POST",
                headers={"apikey": self.cfg.supabase_key,
                         "Authorization": f"Bearer {self.cfg.supabase_key}",
                         "Content-Type": tipo, "x-upsert": "true"})
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    if r.status < 300:
                        return (f"{self.cfg.supabase_url}/storage/v1/object/"
                                f"public/{self.cfg.posts_bucket_publico}/{nome}")
                    ultimo = f"HTTP {r.status}"
            except Exception as exc:
                ultimo = str(exc)
            self.registro.gravar("entrega", "RETRY",
                                 f"{nome} tentativa {tentativa}: {ultimo}")
        raise RuntimeError(f"upload falhou {nome}: {ultimo}")

    def produzir(self, vaga, chave, roteiro):
        serie = vaga["serie"]
        pasta = self.cfg.data_dir / "episodios" / chave
        pasta.mkdir(parents=True, exist_ok=True)
        self.registro.gravar("produzir", "INICIO",
                             f"{serie} {vaga['quando']}", chave)
        roteiro = midia.aprovar_roteiro(roteiro)

        filme = corte = None
        banidos = fontes.carregar_banidos(self.cfg, self.registro)
        for candidato in fontes.buscar(roteiro, self.registro, banidos):
            try:
                filme = fontes.baixar(
                    candidato, self.cfg.data_dir / "fontes" / serie,
                    self.registro, roteiro=roteiro)
                # Melhores partes ja aqui: filme fora do tema ou sem
                # trecho bom reprova alto e pula pro proximo candidato,
                # nunca entrega torto em silencio.
                corte = midia.cortar(filme, pasta / "corte-916.mp4",
                                     teto=self.cfg.teto_render,
                                     roteiro=roteiro)
                break
            except Exception as exc:
                filme = corte = None
                self.registro.gravar("fontes", "PULOU_CANDIDATO",
                                     f"{candidato['identifier']}: {exc}", chave)
        if not filme or not corte:
            raise RuntimeError(
                f"{serie}: nenhuma fonte livre do tema com trecho aprovado")
        voz = midia.narrar(roteiro, pasta / "voz.wav", self.cfg.piper_model)
        leg = midia.legenda(roteiro, voz, vaga["nome"], pasta / "legenda.ass")
        montagem = midia.montar(corte, voz, leg, pasta / "video.mp4", pasta,
                                teto=self.cfg.teto_render)
        cap = midia.capa(corte, montagem, pasta / "capa.jpg")
        conferencia = midia.conferir(roteiro, filme, montagem, cap,
                                     pasta / "quadros.jpg")
        (pasta / "conferencia.json").write_text(
            json.dumps(conferencia, ensure_ascii=False, indent=1),
            encoding="utf-8")

        marca = hashlib.sha256(chave.encode()).hexdigest()[:16]
        video_url = self._subir(Path(montagem["arquivo"]),
                                f"novo-{chave}-{marca}.mp4", "video/mp4")
        capa_url = self._subir(Path(cap["arquivo"]),
                               f"novo-{chave}-{marca}.jpg", "image/jpeg")
        self.registro.gravar(
            "produzir", "PRONTO",
            f"{montagem['duracao_s']:.1f}s filme={filme['identificador']}",
            chave)
        return {
            "chave": chave,
            "serie": serie,
            "nome": vaga["nome"],
            "quando": vaga["quando"],
            "status": "fila",
            "tema": roteiro["tema"],
            "video": video_url,
            "capa": capa_url,
            "duracao_s": montagem["duracao_s"],
            "filme": filme["identificador"],
            "licenca_filme": filme["licenca"],
            "conferencia": conferencia,
        }
