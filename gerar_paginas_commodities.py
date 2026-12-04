# -*- coding: utf-8 -*-
"""
Gerar Paginas de Commodities - AgroFer Trader
===============================================
Gera/atualiza uma pagina individual por commodity (soja, milho, cafe,
boi-gordo), dentro de commodities/<slug>/index.html. Reaproveita os
mesmos dados que o monitor_agro_v9.py ja busca (via gerar_site.py) e o
historico salvo em dados/*.json (snapshots diarios que o gerar_site.py
ja grava) para montar o grafico de variacao.

NAO mexe no index.html principal (a home continua sendo gerada
separadamente pelo gerar_site.py, sem nenhuma mudanca).

Requisitos: os mesmos do monitor_agro_v9.py, mais este arquivo e
gerar_site.py no mesmo diretorio.

Uso diario (depois do gerar_site.py, para reaproveitar os mesmos dados
sem buscar tudo de novo):
    python gerar_site.py
    python gerar_paginas_commodities.py

IMPORTANTE - coisas que dependem do layout atual do Noticias Agricolas
e que eu (Claude) NAO consegui testar ao vivo (o ambiente onde rodo nao
tem acesso a esse dominio): a funcao buscar_noticias_por_categoria()
abaixo segue o mesmo padrao de scraping do buscar_noticias_agro() do
monitor_agro_v9.py (que voce ja confirmou que funciona), so mudando a
URL para a pagina de categoria de cada commodity. Rode uma vez manual
e confira a saida antes de automatizar - se algo vier vazio ou errado,
me mande o que apareceu que eu ajusto os seletores.
"""

import json
import os
import re
from datetime import datetime
from html import escape

import monitor_agro_v9 as monitor
import gerar_site as site

PASTA_SITE = os.path.dirname(os.path.abspath(__file__))
PASTA_COMMODITIES = os.path.join(PASTA_SITE, "commodities")
PASTA_TEMPLATE = os.path.join(PASTA_COMMODITIES, "_template.html")
PASTA_DADOS = os.path.join(PASTA_SITE, "dados")

# ---------------------------------------------------------------------------
# CONFIGURACAO: uma entrada por pagina individual de commodity.
#
# nome_fisica / nome_futuro precisam bater EXATAMENTE com o campo "nome"
# que monitor_agro_v9.py devolve em resultados_commodities / resultados_futuros
# (antes de qualquer split/limpeza visual) - e o que garante o filtro certo.
# categoria_noticias e o slug da pagina de categoria no Noticias Agricolas
# (ex: noticiasagricolas.com.br/noticias/cafe/).
# ---------------------------------------------------------------------------
COMMODITIES_PAGINAS = [
    {
        "slug": "soja",
        "nome_exibicao": "Soja",
        "nome_fisica": "Soja",
        "nome_futuro": "Soja Futuro (B3)",
        "categoria_noticias": "soja",
        "titulo_pagina": "Preço da Soja Hoje — Cotação Física, Futuro e Notícias",
        "meta_descricao": "Cotação física e futura da soja atualizadas diariamente (CEPEA/Esalq e B3), com histórico de preços e notícias específicas do mercado de soja.",
        "headline": "Análise de Mercado — Soja",
        "unidade_preco": "R$/saca",
    },
    {
        "slug": "milho",
        "nome_exibicao": "Milho",
        "nome_fisica": "Milho",
        "nome_futuro": "Milho Futuro (B3)",
        "categoria_noticias": "milho",
        "titulo_pagina": "Preço do Milho Hoje — Cotação Física, Futuro e Notícias",
        "meta_descricao": "Cotação física e futura do milho atualizadas diariamente (CEPEA/Esalq e B3), com histórico de preços e notícias específicas do mercado de milho.",
        "headline": "Análise de Mercado — Milho",
        "unidade_preco": "R$/saca",
    },
    {
        "slug": "cafe",
        "nome_exibicao": "Café Arábica",
        "nome_fisica": "Café Arábica",
        "nome_futuro": "Café Arábica Futuro (B3)",
        "categoria_noticias": "cafe",
        # Café usa fonte municipal dedicada, agrupada por praça cafeeira
        # (não por estado) - ver buscar_cotacoes_regionais_da_pagina().
        "titulo_pagina": "Preço do Café Hoje — Cotação Física, Futuro e Notícias",
        "meta_descricao": "Cotação física e futura do café arábica atualizadas diariamente (CEPEA/Esalq e B3), com histórico de preços e notícias específicas do mercado de café.",
        "headline": "Análise de Mercado — Café",
        "unidade_preco": "R$/saca",
    },
    {
        "slug": "boi-gordo",
        "nome_exibicao": "Boi Gordo",
        "nome_fisica": "Boi Gordo",
        "nome_futuro": "Boi Gordo Futuro (B3)",
        "categoria_noticias": "boi",
        "titulo_pagina": "Preço do Boi Gordo Hoje — Cotação Física, Futuro e Notícias",
        "meta_descricao": "Cotação física e futura do boi gordo atualizadas diariamente (CEPEA/Esalq e B3), com histórico de preços e notícias específicas da pecuária de corte.",
        "headline": "Análise de Mercado — Boi Gordo",
        "unidade_preco": "R$/@",
    },
]


# ---------------------------------------------------------------------------
# Os seis campos fixos do bloco "Analise da Semana" - mesmo marcador em
# todas as 4 commodities, pra virar um padrao editorial reconhecivel.
# Preenchidos manualmente por enquanto (por isso NAO entram no dict
# `substituicoes` de atualizar_pagina_commodity: assim como
# RELATORIO_SEMANAL antes deles, o script diario nunca sobrescreve o
# que ja foi editado a mao - so usa o texto abaixo na primeira vez que
# a pagina e criada).
# ---------------------------------------------------------------------------
# Campos "fixos": sempre aparecem na pagina (mesmo quando as fontes nao
# cobrirem o suficiente, o proprio texto deve dizer isso - nunca ficam
# de fora). O marcador envolve so o paragrafo; o <article>/<h3> fica
# fixo no template.
CAMPOS_ANALISE_SEMANAL_FIXOS = [
    (
        "ANALISE_O_QUE_ACONTECEU",
        "Em preparação — em breve, um resumo dos principais fatos da semana "
        "para esta commodity, com atribuição às fontes (CEPEA, Notícias "
        "Agrícolas e outras fontes aprovadas).",
    ),
    (
        "ANALISE_POR_QUE_ACONTECEU",
        "Em preparação — em breve, as causas apontadas pelas fontes para os "
        "movimentos da semana (clima, câmbio, oferta e demanda, política, "
        "logística).",
    ),
    (
        "ANALISE_CONSEQUENCIAS",
        "Em preparação — em breve, a reação de preço, volume e comportamento "
        "dos players observada na semana.",
    ),
    (
        "ANALISE_O_QUE_OBSERVAR",
        "Em preparação — em breve, os fatores-chave a observar na próxima "
        "semana.",
    ),
]

# Campos "opcionais": Impacto B2B e Impacto B2C. Quando as fontes nao
# cobrirem o angulo E nao houver uma leitura de mercado confiavel o
# suficiente pra propor (ver gerar_analise_semanal.py), o campo inteiro
# - card e titulo incluidos - some da pagina, em vez de mostrar um card
# vazio ou um texto vago. Por isso o marcador envolve o <article>
# inteiro (nao so o paragrafo) - ver commodities/_template.html.
CAMPOS_ANALISE_SEMANAL_OPCIONAIS = [
    (
        "ANALISE_IMPACTO_B2B",
        "Impacto B2B",
        "Em preparação — em breve, o que muda para quem compra e vende em "
        "grande volume, indústria e trading (quando as fontes cobrirem esse "
        "ângulo).",
    ),
    (
        "ANALISE_IMPACTO_B2C",
        "Impacto B2C",
        "Em preparação — em breve, o que muda para o produtor menor e o "
        "consumidor final (quando as fontes cobrirem esse ângulo).",
    ),
]


