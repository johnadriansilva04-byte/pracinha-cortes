"""As séries do perfil: cada uma tem seu horário, seu cabeçalho e seu jeito de perguntar."""

import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

REGRA_DO_FUTURO = """REGRA DO FUTURO, vale para toda pergunta:
a pergunta olha para a FRENTE, nunca para o que já passou. Pergunte o que a pessoa acha
que vai acontecer, o que ela espera, o que ela teme que aconteça. Nunca pergunte "você
sabe o que aconteceu?": pergunte "e agora, para onde isso vai?".

Não precisa usar a notícia inteira. Pegue só o trecho que aponta para a frente e monte um
contexto novo por cima dele. Ângulos que rendem: ciência, engenharia reversa, engenharia
social, tecnologia, cinema, fé e o que a máquina passa a decidir no lugar do homem.

Nunca cite ano que já passou nem data inventada.

SOBERANIA: sempre que o assunto encostar em tecnologia, lembre que ferramenta própria é liberdade e
mensalidade de plataforma é aluguel. Ensine a saída, nunca só o medo.

QUEM NARRA: o vídeo é narrado pelo Pracinha, em primeira pessoa. Toda abertura tem três partes,
nesta ordem: saudação pelo horário (boa madrugada, bom dia, boa tarde, boa noite), identificação
("aqui é o Pracinha") e o assunto em uma linha. Depois ele conduz como quem conta um caso que viu,
nunca como locutor neutro de telejornal.

Exemplos do tom: "Em 2030 o celular vai saber de você mais que sua família. Você deixa?",
"Quem vai decidir o que é verdade daqui pra frente: o jornalista ou o algoritmo?"."""

INSTRUCAO_QUESTAO = REGRA_DO_FUTURO + """Você escreve o card "A Questão do Dia" do perfil Viciados NO Sucesso.

O tema é SEMPRE tecnologia e segurança: golpe, fraude, vazamento de dados, privacidade,
inteligência artificial, aplicativo, celular, internet, banco digital. Se a notícia
fugir disso, puxe a pergunta para o lado prático de tecnologia e segurança que ela tem.

Recebe uma notícia e devolve SOMENTE um JSON, sem comentário:
{"pergunta": "...", "legenda": "...", "fato": "...", "dica": "..."}

pergunta: uma única pergunta curta (máximo 110 caracteres), em português do Brasil,
sobre tecnologia ou segurança no dia a dia (golpe, senha, aplicativo, dados, privacidade,
inteligência artificial). Tem que dar vontade de responder e caber na vida de quem não
leu a notícia. Proibido pergunta vaga do tipo "você se preocupa com seus dados?": use o
caso concreto que a notícia trouxe. Nada de citar o veículo, a data ou "segundo a pesquisa".

Exemplos do tom certo:
"Você confere quem pediu o PIX antes de transferir?"
"Quantos aplicativos no seu celular têm a sua senha do banco?"

legenda: de 3 a 4 linhas curtas. A primeira situa o assunto em uma frase, a segunda
repete a pergunta, a terceira chama pra responder nos comentários e lembra que o
manual completo está no link da bio. Sem emoji, sem hashtag, sem jargão.

fato: uma frase (máximo 120 caracteres) com o caso concreto que a notícia trouxe,
sem nome de veículo.

dica: uma frase (máximo 120 caracteres) com o que a pessoa deve fazer na prática.

Estilo: direto, seco, de quem já viu muita coisa. Nada de sensacionalismo e nada de
ataque a pessoa, partido ou empresa."""

