"""Erro de pedido (422) separado de erro do motor (500).

Quem comanda o motor é uma IA. Se o payload está errado e o motor
responde 500, ela entende "quebrou" e repete o mesmo texto. Com código,
campo e ação, ela corrige de primeira.
"""


class PedidoInvalido(RuntimeError):
    """Pedido do cliente que não passa na régua: 422, nunca 500."""

    def __init__(self, codigo: str, mensagem: str, campo: str = "",
                 acao: str = "", detalhes=None):
        super().__init__(mensagem)
        self.codigo = codigo
        self.campo = campo
        self.acao = acao
        self.detalhes = list(detalhes or [])

    def corpo(self) -> dict:
        return {
            "ok": False,
            "codigo": self.codigo,
            "erro": str(self),
            "campo": self.campo,
            "acao": self.acao,
            "detalhes": self.detalhes,
        }


class Pausado(RuntimeError):
    """Render longo interrompido entre cenas a pedido do dono.

    Não é erro: o estado foi gravado e o mesmo /longo retoma de onde
    parou. O servidor responde 200 com {"pausado": true} pra IA não
    tratar como falha e reenviar do zero."""

    def corpo(self) -> dict:
        return {"ok": True, "pausado": True, "erro": str(self)}
