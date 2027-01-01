"""Motor novo: fontes -> corta e junta -> audiovisual -> entrega.

Recebe vaga + roteiro aprovado do bot, produz o episódio conferido
item a item e sobe vídeo e capa pro balde público do cofre. Nome do
arquivo deriva da chave do episódio (Lei 1): retry cai no mesmo
endereço e sobe por cima, nunca duplica.
"""
import hashlib
import json
import time
import re
import urllib.request
from pathlib import Path

from . import clipes as clipes_mod
from . import erros, fontes, midia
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

    # --- extensão do Muse: cada peça numa requisição, nada de filme inteiro ---
    def _pasta_extensao(self, identificador: str) -> Path:
        seguro = re.sub(r"[^A-Za-z0-9._-]+", "-", str(identificador or ""))[:120].strip("-")
        if not seguro:
            raise erros.PedidoInvalido(
                "IDENTIFICADOR_VAZIO", "identificador vazio",
                campo="identificador",
                acao="mande o identificador devolvido por /pesquisar")
        pasta = self.cfg.data_dir / "extensao" / seguro
        pasta.mkdir(parents=True, exist_ok=True)
        return pasta

    def _guardar(self, identificador: str, nome: str, dados) -> None:
        (self._pasta_extensao(identificador) / nome).write_text(
            json.dumps(dados, ensure_ascii=False), encoding="utf-8"
        )

    def _ler(self, identificador: str, nome: str):
        arquivo = self._pasta_extensao(identificador) / nome
        if not arquivo.exists():
            return None
        return json.loads(arquivo.read_text(encoding="utf-8"))

    def _subir_ou_aviso(self, arquivo: Path, nome: str, tipo: str) -> tuple[str, str]:
        """Sobe a peça; sem cofre, devolve o caminho local e o aviso, nunca silêncio."""
        try:
            return self._subir(arquivo, nome, tipo), ""
        except Exception as exc:
            return "", f"peça não subiu ao cofre ({exc}); use o caminho local no agente"

    def pesquisar(self, roteiro: dict) -> dict:
        """Só pesquisa: devolve candidatos com licença, sem baixar nada."""
        roteiro = midia.aprovar_roteiro(roteiro)
        serie = str(roteiro.get("serie") or roteiro.get("tema") or "")
        banidos = fontes.carregar_banidos(self.cfg, self.registro)
        candidatos = fontes.buscar(roteiro, self.registro, banidos, serie=serie)
        return {
            "roteiro": {
                k: roteiro.get(k)
                for k in ("tema", "busca", "termos", "termos_obrigatorios",
                          "termos_proibidos", "cenas", "cta", "roteiro",
                          "fonte", "pesquisa")
            },
            "candidatos": [
                {
                    "identificador": c.get("identifier"),
                    "titulo": c.get("title"),
                    "licenca": c.get("licenca"),
                    "pontos": c.get("pontos"),
                    "url_item": c.get("url_item") or f"https://archive.org/details/{c.get('identifier')}",
                    "fonte": c.get("fonte"),
                    "termos_casados": c.get("termos_casados") or [],
                    "arquivo_url": c.get("arquivo_url"),
                    "duracao_s": c.get("duracao_s"),
                }
                for c in candidatos
            ],
        }

    def baixar(self, candidato: dict, roteiro: dict) -> dict:
        """Baixa o filme escolhido pelo Muse e guarda o caminho local."""
        roteiro = midia.aprovar_roteiro(roteiro)
        candidato = dict(candidato or {})
        # O manifesto devolve `identificador`/`titulo`; fontes.baixar
        # fala `identifier`/`title`. Normaliza aqui para o Muse não
        # precisar conhecer o nome interno do archive.org.
        candidato.setdefault("identifier", candidato.get("identificador"))
        candidato.setdefault("title", candidato.get("titulo"))
        identificador = str(candidato.get("identifier") or "")
        if not identificador:
            raise erros.PedidoInvalido(
                "CANDIDATO_SEM_ID", "baixar: candidato sem identificador",
                campo="candidato.identificador",
                acao="use um item inteiro devolvido por /pesquisar")
        if not candidato.get("licenca"):
            raise erros.PedidoInvalido(
                "CANDIDATO_SEM_LICENCA", "baixar: candidato sem licença declarada",
                campo="candidato.licenca",
                acao="só baixe item de /pesquisar: ele traz a licença")
        filme = fontes.baixar(
            candidato,
            self.cfg.data_dir / "fontes" / re.sub(r"[^A-Za-z0-9._-]+", "-", identificador)[:120],
            self.registro,
            roteiro=roteiro,
        )
        self._guardar(identificador, "filme.json", filme)
        self._guardar(identificador, "roteiro.json", roteiro)
        return {
            "identificador": filme.get("identificador"),
            "titulo": filme.get("titulo"),
            "licenca": filme.get("licenca"),
            "duracao_s": filme.get("duracao_s"),
            "tema_aprovado": filme.get("tema_aprovado"),
            "aprovado": filme.get("aprovado"),
        }

    def cortar(
        self,
        identificador: str,
        roteiro: dict,
        segundos: int = 50,
        tamanho: float = 4.0,
        maximo: int = 16,
    ) -> dict:
        """Corta o filme em clipes curtos para o Muse conferir e escolher."""
        filme = self._ler(identificador, "filme.json")
        if not filme:
            raise erros.PedidoInvalido(
                "SEM_FILME", "cortar: baixe o filme primeiro",
                campo="identificador",
                acao="chame /baixar com o candidato antes de /cortar")
        roteiro = midia.aprovar_roteiro(roteiro)
        pasta = self._pasta_extensao(identificador)
        corte = midia.selecionar(
            filme, segundos=segundos,
            teto=self.cfg.teto_render, roteiro=roteiro,
        )
        pedacos = clipes_mod.cortar(
            filme, corte.get("trechos") or [], pasta / "clipes",
            tamanho=max(3.0, min(float(tamanho), 5.0)),
            maximo=max(1, min(int(maximo), 20)),
        )
        for pedaco in pedacos:
            marca = hashlib.sha256(
                f"{identificador}|{pedaco['indice']}|{pedaco['inicio_s']}".encode()
            ).hexdigest()[:12]
            url, aviso = self._subir_ou_aviso(
                Path(pedaco["arquivo"]),
                f"muse-{marca}-clipe-{pedaco['indice']:02d}.mp4",
                "video/mp4",
            )
            pedaco["url"] = url
            if aviso:
                pedaco["aviso"] = aviso
        self._guardar(
            identificador, "clipes.json",
            {"filme": filme, "roteiro": roteiro, "corte": corte, "clipes": pedacos},
        )
        return {
            "identificador": identificador,
            "filme": {
                "identificador": filme.get("identificador"),
                "titulo": filme.get("titulo"),
                "licenca": filme.get("licenca"),
                "duracao_s": filme.get("duracao_s"),
            },
            "janelas_aprovadas": corte.get("janelas_aprovadas"),
            "clipes": pedacos,
        }

    def _escolhidos(self, todos: list[dict], escolhidos) -> list[dict]:
        if not escolhidos:
            return list(todos)
        indices: set[int] = set()
        for escolha in escolhidos:
            if isinstance(escolha, dict):
                escolha = escolha.get("indice")
            try:
                indices.add(int(escolha))
            except (TypeError, ValueError):
                continue
        filtrados = [c for c in todos if int(c.get("indice") or 0) in indices]
        if not filtrados:
            raise erros.PedidoInvalido(
                "CLIPES_INEXISTENTES", "editar: nenhum clipe escolhido existe",
                campo="clipes",
                acao="use os índices devolvidos por /cortar")
        return filtrados

    def editar(
        self,
        identificador: str,
        roteiro: dict,
        escolhidos=None,
        serie: str = "",
        quando: str = "",
        chave: str = "",
        nome: str = "",
    ) -> dict:
        """Monta o episódio com os clipes escolhidos pelo Muse e confere item a item."""
        dados = self._ler(identificador, "clipes.json")
        if not dados:
            raise erros.PedidoInvalido(
                "SEM_CLIPES", "editar: corte os clipes primeiro",
                campo="identificador",
                acao="chame /cortar com esse identificador antes de /editar")
        filme = dados.get("filme") or {}
        roteiro = {**midia.aprovar_roteiro(roteiro),
                   "serie": serie or roteiro.get("serie") or ""}
        pasta = self._pasta_extensao(identificador)
        pedacos = self._escolhidos(dados.get("clipes") or [], escolhidos)
        voz = midia.narrar(roteiro, pasta / "voz.wav", self.cfg.piper_model)
        total_clipes = sum(float(c.get("duracao_s") or 0) for c in pedacos)
        if total_clipes < float(voz.get("duracao_s") or 0) + 0.5:
            faltam = float(voz.get("duracao_s") or 0) + 0.5 - total_clipes
            raise erros.PedidoInvalido(
                "CLIPES_CURTOS",
                f"editar: clipes somam {total_clipes:.1f}s e a voz pede "
                f"{voz.get('duracao_s'):.1f}s; escolha mais {faltam:.1f}s de clipe",
                campo="clipes",
                acao=f"escolha mais {faltam:.1f}s de clipe e mande de novo",
                detalhes=[f"faltam {faltam:.1f}s"])

        junto = clipes_mod.juntar(pedacos, pasta / "corte-escolhido.mp4")
        corte = {
            "arquivo": str(junto),
            "duracao_s": total_clipes,
            "trechos": pedacos,
            "aprovado": True,
        }
        corte = midia.acoplar_imagens(corte, roteiro, voz, pasta,
                                      cfg=self.cfg)
        legenda = midia.legenda(
            roteiro, voz, nome or serie or "PRACINHA", pasta / "legenda.ass"
        )
        montagem = midia.montar(
            corte, voz, legenda, pasta / "video.mp4", pasta,
            teto=self.cfg.teto_render, serie=serie or nome,
        )
        montagem = {**montagem, "imagens": corte.get("imagens") or []}
        capa = midia.capa(corte, montagem, pasta / "capa.jpg")
        conferencia = midia.conferir(
            roteiro, filme, montagem, capa, pasta / "quadros.jpg"
        )
        chave = chave or (
            f"{serie}-{quando[:10]}-{quando[11:16].replace(':', '')}"
            if serie and quando else ""
        )
        marca = hashlib.sha256(
            (chave or f"{identificador}|{total_clipes}").encode()
        ).hexdigest()[:16]
        video_url, aviso_video = self._subir_ou_aviso(
            Path(montagem["arquivo"]), f"muse-{marca}.mp4", "video/mp4"
        )
        capa_url, aviso_capa = self._subir_ou_aviso(
            Path(capa["arquivo"]), f"muse-{marca}.jpg", "image/jpeg"
        )
        corpo = {
            "chave": chave,
            "serie": serie,
            "nome": nome,
            "quando": quando,
            "tema": roteiro.get("tema") or "",
            "video": video_url,
            "capa": capa_url,
            "duracao_s": montagem.get("duracao_s"),
            "filme": filme.get("identificador") or identificador,
            "licenca_filme": filme.get("licenca") or "",
            "conferencia": conferencia,
            "clipes": [c.get("indice") for c in pedacos],
            "legenda": (
                f"{roteiro.get('tema') or ''}\n\n{roteiro.get('roteiro') or ''}\n\n"
                f"#{serie} #pracinha"
            ).strip(),
            "origem": "muse",
        }
        avisos = [a for a in (aviso_video, aviso_capa) if a]
        if avisos:
            corpo["aviso"] = "; ".join(avisos)
        return corpo

    def longo(self, pedido: dict) -> dict:
        """Formato longo (história 3-5 min): cenas de fontes mistas,
        narração corrida e upload direto pro YouTube, sem cofre."""
        from . import longo as longo_mod
        return longo_mod.gerar(self.cfg, self.registro, pedido or {})

    def comercial(self, pedido: dict) -> dict:
        """Comercial de produto: fotos da vitrine + narração + preço
        na tela. Sobe vídeo e capa pro bucket público e devolve as
        URLs — quem publica nos canais é o bot."""
        from . import comercial as comercial_mod
        return comercial_mod.gerar(self.cfg, self.registro,
                                   pedido or {}, self._subir)

    def produzir(self, vaga, chave, roteiro):
        serie = vaga["serie"]
        def _pausa_urgente():
            bandeira = Path(self.cfg.data_dir) / ".pausar-render"
            if vaga.get("urgente"):
                bandeira.unlink(missing_ok=True); return
            if bandeira.exists():
                bandeira.unlink(missing_ok=True)
                raise erros.Pausado("pausado: urgente na frente")
        _pausa_urgente()
        pasta = self.cfg.data_dir / "episodios" / chave
        pasta.mkdir(parents=True, exist_ok=True)
        self.registro.gravar("produzir", "INICIO",
                             f"{serie} {vaga['quando']}", chave)
        roteiro = {**midia.aprovar_roteiro(roteiro), "serie": serie}
        # Horário Kids: corte 9:16 com som original do desenho e
        # narração INTERCALADA (gancho/meio/fecho, dono 28/12/2026):
        # fala, para e deixa o desenho, volta no meio, fecho CTA.
        # sem_narracao aqui = áudio original do desenho no corte.
        sem_narracao = bool(roteiro.get("sem_narracao")
                            or serie == "kids")
        if sem_narracao:
            roteiro = {**roteiro, "sem_narracao": True}

        # Voz uma vez so, antes dos candidatos: ela nao depende do
        # filme. O que depende (corte, montagem, conferencia) roda
        # POR CANDIDATO abaixo.
        voz = voz_kids = leg = None
        if sem_narracao:
            voz_kids = midia.narrar_kids(roteiro, pasta,
                                         self.cfg.piper_model)
        else:
            voz = midia.narrar(roteiro, pasta / "voz.wav",
                               self.cfg.piper_model)
            leg = midia.legenda(roteiro, voz, vaga["nome"],
                                pasta / "legenda.ass")

        filme = corte = montagem = cap = conferencia = None
        banidos = fontes.carregar_banidos(self.cfg, self.registro)
        candidatos = fontes.buscar(roteiro, self.registro, banidos, serie=serie)
        if sem_narracao:
            # Kids e desenho antigo de patrimonio aberto: so
            # archive.org. Stock/YouTube atual nao e desenho de
            # 1928 e so torra o motor em candidato errado.
            candidatos = [c for c in candidatos
                          if not str(c.get("identifier") or "").startswith(
                              ("pexels:", "pixabay:", "youtube:"))]
        # Teto de tentativas e de tempo: loop de candidato sem
        # limite prendia o motor 25min+ num render duplicado
        # (kids 09:00 em 28/12/2026), bloqueando deploy e grade.
        # Montagem e conferencia DENTRO do loop (01/01/2027): fora
        # dele, candidato torto reprovado na conferencia matava o
        # episodio e o retry deterministico baixava o MESMO filme
        # ate queimar as tentativas e perder a vaga. Reprovou,
        # pula pro proximo e gera limpo na mesma producao.
        prazo = time.monotonic() + 1200
        ultimo_erro = ""
        for candidato in candidatos[:5]:
            _pausa_urgente()
            if time.monotonic() > prazo:
                self.registro.gravar("fontes", "PRAZO",
                                     "20min de candidatos, paro alto", chave)
                break
            try:
                filme = fontes.baixar(
                    candidato, self.cfg.data_dir / "fontes" / serie,
                    self.registro, roteiro=roteiro)
                # Melhores partes ja aqui: filme fora do tema ou sem
                # trecho bom reprova alto e pula pro proximo candidato,
                # nunca entrega torto em silencio.
                corte = midia.cortar(
                    filme, pasta / "corte-916.mp4",
                    segundos=44 if sem_narracao else 52,
                    teto=self.cfg.teto_render, roteiro=roteiro,
                    audio_original=sem_narracao)
                if sem_narracao:
                    linha = midia.linha_tempo_kids(
                        [f["duracao_s"] for f in voz_kids["falas"]],
                        corte["duracao_s"])
                    falas_leg = [{**f, **t} for f, t in
                                 zip(voz_kids["falas"], linha)]
                    leg_kids = midia.legenda_kids(
                        roteiro, corte["duracao_s"], vaga["nome"],
                        pasta / "legenda.ass", falas=falas_leg)
                    montagem = midia.montar_kids(
                        corte, leg_kids, pasta / "video.mp4", pasta,
                        teto=self.cfg.teto_render, voz=voz_kids)
                else:
                    # Imagem do motor na palavra: cada cena ilustra a
                    # frase que fala daquele assunto, intercalada com
                    # o filme (26/12/2026).
                    corte = midia.acoplar_imagens(
                        corte, roteiro, voz, pasta, cfg=self.cfg)
                    montagem = midia.montar(
                        corte, voz, leg, pasta / "video.mp4", pasta,
                        teto=self.cfg.teto_render, serie=serie)
                montagem = {**montagem,
                            "imagens": corte.get("imagens") or []}
                cap = midia.capa(corte, montagem, pasta / "capa.jpg")
                conferencia = midia.conferir(
                    roteiro, filme, montagem, cap, pasta / "quadros.jpg")
                break
            except erros.Pausado:
                raise
            except Exception as exc:
                ultimo_erro = str(exc)
                filme = corte = montagem = cap = conferencia = None
                self.registro.gravar("fontes", "PULOU_CANDIDATO",
                                     f"{candidato['identifier']}: {exc}", chave)
        if not filme or not conferencia:
            raise RuntimeError(
                f"{serie}: nenhuma fonte livre do tema com trecho "
                f"aprovado ({ultimo_erro or 'sem candidato'})")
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
            "imagens": corte.get("imagens") or [],
        }
