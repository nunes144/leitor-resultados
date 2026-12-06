import json
import os
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

CAMINHO_JSON = "outputs/extracao_3t26.json"
CAMINHO_VALIDACAO = "outputs/validacao_3t26.json"
CAMINHO_XLSX = "outputs/embraer_3t26.xlsx"
PERIODO = "3T26"

# Margens divulgadas no release (tabela "Principais Indicadores Financeiros").
# Digitadas à mão a partir do PDF; confira com o seu documento.
MARGEM_EBITDA_DIVULGADA = 0.135
MARGEM_EBIT_DIVULGADA = 0.109

ROTULOS = [
    ("receita_liquida", "Receita líquida"),
    ("ebitda_ajustado", "EBITDA ajustado"),
    ("ebit_ajustado", "EBIT ajustado"),
    ("lucro_liquido_ajustado", "Lucro líquido ajustado"),
]

AZUL = Font(color="0000FF")
NEGRITO = Font(bold=True)
FUNDO_CABECALHO = PatternFill("solid", fgColor="DDE6EE")


def carregar(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def para_numero(valor):
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def estilizar_cabecalho(ws, ultima_coluna):
    for celula in ws[1][:ultima_coluna]:
        celula.font = NEGRITO
        celula.fill = FUNDO_CABECALHO


def criar_aba_dados(wb, dados, validacao):
    ws = wb.active
    ws.title = "Dados"
    ws.append(["Indicador", PERIODO, "Unidade", "Página no PDF",
               "Trecho citado pelo modelo", "Validação por código"])
    estilizar_cabecalho(ws, 6)

    for campo, rotulo in ROTULOS:
        item = dados.get(campo)
        if item is None:
            ws.append([rotulo, None, None, None, None, "NÃO ENCONTRADO"])
            continue
        problemas = validacao.get("campos", {}).get(campo)
        if problemas is None:
            status = "NÃO VALIDADO (rode o validador)"
        elif problemas:
            status = "REVISAR: " + "; ".join(problemas)
        else:
            status = "OK"
        ws.append([rotulo, para_numero(item.get("valor")), item.get("unidade"),
                   item.get("pagina"), item.get("trecho"), status])

    for linha in range(2, 6):
        ws.cell(row=linha, column=2).font = AZUL
        ws.cell(row=linha, column=2).number_format = "#,##0.0"
        ws.cell(row=linha, column=5).alignment = Alignment(wrap_text=True,
                                                            vertical="top")
        ws.cell(row=linha, column=6).alignment = Alignment(wrap_text=True,
                                                            vertical="top")

    for letra, largura in zip("ABCDEF", [26, 14, 14, 14, 60, 45]):
        ws.column_dimensions[letra].width = largura


def formula_razao(linha_numerador, linha_denominador=2):
    num = f"Dados!B{linha_numerador}"
    den = f"Dados!B{linha_denominador}"
    return (f'=IF(AND(ISNUMBER({num}),ISNUMBER({den}),{den}<>0),'
            f'{num}/{den},"")')


def criar_aba_indicadores(wb):
    ws = wb.create_sheet("Indicadores")
    ws.append(["Indicador", PERIODO, "Como é calculado"])
    estilizar_cabecalho(ws, 3)

    ws.append(["Margem EBITDA ajustada", formula_razao(3),
               "EBITDA ajustado ÷ Receita líquida"])
    ws.append(["Margem EBIT ajustada", formula_razao(4),
               "EBIT ajustado ÷ Receita líquida"])
    ws.append(["Margem líquida ajustada", formula_razao(5),
               "Lucro líquido ajustado ÷ Receita líquida"])
    ws.append([])
    ws.append(["Conferência com o release", None, None])
    ws["A6"].font = NEGRITO

    ws.append(["Margem EBITDA divulgada", MARGEM_EBITDA_DIVULGADA,
               "Digitada do PDF (entrada)"])
    ws.append(["Diferença (calculada − divulgada)",
               '=IF(AND(ISNUMBER(B2),ISNUMBER(B7)),B2-B7,"")',
               "Esperado: perto de zero (o release arredonda)"])
    ws.append(["Margem EBIT divulgada", MARGEM_EBIT_DIVULGADA,
               "Digitada do PDF (entrada)"])
    ws.append(["Diferença (calculada − divulgada)",
               '=IF(AND(ISNUMBER(B3),ISNUMBER(B9)),B3-B9,"")',
               "Esperado: perto de zero (o release arredonda)"])
    ws.append(["Status da conferência",
               '=IF(AND(ISNUMBER(B8),ISNUMBER(B10)),'
               'IF(AND(ABS(B8)<0.001,ABS(B10)<0.001),"OK","REVISAR"),"")',
               "OK se as duas diferenças forem menores que 0,1 ponto percentual"])

    for linha in (2, 3, 4):
        ws.cell(row=linha, column=2).number_format = "0.0%"
    for linha in (7, 9):
        ws.cell(row=linha, column=2).number_format = "0.0%"
        ws.cell(row=linha, column=2).font = AZUL
    for linha in (8, 10):
        ws.cell(row=linha, column=2).number_format = "0.00%"

    for letra, largura in zip("ABC", [36, 14, 62]):
        ws.column_dimensions[letra].width = largura


def criar_aba_leiame(wb):
    ws = wb.create_sheet("Leia-me")
    linhas = [
        "Fonte dos dados: release de resultados do 3T26 da Embraer (PDF público).",
        "Extração: modelo de IA, com página e trecho citados para cada número.",
        "Validação: verificações automáticas em código (aba Dados, coluna F).",
        "",
        "Convenção de cores: fonte AZUL = entrada digitada/extraída; PRETO = fórmula.",
        "As margens são fórmulas do Excel, calculadas a partir da aba Dados.",
        "Os números extraídos devem ser conferidos contra o PDF original.",
    ]
    for linha in linhas:
        ws.append([linha])
    ws.column_dimensions["A"].width = 95


def main():
    dados = carregar(CAMINHO_JSON)
    validacao = carregar(CAMINHO_VALIDACAO) if os.path.exists(CAMINHO_VALIDACAO) else {}

    wb = Workbook()
    criar_aba_dados(wb, dados, validacao)
    criar_aba_indicadores(wb)
    criar_aba_leiame(wb)

    try:
        wb.save(CAMINHO_XLSX)
    except PermissionError:
        print("Não consegui salvar: feche o arquivo no Excel e rode de novo.")
        return
    print("Planilha salva em", CAMINHO_XLSX)


if __name__ == "__main__":
    main()