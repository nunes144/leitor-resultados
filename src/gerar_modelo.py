"""Monta a planilha do modelo da Embraer a partir do Valuation Guide (planilha oficial).

Uso: python src/gerar_modelo.py

Lê:
  data/valuation_guide_3q26.xlsx      (planilha oficial, via src/leitor_guide.py)
  dados_manuais/dados_manuais.json    (o que a planilha oficial não traz, com fonte)
  premissas/premissas_embraer.json    (as suas hipóteses)
  evidencias/evidencias.json          (fatos e notícias que embasam as premissas)
Gera:
  outputs/modelo_embraer.xlsx

Como no resto do projeto: o Python só ESCREVE as fórmulas; quem calcula é o Excel.
"""
import json
import os
import sys

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import LineChart, Reference

import leitor_guide as guide

CAMINHO_MANUAIS = "dados_manuais/dados_manuais.json"
CAMINHO_PREMISSAS = "premissas/premissas_embraer.json"
CAMINHO_EVIDENCIAS = "evidencias/evidencias.json"
CAMINHO_XLSX = "outputs/modelo_embraer.xlsx"
NOME_FONTE = "Valuation Guide 3T26"

# ---------------- estilos ----------------
FONTE = "Arial"
AZUL, VERDE, PRETO, CINZA, VERMELHO = "0000FF", "008000", "000000", "808080", "C00000"
AMARELO = PatternFill("solid", fgColor="FFFF00")
CABECALHO = PatternFill("solid", fgColor="DDE6EE")
SECAO = PatternFill("solid", fgColor="F2F2F2")
CENARIO = PatternFill("solid", fgColor="1F3864")
QUEBRA = Alignment(wrap_text=True, vertical="top")
NUM = '#,##0.0;(#,##0.0);"-"'
INT = '#,##0;(#,##0);"-"'
PCT = '0.0%;(0.0%);"-"'
ANOS = ["2025A", "2026E", "2027E", "2028E", "2029E", "2030E"]
COLS = ["C", "D", "E", "F", "G", "H"]
CENARIOS = [("Pessimista", "D"), ("Base", "E"), ("Otimista", "F")]
NEGOCIOS = [("comercial", "Aviação Comercial"), ("executiva", "Aviação Executiva"),
            ("defesa", "Defesa & Segurança"), ("servicos", "Serviços & Suporte")]


def fonte(cor=PRETO, negrito=False, tamanho=10, italico=False):
    return Font(name=FONTE, color=cor, bold=negrito, size=tamanho, italic=italico)


def carregar_json(caminho):
    if not os.path.exists(caminho):
        print("Arquivo não encontrado:", caminho)
        sys.exit(1)
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


# ---------------- 1. ler os dados oficiais ----------------
def ler_dados(wb):
    """Devolve a lista de dados históricos usados no modelo: (id, rótulo, valor, formato, fonte)."""
    d = []

    def add(id_, rot, func, fmt, onde):
        d.append((id_, rot, func(), fmt, f"{NOME_FONTE} › {onde}"))

    for seg, nome in NEGOCIOS + [("outros", "Outros")]:
        add(f"rec_{seg}", f"Receita {nome} 2025", lambda s=seg: guide.receita(wb, s, "2025"), NUM,
            f"REVENUES BY SEGMENT › {guide.SEGMENTOS[seg][0]} › 2025")
        add(f"ebit_{seg}", f"EBIT ajustado {nome} 2025", lambda s=seg: guide.ebit_segmento(wb, s, "2025"), NUM,
            f"INCOME STATEMENT BY SEGMENT › {guide.SEGMENTOS[seg][1]} › Adjusted Operating profit › 2025")
    add("rec_total", "Receita total 2025", lambda: guide.receita_total(wb, "2025"), NUM,
        "REVENUES BY SEGMENT › Total › 2025")
    add("rec_total_2024", "Receita total 2024", lambda: guide.receita_total(wb, "2024"), NUM,
        "REVENUES BY SEGMENT › Total › 2024")
    add("nao_alocado", "Despesas não alocadas 2025", lambda: guide.nao_alocado(wb, "2025"), NUM,
        "INCOME STATEMENT BY SEGMENT › Unnallocated operating income (expense) › 2025")
    add("ebit_oficial", "EBIT ajustado 2025 (oficial)", lambda: guide.indicador(wb, "Adjusted EBIT", "2025"), NUM,
        "MAIN FINANCIAL INDICATORS › Adjusted EBIT › 2025")
    add("ebitda_oficial", "EBITDA ajustado 2025 (oficial)", lambda: guide.indicador(wb, "Adjusted EBITDA", "2025"), NUM,
        "MAIN FINANCIAL INDICATORS › Adjusted EBITDA › 2025")
    for seg, nome in NEGOCIOS:
        add(f"cart_{seg}", f"Carteira {nome} (3T26)", lambda s=seg: guide.carteira(wb, s, "3Q26"), NUM,
            f"BACKLOG & DELIVERIES › FIRM ORDER BACKLOG › {guide.SEGMENTOS[seg][0]} › 3Q26")
    g = [("g_rec_min", "Guidance 2026: receita mínima", "Revenue US$ billion - Low", 1000, NUM),
         ("g_rec_max", "Guidance 2026: receita máxima", "Revenue US$ billion - High", 1000, NUM),
         ("g_mg_min", "Guidance 2026: margem EBIT mínima", "Adjusted EBIT Margin - Low", 1, PCT),
         ("g_mg_max", "Guidance 2026: margem EBIT máxima", "Adjusted EBIT Margin - High", 1, PCT),
         ("g_com_min", "Guidance 2026: entregas comerciais mín.", "Deliveries - Commercial Aviation - Low", 1, INT),
         ("g_com_max", "Guidance 2026: entregas comerciais máx.", "Deliveries - Commercial Aviation - High", 1, INT),
         ("g_exe_min", "Guidance 2026: entregas executivas mín.", "Deliveries - Executive Aviation - Low", 1, INT),
         ("g_exe_max", "Guidance 2026: entregas executivas máx.", "Deliveries - Executive Aviation - High", 1, INT)]
    for id_, rot, linha, mult, fmt in g:
        add(id_, rot, lambda l=linha, m=mult: guide.guidance(wb, l, "3Q26") * m, fmt, f"GUIDANCE › {linha} › 3Q26")
    return d