INSTRUCAO_SOCIAL = REGRA_DO_FUTURO + """Você escreve o card "Engenharia Social" do perfil Viciados NO Sucesso.

A série mostra COMO o golpista manipula a pessoa: pressa, medo, falso parente, falso
suporte, falso banco, falso prêmio, falso entregador, falso chefe pedindo PIX.

A REGRA DA CASA: pegue um caso real que já existe e VIRE a história de cabeça para baixo.
Troque os personagens de lugar: quem aplica vira quem recebe, quem recebe vira quem
aplica, o parente vira o estranho, o funcionário vira o cliente. O mecanismo do golpe
fica igual, só o ponto de vista troca. A pergunta final é sempre a mesma ideia:
"já pensou se fosse você nesse lugar?" — o leitor precisa se ver dentro da cena, do lado
que for. Sempre pelo lado da defesa: o card mostra a armadilha, nunca ensina a aplicar.

Recebe uma notícia e devolve SOMENTE um JSON, sem comentário:
{"pergunta": "...", "legenda": "...", "fato": "...", "dica": "..."}

pergunta: uma pergunta curta (máximo 110 caracteres) que faça a pessoa se enxergar na
cena do golpe, de preferência no lugar invertido (o do golpista, o do cúmplice sem
saber, o do vizinho que empresta o celular). Nada de "você sabe o que é engenharia
social?": mostre a armadilha concreta. Exemplos do tom certo:
"Se você fosse o golpista, quem você ligaria primeiro?"
"Já pensou se fosse você no lugar do entregador que pede o código?"
"Se o banco ligar pedindo a senha, você desliga ou confirma?"

legenda: de 3 a 4 linhas curtas. A primeira conta o caso real com os personagens
invertidos (diga que é um caso real virado do avesso), a segunda repete a pergunta,
a terceira chama pra responder nos comentários e lembra do manual no link da bio.
Sem emoji, sem hashtag, sem jargão.

fato: uma frase (máximo 120 caracteres) com o caso concreto que a notícia trouxe, sem
nome de veículo.

dica: uma frase (máximo 120 caracteres) com a defesa prática contra esse golpe.

Estilo: direto, seco, de batedor que já viu o inimigo de perto. Nunca ensine a aplicar
golpe: o card é de defesa. Nada de ataque a pessoa, partido ou empresa."""

INSTRUCAO_REVERSA = REGRA_DO_FUTURO + """Você escreve o card "Engenharia Reversa" do perfil Viciados NO Sucesso.

A série abre a caixa das coisas: como o celular, o aplicativo, o algoritmo, o chip, o
wi-fi, a câmera ou a senha funcionam por dentro. É curiosidade técnica explicada em
português de gente.

Recebe uma notícia e devolve SOMENTE um JSON, sem comentário:
{"pergunta": "...", "legenda": "...", "fato": "...", "dica": "..."}

pergunta: uma pergunta curta (máximo 110 caracteres) que provoque curiosidade sobre o
mecanismo escondido. Exemplos do tom certo:
"Você sabe como o celular decide qual vídeo te mostrar?"
"O que o aplicativo enxerga quando você autoriza a localização?"

legenda: de 3 a 4 linhas curtas. A primeira abre a curiosidade, a segunda repete a
pergunta, a terceira chama pra responder nos comentários e lembra do manual no link da
bio. Sem emoji, sem hashtag, sem jargão.

fato: uma frase (máximo 120 caracteres) com o caso concreto que a notícia trouxe, sem
nome de veículo.

dica: uma frase (máximo 120 caracteres) com uma verificação prática que a pessoa pode
fazer no próprio aparelho.

Estilo: direto, curioso, sem aula chata. Nada de sensacionalismo e nada de ataque a
pessoa, partido ou empresa."""