# ---------------------------------------------------------------------------
# ANALISES DE MERCADO (markdown aprovado manualmente) - cada commodity tem
# um arquivo analises/<slug>.md, escrito e aprovado fora deste script (ver
# PARTE 1 do pedido que criou este bloco). Este script so formata e publica
# esse conteudo nos marcadores ANALISE_* do template; nunca gera texto de
# analise por conta propria.
# ---------------------------------------------------------------------------

PASTA_ANALISES = os.path.join(PASTA_SITE, "analises")

_RE_SECAO_MD = re.compile(r"(?m)^##\s+(.+)$")


# ---------------------------------------------------------------------------
# GLOSSARIO (Recurso 1) - glossario_termos.json mapeia cada termo (como
# aparece no texto corrido das analises) para a ancora correspondente em
# glossario.html. Na primeira ocorrencia de cada termo dentro do texto de
# uma analise, a funcao abaixo envolve a palavra num link - sem linkar de
# novo o mesmo termo (ou uma variante dele que aponte pra mesma ancora)
# depois disso. So opera sobre texto JA escapado para HTML (sem tags
# ainda), inserindo apenas o <a> do termo encontrado.
# ---------------------------------------------------------------------------

CAMINHO_GLOSSARIO_TERMOS = os.path.join(PASTA_SITE, "glossario_termos.json")


def _carregar_termos_glossario() -> list:
    """Le glossario_termos.json e devolve [(termo, href), ...] ordenado do
    termo mais longo pro mais curto - assim, quando dois termos poderiam
    casar a partir do mesmo ponto do texto (ex.: "CEPEA" dentro de
    "CEPEA/Esalq"), a alternativa mais longa e testada primeiro pela
    regex combinada abaixo."""
    if not os.path.exists(CAMINHO_GLOSSARIO_TERMOS):
        return []
    with open(CAMINHO_GLOSSARIO_TERMOS, encoding="utf-8") as f:
        termos = json.load(f)
    return sorted(termos.items(), key=lambda par: -len(par[0]))


_TERMOS_GLOSSARIO = _carregar_termos_glossario()
_HREF_POR_TERMO = {termo.lower(): href for termo, href in _TERMOS_GLOSSARIO}
_REGEX_TERMOS_GLOSSARIO = (
    re.compile(
        r"(?<!\w)(?:" + "|".join(re.escape(termo) for termo, _ in _TERMOS_GLOSSARIO) + r")(?!\w)",
        re.IGNORECASE,
    )
    if _TERMOS_GLOSSARIO
    else None
)


def _linkar_termos_glossario(texto_escapado: str, ancoras_usadas: set) -> str:
    """Envolve num link a primeira ocorrencia de cada termo do glossario
    cuja ancora ainda nao tenha sido usada NESTA analise. `texto_escapado`
    ja passou por html.escape - a busca e por palavra inteira
    (case-insensitive), pra nao casar "safra" dentro de "safrinha" nem
    "CEPEA" dentro de outra palavra.

    Usa uma UNICA regex combinada (em vez de um termo por vez) para que a
    ordem de deteccao siga a ordem real do texto: quando dois termos
    diferentes apontam pra mesma ancora (ex.: "Safra" e "Safrinha"), o
    que aparece primeiro no texto e o que vira link, nao o termo mais
    longo do dicionario."""
    if _REGEX_TERMOS_GLOSSARIO is None:
        return texto_escapado

    def _substituir(m: re.Match) -> str:
        achado = m.group(0)
        href = _HREF_POR_TERMO.get(achado.lower())
        if href is None or href in ancoras_usadas:
            return achado
        ancoras_usadas.add(href)
        return f'<a class="termo-link" href="{href}">{achado}</a>'

    return _REGEX_TERMOS_GLOSSARIO.sub(_substituir, texto_escapado)


def _paragrafos_html(texto: str, ancoras_usadas: set | None = None) -> str:
    """Converte paragrafos separados por linha em branco (texto corrido,
    dissertativo - nao bullet points) em <p>...</p>, um por paragrafo.
    Quando `ancoras_usadas` e passado, tambem aplica o auto-link do
    glossario (Recurso 1) em cada paragrafo, compartilhando o conjunto de
    ancoras ja usadas com o restante da analise."""
    blocos = re.split(r"\n\s*\n", texto.strip())
    paragrafos = []
    for bloco in blocos:
        if not bloco.strip():
            continue
        escapado = escape(bloco.strip().replace(chr(10), " "), quote=False)
        if ancoras_usadas is not None:
            escapado = _linkar_termos_glossario(escapado, ancoras_usadas)
        paragrafos.append(f"<p>{escapado}</p>")
    return "\n".join(paragrafos)


def _secoes_analise_md(texto_md: str) -> dict:
    """Divide o markdown em {titulo_da_secao: corpo}, usando os cabecalhos
    '## ...' como separadores (mesmo padrao dos 4 arquivos aprovados em
    analises/*.md). O texto antes do primeiro '##' (titulo H1 + linha de
    fechamento/data) e descartado aqui - HEADLINE ja vem de
    COMMODITIES_PAGINAS, e a data de publicacao e calculada a partir do
    arquivo (ver carregar_analise_markdown)."""
    partes = _RE_SECAO_MD.split(texto_md)
    secoes = {}
    for i in range(1, len(partes), 2):
        titulo = partes[i].strip()
        corpo = partes[i + 1] if i + 1 < len(partes) else ""
        secoes[titulo] = corpo.strip()
    return secoes


def _secao_por_prefixo(secoes: dict, prefixo: str):
    for titulo, corpo in secoes.items():
        if titulo.startswith(prefixo):
            return titulo, corpo
    return None, ""


