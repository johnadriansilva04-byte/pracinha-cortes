"""Campanha de dezembro: um mês inteiro de comercial de presente.

A regra do mês é uma só: ninguém esquece de quem o ama. Cada dia tem o seu
gancho, o seu trio de presentes (a criança, a joia, o vestido) e o seu fecho.
O texto não pede licença: provoca, nomeia o afeto e cobra o gesto.
"""

from datetime import date

BORDAO = "É o Pracinha trazendo o melhor pra você. Pesquisando sempre o melhor pra você."
FECHO_COMUM = "Comenta VITRINE que eu te mando o link da plataforma no direct."

DIAS: dict[int, tuple[str, str, tuple[str, str], str]] = {
    1: (
        "Dezembro começou cobrando",
        "O calendário virou a página e já te cobrou: você sabe o que vai dar de presente?",
        (
            "Todo ano é a mesma coisa: dezembro chega com pressa e você compra no susto, "
            "no preço que sobrar.",
            "Este ano a lista começa hoje, no primeiro dia, com tempo para garimpar.",
        ),
        "Quem compra cedo compra melhor. Quem compra no dia 24 compra o que sobrou.",
    ),
    2: (
        "O brinquedo que a criança vai lembrar",
        "Pensa na cara da criança quando abre o pacote. Você já viu essa cara este ano?",
        (
            "Brinquedo não é gasto: é a memória que ela vai contar daqui a vinte anos.",
            "Tem brinquedo de trinta reais que vale mais que aparelho de mil, se for o certo.",
        ),
        "Não deixa a criança abrir a mão vazia no Natal.",
    ),
    3: (
        "A joia que não pede desculpa",
        "Tem gente que passou o ano inteiro do seu lado e você ainda não escolheu nada.",
        (
            "Joia não é preço, é permanência: fica no pescoço quando a festa acaba.",
            "Uma peça pequena, bem escolhida, diz o que você nunca consegue falar em voz alta.",
        ),
        "Escolhe uma joia e deixa ela fazer o discurso por você.",
    ),
    4: (
        "O vestido que ela vai usar na foto",
        "Você já imaginou a foto da ceia? Ela também já imaginou. E o vestido?",
        (
            "Vestido de festa é o presente que aparece na foto de todo mundo.",
            "Escolhe o tecido, confere a medida, não deixa para a véspera.",
        ),
        "Ela lembra do vestido muito depois de esquecer o preço.",
    ),
    5: (
        "O cheiro que fica na casa",
        "Presente bom é aquele que a pessoa usa e lembra de você sem querer.",
        (
            "Perfume faz isso: entra no ambiente antes da pessoa entrar.",
            "Um frasco certo vale mais que três errados.",
        ),
        "Dá um cheiro, não um objeto. Cheiro não tem devolução.",
    ),
    6: (
        "O presente do homem que não pede nada",
        "Tem um homem na sua vida que nunca pede nada. Você sabe quem é.",
        (
            "Pai, avô, tio, aquele companheiro de trinta anos. Ele não vai pedir, nunca.",
            "Então alguém tem que adivinhar por ele.",
        ),
        "Presente de quem não pede é o que mais emociona. Porque não era obrigação.",
    ),
    7: (
        "Amigo secreto sem vexame",
        "Sorteou o amigo secreto e já ficou com aquele medo de dar coisa errada?",
        (
            "Amigo secreto não é leilão de preço: é escolha certeira dentro de um limite.",
            "Brinquedo bobo, caneca boa, perfume pequeno: o certo é o que a pessoa usa.",
        ),
        "O vexame não vem do valor. Vem do descuido.",
    ),
    8: (
        "A casa que recebe todo mundo",
        "Quem recebe a família toda na ceia é sempre a mesma pessoa. Já pensou nela?",
        (
            "Ela passa o mês inteiro arrumando a casa dos outros e ganha o quê?",
            "Uma peça de cozinha boa dura anos e é usada na frente de todos.",
        ),
        "Presente de casa é presente de quem cuida. Não deixa passar.",
    ),
    9: (
        "O presente que ninguém devolve",
        "Já reparou que presente de tecnologia nunca volta para a loja?",
        (
            "Fone, caixinha de som, aquele acessório que resolve a vida: a pessoa usa no mesmo dia.",
            "Eletrônico certo é o presente que vira rotina.",
        ),
        "Dá algo que ela use amanhã, não em dezembro do ano que vem.",
    ),
    10: (
        "Dez dias e a lista ainda em branco",
        "Ainda faltam dez dias. Você já sabe o que vai dar para cada um?",
        (
            "Quem espera o dia 20 compra o que sobrou na prateleira e paga o preço da pressa.",
            "Dez dias é tempo de sobra para garimpar com calma.",
        ),
        "A lista de hoje é o sossego do dia 24.",
    ),
    11: (
        "A mulher que cuida de todos",
        "Ela lembrou do presente de todo mundo. Alguém lembrou do dela?",
        (
            "A mulher que organiza a casa, o trabalho e a ceia costuma ser a última da lista.",
            "Não seja o esquecimento dela este ano.",
        ),
        "Presente para quem cuida é dívida de gratidão, não de obrigação.",
    ),
    12: (
        "O silêncio de quem não pede",
        "Ele disse 'não precisa'. Você acredita nisso mesmo?",
        (
            "'Não precisa' é o jeito educado de dizer 'eu não quero incomodar'.",
            "Presente bom é o que a pessoa não pediu porque não quis dar trabalho.",
        ),
        "Compra o que ele nunca compraria para si.",
    ),
    13: (
        "Doze dias, e o presente da mãe?",
        "Todo mundo já sabe o que vai dar para os amigos. E para ela?",
        (
            "Mãe é quem mais recebe 'depois eu vejo' e menos recebe caixa com laço.",
            "Joia, vestido, perfume: escolhe um e faz direito.",
        ),
        "Não deixa o presente mais importante para o último dia.",
    ),
    14: (
        "A pressa começa hoje",
        "A partir de hoje, cada dia que passa o frete fica mais caro e a escolha pior.",
        (
            "Quinze de dezembro é a fronteira: antes, escolha; depois, sorte.",
            "Quem compra hoje ainda escolhe cor, tamanho e preço.",
        ),
        "Antecipar não é ansiedade. É economia.",
    ),
    15: (
        "Dez dias e o correio",
        "Sabe o que chega depois do Natal? Presente comprado em cima da hora.",
        (
            "Entrega tem prazo e o prazo não negocia com a sua boa vontade.",
            "Quem quer ver a cara da pessoa abrindo o pacote compra agora.",
        ),
        "Presente atrasado é presente sem a melhor parte: o espanto.",
    ),
    16: (
        "O presente que não se compra",
        "Tem presente que não se compra: presença. Mas o outro também conta.",
        (
            "Você vai estar lá, na mesa, na ceia, no abraço. Isso ninguém embala.",
            "O que se embala é o carinho que sobra quando a conversa acaba.",
        ),
        "Dá presença o ano inteiro e um presente no dia 25.",
    ),
    17: (
        "Brinquedo caro não é amor maior",
        "Já viu gente endividar o ano para comprar um brinquedo que quebra em janeiro?",
        (
            "Criança não mede preço, mede vontade atendida.",
            "Brinquedo certo, bem escolhido, ganha do caro sem graça.",
        ),
        "Escolhe com a criança na cabeça, não com o vizinho na cabeça.",
    ),
    18: (
        "A joia que passa de mão em mão",
        "Joia boa não fica numa gaveta: ela é usada, herdada e contada.",
        (
            "Um anel, um brinco, um colar: peça que atravessa gerações.",
            "Ouro e prata não pedem atualização.",
        ),
        "Presente que dura mais que você é presente de verdade.",
    ),
    19: (
        "O vestido da ceia",
        "A ceia tem foto. A foto fica. O vestido aparece nela para sempre.",
        (
            "Escolhe um vestido que sirva hoje e no ano que vem.",
            "Confortável o suficiente para dançar, bonito o suficiente para a foto.",
        ),
        "Ela vai olhar essa foto durante anos. Faz valer.",
    ),
    20: (
        "Cinco dias",
        "Cinco dias. Ainda dá tempo de fazer bonito, mas acabou o tempo de enrolar.",
        (
            "A partir de hoje a lista encolhe: quem ficou de fora, fica de fora.",
            "Prioriza: a criança, a mulher, a mãe. O resto é conversa.",
        ),
        "Cinco dias é muito, se você usar hoje.",
    ),
    21: (
        "A noite mais longa",
        "Hoje é a noite mais longa do ano. Boa hora para lembrar de quem te ama.",
        (
            "No escuro a gente enxerga o que a correria esconde: quem esteve junto.",
            "Tem gente que passou o ano te segurando sem pedir nada em troca.",
        ),
        "Presente é a forma educada de dizer 'eu vi o que você fez por mim'.",
    ),
    22: (
        "Três dias e o presente do amigo oculto",
        "Sorteou e ainda não comprou? Três dias. Vai resolver hoje ou vai dar o clássico?",
        (
            "O clássico é o presente genérico que ninguém quer e todos agradecem.",
            "Tem coisa boa em qualquer faixa de preço: é só escolher com atenção.",
        ),
        "Não seja o amigo que deu o presente sem pensar.",
    ),
    23: (
        "Véspera da véspera",
        "Amanhã é véspera. Se hoje passar em branco, amanhã é fila.",
        (
            "Fila, preço cheio, prateleira vazia, vendedor cansado. Esse é o dia 24.",
            "Hoje ainda tem escolha e ainda tem entrega.",
        ),
        "Resolve hoje e passa o dia 24 sentado.",
    ),
    24: (
        "Véspera de Natal",
        "Hoje é o dia em que todo mundo lembra de todo mundo ao mesmo tempo.",
        (
            "Se ainda falta um presente, ainda dá: o link está aqui, a escolha é sua.",
            "E se já está tudo pronto, então o trabalho é só o abraço.",
        ),
        "Amanhã a mesa está posta. Hoje é o último dia para o pacote.",
    ),
    25: (
        "Natal",
        "Hoje não se vende nada. Hoje se agradece.",
        (
            "O presente que você deu hoje vai ser lembrado mais que o preço que você pagou.",
            "Quem recebeu, recebeu. Quem não recebeu, ainda pode receber até o Ano-Novo.",
        ),
        "Feliz Natal, companheiro. Que a mesa esteja cheia e a conta, sob controle.",
    ),
    26: (
        "O dia da troca",
        "Errou o tamanho? Errou a cor? Hoje é o dia de consertar sem drama.",
        (
            "Troca não é vergonha: é ajuste. O importante é ter lembrado da pessoa.",
            "E se ainda falta presente para alguém, o prazo agora é o Ano-Novo.",
        ),
        "Conserta hoje, antes que a correria do réveillon engula a semana.",
    ),
    27: (
        "A sobra do ano",
        "Sobrou presente, sobrou comida, sobrou cansaço. E sobrou vontade de fazer diferente.",
        (
            "Dezembro mostra quem a gente lembrou. Janeiro mostra quem a gente esqueceu.",
            "Ainda dá tempo de acertar com quem ficou de fora.",
        ),
        "Não fecha o ano devendo um gesto.",
    ),
    28: (
        "Três dias para o réveillon",
        "Roupa branca, mesa posta, gente na sua casa: você já pensou no que falta?",
        (
            "Réveillon é ceia de novo, com outra roupa e a mesma promessa.",
            "O que faltou no Natal ainda dá para resolver agora.",
        ),
        "Ano novo começa com o que você resolveu no dia 28.",
    ),
    29: (
        "A roupa do réveillon",
        "Roupa de réveillon é a foto que abre o ano. Já escolheu?",
        (
            "Vestido claro, camisa boa, peça que atravessa a virada e o verão inteiro.",
            "Comprar agora é ter escolha; comprar no dia 31 é aceitar o que sobrou.",
        ),
        "Começa o ano na foto que você vai gostar de ver.",
    ),
    30: (
        "Penúltimo dia",
        "Amanhã é a virada. Hoje é o último dia com calma.",
        (
            "Depois de hoje, tudo é correndo e tudo é mais caro.",
            "Se falta alguma coisa, é agora ou nunca.",
        ),
        "Deixa o ano terminar com a lista riscada.",
    ),
    31: (
        "Réveillon",
        "Hoje é o último dia do ano. O que você quer deixar resolvido antes da meia-noite?",
        (
            "Um gesto, um presente, uma ligação: o ano fecha melhor com conta paga e carinho dado.",
            "Amanhã é outro ano, mas a pessoa é a mesma. E ela lembra.",
        ),
        "Que 2026 te encontre com a consciência leve e a mesa cheia.",
    ),
}