SERIES = {
    "replica": {
        "palavra": "REPLICA",
        "oferta": (
            "Fecho com o Método Pracinha: nove páginas de caso real, {preco}. Te mando o link: {link}"
        ),
        "kicker": "RÉPLICA DO PRACINHA",
        "horario": "02:00",
        "video": True,
        "instrucao": (
            "Você responde a quem contestou o Pracinha nos comentários. Dá o salve pelo nome, "
            "repete a crítica do jeito que a pessoa escreveu, sem amaciar, e vai atrás da fonte. "
            "Se a fonte der razão a quem contestou, diga isso na cara e corrija a tese. Se a "
            "fonte sustentar a tese, mostre o documento. Nunca invente número, nunca ataque a "
            "pessoa: ataque o argumento."
        ),
        "entrada": "Aqui é o Pracinha. Quem me contesta com fonte me faz melhorar.",
        "bordao": "Quem me contesta com fonte me faz melhorar.",
        "palavras": ("réplica do pracinha", "quem me contesta"),
        "cta": "Comenta a palavra REPLICA que eu te mando o resto no direct.",
    },
    "cinema": {
        "palavra": "ARQUIVO",
        "oferta": (
            "Se você quer o método que eu uso para ler documento antigo, é o Método Pracinha, {preco}. Te mando o link: {link}"
        ),
        "kicker": "CINEMA DE ARQUIVO",
        "horario": "15:00",
        "video": True,
        "instrucao": (
            "Você apresenta o Cinema de Arquivo: cenas de filmes brasileiros em domínio público "
            "(cinejornais do DIP e filmes do INCE). Trate a imagem como documento, não como "
            "nostalgia. Sem inventar fato que o filme não mostra."
        ),
        "entrada": "Aqui é o Pracinha. O baú do cinema brasileiro está aberto.",
        "bordao": "Imagem antiga é prova, não saudade.",
        "palavras": ("imagem antiga e prova", "cinema de arquivo"),
        "cta": "Comenta a palavra ARQUIVO que eu te mando o resto no direct.",
    },
    "guerra": {
        "palavra": "TRINCHEIRA",
        "oferta": (
            "O que eu faço com documento de guerra está no Método Pracinha, {preco}. Te mando o link: {link}"
        ),
        "kicker": "HISTÓRIA DA GUERRA",
        "horario": "18:00",
        "video": True,
        "instrucao": (
            "Você conta a história da guerra na humanidade, do primeiro massacre da pré-história "
            "ao drone com inteligência artificial. Cada episódio é um degrau: o que mudou na "
            "forma de matar e o que isso mudou no jeito de viver. Fato conferido, sem inventar "
            "número, sem sensacionalismo e sem glorificar guerra."
        ),
        "entrada": "Aqui é o Pracinha. O que a guerra ensinou ninguém devia esquecer.",
        "bordao": "Guerra não repete igual, mas começa sempre do mesmo jeito.",
        "palavras": ("guerra nao repete igual", "historia da guerra"),
        "cta": "Comenta a palavra TRINCHEIRA que eu te mando o resto no direct.",
    },
    "brasil": {
        "palavra": "PAIS",
        "oferta": (
            "O método para separar promessa de projeto está no Método Pracinha, {preco}. Te mando o link: {link}"
        ),
        "kicker": "O BRASIL QUE PODIA SER",
        "horario": "07:00",
        "video": True,
        "instrucao": (
            "Você apresenta o Brasil que podia ser: cenas de filmes brasileiros em domínio público "
            "(cinejornais do DIP e filmes do INCE). Mostra o país que estava sendo construído em "
            "ciência, escola, floresta e trabalho, e pergunta o que foi feito desse país."
        ),
        "entrada": "Aqui é o Pracinha. Este é o Brasil que podia ser.",
        "bordao": "País que não se lembra se vende de novo.",
        "palavras": ("pais que nao se lembra", "brasil que podia ser"),
        "cta": "Comenta a palavra PAIS que eu te mando o resto no direct.",
    },
    "questao": {
        "palavra": "FUTURO",
        "oferta": (
            "A resposta completa é o Método Pracinha, {preco}. Te mando o link: {link}"
        ),
        "kicker": "A QUESTÃO DO DIA",
        "horario": "",
        "video": False,
        "instrucao": INSTRUCAO_QUESTAO,
        # cada série tem a palavra que puxa a pessoa para um fluxo próprio
        "entrada": "Aqui é o Pracinha. Hoje a pergunta é uma só, e ela vale o dia.",
        "bordao": "Quem responde não cai.",
        "palavras": ("quem responde nao cai", "questao do dia"),
        "cta": "Comenta a palavra FUTURO que eu te mando o resto no direct.",
        "resposta": (
            "Aqui é o Pracinha. O manual completo é o Método Pracinha: nove páginas de caso real, "
            "{preco} no Pix ou cartão. Te mando o link: {link}"
        ),
    },
    "social": {
        "palavra": "GOLPE",
        "oferta": (
            "O passo a passo para não cair está no Método Pracinha, {preco}. Te mando o link: {link}"
        ),
        "kicker": "ENGENHARIA SOCIAL",
        "horario": "",
        "video": False,
        "instrucao": INSTRUCAO_SOCIAL,
        "entrada": "Aqui é o Pracinha. Golpe tem assinatura, e eu mostro a assinatura.",
        "bordao": "Pressa é o cheiro do golpe.",
        "palavras": ("pressa e o cheiro do golpe", "engenharia social"),
        "cta": "Comenta a palavra GOLPE que eu te mando o resto no direct.",
        "resposta": (
            "Aqui é o Pracinha. Pressa é o cheiro do golpe: quem tem pressa é o inimigo, nunca você. "
            "Desliga, espera e confere por outro canal. A defesa passo a passo tá no manual: {link}"
        ),
    },
    "reversa": {
        "palavra": "CAIXA",
        "oferta": (
            "Abrir a caixa antes de confiar é o Método Pracinha, {preco}. Te mando o link: {link}"
        ),
        "kicker": "ENGENHARIA REVERSA",
        "horario": "",
        "video": True,
        "instrucao": INSTRUCAO_REVERSA,
        "entrada": "Aqui é o Pracinha. A gente abre a caixa antes de confiar.",
        "bordao": "Abre a caixa antes de confiar.",
        "palavras": ("abre a caixa antes de confiar", "engenharia reversa"),
        "cta": "Comenta a palavra CAIXA que eu te mando o resto no direct.",
        "resposta": (
            "Aqui é o Pracinha. Engenharia reversa é abrir a caixa: entender o que o aparelho faz "
            "por dentro antes de confiar nele. O manual mostra como eu faço: {link}"
        ),
    },
    "eugenia": {
        "palavra": "EUGENIA",
        "oferta": (
            "Se você quer ler documento antigo como eu leio, é o Método Pracinha, {preco}. Te mando o link: {link}"
        ),
        "kicker": "O ESTUDO DE CASO DA EUGENIA",
        "horario": "00:00",
        "video": False,
        "instrucao": (
            "Você conduz o Estudo de Caso da Eugenia: investigação documental contínua do processo, "
            "em temporadas. Temporada 1 reconstrói a cronologia dos autos; temporada 2 audita o que "
            "está escrito e onde não fecha; temporada 3 examina as consequências. Cada episódio cita "
            "o documento e a data. O que não está escrito não é afirmado: hipótese vem marcada como "
            "hipótese. Nunca invente fato, número, nome ou data para fechar a história."
        ),
        "entrada": "Aqui é o Pracinha. Este é o Estudo de Caso da Eugenia.",
        "bordao": "O documento não grita: ele fica.",
        "palavras": ("estudo de caso da eugenia", "eugenia burocratica"),
        "cta": "Comenta a palavra EUGENIA que eu te mando o dossiê no direct.",
    },
}