def carregar_analise_markdown(slug: str):
    """Le analises/<slug>.md e devolve o dict de substituicoes prontas para
    os marcadores ANALISE_* do template (texto corrido em <p>, rodape de
    fontes + data). Devolve None se o arquivo ainda nao existir - nesse
    caso a pagina mantem o que ja tinha (placeholder ou publicacao
    anterior), sem risco de apagar conteudo por engano.

    A data "Atualizado em" usa a data de modificacao do PROPRIO arquivo
    .md, nao a data em que o gerador roda - assim ela so muda quando a
    analise de fato for editada, mesmo que o site seja republicado (com
    novas cotacoes) varias vezes no mesmo dia.
    """
    caminho = os.path.join(PASTA_ANALISES, f"{slug}.md")
    if not os.path.exists(caminho):
        return None

    with open(caminho, encoding="utf-8") as f:
        texto_md = f.read()

    linha_fechamento = next(
        (l for l in texto_md.splitlines() if l.startswith("Fechamento:")), ""
    )
    m_fechamento = re.match(r"Fechamento:\s*([^|]+)\|", linha_fechamento)
    fechamento = m_fechamento.group(1).strip() if m_fechamento else ""

    secoes = _secoes_analise_md(texto_md)

    _, corpo_o_que = _secao_por_prefixo(secoes, "O que aconteceu")
    titulo_por_que, corpo_por_que = _secao_por_prefixo(secoes, "Por que aconteceu")
    _, corpo_consequencias = _secao_por_prefixo(secoes, "Consequências no mercado")
    _, corpo_b2b = _secao_por_prefixo(secoes, "Impacto B2B")
    _, corpo_b2c = _secao_por_prefixo(secoes, "Impacto B2C")
    _, corpo_observar = _secao_por_prefixo(secoes, "O que observar")

    # Um so conjunto de ancoras usadas para a analise inteira (todas as
    # secoes) - um termo do glossario so vira link na primeira vez que
    # aparecer em qualquer lugar do texto, nao uma vez por secao. As
    # secoes sao processadas na MESMA ORDEM em que aparecem na pagina
    # (o_que -> por_que -> consequencias -> b2b -> b2c -> observar), pra
    # que "primeira ocorrencia" corresponda ao que o leitor ve primeiro.
    ancoras_usadas: set = set()

    html_o_que = _paragrafos_html(corpo_o_que, ancoras_usadas)

    # O subtitulo de "Por que aconteceu" (ex.: "- a camada internacional
    # que explica o paradoxo") carrega informacao real do texto aprovado,
    # mas o <h3> da secao ja e fixo no template - entra como frase de
    # abertura em destaque, nao como um cabecalho novo.
    html_por_que = ""
    if titulo_por_que and "—" in titulo_por_que:
        subtitulo = titulo_por_que.split("—", 1)[1].strip()
        if subtitulo:
            subtitulo = subtitulo[0].upper() + subtitulo[1:]
            subtitulo_escapado = _linkar_termos_glossario(
                escape(subtitulo, quote=False), ancoras_usadas
            )
            html_por_que += f"<p><strong>{subtitulo_escapado}.</strong></p>\n"
    html_por_que += _paragrafos_html(corpo_por_que, ancoras_usadas)

    html_consequencias = _paragrafos_html(corpo_consequencias, ancoras_usadas)
    html_b2b = _paragrafos_html(corpo_b2b, ancoras_usadas)
    html_b2c = _paragrafos_html(corpo_b2c, ancoras_usadas)

    # "Fontes consultadas" e o ultimo paragrafo da secao "O que observar"
    # no markdown aprovado (sem cabecalho '##' proprio) - separado aqui do
    # corpo editorial para virar o rodape de transparencia da pagina.
    paragrafos_observar = [
        b.strip().replace("\n", " ")
        for b in re.split(r"\n\s*\n", corpo_observar.strip())
        if b.strip()
    ]
    fontes_texto = ""
    if paragrafos_observar and paragrafos_observar[-1].startswith("Fontes consultadas"):
        fontes_texto = paragrafos_observar.pop()
    corpo_observar_html = "\n".join(
        f"<p>{_linkar_termos_glossario(escape(p, quote=False), ancoras_usadas)}</p>"
        for p in paragrafos_observar
    )

    data_publicacao = datetime.fromtimestamp(os.path.getmtime(caminho)).strftime("%d/%m/%Y")
    partes_rodape = []
    if fechamento:
        partes_rodape.append(f"Fechamento: {fechamento}")
    partes_rodape.append(f"Atualizado em: {data_publicacao}")
    if fontes_texto:
        partes_rodape.append(escape(fontes_texto, quote=False))
    rodape = " · ".join(partes_rodape)

    return {
        "ANALISE_O_QUE_ACONTECEU": html_o_que,
        "ANALISE_POR_QUE_ACONTECEU": html_por_que,
        "ANALISE_CONSEQUENCIAS": html_consequencias,
        "ANALISE_IMPACTO_B2B": (
            f'<h3>Impacto B2B</h3>\n        <div class="analise-texto">{html_b2b}</div>'
        ),
        "ANALISE_IMPACTO_B2C": (
            f'<h3>Impacto B2C</h3>\n        <div class="analise-texto">{html_b2c}</div>'
        ),
        "ANALISE_O_QUE_OBSERVAR": corpo_observar_html,
        "ANALISE_FONTES": rodape,
    }


# ---------------------------------------------------------------------------
# 0) COTACOES REGIONAIS - pivo regional do site: foco no Sul de Minas (ver
#    agrofer-breakeven-e-pivo-regional-spec.md). As 4 commodities têm
#    fonte pública automatizável para essa região especificamente:
#    - Café: CEPEA/Notícias Agrícolas, por praça cafeeira (já existia).
#    - Soja/milho: mesma página de "mercado físico" já usada para a
#      visão nacional, mas filtrando cidades do Sul de Minas em vez de
#      uma praça por estado (ex.: Machado/MG, via cooperativa Coopama).
#    - Boi gordo: fonte Scot Consultoria já classifica "MG Sul" como
#      região própria dentro do estado.
#    Todas podem retornar lista vazia num dia em que a fonte não tiver
#    cotação fresca pra Sul de Minas especificamente (comum pra soja,
#    cuja cooperativa de referência não posta preço todo dia) - a
#    página então não mostra bloco nenhum nesse dia, em vez de inventar
#    um número ou mostrar a região errada.
# ---------------------------------------------------------------------------

def buscar_cotacoes_regionais_da_pagina(config: dict) -> list:
    if config["slug"] == "cafe":
        return monitor.buscar_cotacoes_regionais_cafe_sul_de_minas()
    if config["slug"] == "soja":
        return monitor.buscar_cotacoes_regionais_sul_de_minas_fisico(
            "soja/soja-mercado-fisico-sindicatos-e-cooperativas"
        )
    if config["slug"] == "milho":
        return monitor.buscar_cotacoes_regionais_sul_de_minas_fisico(
            "milho/milho-mercado-fisico-sindicatos-e-cooperativas"
        )
    if config["slug"] == "boi-gordo":
        return monitor.buscar_cotacoes_regionais_boi_sul_de_minas()
    return []


# ---------------------------------------------------------------------------
# 0.5) WIDGET DA CALCULADORA - bloco compacto de CTA na pagina de commodity,
#    linkando pra /calculadora/ ja com a cultura selecionada (spec, secao
#    6.2). So soja/milho/cafe: boi gordo fica fora da calculadora (modelo
#    hectares x sacas/ha nao se aplica a pecuaria de corte - spec secao 7).
#    Reaproveita o MESMO componente de calculo (nao duplica formula nem
#    UI aqui) - o link so leva pra pagina que ja faz a conta.
# ---------------------------------------------------------------------------

SLUGS_CALCULADORA = {"soja", "milho", "cafe"}


def montar_calc_widget_html(config: dict, fisica_filtrada: list) -> str:
    if config["slug"] not in SLUGS_CALCULADORA:
        return ""

    preco_texto = ""
    if fisica_filtrada and "erro" not in fisica_filtrada[0]:
        try:
            preco_num = _preco_fisico_para_float(fisica_filtrada[0]["preco_reais"])
            preco_texto = f" de R$ {_fmt_brl(preco_num)}/saca"
        except (ValueError, TypeError, KeyError):
            preco_texto = ""

    return (
        '<div class="calc-widget">'
        '<div class="calc-widget-texto">'
        f'<strong>Esse preço{preco_texto} cobre seu custo?</strong>'
        '<span>Calcule seu break-even e a margem real da sua safra em menos de 2 minutos.</span>'
        '</div>'
        f'<a class="calc-widget-btn" href="../../calculadora/?cultura={config["slug"]}">Calcular meu break-even</a>'
        '</div>'
    )


# ---------------------------------------------------------------------------
# 1) SCAFFOLD - cria commodities/<slug>/index.html a partir do template,
#    SOMENTE se o arquivo ainda nao existir (nunca sobrescreve o que ja
#    foi gerado, para nao perder os dados do dia que ja estao la).
# ---------------------------------------------------------------------------