def ler_serie(wb):
    """Série histórica 2018–2025 e 9M26: receita e EBIT ajustado de cada negócio."""
    periodos = [str(a) for a in range(2018, 2026)]
    serie = {}
    for seg, _ in NEGOCIOS:
        serie[seg] = {}
        for p in periodos:
            serie[seg][p] = (guide.receita_segmento_resultado(wb, seg, p), guide.ebit_segmento(wb, seg, p))
        trimestres = ("1Q26", "2Q26", "3Q26")
        serie[seg]["9M26"] = (sum(guide.receita_segmento_resultado(wb, seg, q) for q in trimestres),
                              sum(guide.ebit_segmento(wb, seg, q) for q in trimestres))
    return periodos + ["9M26"], serie


# ---------------- 2. abas ----------------
def aba_leiame(wb, avisos, manuais_pendentes):
    ws = wb.active
    ws.title = "Leia-me"
    ws.column_dimensions["A"].width = 115
    linhas = [
        ("Modelo financeiro da Embraer por segmento (2025A a 2030E), com 3 cenários", fonte(negrito=True, tamanho=14)),
        ("Exercício educativo. Não é recomendação de compra ou venda.", fonte(italico=True, cor=CINZA)),
        ("", None),
        ("DE ONDE VÊM OS NÚMEROS", fonte(negrito=True)),
        (f"• Dados históricos: lidos por código do {NOME_FONTE} (planilha oficial da Embraer), procurando aba, linha e período pelo nome.", fonte()),
        ("  Antes de gerar a planilha, o código confere: soma dos negócios = total; receita igual nas duas abas; soma dos EBITs = EBIT oficial.", fonte()),
        ("• Entregas de 2025: digitadas à mão (o Valuation Guide não traz o ano), com fonte, em dados_manuais/dados_manuais.json.", fonte()),
        ("• Premissas: as suas hipóteses, em premissas/premissas_embraer.json.", fonte()),
        ("• Evidências: fatos e notícias que embasam cada premissa, em evidencias/evidencias.json (aba Evidencias).", fonte()),
        ("  Na aba Premissas, as colunas 'Evidências' e 'Não conferidas' mostram quão embasada está cada premissa.", fonte()),
        ("", None),
        ("COMO O MODELO CALCULA", fonte(negrito=True)),
        ("  • Comercial e Executiva: receita = entregas × receita média por avião entregue.", fonte()),
        ("  • Defesa, Serviços e Outros: receita = ano anterior × (1 + crescimento).", fonte()),
        ("  • EBIT dos 4 negócios = receita × margem. Outros e despesas não alocadas entram como valor em US$ (dão prejuízo).", fonte()),
        ("  • EBIT consolidado = soma de tudo. Na coluna 2025A, essa soma é conferida contra o EBIT oficial.", fonte()),
        ("  • Tudo em US$ milhões. A Eve fica de fora (o EBIT ajustado a exclui).", fonte()),
        ("", None),
        ("ONDE MEXER", fonte(negrito=True)),
        ("  Edite premissas/premissas_embraer.json e rode de novo: python src/gerar_modelo.py", fonte()),
        ("  (A planilha é recriada a cada execução: mudanças feitas direto no Excel se perdem.)", fonte()),
        ("", None),
        ("CORES", fonte(negrito=True)),
        ("  Azul = número lido da fonte ou digitado.  Verde = puxa de outra aba.  Preto = fórmula.  Amarelo = conferir.", fonte()),
        ("", None),
        ("AVISOS SOBRE A FONTE (problemas encontrados no Valuation Guide)", fonte(negrito=True, cor=VERMELHO)),
    ]
    linhas += [(f"  • {a}", fonte(tamanho=9)) for a in avisos] or [("  Nenhum.", fonte())]
    if manuais_pendentes:
        linhas += [("", None), ("DADOS MANUAIS AINDA NÃO CONFERIDOS NO PDF", fonte(negrito=True, cor=VERMELHO))]
        linhas += [(f"  • {m}", fonte()) for m in manuais_pendentes]
    for texto, f in linhas:
        ws.append([texto])
        if f:
            ws.cell(row=ws.max_row, column=1).font = f


