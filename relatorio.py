"""Relatório do raio-x: python3 relatorio.py [--csv]"""

import sys

import pesquisa


def _tabela(linhas: list[dict], total: dict) -> str:
    largura = 44
    corpo = [f"{'pergunta':<{largura}} {'respostas':>9} {'risco':>7} {'%':>4}"]
    corpo.append("-" * (largura + 23))
    for linha in linhas:
        texto = linha["pergunta"]
        texto = texto if len(texto) <= largura else texto[: largura - 1] + "…"
        corpo.append(f"{texto:<{largura}} {linha['respostas']:>9} {linha['riscos']:>7} {linha['percentual']:>3}%")
    corpo.append("-" * (largura + 23))
    corpo.append(f"{'TOTAL':<{largura}} {total['respostas']:>9} {total['riscos']:>7} {total['percentual']:>3}%")
    corpo.append("")
    corpo.append(f"Termômetro do cidadão: {total['estado'].upper()}")
    return "\n".join(corpo)


def main() -> None:
    registros = pesquisa.ler()
    linhas = pesquisa.resumo(registros)
    total = pesquisa.termometro(registros)
    if "--csv" in sys.argv:
        print("pergunta,respostas,riscos,percentual")
        for linha in linhas:
            print(f'"{linha["pergunta"]}",{linha["respostas"]},{linha["riscos"]},{linha["percentual"]}')
        print(f'"TOTAL",{total["respostas"]},{total["riscos"]},{total["percentual"]}')
        return
    print(_tabela(linhas, total))


if __name__ == "__main__":
    main()