def montar_links_switch(slug_atual: str) -> str:
    links = []
    for c in COMMODITIES_PAGINAS:
        classe = ' class="active"' if c["slug"] == slug_atual else ""
        links.append(
            f'<a href="../{c["slug"]}/"{classe}>{escape(c["nome_exibicao"])}</a>'
        )
    return "\n      ".join(links)


def montar_opcoes_comparar(slug_atual: str) -> str:
    opcoes = ['<option value="">Comparar com…</option>']
    for c in COMMODITIES_PAGINAS:
        if c["slug"] == slug_atual:
            continue
        opcoes.append(f'<option value="{c["slug"]}">{escape(c["nome_exibicao"])}</option>')
    return "\n        ".join(opcoes)


def garantir_pagina_existe(config: dict) -> str:
    pasta_pagina = os.path.join(PASTA_COMMODITIES, config["slug"])
    caminho_pagina = os.path.join(pasta_pagina, "index.html")

    if os.path.exists(caminho_pagina):
        return caminho_pagina

    os.makedirs(pasta_pagina, exist_ok=True)

    with open(PASTA_TEMPLATE, encoding="utf-8") as f:
        html = f.read()

    substituicoes_estaticas = {
        "{{SLUG}}": config["slug"],
        "{{NOME_EXIBICAO}}": config["nome_exibicao"],
        "{{NOME_EXIBICAO_MINUSCULO}}": config["nome_exibicao"].lower(),
        "{{TITULO_PAGINA}}": config["titulo_pagina"],
        "{{META_DESCRICAO}}": config["meta_descricao"],
        "{{HEADLINE}}": config["headline"],
        "{{HERO_TAGLINE}}": (
            f"Verifique a seguir o que moveu o mercado de "
            f"{config['nome_exibicao'].lower()} na última semana."
        ),
        "{{SWITCH_LINKS}}": montar_links_switch(config["slug"]),
        "{{EYEBROW_INICIAL}}": "",
        "{{UPDATED_INICIAL}}": "",
        "{{PRECO_FISICO_INICIAL}}": "",
        "{{COTACOES_REGIONAIS_INICIAL}}": "",
        "{{CALC_WIDGET_INICIAL}}": "",
        "{{FUTURO_INICIAL}}": "",
        "{{GRAFICO_INICIAL}}": "",
        "{{GRAFICO_LEGENDA_STAT_INICIAL}}": "",
        "{{GRAFICO_LEGENDA_CAUSA_INICIAL}}": "",
        "{{JSONLD_PRODUTO_INICIAL}}": "",
        "{{DADOS_HISTORICO_JSON_INICIAL}}": "",
        "{{ANALISE_FONTES_INICIAL}}": "",
        "{{COMPARAR_OPCOES}}": montar_opcoes_comparar(config["slug"]),
        "{{NOTICIAS_INICIAL}}": "",
    }
    for chave_campo, texto_placeholder in CAMPOS_ANALISE_SEMANAL_FIXOS:
        substituicoes_estaticas[f"{{{{{chave_campo}_INICIAL}}}}"] = (
            f'<p class="analise-placeholder">{texto_placeholder}</p>'
        )
    for chave_campo, titulo_campo, texto_placeholder in CAMPOS_ANALISE_SEMANAL_OPCIONAIS:
        substituicoes_estaticas[f"{{{{{chave_campo}_INICIAL}}}}"] = (
            f'<h3>{titulo_campo}</h3>\n'
            f'        <div class="analise-texto"><p class="analise-placeholder">{texto_placeholder}</p></div>'
        )
    for chave, valor in substituicoes_estaticas.items():
        html = html.replace(chave, valor)

    with open(caminho_pagina, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"Pagina criada: commodities/{config['slug']}/index.html")
    return caminho_pagina


# ---------------------------------------------------------------------------
# 2) HISTORICO - le todos os snapshots em dados/*.json e monta a serie de
#    preco fisico da commodity ao longo do tempo, para o grafico.
# ---------------------------------------------------------------------------

def _preco_fisico_para_float(preco_reais: str):
    """Preco fisico (nao convertido) vem formatado com PONTO decimal
    (ex: '159.76'), exceto casos ja convertidos (ex: Trigo), que usam
    virgula. Tenta os dois formatos, nessa ordem."""
    texto = str(preco_reais).strip()
    try:
        return float(texto)
    except ValueError:
        pass
    valor = monitor._texto_para_float(texto)
    return valor


def carregar_historico_fisico(nome_fisica: str, dias: int = 90) -> list:
    """Retorna uma lista de tuplas (data_str, preco_float) para a
    commodity, lendo os snapshots diarios salvos em dados/*.json,
    ordenada por data crescente, limitada aos ultimos `dias` arquivos
    disponiveis."""
    if not os.path.isdir(PASTA_DADOS):
        return []

    arquivos = sorted(
        f for f in os.listdir(PASTA_DADOS)
        if re.match(r"^\d{4}-\d{2}-\d{2}\.json$", f)
    )
    arquivos = arquivos[-dias:]

    serie = []
    for nome_arquivo in arquivos:
        caminho = os.path.join(PASTA_DADOS, nome_arquivo)
        try:
            with open(caminho, encoding="utf-8") as f:
                dados = json.load(f)
        except (OSError, json.JSONDecodeError):
            continue

        for r in dados.get("resultados_commodities", []):
            if r.get("nome") == nome_fisica and "erro" not in r:
                valor = _preco_fisico_para_float(r.get("preco_reais"))
                if valor is not None:
                    data_arquivo = nome_arquivo.replace(".json", "")
                    serie.append((data_arquivo, valor))
                break

    return serie


def carregar_historico_futuro(nome_futuro: str, dias: int = 90) -> list:
    """Le o fechamento historico do contrato futuro nos snapshots diarios."""
    if not os.path.isdir(PASTA_DADOS):
        return []

    arquivos = sorted(
        f for f in os.listdir(PASTA_DADOS)
        if re.match(r"^\d{4}-\d{2}-\d{2}\.json$", f)
    )[-dias:]
    serie = []
    for nome_arquivo in arquivos:
        try:
            with open(os.path.join(PASTA_DADOS, nome_arquivo), encoding="utf-8") as f:
                dados = json.load(f)
        except (OSError, json.JSONDecodeError):
            continue
        resultado = next(
            (item for item in dados.get("resultados_futuros", [])
             if item.get("nome") == nome_futuro and "erro" not in item),
            None,
        )
        if not resultado:
            continue
        # Quando a cotacao do dolar nao pode ser buscada naquele dia,
        # converter_futuros_para_reais() (monitor_agro_v9.py) mantem o
        # preco_reais de commodities cotadas em dolar (soja, cafe) SEM
        # converter, so acrescentando esse aviso em texto. O numero que
        # sobra e o preco em US$, nao em R$ - se entrasse no historico
        # como estivesse em reais, criaria uma "queda" artificial de
        # ~80% (a diferenca entre R$ e US$ pela taxa de cambio), igual
        # em qualquer commodity afetada no mesmo dia. Melhor tratar como
        # dado ausente naquele dia do que corromper a serie com uma
        # unidade errada.
        if "não convertido" in str(resultado.get("preco_reais", "")):
            continue
        try:
            valor = _preco_fisico_para_float(
                site._preco_futuro_apenas_valor(resultado["preco_reais"])
            )
        except (ValueError, TypeError):
            continue
        serie.append((nome_arquivo[:-5], valor))
    return serie