def aba_historico(wb, dados, manuais):
    h = wb.create_sheet("Historico")
    for col, larg in zip("ABCD", [42, 13, 13, 95]):
        h.column_dimensions[col].width = larg
    h.append(["Dados históricos usados no modelo (US$ milhões, exceto % e aviões)"])
    h["A1"].font = fonte(negrito=True, tamanho=13)
    h.append([])
    h.append(["Item", "Valor", "Unidade", "Fonte"])
    for c in h[3]:
        c.font = fonte(negrito=True)
        c.fill = CABECALHO
    linha = {}
    unidade = {NUM: "US$ mi", PCT: "%", INT: "aviões"}
    for id_, rot, valor, fmt, onde in dados:
        h.append([rot, valor, unidade[fmt], onde])
        r = h.max_row
        linha[id_] = r
        h.cell(row=r, column=2).font = fonte(AZUL)
        h.cell(row=r, column=2).number_format = fmt
        h.cell(row=r, column=4).font = fonte(tamanho=9, cor=CINZA)
    for id_, info in manuais.items():
        h.append([f"Entregas {'comerciais' if 'comercial' in id_ else 'executivas'} 2025 (manual)",
                  info["valor"], "aviões", info["fonte"]])
        r = h.max_row
        linha[id_] = r
        h.cell(row=r, column=2).font = fonte(AZUL)
        h.cell(row=r, column=2).number_format = INT
        h.cell(row=r, column=4).font = fonte(tamanho=9, cor=CINZA)
        h.cell(row=r, column=4).alignment = QUEBRA
        if not info.get("conferido_no_pdf"):
            h.cell(row=r, column=2).fill = AMARELO
    h.freeze_panes = "A4"
    return linha


def aba_serie(wb, periodos, serie):
    s = wb.create_sheet("Serie")
    s.column_dimensions["A"].width = 30
    s.append([f"Série histórica por negócio ({NOME_FONTE}, aba INCOME STATEMENT BY SEGMENT). 9M26 = soma de 1T26 a 3T26."])
    s["A1"].font = fonte(negrito=True, tamanho=12)
    s.append(["2014–2017 ficam de fora: Serviços ainda não era um negócio separado, então não dá para comparar."])
    s["A2"].font = fonte(italico=True, cor=CINZA)
    s.append([])
    s.append(["Negócio / linha"] + periodos)
    for c in s[4]:
        c.font = fonte(negrito=True)
        c.fill = CABECALHO
    linhas = {}
    from openpyxl.utils import get_column_letter as letra
    for seg, nome in NEGOCIOS:
        s.append([nome])
        s.cell(row=s.max_row, column=1).font = fonte(negrito=True)
        r_rec = s.max_row + 1
        s.append(["  Receita"] + [serie[seg][p][0] for p in periodos])
        s.append(["  EBIT ajustado"] + [serie[seg][p][1] for p in periodos])
        s.append(["  Margem EBIT ajustada"])
        r_mg = s.max_row
        for i in range(len(periodos)):
            c = letra(i + 2)
            s[f"{c}{r_rec}"].font = s[f"{c}{r_rec + 1}"].font = fonte(AZUL)
            s[f"{c}{r_rec}"].number_format = s[f"{c}{r_rec + 1}"].number_format = NUM
            s[f"{c}{r_mg}"] = f"=IF({c}{r_rec}<>0,{c}{r_rec + 1}/{c}{r_rec},0)"
            s[f"{c}{r_mg}"].number_format = PCT
        linhas[seg] = r_mg
    for i in range(len(periodos)):
        s.column_dimensions[letra(i + 2)].width = 10
    s.freeze_panes = "B5"
    col = {p: letra(i + 2) for i, p in enumerate(periodos)}
    return linhas, col


