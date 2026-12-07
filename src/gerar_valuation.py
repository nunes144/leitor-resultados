"""Acrescenta a aba Valuation à planilha outputs/modelo_embraer.xlsx (rode antes o gerar_modelo.py).

Fluxo de caixa descontado (DCF) da Embraer SEM a Eve, nos três cenários:
  caixa livre 2026-2030 (a partir do EBITDA, receita e EBIT da aba Modelo e das premissas de caixa;
  o capital de giro vem do aumento da carteira de pedidos)
  -> valor presente pelo WACC -> valor terminal -> + caixa líquido sem Eve + fatia na Eve
  -> valor das ações -> valor por ação, comparado ao valor de mercado.
E uma tabela de sensibilidade (WACC x crescimento na perpetuidade) para o cenário base.

Convenções (também escritas na aba):
  - Data-base do valuation: 30/09/2026 (último balanço: caixa, dívida e ações do 3T26).
  - Do caixa livre de 2026, só entra o que falta gerar no 4T26: o ano projetado menos o que
    já foi gerado de janeiro a setembro (oficial, Valuation Guide).
  - O caixa entra no meio de cada período (convenção de meio de período).
  - Os dados de mercado vêm de dados_mercado/dados_mercado.json; o que não foi conferido é listado.

Como no resto do projeto: o Python só ESCREVE as fórmulas; quem calcula é o Excel.

Uso:
    python src/gerar_modelo.py
    python src/gerar_valuation.py
"""
import sys

from openpyxl import load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill

import leitor_guide as guide
from historico_giro import ler_giro
from taxa_desconto import calcular, carregar_mercado, divida_bruta_sem_eve

CAMINHO_XLSX = "outputs/modelo_embraer.xlsx"
TRIMESTRES_2026 = ("1Q26", "2Q26", "3Q26")
CENARIOS = [("Pessimista", "D"), ("Base", "E"), ("Otimista", "F")]  # coluna do cenário na aba Premissas
ANOS = ["2026E (4T)", "2027E", "2028E", "2029E", "2030E"]
COLS = ["D", "E", "F", "G", "H"]                     # mesmas colunas de 2026 a 2030 da aba Modelo
TEMPO = [0.125, 0.75, 1.75, 2.75, 3.75]             # anos desde 30/09/2026 até o meio de cada período
TEMPO_TERMINAL = 4.25                                # fim de 2030

ARIAL = "Arial"
AZUL, VERDE, PRETO, CINZA = "0000FF", "008000", "000000", "808080"
CABECALHO = PatternFill("solid", fgColor="DDE6EE")
CENARIO_FILL = PatternFill("solid", fgColor="1F3864")
AMARELO = PatternFill("solid", fgColor="FFFF00")
NUM = '#,##0.0;(#,##0.0);"-"'
PCT = '0.0%;(0.0%);"-"'
PCT2 = '0.00%;(0.00%);"-"'
DOLAR = '"US$ "0.00'
X = '0.00'


def fonte(cor=PRETO, negrito=False, tamanho=10, italico=False):
    return Font(name=ARIAL, color=cor, bold=negrito, size=tamanho, italic=italico)


def achar_linhas_premissas(ws):
    """{chave: linha} lendo a coluna H (Chave) da aba Premissas."""
    return {ws.cell(row=r, column=8).value: r for r in range(5, ws.max_row + 1) if ws.cell(row=r, column=8).value}


def achar_linhas_modelo(ws):
    """{cenário: {'receita': linha, 'ebit': linha, 'ebitda': linha}} no bloco 'Consolidado' de cada cenário."""
    resultado, cenario, consolidado = {}, None, False
    for r in range(1, ws.max_row + 1):
        texto = str(ws.cell(row=r, column=1).value or "").strip()
        if texto.startswith("Cenário "):
            cenario, consolidado = texto.replace("Cenário ", ""), False
            resultado[cenario] = {}
        elif texto.startswith("Consolidado"):
            consolidado = True
        elif consolidado and cenario:
            nomes = {"Receita total": "receita", "EBIT ajustado": "ebit", "EBITDA ajustado": "ebitda"}
            if texto in nomes and nomes[texto] not in resultado[cenario]:
                resultado[cenario][nomes[texto]] = r
    for cen, linhas in resultado.items():
        if set(linhas) != {"receita", "ebit", "ebitda"}:
            raise KeyError(f"Aba Modelo, cenário {cen}: não achei receita, EBIT e EBITDA consolidados")
    return resultado