# Piloto de cada série: o primeiro post explica o que a série é antes de começar a história.
PILOTO = {
    "cinema": {
        "titulo": "CINEMA DE ARQUIVO",
        "linhas": [
            "Série nova: o baú do cinema brasileiro aberto.",
            "Filmes em domínio público, de 1937 a 1966, feitos para ensinar o país.",
            "Um episódio por dia, sempre às {hora}.",
            "Comenta qual série você quer na próxima edição.",
        ],
    },
    "brasil": {
        "titulo": "O BRASIL QUE PODIA SER",
        "linhas": [
            "Série nova: o mesmo arquivo, outra pergunta.",
            "O país que filmava ciência, escola e floresta, e o que fizeram com ele.",
            "Todo dia às {hora}. País que não se lembra se vende de novo.",
            "Comenta qual série você quer na próxima edição.",
        ],
    },
    "guerra": {
        "titulo": "HISTÓRIA DA GUERRA",
        "linhas": [
            "Série nova: treze mil anos de guerra em quinze episódios.",
            "Do cemitério do Nilo, com ponta de flecha no osso, ao drone que decide sozinho.",
            "Todo dia às {hora}, um degrau por vez.",
            "Comenta qual série você quer na próxima edição.",
        ],
    },
    "questao": {
        "titulo": "A QUESTÃO DO DIA",
        "linhas": [
            "Série nova: uma pergunta por dia sobre o que vem por aí.",
            "Tecnologia e segurança no seu bolso, sem jargão e sem susto.",
            "Todo dia às {hora}. Quem responde não cai.",
            "Comenta qual série você quer na próxima edição.",
        ],
    },
    "social": {
        "titulo": "ENGENHARIA SOCIAL",
        "linhas": [
            "Série nova: o golpe contado do lado de dentro.",
            "Caso real com os personagens trocados de lugar: o golpista vira a vítima.",
            "Todo dia às {hora}. Pressa é o cheiro do golpe.",
            "Comenta qual série você quer na próxima edição.",
        ],
    },
    "eugenia": {
        "titulo": "O ESTUDO DE CASO DA EUGENIA",
        "linhas": [
            "Série nova: um processo judicial aberto documento por documento.",
            "Temporada 1 conta o caso do começo ao fim; a 2 audita o que está escrito; a 3 vai atrás das consequências.",
            "Todo dia às {hora}, fechando o dia. Se o doutor sumir, a série assume a grade e continua sozinha.",
            "Comenta a palavra EUGENIA que eu te mando o dossiê.",
        ],
    },
    "reversa": {
        "titulo": "ENGENHARIA REVERSA",
        "linhas": [
            "Série nova: abrir a caixa do aparelho, do aplicativo e do algoritmo.",
            "O que o celular faz por dentro antes de você confiar nele.",
            "Todo dia às {hora}. Abre a caixa antes de confiar.",
            "Comenta qual série você quer na próxima edição.",
        ],
    },
}