def aba_premissas(wb, premissas):
    p = wb.create_sheet("Premissas")
    for col, larg in zip("ABCDEFGHIJ", [40, 10, 14, 15, 13, 15, 90, 12, 11, 13]):
        p.column_dimensions[col].width = larg
    p.append(["Premissas (cópia de premissas/premissas_embraer.json)"])
    p["A1"].font = fonte(negrito=True, tamanho=13)
    p.append(["Coluna C vale para 2026 nos três cenários. Colunas D a F valem para cada ano de 2027 a 2030."])
    p["A2"].font = fonte(italico=True, cor=CINZA)
    p.append([])
    p.append(["Premissa", "Unidade", "2026E (todos)", "Pessimista 27–30", "Base 27–30", "Otimista 27–30", "Justificativa",
              "Chave", "Evidências", "Não conferidas"])
    for c in p[4]:
        c.font = fonte(negrito=True)
        c.fill = CABECALHO
    linha = {}
    formatos = {"inteiro": INT, "percentual": PCT, "dinheiro": NUM}
    for secao in premissas["secoes"]:
        p.append([secao["nome"]])
        r = p.max_row
        for col in range(1, 11):
            p.cell(row=r, column=col).fill = SECAO
        p.cell(row=r, column=1).font = fonte(negrito=True)
        for item in secao["itens"]:
            valores = [item.get("2026"), item.get("pessimista"), item.get("base"), item.get("otimista")]
            p.append([item["rotulo"], item["unidade"], *valores, item.get("justificativa", "")])
            r = p.max_row
            linha[item["chave"]] = r
            for col, v in zip(range(3, 7), valores):
                c = p.cell(row=r, column=col)
                if v is None:
                    c.value = "—"
                    c.font = fonte(cor=CINZA)
                    c.alignment = Alignment(horizontal="center")
                else:
                    c.font = fonte(AZUL)
                    c.number_format = formatos[item["formato"]]
            p.cell(row=r, column=7).alignment = QUEBRA
            p.cell(row=r, column=7).font = fonte(tamanho=9)
            # quantas evidências sustentam esta premissa (contadas na aba Evidencias)
            p.cell(row=r, column=8, value=item["chave"]).font = fonte(cor=CINZA, tamanho=9)
            p.cell(row=r, column=9, value=f"=COUNTIF(Evidencias!$D$5:$D$1000,H{r})")
            p.cell(row=r, column=10, value=f'=COUNTIFS(Evidencias!$D$5:$D$1000,H{r},Evidencias!$M$5:$M$1000,"NÃO")')
            for col in (9, 10):
                p.cell(row=r, column=col).number_format = INT
                p.cell(row=r, column=col).alignment = Alignment(horizontal="center")
    p.freeze_panes = "C5"
    return linha


def chaves_de_premissas(premissas):
    """{chave: 'Seção: rótulo'} para todas as premissas do JSON."""
    return {item["chave"]: f"{secao['nome']}: {item['rotulo']}"
            for secao in premissas["secoes"] for item in secao["itens"]}


def validar_evidencias(dados, chaves):
    """Confere cada evidência. Devolve (lista de evidências, lista de erros)."""
    obrigatorios = ("id", "data", "tipo", "resumo", "premissa", "efeito", "cenario", "fonte_primaria", "conferido")
    permitidos = {"tipo": {"fato", "opiniao"}, "efeito": {"sobe", "desce", "misto"},
                  "cenario": {"pessimista", "base", "otimista", "todos"}}
    lista = dados.get("evidencias", [])
    erros, vistos = [], set()
    for i, ev in enumerate(lista, start=1):
        nome = ev.get("id", f"evidência nº {i}")
        faltam = [c for c in obrigatorios if c not in ev]
        if faltam:
            erros.append(f"{nome}: faltam os campos {', '.join(faltam)}")
            continue
        if ev["id"] in vistos:
            erros.append(f"{nome}: id repetido")
        vistos.add(ev["id"])
        if ev["premissa"] not in chaves:
            erros.append(f"{nome}: a premissa '{ev['premissa']}' não existe em {CAMINHO_PREMISSAS}")
        for campo, opcoes in permitidos.items():
            if ev[campo] not in opcoes:
                erros.append(f"{nome}: '{campo}' deve ser um destes: {', '.join(sorted(opcoes))}")
        if not isinstance(ev["conferido"], bool):
            erros.append(f"{nome}: 'conferido' deve ser true ou false (sem aspas)")
    return lista, erros


def aba_evidencias(wb, lista, chaves):
    e = wb.create_sheet("Evidencias")
    larguras = [6, 11, 8, 12, 34, 8, 11, 60, 50, 36, 7, 32, 10]
    for i, larg in enumerate(larguras):
        e.column_dimensions["ABCDEFGHIJKLM"[i]].width = larg
    e.append(["Registro de evidências (cópia de evidencias/evidencias.json)"])
    e["A1"].font = fonte(negrito=True, tamanho=13)
    e.append(["Cada linha é um fato ou notícia ligado a UMA premissa. Amarelo = ainda não conferido no documento oficial."])
    e["A2"].font = fonte(italico=True, cor=CINZA)
    e.append([])
    e.append(["ID", "Data", "Tipo", "Chave", "Premissa", "Efeito", "Cenário", "Resumo", "Por que importa",
              "Fonte primária", "Página", "Fonte secundária", "Conferido"])
    for c in e[4]:
        c.font = fonte(negrito=True)
        c.fill = CABECALHO
    setas = {"sobe": "↑ sobe", "desce": "↓ desce", "misto": "↕ misto"}
    for ev in lista:
        e.append([ev["id"], ev["data"], ev["tipo"], ev["premissa"], chaves.get(ev["premissa"], "?"),
                  setas[ev["efeito"]], ev["cenario"], ev["resumo"], ev.get("por_que_importa", ""),
                  ev["fonte_primaria"], ev.get("pagina"), ev.get("fonte_secundaria") or "",
                  "SIM" if ev["conferido"] else "NÃO"])
        r = e.max_row
        for col in range(1, 14):
            e.cell(row=r, column=col).alignment = QUEBRA
            e.cell(row=r, column=col).font = fonte(tamanho=9)
        if not ev["conferido"]:
            e.cell(row=r, column=13).fill = AMARELO
            e.cell(row=r, column=1).fill = AMARELO
    e.freeze_panes = "B5"


