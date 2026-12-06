import json
import sys
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

PERIODOS = ["3T26", "2T26", "3T25", "9M26", "9M25"]
COLUNAS = ["B", "C", "D", "E", "F"]
CAMPOS = [("receita_liquida", "Receita líquida"),
          ("ebitda_ajustado", "EBITDA ajustado"),
          ("ebit_ajustado", "EBIT ajustado"),
          ("lucro_liquido_ajustado", "Lucro líquido ajustado")]
# margens divulgadas no release (digitadas do PDF; confira)
DIVULGADA_EBITDA = [0.135, 0.160, 0.117, 0.135, 0.120]
DIVULGADA_EBIT = [0.109, 0.134, 0.085, 0.107, 0.086]

AZUL = Font(color="0000FF")
NEGRITO = Font(bold=True)
FUNDO = PatternFill("solid", fgColor="DDE6EE")


def numero(valor):
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def razao(col, linha_num, linha_den=2):
    n, d = f"Dados!{col}{linha_num}", f"Dados!{col}{linha_den}"
    return f'=IF(AND(ISNUMBER({n}),ISNUMBER({d}),{d}<>0),{n}/{d},"")'


def variacao(col_novo, col_base, linha):
    novo, base = f"Dados!{col_novo}{linha}", f"Dados!{col_base}{linha}"
    return f'=IF(AND(ISNUMBER({novo}),ISNUMBER({base}),{base}<>0),{novo}/{base}-1,"")'


def cabecalho(ws, valores):
    ws.append(valores)
    for celula in ws[ws.max_row]:
        celula.font = NEGRITO
        celula.fill = FUNDO


def aba_dados(wb, periodos):
    ws = wb.active
    ws.title = "Dados"
    cabecalho(ws, ["Indicador (R$ milhões)"] + PERIODOS + ["Página (3T26)"])
    for campo, rotulo in CAMPOS:
        linha = [rotulo]
        for periodo in PERIODOS:
            item = (periodos.get(periodo) or {}).get(campo)
            linha.append(numero(item.get("valor")) if item else None)
        item_base = (periodos.get("3T26") or {}).get(campo)
        linha.append(item_base.get("pagina") if item_base else None)
        ws.append(linha)
    for r in range(2, 6):
        for col in COLUNAS:
            ws[f"{col}{r}"].font = AZUL
            ws[f"{col}{r}"].number_format = "#,##0.0"
    ws.column_dimensions["A"].width = 28


def aba_indicadores(wb):
    ws = wb.create_sheet("Indicadores")
    cabecalho(ws, ["Margens"] + PERIODOS)
    for r, (rotulo, linha_dados) in zip((2, 3, 4), [("Margem EBITDA ajustada", 3),
                                                     ("Margem EBIT ajustada", 4),
                                                     ("Margem líquida ajustada", 5)]):
        ws[f"A{r}"] = rotulo
        for col in COLUNAS:
            ws[f"{col}{r}"] = razao(col, linha_dados)
            ws[f"{col}{r}"].number_format = "0.0%"

    ws["A6"] = "Crescimento"
    ws["A6"].font = NEGRITO
    crescimentos = [("Receita: 3T26 vs 3T25 (anual)", "B", "D", 2),
                    ("Receita: 3T26 vs 2T26 (trimestral)", "B", "C", 2),
                    ("EBITDA ajustado: 3T26 vs 3T25", "B", "D", 3),
                    ("EBIT ajustado: 3T26 vs 3T25", "B", "D", 4),
                    ("Lucro líquido ajustado: 3T26 vs 3T25", "B", "D", 5),
                    ("Receita: 9M26 vs 9M25", "E", "F", 2)]
    for r, (rotulo, novo, base, linha) in enumerate(crescimentos, start=7):
        ws[f"A{r}"] = rotulo
        ws[f"B{r}"] = variacao(novo, base, linha)
        ws[f"B{r}"].number_format = "0.0%"

    ws["A14"] = "Conferência com as margens divulgadas no release"
    ws["A14"].font = NEGRITO
    ws["A15"], ws["A16"] = "Margem EBITDA divulgada (digitada)", "Diferença EBITDA (calculada − divulgada)"
    ws["A17"], ws["A18"] = "Margem EBIT divulgada (digitada)", "Diferença EBIT (calculada − divulgada)"
    ws["A19"] = "Status"
    for i, col in enumerate(COLUNAS):
        ws[f"{col}15"], ws[f"{col}17"] = DIVULGADA_EBITDA[i], DIVULGADA_EBIT[i]
        ws[f"{col}15"].font = ws[f"{col}17"].font = AZUL
        ws[f"{col}16"] = f'=IF(AND(ISNUMBER({col}2),ISNUMBER({col}15)),{col}2-{col}15,"")'
        ws[f"{col}18"] = f'=IF(AND(ISNUMBER({col}3),ISNUMBER({col}17)),{col}3-{col}17,"")'
        ws[f"{col}19"] = (f'=IF(AND(ISNUMBER({col}16),ISNUMBER({col}18)),'
                          f'IF(AND(ABS({col}16)<0.001,ABS({col}18)<0.001),"OK","REVISAR"),"")')
        for r in (15, 17):
            ws[f"{col}{r}"].number_format = "0.0%"
        for r in (16, 18):
            ws[f"{col}{r}"].number_format = "0.00%"
    ws.column_dimensions["A"].width = 44


def main():
    origem = sys.argv[1] if len(sys.argv) > 1 else "outputs/extracao_multi_run1.json"
    with open(origem, encoding="utf-8") as arquivo:
        periodos = json.load(arquivo).get("periodos") or {}
    wb = Workbook()
    aba_dados(wb, periodos)
    aba_indicadores(wb)
    try:
        wb.save("outputs/embraer_3t26_multi.xlsx")
    except PermissionError:
        print("Feche o arquivo no Excel e rode de novo.")
        return
    print("Planilha salva em outputs/embraer_3t26_multi.xlsx")


if __name__ == "__main__":
    main()