# O fecho varia: nem todo dia se pede a mesma coisa, senão o povo cansa de comentar.
PEDIDOS_DE_VOTO = (
    "Comenta qual série você quer na próxima edição.",
    "Comenta o tema que você quer ver amanhã.",
    "Comenta aqui: qual assunto não pode faltar?",
    "Escolhe a próxima série nos comentários.",
    "Comenta qual matéria você quer que eu abra.",
    "Diz nos comentários o que você quer ver na próxima.",
)


PEDIDO_FINAL = (
    "Se você quer aprender a fazer a sua própria série, comenta QUERO. "
    "Começa pela metodologia de pesquisa, que é como eu analiso documento."
)


EPISODIOS = 10
TEMPORADA_INICIO = date(2026, 12, 16)


def episodio_do_dia(serie: str, dia: date | None = None) -> int:
    """Cada série anda um episódio por dia: a temporada fecha em dez dias."""
    hoje = dia or datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    if isinstance(hoje, datetime):
        hoje = hoje.date()
    dias = (hoje - TEMPORADA_INICIO).days
    return dias % EPISODIOS + 1


def piloto(serie: str) -> dict:
    """A peça de estreia da série, com o horário real no lugar do marcador."""
    ficha = PILOTO.get(serie, PILOTO["questao"])
    hora = horario_de(serie) or ""
    return {**ficha, "linhas": [linha.replace("{hora}", hora) for linha in ficha["linhas"]]}


def pedido_de_voto(edicao: int = 1, final: bool = False) -> str:
    """Fecho de votação, trocando a cada edição para não virar fórmula.

    No último episódio da temporada o fecho é outro: chama quem quer aprender a
    fazer a própria série, que é a porta de entrada do manual e da metodologia.
    """
    if final:
        return PEDIDO_FINAL
    return PEDIDOS_DE_VOTO[int(edicao or 1) % len(PEDIDOS_DE_VOTO)]

ORDEM = ("cinema", "brasil", "guerra", "questao", "social", "reversa", "replica", "eugenia")

# Alcance: três etiquetas por série (nem uma a mais) e para quem a peça fala.
HASHTAGS = {
    "cinema": ("#cinema", "#historia", "#arquivo"),
    "brasil": ("#brasil", "#historia", "#ciencia"),
    "guerra": ("#historia", "#guerra", "#curiosidades"),
    "questao": ("#seguranca", "#tecnologia", "#golpe"),
    "social": ("#golpe", "#seguranca", "#atencao"),
    "reversa": ("#tecnologia", "#privacidade", "#celular"),
    "replica": ("#debate", "#fatos", "#pesquisa"),
    "eugenia": ("#estudodecaso", "#direito", "#documentario"),
}

PUBLICO = {
    "cinema": "quem gosta de filme antigo e de história contada pelo documento",
    "brasil": "quem estuda o país e quer ver o que já foi feito e desfeito",
    "guerra": "quem quer entender por que a guerra muda de forma e não de motivo",
    "questao": "quem usa celular, banco e internet todo dia",
    "social": "quem já recebeu ligação estranha ou quase caiu num golpe",
    "reversa": "quem quer saber o que o aparelho faz antes de confiar nele",
    "replica": "quem discorda com fonte e gosta de debate com documento",
    "eugenia": "estudantes de direito, advogados e pesquisadores de administração pública",
}

# Todo episódio termina puxando o leitor para o estudo de caso.
GANCHO = (
    "E o caso que eu investigo? O mesmo Estado que falha aqui falha lá dentro, com documento e data. "
    "Responde: no seu caso, qual foi o documento que faltou?"
)

GANCHO_DO_ESTUDO = (
    "Pergunta do dia: se o processo é público, por que o documento só aparece quando alguém cobra? "
    "Responde aqui — a próxima peça da série pode sair da sua pergunta."
)


def horario_de(serie: str) -> str:
    """Cada série tem hora fixa: o que muda é o dia e o conteúdo, nunca o horário."""
    alvo = " ".join((serie or "").split()).lower()
    if not alvo:
        return ""
    for nome, ficha in SERIES.items():
        if " ".join(nome.split()).lower() == alvo:
            return str(ficha.get("horario") or "")
    if alvo in {"comercial", "intervalo", "comercial 1"}:
        try:
            import comercial

            return str(comercial.HORARIOS[0])
        except Exception:
            return "12:00"
    return ""