def aba_modelo(wb, H, P):
    m = wb.create_sheet("Modelo")
    m.column_dimensions["A"].width = 40
    m.column_dimensions["B"].width = 10
    for c in COLS:
        m.column_dimensions[c].width = 11
    m.append(["Modelo por segmento (US$ milhões, exceto entregas e percentuais). Só fórmulas."])
    m["A1"].font = fonte(negrito=True, tamanho=12)
    m.append([])
    hist = lambda id_: f"Historico!$B${H[id_]}"
    prem = lambda chave, col: f"Premissas!${col}${P[chave]}"
    L = {}

    def escreve(end, formula, cor=PRETO, negrito=False):
        m[end] = formula
        m[end].font = fonte(cor, negrito)

    for nome, pcol in CENARIOS:
        r = m.max_row + 1
        m.cell(row=r, column=1, value=f"Cenário {nome}").font = fonte(cor="FFFFFF", negrito=True, tamanho=11)
        for col in range(1, 9):
            m.cell(row=r, column=col).fill = CENARIO
        r += 1
        m.cell(row=r, column=1, value="Linha").font = fonte(negrito=True)
        m.cell(row=r, column=2, value="Unidade").font = fonte(negrito=True)
        for c, ano in zip(COLS, ANOS):
            m[f"{c}{r}"] = ano
            m[f"{c}{r}"].font = fonte(negrito=True)
            m[f"{c}{r}"].alignment = Alignment(horizontal="right")
        for col in range(1, 9):
            m.cell(row=r, column=col).fill = CABECALHO

        def nova(rot, uni, fmt):
            rr = m.max_row + 1
            m.cell(row=rr, column=1, value=rot).font = fonte()
            m.cell(row=rr, column=2, value=uni).font = fonte(cor=CINZA, tamanho=9)
            for c in COLS:
                m[f"{c}{rr}"].number_format = fmt
            return rr

        def titulo(t):
            m.cell(row=m.max_row + 1, column=1, value=t).font = fonte(negrito=True)

        ebits, receitas = [], []

        def aviao(seg, rotulo, pref):
            titulo(rotulo)
            re_ = nova("  Entregas", "aviões", INT)
            rp = nova("  Receita por avião entregue", "US$ mi", NUM)
            rr = nova("  Receita", "US$ mi", NUM)
            rm = nova("  Margem EBIT ajustada", "%", PCT)
            rb = nova("  EBIT ajustado", "US$ mi", NUM)
            escreve(f"C{re_}", f"={hist(f'entregas_{seg}_2025')}", VERDE)
            escreve(f"C{rr}", f"={hist(f'rec_{seg}')}", VERDE)
            escreve(f"C{rp}", f"=IF(C{re_}>0,C{rr}/C{re_},0)")
            escreve(f"C{rb}", f"={hist(f'ebit_{seg}')}", VERDE)
            escreve(f"C{rm}", f"=IF(C{rr}<>0,C{rb}/C{rr},0)")
            escreve(f"D{re_}", f"={prem(pref + '_ent26', 'C')}", VERDE)
            escreve(f"D{rp}", f"=C{rp}*(1+{prem(pref + '_reaj', 'C')})")
            escreve(f"D{rm}", f"={prem(pref + '_mg', 'C')}", VERDE)
            for i in range(2, 6):
                c, a = COLS[i], COLS[i - 1]
                escreve(f"{c}{re_}", f"={a}{re_}*(1+{prem(pref + '_cresc', pcol)})")
                escreve(f"{c}{rp}", f"={a}{rp}*(1+{prem(pref + '_reaj', pcol)})")
                escreve(f"{c}{rm}", f"={prem(pref + '_mg', pcol)}", VERDE)
            for c in COLS[1:]:
                escreve(f"{c}{rr}", f"={c}{re_}*{c}{rp}")
                escreve(f"{c}{rb}", f"={c}{rr}*{c}{rm}")
            ebits.append(rb)
            receitas.append(rr)
            L[(nome, seg, "receita")] = rr
            L[(nome, seg, "entregas")] = re_

        def crescimento(seg, rotulo, pref, margem=True):
            titulo(rotulo)
            rr = nova("  Receita", "US$ mi", NUM)
            rg = nova("  Crescimento da receita", "% a.a.", PCT)
            rm = nova("  Margem EBIT ajustada", "%", PCT)
            rb = nova("  EBIT ajustado", "US$ mi", NUM)
            escreve(f"C{rr}", f"={hist(f'rec_{seg}')}", VERDE)
            escreve(f"C{rb}", f"={hist(f'ebit_{seg}')}", VERDE)
            escreve(f"C{rm}", f"=IF(C{rr}<>0,C{rb}/C{rr},0)")
            m[f"C{rg}"] = "n.d."
            m[f"C{rg}"].font = fonte(cor=CINZA)
            m[f"C{rg}"].alignment = Alignment(horizontal="right")
            for i in range(1, 6):
                c, a = COLS[i], COLS[i - 1]
                col_p = "C" if i == 1 else pcol
                escreve(f"{c}{rg}", f"={prem(pref + '_cresc', col_p)}", VERDE)
                escreve(f"{c}{rr}", f"={a}{rr}*(1+{c}{rg})")
                if margem:
                    escreve(f"{c}{rm}", f"={prem(pref + '_mg', col_p)}", VERDE)
                    escreve(f"{c}{rb}", f"={c}{rr}*{c}{rm}")
                else:  # Outros: EBIT é um valor em US$; a margem é só consequência
                    escreve(f"{c}{rb}", f"={prem(pref + '_ebit', col_p)}", VERDE)
                    escreve(f"{c}{rm}", f"=IF({c}{rr}<>0,{c}{rb}/{c}{rr},0)")
            ebits.append(rb)
            receitas.append(rr)
            L[(nome, seg, "receita")] = rr

        aviao("comercial", "Aviação Comercial", "com")
        aviao("executiva", "Aviação Executiva", "exe")
        crescimento("defesa", "Defesa & Segurança", "def")
        crescimento("servicos", "Serviços & Suporte", "ser")
        crescimento("outros", "Outros", "out", margem=False)

        titulo("Custos corporativos")
        rna = nova("  Despesas não alocadas", "US$ mi", NUM)
        escreve(f"C{rna}", f"={hist('nao_alocado')}", VERDE)
        for i in range(1, 6):
            escreve(f"{COLS[i]}{rna}", f"={prem('nao_alocado', 'C' if i == 1 else pcol)}", VERDE)
        ebits.append(rna)

        titulo("Consolidado (ajustado, sem Eve)")
        rt = nova("  Receita total", "US$ mi", NUM)
        rg = nova("  Crescimento da receita total", "% a.a.", PCT)
        re_ = nova("  EBIT ajustado", "US$ mi", NUM)
        rme = nova("  Margem EBIT ajustada", "%", PCT)
        rda = nova("  D&A", "US$ mi", NUM)
        rbd = nova("  EBITDA ajustado", "US$ mi", NUM)
        rmd = nova("  Margem EBITDA ajustada", "%", PCT)
        rch = nova("  Conferência: EBIT 2025 calculado − oficial", "US$ mi", NUM)
        for c in COLS:
            escreve(f"{c}{rt}", "=" + "+".join(f"{c}{x}" for x in receitas), negrito=True)
            escreve(f"{c}{re_}", "=" + "+".join(f"{c}{x}" for x in ebits), negrito=True)
            escreve(f"{c}{rme}", f"=IF({c}{rt}<>0,{c}{re_}/{c}{rt},0)")
            escreve(f"{c}{rbd}", f"={c}{re_}+{c}{rda}")
            escreve(f"{c}{rmd}", f"=IF({c}{rt}<>0,{c}{rbd}/{c}{rt},0)")
        escreve(f"C{rg}", f"=C{rt}/{hist('rec_total_2024')}-1")
        escreve(f"C{rda}", f"={hist('ebitda_oficial')}-{hist('ebit_oficial')}", VERDE)
        escreve(f"C{rch}", f"=C{re_}-{hist('ebit_oficial')}")
        m.cell(row=rch, column=4, value="← deve ser perto de zero (arredondamentos da fonte)").font = fonte(cor=CINZA, tamanho=9)
        for i in range(1, 6):
            c, a = COLS[i], COLS[i - 1]
            escreve(f"{c}{rg}", f"=IF({a}{rt}<>0,{c}{rt}/{a}{rt}-1,0)")
            escreve(f"{c}{rda}", f"={c}{rt}*{prem('da', 'C' if i == 1 else pcol)}")
        L[(nome, "total", "receita")] = rt
        L[(nome, "total", "ebit")] = re_
        L[(nome, "total", "margem")] = rme
        L[(nome, "total", "ebitda")] = rbd
        m.append([])
        m.append([])
    m.freeze_panes = "C3"
    return L