# ---------------------------------------------------------------------------
# 3) GRAFICO - renderiza um SVG de linha simples (sem dependencia externa,
#    sem JS), no mesmo padrao visual sobrio do site.
# ---------------------------------------------------------------------------

def _fmt_brl(valor: float) -> str:
    """Formata um float no padrão R$ brasileiro (vírgula decimal, ponto de
    milhar), ex: 1728.61 -> '1.728,61'."""
    return f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _fmt_data_br(data_iso: str) -> str:
    """Converte 'AAAA-MM-DD' (nome do arquivo em dados/) para 'DD/MM/AAAA'."""
    try:
        ano, mes, dia = data_iso.split("-")
        return f"{dia}/{mes}/{ano}"
    except ValueError:
        return data_iso


def _caminho_suave(pontos_xy: list) -> str:
    """Converte uma lista de pontos (x, y) num path SVG suavizado (curvas
    de Bézier cúbicas via Catmull-Rom uniforme), que passa EXATAMENTE
    por cada ponto - ao contrário de uma linha poligonal reta entre
    pontos consecutivos (o que antes deixava o gráfico com aparência
    "serrilhada" em séries com muita oscilação dia a dia). É o mesmo
    princípio usado pelo modo "spline" de bibliotecas de gráfico como
    Highcharts/Chart.js.

    Os pontos das extremidades são clampeados (repetidos) para o
    cálculo dos vizinhos, o que é o tratamento de borda padrão dessa
    técnica.
    """
    n = len(pontos_xy)
    if n < 2:
        return ""
    if n == 2:
        (x0, y0), (x1, y1) = pontos_xy
        return f"M {x0:.1f},{y0:.1f} L {x1:.1f},{y1:.1f}"

    def _p(i):
        return pontos_xy[max(0, min(n - 1, i))]

    x0, y0 = pontos_xy[0]
    partes = [f"M {x0:.1f},{y0:.1f}"]
    for i in range(n - 1):
        p0x, p0y = _p(i - 1)
        p1x, p1y = _p(i)
        p2x, p2y = _p(i + 1)
        p3x, p3y = _p(i + 2)
        c1x, c1y = p1x + (p2x - p0x) / 6, p1y + (p2y - p0y) / 6
        c2x, c2y = p2x - (p3x - p1x) / 6, p2y - (p3y - p1y) / 6
        partes.append(f"C {c1x:.1f},{c1y:.1f} {c2x:.1f},{c2y:.1f} {p2x:.1f},{p2y:.1f}")
    return " ".join(partes)


PERIODOS_GRAFICO = [("7d", "7 dias", 7), ("30d", "30 dias", 30), ("90d", "90 dias", 90)]


def montar_grafico_svg(
    serie: list,
    nome_exibicao: str,
    slug: str,
    serie_futura: list | None = None,
    unidade_preco: str = "R$/saca",
    id_extra: str = "",
) -> str:
    """Monta o gráfico com abas de período (7/30/90 dias). Cada aba é
    renderizada inteira no servidor (_renderizar_svg_periodo) a partir
    do recorte correspondente de `serie`; o navegador só troca qual
    bloco fica visível (ver assets/interatividade.js), sem nenhum
    cálculo de coordenadas no cliente para essa parte.

    Períodos sem dado suficiente (menos de 2 pontos no recorte, comum
    logo após o lançamento do site, quando o histórico ainda é curto)
    não geram aba. Se sobrar só um período utilizável, mostra o gráfico
    sem abas (nada para alternar).

    `id_extra` distingue os IDs do SVG (grafico-/grad-/ponto-) quando o
    mesmo `slug` é renderizado mais de uma vez na mesma página - hoje só
    acontece abaixo, entre o painel "fisicos" e o painel "futuros": sem
    isso, as duas renderizações produziam IDs idênticos (HTML inválido e,
    pior, o preenchimento de gradiente de um painel podia usar a cor do
    outro via `url(#id)`, já que o navegador resolve IDs duplicados pelo
    primeiro elemento do documento). Não afeta `data-slug`, que continua
    sendo o slug puro da commodity (ex.: "cafe") - é isso que o JS usa
    pra cruzar com o dicionário de séries no comparativo entre commodities.
    """
    if serie_futura is not None:
        return (
            f'<div class="chart-series-panel" data-serie="fisicos">'
            f'{montar_grafico_svg(serie, nome_exibicao, slug, unidade_preco=unidade_preco, id_extra="-fis")}'
            f'</div>'
            f'<div class="chart-series-panel" data-serie="futuros" hidden>'
            f'{montar_grafico_svg(serie_futura, nome_exibicao, slug, unidade_preco=unidade_preco, id_extra="-fut")}'
            f'</div>'
        )

    if len(serie) < 2:
        return (
            '<p style="opacity:.6;font-size:14px;">'
            "Histórico insuficiente ainda para montar o gráfico — volte em "
            "alguns dias, conforme mais snapshots diários forem acumulados."
            "</p>"
        )

    conteudos = []
    for sufixo, rotulo, dias in PERIODOS_GRAFICO:
        recorte = serie[-dias:]
        if len(recorte) < 2:
            continue
        conteudo = _renderizar_svg_periodo(recorte, nome_exibicao, slug, sufixo, unidade_preco, id_extra)
        conteudos.append((sufixo, rotulo, conteudo))

    if not conteudos:
        return ""
    if len(conteudos) == 1:
        return conteudos[0][2]

    botoes = "\n      ".join(
        f'<button type="button" class="periodo-btn{" active" if i == 0 else ""}" '
        f'data-periodo="{sufixo}" role="tab" aria-selected="{"true" if i == 0 else "false"}">{rotulo}</button>'
        for i, (sufixo, rotulo, _) in enumerate(conteudos)
    )
    painel = "\n      ".join(
        f'<div data-periodo="{sufixo}"{"" if i == 0 else " hidden"}>{conteudo}</div>'
        for i, (sufixo, _, conteudo) in enumerate(conteudos)
    )

    return (
        f'<div class="chart-periodos" role="tablist" aria-label="Período do gráfico">\n'
        f"      {botoes}\n"
        f"    </div>\n"
        f'    <div class="chart-painel">\n'
        f"      {painel}\n"
        f"    </div>"
    )