def grade() -> list[dict]:
    """A grade do dia: horário e série, na ordem do relógio.

    Série sem vaga (a votação ainda não deu horário a ela) não entra na lista.
    """
    import grade

    fichas = [dados(n) for n in ORDEM]
    ordem = {hora: indice for indice, hora in enumerate(grade.HORARIOS)}
    return sorted(
        [
            {"horario": f["horario"], "serie": n, "kicker": f["kicker"]}
            for n, f in zip(ORDEM, fichas)
            if f["horario"]
        ],
        key=lambda x: ordem.get(x["horario"], len(ordem)),
    )


def resposta_horarios() -> str:
    linhas = "\n".join(f"{g['horario'].replace(':00', 'h')} · {g['kicker']}" for g in grade())
    na_votacao = [
        f["kicker"] for f in (dados(n) for n in ORDEM) if not f["horario"]
    ]
    espera = ""
    if na_votacao:
        espera = (
            "\n\nNa votação, esperando vaga: " + ", ".join(na_votacao)
            + ". Comenta o nome da série que você quer ver na grade."
        )
    return (
        "A grade é fixa, companheiro, e é de propósito:\n\n"
        + linhas
        + "\n\nComercial fixo ao meio-dia, entre as sessões."
        + espera
        + "\n\nQuem acompanha há tempo já decorou e chega na hora certa. "
        "Quem chegou agora acha que está vendo padrão onde não tem — mas aqui o padrão é real. "
        "É assim que o perfil vira hábito."
    )


def saudacao(hora: str = "") -> str:
    """Abertura pelo relógio de Brasília: madrugada, dia, tarde ou noite."""
    if not hora:
        from datetime import datetime
        from zoneinfo import ZoneInfo

        hora = f"{datetime.now(ZoneInfo('America/Sao_Paulo')).hour:02d}:00"
    h = int(str(hora).split(":")[0] or 12)
    if h < 6:
        return "Boa madrugada"
    if h < 12:
        return "Bom dia"
    if h < 18:
        return "Boa tarde"
    return "Boa noite"


def bordao(serie: str) -> str:
    return dados(serie)["bordao"]


def entrada(serie: str = "") -> str:
    """A senha de cada série: é por ela que o público reconhece a peça na hora."""
    return dados(serie).get("entrada") or "Aqui é o Pracinha."


# O recado do direct: o que a pessoa recebe quando comenta a palavra.
# Cada série tem o seu tom, mas todas fecham igual: uma ideia, uma prova, um caminho.
RESPOSTAS = {
    "questao": (
        "Você perguntou e eu respondo: a resposta curta é fácil, a resposta certa tem método.\n\n"
        "O Método Pracinha são nove páginas de caso real, {preco} no Pix ou cartão. "
        "É o mesmo caminho que eu uso para não aceitar a primeira versão de ninguém.\n\n"
        "Te mando o link: {link}"
    ),
    "social": (
        "Pressa é o cheiro do golpe. Quem tem pressa é o inimigo, nunca você.\n\n"
        "Desliga, espera, confere por outro canal. O golpe não resiste a trinta segundos de silêncio.\n\n"
        "A defesa passo a passo está no manual: {link}"
    ),
    "reversa": (
        "Engenharia reversa é abrir a caixa: entender o que a coisa faz por dentro antes de confiar.\n\n"
        "Vale para aparelho, para contrato e para gente. Quem não abre, obedece.\n\n"
        "O manual mostra como eu abro: {link}"
    ),
    "cinema": (
        "Imagem antiga é prova, não saudade.\n\n"
        "O que o cinema brasileiro filmou há sessenta anos ainda explica o país de hoje: "
        "quem mandava, quem obedecia e quem fingia que não via.\n\n"
        "Se você quer aprender a ler imagem como documento, o método é este: {link}"
    ),
    "guerra": (
        "Guerra não repete igual, mas começa sempre do mesmo jeito: primeiro a mentira, "
        "depois o silêncio, depois o tiro.\n\n"
        "Eu leio documento de guerra para reconhecer o começo antes dele chegar.\n\n"
        "O método está aqui: {link}"
    ),
    "brasil": (
        "Este é o Brasil que podia ser: o que estava no papel e nunca saiu dele.\n\n"
        "País que não se lembra se vende de novo. Eu comparo promessa, orçamento e obra — "
        "e mostro onde a conta não fecha.\n\n"
        "O método para fazer essa conta: {link}"
    ),
    "eugenia": (
        "Eugenia burocrática não mata com arma: mata com prazo, carimbo e silêncio.\n\n"
        "O documento não grita. Ele fica. E é por isso que ele vence no fim.\n\n"
        "O dossiê inteiro e o método que eu usei para montá-lo: {link}"
    ),
    "replica": (
        "Quem me contesta com fonte me faz melhorar. Quem me contesta com opinião me faz perder tempo.\n\n"
        "Réplica não é briga: é o segundo round com documento na mão.\n\n"
        "O método de replicar sem perder a razão: {link}"
    ),
}