def aba_resumo(wb, H, P, L, S, scol):
    s = wb.create_sheet("Resumo")
    s.column_dimensions["A"].width = 50
    for col in "BCDEF":
        s.column_dimensions[col].width = 14
    s.column_dimensions["G"].width = 60
    s["A1"] = "Resumo dos cenários (US$ milhões)"
    s["A1"].font = fonte(negrito=True, tamanho=13)
    nomes = [n for n, _ in CENARIOS]

    def cab(r, textos):
        for col, t in zip("ABCDEFG", textos):
            s[f"{col}{r}"] = t
            s[f"{col}{r}"].font = fonte(negrito=True)
            s[f"{col}{r}"].fill = CABECALHO

    def secao(r, t):
        s[f"A{r}"] = t
        s[f"A{r}"].font = fonte(negrito=True)
        for col in "ABCDEFG":
            s[f"{col}{r}"].fill = SECAO

    def nota(r, t):
        s[f"G{r}"] = t
        s[f"G{r}"].font = fonte(tamanho=9, cor=CINZA)
        s[f"G{r}"].alignment = QUEBRA

    def cel(end, formula, fmt, cor=VERDE):
        s[end] = formula
        s[end].font = fonte(cor)
        s[end].number_format = fmt

    r = 3
    cab(r, ["Indicador", "Pessimista", "Base", "Otimista", "", "", "Como ler"])
    itens = [
        ("Receita 2030E", lambda n: f"=Modelo!H{L[(n, 'total', 'receita')]}", NUM, ""),
        ("Crescimento médio anual da receita 2025A–2030E (CAGR)",
         lambda n: (f"=IF(Modelo!C{L[(n, 'total', 'receita')]}>0,(Modelo!H{L[(n, 'total', 'receita')]}"
                    f"/Modelo!C{L[(n, 'total', 'receita')]})^(1/5)-1,0)"), PCT,
         "A taxa constante que levaria a receita de 2025 até a de 2030."),
        ("EBIT ajustado 2030E", lambda n: f"=Modelo!H{L[(n, 'total', 'ebit')]}", NUM, ""),
        ("Margem EBIT ajustada 2030E", lambda n: f"=Modelo!H{L[(n, 'total', 'margem')]}", PCT,
         "Compare com 8,7% em 2025 e 10,0%–10,6% no guidance de 2026."),
        ("EBITDA ajustado 2030E", lambda n: f"=Modelo!H{L[(n, 'total', 'ebitda')]}", NUM,
         "Vai alimentar o valuation por múltiplos (EV/EBITDA)."),
        ("Entregas comerciais 2030E", lambda n: f"=Modelo!H{L[(n, 'comercial', 'entregas')]}", INT, ""),
        ("Entregas executivas 2030E", lambda n: f"=Modelo!H{L[(n, 'executiva', 'entregas')]}", INT, ""),
    ]
    for rot, f, fmt, t in itens:
        r += 1
        s[f"A{r}"] = rot
        for col, n in zip("BCD", nomes):
            cel(f"{col}{r}", f(n), fmt)
        nota(r, t)

    # margens: histórico x premissas
    r += 2
    secao(r, "Margem EBIT ajustada: histórico oficial x as suas premissas")
    r += 1
    cab(r, ["Negócio", "Média 2022–25", "2025", "9M26", "Premissa 2026", "Base 27–30", "Como ler"])
    c22, c25, c9m = scol["2022"], scol["2025"], scol["9M26"]
    primeira = r + 1
    for seg, nome in NEGOCIOS:
        r += 1
        rm = S[seg]
        chave = {"comercial": "com_mg", "executiva": "exe_mg", "defesa": "def_mg", "servicos": "ser_mg"}[seg]
        s[f"A{r}"] = nome
        cel(f"B{r}", f"=AVERAGE(Serie!{c22}{rm}:Serie!{c25}{rm})", PCT)
        cel(f"C{r}", f"=Serie!{c25}{rm}", PCT)
        cel(f"D{r}", f"=Serie!{c9m}{rm}", PCT)
        cel(f"E{r}", f"=Premissas!C{P[chave]}", PCT)
        cel(f"F{r}", f"=Premissas!E{P[chave]}", PCT)
    nota(primeira, "Premissa muito longe do histórico precisa de um porquê escrito na justificativa.")

    # guidance
    r += 2
    secao(r, "Conferência de 2026E com o guidance (igual nos 3 cenários)")
    r += 1
    cab(r, ["Item", "Modelo 2026E", "Guidance mín.", "Guidance máx.", "Status"])
    conf = [("Receita total", f"=Modelo!D{L[('Base', 'total', 'receita')]}", "g_rec_min", "g_rec_max", NUM),
            ("Margem EBIT ajustada", f"=Modelo!D{L[('Base', 'total', 'margem')]}", "g_mg_min", "g_mg_max", PCT),
            ("Entregas comerciais", f"=Modelo!D{L[('Base', 'comercial', 'entregas')]}", "g_com_min", "g_com_max", INT),
            ("Entregas executivas", f"=Modelo!D{L[('Base', 'executiva', 'entregas')]}", "g_exe_min", "g_exe_max", INT)]
    primeira = r + 1
    for rot, f, kmin, kmax, fmt in conf:
        r += 1
        s[f"A{r}"] = rot
        cel(f"B{r}", f, fmt)
        cel(f"C{r}", f"=Historico!B{H[kmin]}", fmt)
        cel(f"D{r}", f"=Historico!B{H[kmax]}", fmt)
        s[f"E{r}"] = f'=IF(AND(ISNUMBER(B{r}),B{r}>=C{r},B{r}<=D{r}),"DENTRO","FORA")'
        s[f"E{r}"].font = fonte(negrito=True)
    nota(primeira, "FORA não é erro de conta: a sua premissa de 2026 contradiz a empresa. Justifique ou ajuste.")

    # carteira
    r += 2
    secao(r, "Receita projetada 2027E–2030E (soma) ÷ carteira de pedidos do 3T26")
    r += 1
    cab(r, ["Negócio", "Pessimista", "Base", "Otimista", "", "", "Como ler"])
    notas = ["Abaixo de 100%: a carteira atual já cobre a projeção.",
             "Acima de 100%: a projeção depende de pedidos que ainda não existem.",
             "Normal em Serviços e Executiva (pedidos de prazo mais curto).",
             "Em Comercial e Defesa, muito acima de 100% pede justificativa."]
    for (seg, nome), t in zip(NEGOCIOS, notas):
        r += 1
        s[f"A{r}"] = nome
        for col, n in zip("BCD", nomes):
            rr = L[(n, seg, "receita")]
            cel(f"{col}{r}", f"=IF(Historico!B{H['cart_' + seg]}>0,SUM(Modelo!E{rr}:Modelo!H{rr})/Historico!B{H['cart_' + seg]},0)", "0%")
        nota(r, t)

    # gráfico
    r += 2
    secao(r, "Receita total por ano (dados do gráfico)")
    r += 1
    cab(r, ["Ano", "Pessimista", "Base", "Otimista"])
    topo = r
    for c, ano in zip(COLS, ANOS):
        r += 1
        s[f"A{r}"] = ano
        for col, n in zip("BCD", nomes):
            cel(f"{col}{r}", f"=Modelo!{c}{L[(n, 'total', 'receita')]}", "#,##0")
    g = LineChart()
    g.title = "Receita total por cenário (US$ milhões)"
    g.y_axis.title = "US$ milhões"
    g.x_axis.title = "Ano"
    g.height, g.width = 8, 16
    g.add_data(Reference(s, min_col=2, max_col=4, min_row=topo, max_row=r), titles_from_data=True)
    g.set_categories(Reference(s, min_col=1, min_row=topo + 1, max_row=r))
    g.roundedCorners = False
    g.legend.overlay = False
    for t in (g.title, g.x_axis.title, g.y_axis.title):
        t.overlay = False
    g.x_axis.delete = False
    g.y_axis.delete = False
    for serie, cor in zip(g.series, ["C00000", "1F3864", "00B050"]):
        serie.graphicalProperties.line.solidFill = cor
        serie.graphicalProperties.line.width = 22000
        serie.smooth = False
    s.add_chart(g, f"A{r + 2}")