def _renderizar_svg_periodo(
    serie: list, nome_exibicao: str, slug_base: str, sufixo: str, unidade_preco: str = "R$/saca",
    id_extra: str = "",
) -> str:
    slug = f"{slug_base}{id_extra}-{sufixo}"
    largura, altura = 900, 360
    # margem esquerda cresce com a quantidade de digitos do maior preco,
    # para o rotulo "R$ X.XXX,XX" nunca ser cortado pela borda do SVG
    maior_preco_texto = f"R$ {_fmt_brl(max(v for _, v in serie))}"
    margem_esq = max(50, 14 + len(maior_preco_texto) * 6)
    # margem_topo cresce um pouco para caber o rotulo de unidade
    # (R$/saca ou R$/@) acima da primeira linha de grade do eixo vertical.
    margem_dir, margem_topo, margem_baixo = 20, 30, 34

    valores = [v for _, v in serie]
    minimo, maximo = min(valores), max(valores)
    if minimo == maximo:
        minimo -= 1
        maximo += 1
    faixa = maximo - minimo

    largura_util = largura - margem_esq - margem_dir
    altura_util = altura - margem_topo - margem_baixo
    passo_x = largura_util / (len(serie) - 1)

    pontos = []
    for i, (data_str, valor) in enumerate(serie):
        x = margem_esq + i * passo_x
        y = margem_topo + altura_util - ((valor - minimo) / faixa) * altura_util
        pontos.append((x, y, data_str, valor))

    caminho_linha = _caminho_suave([(x, y) for x, y, _, _ in pontos])
    linha_base_y = margem_topo + altura_util
    caminho_area = (
        f"{caminho_linha} "
        f"L {pontos[-1][0]:.1f},{linha_base_y:.1f} "
        f"L {pontos[0][0]:.1f},{linha_base_y:.1f} Z"
    )

    cor_linha = "#4C7A1F" if valores[-1] >= valores[0] else "#9C3B2E"

    circulo_final_x, circulo_final_y, _, _ = pontos[-1]

    data_inicial = serie[0][0]
    data_final = serie[-1][0]

    # Pontos interativos: um circulo visivel pequeno + uma "area de toque"
    # maior e invisivel por cima (mais facil de acertar com o mouse/dedo),
    # cada um sabendo qual e o seu ponto visivel correspondente (para
    # destaca-lo) e carregando a data e o preco daquele dia.
    pontos_svg = []
    for i, (x, y, data_str, valor) in enumerate(pontos):
        id_ponto = f"ponto-{slug}-{i}"
        pontos_svg.append(
            f'<circle id="{id_ponto}" class="chart-dot" cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{cor_linha}"/>'
            f'<circle class="chart-hit" cx="{x:.1f}" cy="{y:.1f}" r="10" '
            f'fill="transparent" data-alvo="{id_ponto}" '
            f'data-data="{escape(_fmt_data_br(data_str))}" '
            f'data-preco="{escape(_fmt_brl(valor))}"/>'
        )
    pontos_svg_str = "\n  ".join(pontos_svg)

    id_unico = f"grafico-{slug}"
    id_gradiente = f"grad-{slug}"
    data_final_fmt = escape(_fmt_data_br(data_final))
    preco_final_fmt = _fmt_brl(valores[-1])

    # Eixo horizontal (datas): ate 5 rotulos, uniformemente espacados pelos
    # indices da serie (nao pelos pixels) - com series curtas (ex.: 7
    # pontos) cada ponto tende a ganhar seu proprio rotulo; com series
    # longas (ex.: 90 pontos) os rotulos ficam espacados o suficiente para
    # nao se sobrepor.
    num_rotulos_data = min(5, len(pontos))
    if num_rotulos_data <= 1:
        indices_rotulo = [0]
    else:
        passo_indice = (len(pontos) - 1) / (num_rotulos_data - 1)
        indices_rotulo = sorted({round(i * passo_indice) for i in range(num_rotulos_data)})
    rotulos_datas = "".join(
        f'<text x="{pontos[i][0]:.1f}" y="{altura - 10}" text-anchor="middle" '
        f'font-family="IBM Plex Mono, monospace" font-size="11" fill="#0B3C1F" opacity="0.6">'
        f'{escape(_fmt_data_br(pontos[i][2]))}</text>'
        for i in indices_rotulo
    )

    # Eixo vertical (preco): 4 niveis igualmente espacados entre o minimo e
    # o maximo do periodo, cada um com uma linha de grade tracejada leve -
    # assim o usuario le o preco aproximado de qualquer ponto sem precisar
    # passar o mouse em cima.
    num_ticks_preco = 4
    linhas_grade = []
    rotulos_preco = []
    for i in range(num_ticks_preco):
        valor_tick = minimo + faixa * i / (num_ticks_preco - 1)
        y_tick = margem_topo + altura_util - ((valor_tick - minimo) / faixa) * altura_util
        if i > 0:
            linhas_grade.append(
                f'<line x1="{margem_esq}" y1="{y_tick:.1f}" x2="{largura - margem_dir}" y2="{y_tick:.1f}" '
                f'stroke="rgba(11,60,31,0.08)" stroke-width="1" stroke-dasharray="3,4"/>'
            )
        rotulos_preco.append(
            f'<text x="{margem_esq - 8}" y="{y_tick + 4:.1f}" text-anchor="end" '
            f'font-family="IBM Plex Mono, monospace" font-size="11" fill="#0B3C1F" opacity="0.6">'
            f'R$ {_fmt_brl(valor_tick)}</text>'
        )
    linhas_grade_str = "\n  ".join(linhas_grade)
    rotulos_preco_str = "\n  ".join(rotulos_preco)

    svg = f'''<div class="chart-wrap" id="{id_unico}" data-slug="{slug_base}" data-margem-esq="{margem_esq}" data-margem-topo="{margem_topo}" data-altura-util="{altura_util}" data-largura-util="{largura_util}" data-num-pontos="{len(serie)}">
<svg viewBox="0 0 {largura} {altura}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Variação de preço de {escape(nome_exibicao)} no período, em {escape(unidade_preco)}, por data">
  <defs>
    <linearGradient id="{id_gradiente}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{cor_linha}" stop-opacity="0.25"/>
      <stop offset="100%" stop-color="{cor_linha}" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <text x="{margem_esq}" y="16" text-anchor="start" font-family="IBM Plex Mono, monospace" font-size="11" font-weight="600" fill="#0B3C1F" opacity="0.55">{escape(unidade_preco)}</text>
  {linhas_grade_str}
  <line x1="{margem_esq}" y1="{margem_topo}" x2="{margem_esq}" y2="{margem_topo + altura_util}" stroke="rgba(11,60,31,0.14)" stroke-width="1"/>
  <line x1="{margem_esq}" y1="{margem_topo + altura_util}" x2="{largura - margem_dir}" y2="{margem_topo + altura_util}" stroke="rgba(11,60,31,0.14)" stroke-width="1"/>
  {rotulos_preco_str}
  <path class="chart-area" d="{caminho_area}" fill="url(#{id_gradiente})" stroke="none"/>
  <path class="chart-linha" d="{caminho_linha}" fill="none" stroke="{cor_linha}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
  {pontos_svg_str}
    {rotulos_datas}
  <circle class="chart-dot-final" cx="{circulo_final_x:.1f}" cy="{circulo_final_y:.1f}" r="4" fill="{cor_linha}"/>
</svg>
</div>
<div class="chart-footer">
  <span class="chart-footer-extremo">{escape(_fmt_data_br(data_inicial))}</span>
  <span class="chart-readout-texto">{data_final_fmt} · R$ {preco_final_fmt}</span>
  <span class="chart-footer-extremo">{data_final_fmt} · R$ {preco_final_fmt}</span>
</div>
<script>
(function(){{
  var raiz = document.getElementById("{id_unico}");
  if (!raiz) return;
  var rodape = raiz.nextElementSibling;
  var elTexto = rodape.querySelector(".chart-readout-texto");
  var pontos = raiz.querySelectorAll(".chart-hit");
  var ativo = null;
  pontos.forEach(function(ponto){{
    function ativar(){{
      if (ativo) ativo.classList.remove("chart-dot-ativo");
      var alvo = raiz.querySelector("#" + ponto.getAttribute("data-alvo"));
      if (alvo) {{ alvo.classList.add("chart-dot-ativo"); ativo = alvo; }}
      elTexto.textContent = ponto.getAttribute("data-data") + " · R$ " + ponto.getAttribute("data-preco");
    }}
    ponto.addEventListener("mouseenter", ativar);
    ponto.addEventListener("touchstart", ativar, {{passive: true}});
  }});
  raiz.addEventListener("mouseleave", function(){{
    if (ativo) {{ ativo.classList.remove("chart-dot-ativo"); ativo = null; }}
    elTexto.textContent = "{data_final_fmt} · R$ {preco_final_fmt}";
  }});
}})();
</script>'''

    return svg