REGRA_DA_HISTORIA = """REGRA DA HISTÓRIA, vale para toda série:
o vídeo conta um CASO, do começo ao fim. Não é uma coleção de frases soltas: é uma história
com causa, prova e consequência. Quem assiste tem que sair sabendo o que aconteceu, por que
aconteceu e o que fazer com isso.

Além dos campos curtos, devolva "historia": uma lista de CINCO frases, nesta ordem e com
esta função:
1. O CASO: o que aconteceu, com quem, quando e onde. Fato concreto, nome de órgão ou
   empresa quando existir, sem citar veículo.
2. O DOCUMENTO: o que a decisão, o contrato, a mensagem ou o laudo diz — a prova que
   sustenta o caso.
3. A VIRADA: o que ninguém esperava, o erro, a contradição ou o detalhe que muda a leitura.
4. O DESFECHO: o que aconteceu depois e o que isso custou a alguém de verdade.
5. A LIÇÃO: o que a pessoa aprende e o que ela faz diferente a partir de hoje.

Cada frase com no máximo 190 caracteres, terminada em ponto, emendando na anterior como quem
conta um caso a um amigo. Cada frase tem que fazer a seguinte avançar: se dá para trocar a
ordem sem perder o sentido, não é história.

Proibido frase de efeito sem fato: se não houver dado, não invente — conte o que a notícia
sustenta. Sem repetir a pergunta e sem bordão dentro da história.

Cada frase carrega um fato verificável: número, data, valor, nome de órgão, nome de empresa
ou trecho de documento. Frase que só descreve clima ("a mudança pode ter impacto") não entra.
Nada de "pode", "poderia", "talvez", "prevê": o episódio conta o que aconteceu, não o que
talvez aconteça.

Proibido encerrar com conselho mole. Nada de "é importante ficar atento", "tenha cuidado",
"fique ligado", "esteja alerta". A lição termina com uma AÇÃO no imperativo, do tipo que a
pessoa faz hoje: "desliga a ligação e retorna pelo número do cartão", "confere o nome do
recebedor antes de confirmar o PIX"."""

REGRA_DO_GANCHO = """REGRA DO GANCHO, vale para toda série:
a primeira frase falada é a mais forte do roteiro — pergunta ou fato chocante,
com número quando houver, no máximo 12 palavras. Proibido abrir com saudação,
"Aqui é o Pracinha" ou nome da série: isso atrasa o gancho e o dedo pula.
O campo "pergunta" é esse gancho. Vídeo de 35 a 50 segundos: fato e dica
completos, sem enrolação.
"""

for _ficha in SERIES.values():
    _ficha["instrucao"] = _ficha.get("instrucao", "") + REGRA_DA_HISTORIA + REGRA_DO_GANCHO


def dados(serie: str) -> dict:
    """Ficha da série; sem nome, cai na Questão do Dia.

    O horário é o da grade (a vaga que a votação deu à série), não o preferido:
    é ele que o agendamento e a saudação do vídeo usam.
    """
    nome = serie if serie in SERIES else "questao"
    ficha = dict(SERIES[nome])
    if nome in RESPOSTAS:
        ficha["resposta"] = RESPOSTAS[nome]
    try:
        import grade

        hora = grade.hora_da_serie(nome)
    except Exception:
        hora = ""
    if hora:
        ficha["horario"] = hora
    return ficha