# ---------------- 3. programa principal ----------------
def main():
    try:
        wb_fonte = guide.abrir()
    except FileNotFoundError:
        print("Não achei", guide.CAMINHO_GUIDE)
        return

    # Conferências ANTES de usar os dados: se a leitura estiver errada, não gera nada.
    problemas = []
    for periodo in ("2024", "2025", "3Q26"):
        problemas += guide.conferir(wb_fonte, periodo)
    if problemas:
        print("As conferências da fonte falharam. A planilha NÃO foi gerada:")
        for p in problemas:
            print("  -", p)
        sys.exit(1)
    print("Conferências da fonte: OK (2024, 2025, 3T26)")

    dados = ler_dados(wb_fonte)
    periodos, serie = ler_serie(wb_fonte)
    manuais = {k: v for k, v in carregar_json(CAMINHO_MANUAIS).items() if not k.startswith("_")}
    premissas = carregar_json(CAMINHO_PREMISSAS)
    chaves = chaves_de_premissas(premissas)
    evidencias, erros = validar_evidencias(
        carregar_json(CAMINHO_EVIDENCIAS) if os.path.exists(CAMINHO_EVIDENCIAS) else {}, chaves)
    if erros:
        print("Há problemas no arquivo de evidências. A planilha NÃO foi gerada:")
        for e in erros:
            print("  -", e)
        sys.exit(1)
    pendentes = [f"{k}: {v['valor']} ({v['fonte']})" for k, v in manuais.items() if not v.get("conferido_no_pdf")]

    wb = Workbook()
    aba_leiame(wb, guide.AVISOS, pendentes)
    H = aba_historico(wb, dados, manuais)
    S, scol = aba_serie(wb, periodos, serie)
    P = aba_premissas(wb, premissas)
    L = aba_modelo(wb, H, P)
    aba_resumo(wb, H, P, L, S, scol)
    aba_evidencias(wb, evidencias, chaves)
    wb._sheets = [wb["Leia-me"], wb["Resumo"], wb["Premissas"], wb["Evidencias"], wb["Modelo"],
                  wb["Historico"], wb["Serie"]]
    wb.active = 0

    try:
        wb.save(CAMINHO_XLSX)
    except PermissionError:
        print("Não consegui salvar: feche o arquivo no Excel e rode de novo.")
        return
    print("Planilha salva em", CAMINHO_XLSX)
    print(f"Dados lidos do {NOME_FONTE}: {len(dados)}  |  série histórica: {len(periodos)} períodos x 4 negócios")
    if guide.AVISOS:
        print(f"Avisos sobre a fonte: {len(guide.AVISOS)} (listados na aba Leia-me)")
    nao_conferidas = [ev["id"] for ev in evidencias if not ev["conferido"]]
    usadas = {ev["premissa"] for ev in evidencias}
    sem_evidencia = [rotulo for chave, rotulo in chaves.items() if chave not in usadas]
    print(f"\nEvidências: {len(evidencias)} registradas, {len(nao_conferidas)} ainda não conferidas"
          + (f" ({', '.join(nao_conferidas)})" if nao_conferidas else ""))
    print(f"Premissas sem nenhuma evidência: {len(sem_evidencia)} de {len(chaves)}")
    for rotulo in sem_evidencia:
        print("  -", rotulo)
    if pendentes:
        print("Dados manuais ainda não conferidos no PDF:")
        for p in pendentes:
            print("  -", p)


if __name__ == "__main__":
    main()