def ler_guide():
    wb = guide.abrir()
    d = {"divida": divida_bruta_sem_eve(wb),
         "caixa_liquido": guide.indicador(wb, "Net cash w/o Eve*", "3Q26"),
         "acoes": guide.ler(guide.aba(wb, "INCOME STATEMENT"), "CONSOLIDATED STATEMENTS OF INCOME",
                            "Basic", "3Q26", so_tabela=False)}
    d["fcl_9m"] = sum(guide.indicador(wb, "Adjusted free cash flow w/o EVE", t) for t in TRIMESTRES_2026)
    d["juros_9m"] = -sum(guide.ler(guide.aba(wb, "CASH FLOW"), "CONSOLIDATED STATEMENTS OF CASH FLOWS",
                                   "Interest paid", t, so_tabela=False) for t in TRIMESTRES_2026)
    d["carteira"] = guide.ler(guide.aba(wb, "BACKLOG & DELIVERIES"), "FIRM ORDER BACKLOG", "Total Backlog", "3Q26")
    giro_ws = guide.aba(wb, "WORKING CAPITAL")
    d["giro_9m"] = ler_giro(giro_ws, "Working Capital (A-B)", "4Q25") - ler_giro(giro_ws, "Working Capital (A-B)", "3Q26")
    return d