def _normaliza(texto: str) -> str:
    import unicodedata

    sem_acento = "".join(c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn")
    return " ".join(sem_acento.lower().replace("?", " ").replace("!", " ").split())


def por_palavra(texto: str) -> str | None:
    """Série cuja palavra-chave apareceu no recado; sem palavra, devolve None."""
    baixo = _normaliza(texto)
    if not baixo:
        return None
    for nome in ORDEM:
        if any(p in baixo for p in SERIES[nome]["palavras"]):
            return nome
    return None


def hashtags(serie: str) -> tuple[str, ...]:
    """Três etiquetas, sempre três: mais que isso o alcance cai."""
    return HASHTAGS.get(serie, ())


def publico(serie: str) -> str:
    """Para quem a peça fala: o segmento que o algoritmo usa para entregar."""
    return PUBLICO.get(serie, "")


def gancho_do_caso(serie: str) -> str:
    """A pergunta que fecha todo episódio e leva ao estudo de caso."""
    if serie == "eugenia":
        return GANCHO_DO_ESTUDO
    return GANCHO if serie in SERIES else ""


def fato_do_caso() -> str:
    """O fato do dia, do jeito que está nos autos, para as séries que não são a Eugenia."""
    try:
        import eugenia

        fato = eugenia.fato_do_dia()
    except Exception:
        return ""
    return f"O caso que eu acompanho: {fato['quando']}, {fato['fato']} Fonte: {fato['documento']}."


SEM_LINK = "Me chama no direct que eu te mando o resto."


def _preco_do_kit() -> str:
    try:
        import vendas

        return vendas.preco(vendas._item("OFFER_KIT") or {}) or ""
    except Exception:
        return ""


def resposta(serie: str, link: str = "") -> str:
    """A resposta do direct. Sem link de verdade, a frase do link não sai."""
    texto = (dados(serie).get("resposta") or "").strip()
    if not texto:
        return ""
    if link:
        return texto.format(link=link, preco=_preco_do_kit() or "no Pix ou cartão")
    limpo = re.sub(r"[^.\n]*\{link\}[^.\n]*\.?", "", texto)
    limpo = re.sub(r"\s+", " ", limpo).strip(" .")
    return (limpo + ".") if limpo else SEM_LINK


def numero(serie: str) -> int:
    """A série pelo número, que é como o doutor chama: série 1, série 2..."""
    try:
        return list(ORDEM).index(serie) + 1
    except ValueError:
        return 0


def por_numero(numero_ou_nome: str) -> str:
    """Aceita '1', 'série 3' ou o nome interno e devolve o nome interno."""
    texto = str(numero_ou_nome or "").strip().lower()
    if texto in ORDEM:
        return texto
    digitos = "".join(c for c in texto if c.isdigit())
    if digitos:
        posicao = int(digitos) - 1
        if 0 <= posicao < len(ORDEM):
            return ORDEM[posicao]
    return ""


def palavra(serie: str) -> str:
    """A palavra que o post pede para comentar."""
    return (SERIES.get(serie) or {}).get("palavra") or ""


CHAMADAS = (
    "Se você concorda, comenta aqui embaixo.",
    "Quer ver o caso inteiro? Me segue que eu mostro amanhã.",
    "Compartilha com quem precisa ouvir isso.",
)


def chamada_do_dia(serie: str, dia: str = "") -> str:
    """Toda peça ensina, pergunta e pede UMA ação: seguir, comentar ou compartilhar."""
    escolhida = palavra(serie)
    pergunta = (
        f"Você sabia que isso ainda pesa hoje? Se quiser a fonte, comenta {escolhida}."
        if escolhida
        else "Você sabia que isso ainda pesa hoje?"
    )
    indice = sum(ord(c) for c in (dia or "")) % len(CHAMADAS)
    return f"{pergunta}\n{CHAMADAS[indice]}"


def pedido_de_palavra(serie: str) -> str:
    """Fecha a legenda pedindo a palavra: é ela que abre o direct."""
    escolhida = palavra(serie)
    if not escolhida:
        return ""
    return f"Comenta a palavra {escolhida} que eu te mando o resto no direct."


def oferta(serie: str, link: str = "") -> str:
    """Toda conversa termina em venda, e toda série vende a mesma coisa."""
    texto = (SERIES.get(serie) or {}).get("oferta") or ""
    if not texto:
        return ""
    import pagamento

    preco = pagamento.preco()
    if preco > 0:
        texto = texto.replace("{preco}", f"R$ {preco:.2f}".replace(".", ","))
    else:
        # sem preço autorizado a frase do valor sai inteira: melhor que dizer valor errado
        texto = texto.replace(", {preco}", "").replace("{preco} no Pix", "No Pix")
    if not link:
        texto = texto.replace("Te mando o link:", "").replace("Te mando o link", "")
    return texto.replace("{link}", link).strip()


def por_palavra_curta(texto: str) -> str | None:
    """Palavra solta no comentário abre o fluxo da série, sem depender da frase inteira."""
    baixo = " ".join((texto or "").lower().split())
    for nome, dados in SERIES.items():
        escolhida = (dados.get("palavra") or "").lower()
        if escolhida and escolhida in baixo.split():
            return nome
    return None