PRIMEIRO_DE_JANEIRO = (
    "Primeiro dia",
    "Ano novo não apaga dívida nem atraso. Mas abre a chance de fazer certo desde o começo.",
    (
        "O presente de janeiro é o que você não deu em dezembro, com o pedido de desculpa junto.",
        "E é também a promessa de não repetir a correria no fim do ano que vem.",
    ),
    "Começa o ano devendo um carinho? Paga hoje.",
)


def peca(dia: int) -> dict:
    """A peça do dia: gancho, trio de presentes e fecho, no formato do comercial."""
    titulo, gancho, corpo, fecho = DIAS.get(int(dia), DIAS[1])
    return {
        "titulo": titulo,
        "linhas": (gancho, *corpo, fecho),
        "chave": "VITRINE",
        "padrao": ("a plataforma", ""),
    }


def do_ano_novo() -> dict:
    titulo, gancho, corpo, fecho = PRIMEIRO_DE_JANEIRO
    return {
        "titulo": titulo,
        "linhas": (gancho, *corpo, fecho),
        "chave": "VITRINE",
        "padrao": ("a plataforma", ""),
    }


def ativa(quando: date | None = None) -> bool:
    """De 1º de dezembro ao primeiro de janeiro: o mês do presente."""
    hoje = quando or date.today()
    return (hoje.month == 12) or (hoje.month == 1 and hoje.day == 1)


def do_dia(quando: date | None = None) -> dict:
    """A peça que vale hoje, com o bordão do mês no fim."""
    hoje = quando or date.today()
    escolhida = do_ano_novo() if (hoje.month == 1 and hoje.day == 1) else peca(hoje.day)
    escolhida["linhas"] = (*escolhida["linhas"], BORDAO, FECHO_COMUM)
    return escolhida


def mes() -> list[dict]:
    """O mês inteiro, para conferir roteiro por roteiro."""
    return [peca(dia) for dia in sorted(DIAS)] + [do_ano_novo()]