def main():
    valores, itens, escolhas, erros, _ = carregar_mercado()
    for chave in ("participacao_eve", "valor_mercado_eve"):
        if valores.get(chave) is None:
            erros.append(f"falta o valor de '{chave}', necessário para somar a Eve")
    if erros:
        print("Problemas no arquivo de dados de mercado. A aba Valuation NÃO foi gerada:")
        for e in erros:
            print("  -", e)
        sys.exit(1)
    try:
        wb = load_workbook(CAMINHO_XLSX)
    except FileNotFoundError:
        print("Não achei", CAMINHO_XLSX, "- rode antes: python src/gerar_modelo.py")
        sys.exit(1)
    P = achar_linhas_premissas(wb["Premissas"])
    for chave in ("inv", "imp", "cart_cresc", "giro_cart", "outros_caixa", "g"):
        if chave not in P:
            print(f"A premissa '{chave}' não está na aba Premissas. Confira premissas_embraer.json.")
            sys.exit(1)
    M = achar_linhas_modelo(wb["Modelo"])
    G = ler_guide()
    beta_setor = valores[escolhas["beta_base"]]
    wacc_python = calcular(valores, G["divida"], beta_setor, escolhas["fator_risco_pais_base"])["wacc"]

    if "Valuation" in wb.sheetnames:
        del wb["Valuation"]
    v = wb.create_sheet("Valuation", index=2)
    v.column_dimensions["A"].width = 52
    v.column_dimensions["B"].width = 11
    for c in "CDEFGH":
        v.column_dimensions[c].width = 13
    v.column_dimensions["I"].width = 70

    def escreve(end, valor, cor=PRETO, fmt=None, negrito=False):
        v[end] = valor
        v[end].font = fonte(cor, negrito)
        if fmt:
            v[end].number_format = fmt

    def rotulo(r, texto, unidade="", negrito=False):
        v.cell(row=r, column=1, value=texto).font = fonte(negrito=negrito)
        v.cell(row=r, column=2, value=unidade).font = fonte(cor=CINZA, tamanho=9)

    def nota(r, texto, col=9):
        c = v.cell(row=r, column=col, value=texto)
        c.font = fonte(cor=CINZA, tamanho=9, italico=True)

    def titulo(r, texto):
        v.cell(row=r, column=1, value=texto).font = fonte(negrito=True, tamanho=11)
        for col in range(1, 10):
            v.cell(row=r, column=col).fill = CABECALHO

    v["A1"] = "Valuation da Embraer sem a Eve: fluxo de caixa descontado (US$ milhões, exceto por ação)"
    v["A1"].font = fonte(negrito=True, tamanho=12)
    v["A2"] = ("Data-base 30/09/2026 (balanço do 3T26). Caixa no meio de cada período. Azul = dado de entrada; "
               "verde = vem de outra aba; preto = fórmula. Amarelo = dado de mercado ainda não conferido.")
    v["A2"].font = fonte(cor=CINZA, italico=True, tamanho=9)

    # ---------------- 1. Taxa de desconto ----------------
    r = 4
    titulo(r, "1. Taxa de desconto (WACC)")
    entradas = [("rf", "Juro sem risco (Tesouro EUA 10 anos)", PCT2),
                ("erp", "Prêmio de risco de mercado", PCT2),
                ("crp", "Prêmio de risco-país do Brasil", PCT2),
                (escolhas["beta_base"], "Beta do setor (desalavancado)", X),
                ("imposto_marginal", "Imposto marginal", PCT),
                ("spread_divida", "Spread da dívida da Embraer", PCT2),
                ("valor_mercado", "Valor de mercado das ações (3T26)", NUM),
                ("participacao_eve", "Participação da Embraer na Eve", PCT),
                ("valor_mercado_eve", "Valor de mercado da Eve", NUM)]
    E = {}
    for chave, texto, fmt in entradas:
        r += 1
        rotulo(r, texto, "US$ mi" if fmt == NUM else "")
        escreve(f"C{r}", valores[chave], AZUL, fmt)
        item = itens[chave]
        v[f"C{r}"].comment = Comment(f"Fonte: {item['fonte']} ({item['data']}). {item['observacao']}", "dados_mercado")
        if not item["conferido"]:
            v[f"C{r}"].fill = AMARELO
        nota(r, f"{item['fonte']} ({item['data']})" + ("" if item["conferido"] else "  [não conferido]"))
        E[chave if chave != escolhas["beta_base"] else "beta"] = f"$C${r}"
    r += 1
    rotulo(r, "Fator aplicado ao risco-país (escolha)")
    escreve(f"C{r}", escolhas["fator_risco_pais_base"], AZUL, PCT)
    nota(r, escolhas.get("justificativa", ""))
    E["fator"] = f"$C${r}"
    r += 1
    rotulo(r, "Dívida bruta sem Eve (3T26)", "US$ mi")
    escreve(f"C{r}", G["divida"], AZUL, NUM)
    nota(r, "Valuation Guide 3T26, aba NET CASH POSITION, 'Embraer gross debt'")
    E["divida"] = f"$C${r}"
    calculos = [("de", "Dívida / valor de mercado (D/E)", f"={E['divida']}/{E['valor_mercado']}", PCT),
                ("beta_l", "Beta realavancado", f"={E['beta']}*(1+(1-{E['imposto_marginal']})*{{de}})", X),
                ("ke", "Retorno exigido pelo acionista",
                 f"={E['rf']}+{{beta_l}}*{E['erp']}+{E['fator']}*{E['crp']}", PCT2),
                ("kd", "Custo da dívida depois do imposto",
                 f"=({E['rf']}+{E['spread_divida']})*(1-{E['imposto_marginal']})", PCT2),
                ("peso_e", "Peso das ações", f"={E['valor_mercado']}/({E['valor_mercado']}+{E['divida']})", PCT),
                ("wacc", "WACC", "={peso_e}*{ke}+(1-{peso_e})*{kd}", PCT2)]
    for chave, texto, formula, fmt in calculos:
        r += 1
        rotulo(r, texto, negrito=(chave == "wacc"))
        escreve(f"C{r}", formula.format(**E), PRETO, fmt, negrito=(chave == "wacc"))
        E[chave] = f"$C${r}"
    r += 1
    rotulo(r, "Conferência: WACC da planilha − WACC calculado em Python")
    escreve(f"C{r}", f"={E['wacc']}-{wacc_python}", PRETO, PCT2)
    nota(r, "← deve ser zero (taxa_desconto.py faz a mesma conta)")

    r += 2
    titulo(r, "2. Ponte até o valor das ações (dados do 3T26)")
    ponte = [("caixa", "Caixa líquido sem Eve (3T26)", G["caixa_liquido"],
              "Valuation Guide 3T26, MAIN FINANCIAL INDICATORS, 'Net cash w/o Eve*'"),
             ("acoes", "Número de ações (média do 3T26)", G["acoes"],
              "Valuation Guide 3T26, INCOME STATEMENT, 'Basic' (milhões). Ideal: ações no fim do trimestre"),
             ("fcl_9m", "Caixa livre sem Eve já gerado em 1T26-3T26 (após juros)", G["fcl_9m"],
              "Valuation Guide, MAIN FINANCIAL INDICATORS, 'Adjusted free cash flow w/o EVE' (1T26+2T26+3T26)"),
             ("juros_9m", "Juros pagos em 1T26-3T26", G["juros_9m"],
              "Valuation Guide, CASH FLOW, 'Interest paid' (1T26+2T26+3T26)"),
             ("carteira", "Carteira de pedidos total (3T26)", G["carteira"],
              "Valuation Guide 3T26, BACKLOG & DELIVERIES, 'Total Backlog'"),
             ("giro_9m", "Caixa trazido pelo capital de giro em 1T26-3T26", G["giro_9m"],
              "Valuation Guide, WORKING CAPITAL (sem Eve): capital de giro do 4T25 menos o do 3T26")]
    for chave, texto, valor, fonte_txt in ponte:
        r += 1
        rotulo(r, texto, "milhões" if chave == "acoes" else "US$ mi")
        escreve(f"C{r}", valor, AZUL, NUM)
        nota(r, fonte_txt)
        E[chave] = f"$C${r}"
    r += 1
    rotulo(r, "Participação na Eve a valor de mercado", "US$ mi")
    escreve(f"C{r}", f"={E['participacao_eve']}*{E['valor_mercado_eve']}", PRETO, NUM)
    E["eve"] = f"$C${r}"

    # ---------------- 3. DCF por cenário ----------------
    resumo = {}
    prem = lambda chave, col: f"Premissas!${col}${P[chave]}"
    for nome, pcol in CENARIOS:
        r += 2
        v.cell(row=r, column=1, value=f"3. DCF: cenário {nome}").font = fonte(cor="FFFFFF", negrito=True, tamanho=11)
        for col in range(1, 10):
            v.cell(row=r, column=col).fill = CENARIO_FILL
        r += 1
        rotulo(r, "Linha", "Unidade", negrito=True)
        for c, ano in zip(COLS, ANOS):
            escreve(f"{c}{r}", ano, negrito=True)
            v[f"{c}{r}"].alignment = Alignment(horizontal="right")
        linhas = {}

        def nova(chave, texto, unidade="US$ mi", negrito=False):
            nonlocal r
            r += 1
            rotulo(r, texto, unidade, negrito)
            linhas[chave] = r
            return r

        nova("receita", "Receita total")
        nova("ebit", "EBIT ajustado")
        nova("ebitda", "EBITDA ajustado")
        nova("inv", "(−) Investimento sem Eve")
        nova("imp", "(−) Impostos pagos")
        nova("carteira", "Carteira de pedidos no fim do período")
        nova("giro", "(±) Capital de giro (caixa x aumento da carteira)")
        nova("outros", "(±) Outros itens de caixa")
        nova("fcl", "(=) Caixa livre antes dos juros (ano inteiro)", negrito=True)
        nova("realizado", "(−) Já gerado em 1T26-3T26 (antes dos juros)")
        nova("descontar", "(=) Caixa livre a descontar", negrito=True)
        nova("tempo", "Tempo desde 30/09/2026 (meio do período)", "anos")
        nova("fator", "Fator de desconto", "")
        nova("vp", "Valor presente", negrito=True)
        for i, (c, t) in enumerate(zip(COLS, TEMPO)):
            pc = "C" if i == 0 else pcol  # 2026 usa a coluna C (todos os cenários)
            escreve(f"{c}{linhas['receita']}", f"=Modelo!{c}{M[nome]['receita']}", VERDE, NUM)
            escreve(f"{c}{linhas['ebit']}", f"=Modelo!{c}{M[nome]['ebit']}", VERDE, NUM)
            escreve(f"{c}{linhas['ebitda']}", f"=Modelo!{c}{M[nome]['ebitda']}", VERDE, NUM)
            escreve(f"{c}{linhas['inv']}", f"=-{c}{linhas['receita']}*{prem('inv', pc)}", PRETO, NUM)
            escreve(f"{c}{linhas['imp']}", f"=-{c}{linhas['ebit']}*{prem('imp', pc)}", PRETO, NUM)
            anterior = E["carteira"] if i == 0 else f"{COLS[i - 1]}{linhas['carteira']}"
            escreve(f"{c}{linhas['carteira']}", f"={anterior}*(1+{prem('cart_cresc', pc)})", PRETO, NUM)
            giro = f"{prem('giro_cart', pc)}*({c}{linhas['carteira']}-{anterior})"
            escreve(f"{c}{linhas['giro']}", f"={giro}+{E['giro_9m']}" if i == 0 else f"={giro}", PRETO, NUM)
            escreve(f"{c}{linhas['outros']}", f"={prem('outros_caixa', pc)}", VERDE, NUM)
            escreve(f"{c}{linhas['fcl']}", f"={c}{linhas['ebitda']}+{c}{linhas['inv']}+{c}{linhas['imp']}"
                                           f"+{c}{linhas['giro']}+{c}{linhas['outros']}", PRETO, NUM, True)
            if i == 0:
                escreve(f"{c}{linhas['realizado']}", f"=-({E['fcl_9m']}+{E['juros_9m']})", PRETO, NUM)
                escreve(f"{c}{linhas['descontar']}", f"={c}{linhas['fcl']}+{c}{linhas['realizado']}", PRETO, NUM, True)
            else:
                escreve(f"{c}{linhas['descontar']}", f"={c}{linhas['fcl']}", PRETO, NUM, True)
            escreve(f"{c}{linhas['tempo']}", t, AZUL, X)
            escreve(f"{c}{linhas['fator']}", f"=1/(1+{E['wacc']})^{c}{linhas['tempo']}", PRETO, '0.000')
            escreve(f"{c}{linhas['vp']}", f"={c}{linhas['descontar']}*{c}{linhas['fator']}", PRETO, NUM, True)
        nota(linhas["realizado"], "Oficial: caixa livre sem Eve de 1T26 a 3T26 + juros pagos (para ficar antes dos juros)")
        nota(linhas["tempo"], "Convenção de meio de período: o caixa entra ao longo do ano, não só em 31/12")
        nota(linhas["carteira"], "2026: carteira do 3T26 crescendo no 4T26; depois, crescimento anual do cenário")
        nota(linhas["giro"], "2026: giro já realizado nos 9M26 (oficial) + o do 4T26")

        r += 1
        g_cel = prem("g", pcol)
        res = [("soma_vp", "Soma dos valores presentes 2026-2030", f"=SUM(D{linhas['vp']}:H{linhas['vp']})", NUM),
               ("g", "Crescimento depois de 2030 (premissa)", f"={g_cel}", PCT),
               ("vt", "Valor terminal em 2030",
                f"=IF({E['wacc']}>{{g}},H{linhas['descontar']}*(1+{{g}})/({E['wacc']}-{{g}}),NA())", NUM),
               ("vp_vt", "Valor presente do valor terminal", f"={{vt}}/(1+{E['wacc']})^{TEMPO_TERMINAL}", NUM),
               ("ev", "Valor da operação sem Eve", "={soma_vp}+{vp_vt}", NUM),
               ("pct_vt", "  parte que vem do valor terminal", "=IF({ev}<>0,{vp_vt}/{ev},0)", PCT),
               ("caixa", "(+) Caixa líquido sem Eve", f"={E['caixa']}", NUM),
               ("eve", "(+) Participação na Eve a valor de mercado", f"={E['eve']}", NUM),
               ("acoes_valor", "(=) Valor das ações", "={ev}+{caixa}+{eve}", NUM),
               ("por_acao", "Valor por ação", f"={{acoes_valor}}/{E['acoes']}", DOLAR),
               ("mercado_acao", "Valor de mercado por ação (3T26)", f"={E['valor_mercado']}/{E['acoes']}", DOLAR),
               ("diferenca", "Diferença: valor estimado / valor de mercado − 1", "={por_acao}/{mercado_acao}-1", PCT)]
        L = {}
        for chave, texto, formula, fmt in res:
            r += 1
            negrito = chave in ("ev", "acoes_valor", "por_acao", "diferenca")
            rotulo(r, texto, "US$" if fmt == DOLAR else ("" if fmt == PCT else "US$ mi"), negrito)
            cor = VERDE if chave in ("g", "caixa", "eve") else PRETO
            escreve(f"C{r}", formula.format(**{k: f"C{x}" for k, x in L.items()}), cor, fmt, negrito)
            L[chave] = r
        nota(L["vt"], "Caixa de 2030 crescendo a g para sempre: caixa de 2031 / (WACC − g)")
        nota(L["pct_vt"], "Se for muito alto (acima de ~70%), o resultado depende demais do longo prazo")
        nota(L["diferenca"], "Positivo = o modelo vale mais que o mercado; negativo = menos. Não é recomendação.")
        resumo[nome] = {"linhas": linhas, "L": L}

    # ---------------- 4. Resumo e sensibilidade ----------------
    r += 2
    titulo(r, "4. Resumo por cenário")
    r += 1
    for col, txt in zip("ACDE", ["", "Pessimista", "Base", "Otimista"]):
        escreve(f"{col}{r}", txt, negrito=True)
    for chave, texto, fmt in [("ev", "Valor da operação sem Eve", NUM), ("acoes_valor", "Valor das ações", NUM),
                              ("por_acao", "Valor por ação", DOLAR), ("diferenca", "Diferença para o valor de mercado", PCT),
                              ("pct_vt", "Parte do valor terminal", PCT)]:
        r += 1
        rotulo(r, texto)
        for col, (nome, _) in zip("CDE", CENARIOS):
            escreve(f"{col}{r}", f"=C{resumo[nome]['L'][chave]}", PRETO, fmt)

    r += 2
    titulo(r, "5. Sensibilidade do valor por ação (cenário base): WACC nas linhas, crescimento depois de 2030 nas colunas")
    base = resumo["Base"]
    lb, Lb = base["linhas"], base["L"]
    r += 1
    deltas_g = [-0.01, -0.005, 0, 0.005, 0.01]
    deltas_w = [-0.02, -0.01, 0, 0.01, 0.02]
    escreve(f"B{r}", "WACC \\ g", negrito=True)
    for col, dg in zip("CDEFG", deltas_g):
        escreve(f"{col}{r}", f"=C{Lb['g']}+({dg})", PRETO, PCT, True)
    linha_g = r
    for dw in deltas_w:
        r += 1
        escreve(f"B{r}", f"={E['wacc']}+({dw})", PRETO, PCT2, True)
        for col in "CDEFG":
            w, g = f"$B{r}", f"{col}${linha_g}"
            vp = f"SUMPRODUCT($D${lb['descontar']}:$H${lb['descontar']}/(1+{w})^$D${lb['tempo']}:$H${lb['tempo']})"
            vt = f"$H${lb['descontar']}*(1+{g})/({w}-{g})/(1+{w})^{TEMPO_TERMINAL}"
            escreve(f"{col}{r}", f"=IF({w}>{g},({vp}+{vt}+{E['caixa']}+{E['eve']})/{E['acoes']},NA())", PRETO, DOLAR)
            if dw == 0 and col == "E":
                v[f"{col}{r}"].fill = AMARELO
    nota(r, "Célula amarela = caso base. A faixa de WACC do taxa_desconto.py (9,8% a 12,3%) cabe nesta tabela.")

    v.freeze_panes = "C4"
    try:
        wb.save(CAMINHO_XLSX)
    except PermissionError:
        print("Não consegui salvar: feche o arquivo no Excel e rode de novo.")
        sys.exit(1)

    print(f"Aba Valuation acrescentada em {CAMINHO_XLSX}")
    print(f"WACC (Python, caso base): {wacc_python:.2%}")
    print(f"Do Valuation Guide (3T26): dívida bruta sem Eve {G['divida']:,.1f} | caixa líquido sem Eve "
          f"{G['caixa_liquido']:,.1f} | ações {G['acoes']:,.1f} mi")
    print(f"Caixa livre sem Eve já gerado em 1T26-3T26: {G['fcl_9m']:,.1f} (após juros) + juros {G['juros_9m']:,.1f}")
    nao = [k for k, it in itens.items() if not it["conferido"]]
    print(f"Dados de mercado ainda não conferidos: {len(nao)} de {len(itens)} (aparecem em amarelo na aba)")
    print("Os valores são calculados pelo Excel: abra a planilha e veja a aba Valuation.")


if __name__ == "__main__":
    main()