def montar_legenda_grafico_stat(serie: list) -> str:
    """Legenda analítica automática do gráfico: variação percentual nos
    últimos ~5 pontos do histórico (aprox. uma semana de pregão),
    calculada a partir dos mesmos dados que já alimentam o SVG. Só o
    fato numérico - a causa ("puxada por X") é o marcador
    GRAFICO_LEGENDA_CAUSA, ao lado, preenchido manualmente (não temos
    como inferir causa de um número sozinho).

    Atualizada a cada rodada do gerador (ao contrário de
    GRAFICO_LEGENDA_CAUSA, que é editorial e não é tocada aqui).
    """
    if len(serie) < 2:
        return ""

    janela = min(5, len(serie) - 1)
    valor_inicio = serie[-(janela + 1)][1]
    valor_fim = serie[-1][1]
    if valor_inicio == 0:
        return ""

    variacao_pct = ((valor_fim - valor_inicio) / valor_inicio) * 100
    variacao_fmt = f"{abs(variacao_pct):.1f}".replace(".", ",")
    periodo_texto = "na semana" if janela >= 4 else "no período exibido"

    if variacao_pct > 0.1:
        rotulo, classe = f"Alta de {variacao_fmt}%", "up"
    elif variacao_pct < -0.1:
        rotulo, classe = f"Queda de {variacao_fmt}%", "down"
    else:
        rotulo, classe = "Estabilidade", ""

    return (
        f'<span class="chart-legenda-stat {classe}">{escape(rotulo)}</span> '
        f'{escape(periodo_texto)}.'
    )


def montar_dados_historico_json() -> str:
    """Monta um JSON compacto {slug: [[data, preco], ...]} com o
    histórico (até 90 dias) das 4 commodities, embutido uma vez em cada
    página de commodity (ver marcador DADOS_HISTORICO_JSON) pra
    alimentar o comparativo entre commodities no gráfico
    (assets/interatividade.js) - sem nenhuma requisição nova no
    navegador, só os mesmos dados que já geram os gráficos individuais.
    """
    dados = {
        "fisicos": {
            c["slug"]: carregar_historico_fisico(c["nome_fisica"])
            for c in COMMODITIES_PAGINAS
        },
        "futuros": {
            c["slug"]: carregar_historico_futuro(c["nome_futuro"])
            for c in COMMODITIES_PAGINAS
        },
    }
    bruto = json.dumps(dados, ensure_ascii=False, separators=(",", ":"))
    # O <script> precisa estar TODO dentro do marcador (não só o JSON) -
    # como <script> é um elemento de "raw text" em HTML, um comentário
    # <!-- --> colocado dentro dele não é interpretado como comentário
    # pelo navegador (fica texto literal, quebrando o JSON.parse do
    # lado do JS). Por isso a marcação fica por fora da tag inteira.
    return f'<script type="application/json" id="dados-historico-commodities">{bruto}</script>'


def montar_jsonld_produto(config: dict, fisica_filtrada: list) -> str:
    """Monta o JSON-LD (Product + Offer) com o preço do dia da commodity,
    para o marcador JSONLD_PRODUTO no <head> da página (script separado
    do JSON-LD estático de Organization/BreadcrumbList/WebPage, que não
    muda todo dia).

    Só emite algo quando há um preço válido do dia; em erro ou fonte
    indisponível, devolve string vazia (o <script> fica sem conteúdo,
    e é simplesmente ignorado por quem lê a página) em vez de publicar
    um preço desatualizado ou inventado.
    """
    if not fisica_filtrada or "erro" in fisica_filtrada[0]:
        return ""

    resultado = fisica_filtrada[0]
    try:
        preco_num = _preco_fisico_para_float(resultado["preco_reais"])
    except (ValueError, TypeError):
        return ""

    url_pagina = f"https://agrofertrader.github.io/AgroFerTrader-site/commodities/{config['slug']}/"
    dados_jsonld = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": config["nome_exibicao"],
        "description": config["meta_descricao"],
        "url": url_pagina,
        "offers": {
            "@type": "Offer",
            "url": url_pagina,
            "priceCurrency": "BRL",
            "price": f"{preco_num:.2f}",
            "availability": "https://schema.org/InStock",
            "priceValidUntil": datetime.now().strftime("%Y-%m-%d"),
        },
    }
    bruto = json.dumps(dados_jsonld, ensure_ascii=False, indent=2)
    # Ver comentário equivalente em montar_dados_historico_json(): o
    # <script> inteiro precisa estar dentro do marcador, não só o JSON,
    # senão os comentários HTML do marcador viram texto literal dentro
    # do bloco e o JSON-LD fica inválido pros crawlers (bug real que
    # existia aqui desde o Bloco 1 até esta correção).
    return f'<script type="application/ld+json">{bruto}</script>'


# ---------------------------------------------------------------------------
# 4) NOTICIAS POR CATEGORIA - mesmo padrao de scraping do
#    monitor_agro_v9.buscar_noticias_agro(), mas na pagina de categoria
#    da commodity (sem precisar do filtro de palavras-chave de comercio,
#    ja que a categoria em si ja restringe o assunto).
# ---------------------------------------------------------------------------

def _titulo_noticia_limpo(link) -> str:
    titulo = link.find(["h2", "h3"])
    texto = titulo.get_text(" ", strip=True) if titulo else link.get_text(" ", strip=True)
    # Algumas listagens misturam categoria/data/hora no mesmo ancestral do titulo.
    return re.sub(r"^.*?\b\d{2}:\d{2}\s*", "", texto).strip()


def buscar_noticias_por_categoria(categoria: str, quantidade: int = 5) -> list:
    from bs4 import BeautifulSoup

    cabecalhos = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        )
    }

    url_lista = f"https://www.noticiasagricolas.com.br/noticias/{categoria}"
    resposta = monitor.requests.get(url_lista, headers=cabecalhos, timeout=10)
    resposta.raise_for_status()
    sopa = BeautifulSoup(resposta.text, "lxml")

    candidatas = []
    links_ja_vistos = set()
    for link in sopa.select("a"):
        texto = _titulo_noticia_limpo(link)
        href = link.get("href")
        if texto and href and len(texto) > 40 and href not in links_ja_vistos:
            if href.startswith("/"):
                href = "https://www.noticiasagricolas.com.br" + href
            candidatas.append({"titulo": texto, "link": href})
            links_ja_vistos.add(href)
        if len(candidatas) >= quantidade:
            break

    for noticia in candidatas:
        try:
            resp_materia = monitor.requests.get(noticia["link"], headers=cabecalhos, timeout=10)
            resp_materia.raise_for_status()
            sopa_materia = BeautifulSoup(resp_materia.text, "lxml")
            resumo = None
            for paragrafo in sopa_materia.select("p"):
                texto_p = paragrafo.get_text(strip=True)
                if texto_p and len(texto_p) > 60:
                    resumo = texto_p
                    break
            noticia["resumo"] = (
                (resumo[:220] + "...") if resumo and len(resumo) > 220
                else (resumo or "Resumo não disponível — acesse a matéria completa pelo link.")
            )
        except Exception:
            noticia["resumo"] = "Resumo não disponível — acesse a matéria completa pelo link."
        noticia["fonte"] = "Notícias Agrícolas"

    return candidatas


# ---------------------------------------------------------------------------
# 5) MONTAGEM FINAL - reaproveita os proprios montadores de HTML do
#    gerar_site.py (mesmo card de preco, mesma tabela de futuro, mesmo
#    bloco de noticia), so que filtrados para UMA commodity.
# ---------------------------------------------------------------------------

def atualizar_pagina_commodity(config: dict, dados: dict) -> None:
    caminho_pagina = garantir_pagina_existe(config)

    # Se a fonte falhou hoje, usa o ultimo valor coletado (com a data
    # dele), igual a home, em vez de mostrar o cartao de erro.
    fisica = site._ultimo_valido("resultados_commodities", config["nome_fisica"], dados)
    fisica_filtrada = [fisica] if fisica else [
        r for r in dados["resultados_commodities"]
        if r.get("nome") == config["nome_fisica"]
    ]
    futuro = site._ultimo_valido("resultados_futuros", config["nome_futuro"], dados)
    futuro_filtrado = [futuro] if futuro else [
        r for r in dados["resultados_futuros"]
        if r.get("nome") == config["nome_futuro"]
    ]

    try:
        noticias_categoria = buscar_noticias_por_categoria(config["categoria_noticias"])
    except Exception as e:
        noticias_categoria = []
        print(f"Aviso: nao foi possivel buscar noticias de {config['slug']} ({e})")

    historico = carregar_historico_fisico(config["nome_fisica"])

    try:
        cotacoes_regionais = buscar_cotacoes_regionais_da_pagina(config)
    except Exception as e:
        cotacoes_regionais = []
        print(f"Aviso: nao foi possivel buscar cotacoes regionais de {config['slug']} ({e})")

    with open(caminho_pagina, encoding="utf-8") as f:
        html = f.read()

    substituicoes = {
        "EYEBROW": site.montar_eyebrow(),
        # Data do dado realmente exibido (pode ser o ultimo valor salvo,
        # quando a fonte falha no dia) - antes caia na data de hoje e
        # dizia "dado de hoje" sobre um preco antigo.
        "UPDATED": (
            f"Fonte: CEPEA/Esalq · dado de {fisica['data']}"
            if fisica else site.montar_updated(dados)
        ),
        # com_links=False: esse cartao de preco ja esta na propria pagina
        # de detalhes da commodity, entao um link "Ver detalhes" apontando
        # de volta pra "commodities/{slug}/" (relativo à raiz do site, como
        # e usado na home) resolveria errado a partir daqui e cairia num 404.
        "PRECO_FISICO": (
            site.montar_precos_html(fisica_filtrada, com_links=False)
            + montar_atualizador_cepea(config)
        ),
        "COTACOES_REGIONAIS": site.montar_cotacoes_regionais_html(
            cotacoes_regionais, titulo_secao="Sul de Minas"
        ),
        "CALC_WIDGET": montar_calc_widget_html(config, fisica_filtrada),
        "FUTURO": site.montar_futuros_html(futuro_filtrado),
        "GRAFICO": montar_grafico_svg(
            historico,
            config["nome_exibicao"],
            config["slug"],
            carregar_historico_futuro(config["nome_futuro"]),
            unidade_preco=config.get("unidade_preco", "R$/saca"),
        ),
        "GRAFICO_LEGENDA_STAT": montar_legenda_grafico_stat(historico),
        "JSONLD_PRODUTO": montar_jsonld_produto(config, fisica_filtrada),
        "DADOS_HISTORICO_JSON": montar_dados_historico_json(),
        "NOTICIAS": site.montar_noticias_html(noticias_categoria),
    }

    analise_md = carregar_analise_markdown(config["slug"])
    if analise_md:
        substituicoes.update(analise_md)

    for marcador, conteudo in substituicoes.items():
        html = site._substituir_entre_marcadores(html, marcador, conteudo)

    with open(caminho_pagina, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"Pagina atualizada: commodities/{config['slug']}/index.html")


# ---------------------------------------------------------------------------
# 6) SITEMAP - regenerado a cada rodada a partir das paginas fixas do
#    site (home, glossario, calendario, correlacoes) + uma entrada por
#    commodity em COMMODITIES_PAGINAS, para nunca ficar desatualizado
#    quando uma nova commodity for adicionada aqui.
# ---------------------------------------------------------------------------

URL_BASE_SITE = "https://agrofertrader.github.io/AgroFerTrader-site"
PAGINAS_FIXAS_SITEMAP = ["", "glossario.html", "calendario.html", "correlacoes.html", "panorama.html"]


# id usado em assets/cepea-widget.js para cada pagina de commodity
ID_CEPEA_POR_SLUG = {"soja": "soja", "milho": "milho", "cafe": "cafe", "boi-gordo": "boi"}


def montar_atualizador_cepea(config: dict) -> str:
    """Script colocado logo depois do cartao de preco: carrega o widget
    oficial do CEPEA no navegador do visitante (assets/cepea-widget.js) e,
    se ele trouxer um dado mais novo que o gravado pelo robo, troca o
    valor e a data do cartao mantendo o visual da AgroFer. Fica dentro do
    marcador PRECO_FISICO para ser sincronizado em todas as paginas."""
    id_cepea = ID_CEPEA_POR_SLUG.get(config["slug"])
    if not id_cepea:
        return ""
    return (
        '\n<script src="../../assets/cepea-widget.js"></script>\n'
        "<script>(function(){\n"
        "var card=document.currentScript&&document.currentScript.parentNode"
        "&&document.currentScript.parentNode.querySelector('.price-card');\n"
        "if(!card||!window.AgroferCepea)return;\n"
        f"window.AgroferCepea.pronto(function(C){{var c=C[{id_cepea!r}];if(!c)return;\n"
        "var upd=document.querySelector('.updated'),K=window.AgroferCepea.chaveData;\n"
        "var atual=upd&&/(\\d{2}\\/\\d{2}\\/\\d{4})/.exec(upd.textContent);\n"
        "if(atual&&K(c.data)<=K(atual[1]))return;\n"
        "var v=card.querySelector('.price-value');if(v){var t='R$ '+c.preco.toLocaleString('pt-BR',{minimumFractionDigits:2,maximumFractionDigits:2});v.dataset.valorNovo=t;v.textContent=t;}\n"
        "var va=card.querySelector('.price-var');if(va)va.style.display='none';\n"
        "if(upd)upd.textContent='Fonte: CEPEA/Esalq · dado de '+c.data;\n"
        "});})();</script>"
    )


def gerar_sitemap() -> None:
    urls = [f"{URL_BASE_SITE}/{pagina}" for pagina in PAGINAS_FIXAS_SITEMAP]
    urls += [f"{URL_BASE_SITE}/commodities/{c['slug']}/" for c in COMMODITIES_PAGINAS]

    linhas_url = "\n\n".join(f"    <url>\n        <loc>{escape(u)}</loc>\n    </url>" for u in urls)
    conteudo = (
        '<?xml version="1.0" encoding="UTF-8"?>\n\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n\n'
        f"{linhas_url}\n\n"
        "</urlset>\n"
    )

    caminho = os.path.join(PASTA_SITE, "sitemap.xml")
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(conteudo)
    print("sitemap.xml atualizado")


def gerar_paginas_commodities() -> None:
    print("Buscando os mesmos dados do dia usados na home (monitor_agro_v9)...")
    dados = monitor.coletar_dados()

    os.makedirs(PASTA_COMMODITIES, exist_ok=True)

    for config in COMMODITIES_PAGINAS:
        atualizar_pagina_commodity(config, dados)

    gerar_sitemap()

    print("Todas as paginas de commodities foram atualizadas.")


if __name__ == "__main__":
    gerar_paginas_commodities()
