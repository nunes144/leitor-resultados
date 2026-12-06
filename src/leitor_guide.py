"""Lê o Valuation Guide da Embraer (planilha oficial) procurando pelos NOMES
de abas, linhas e períodos, e não pela posição das células.

Uso: python src/leitor_guide.py
     (mostra uma ficha com os números principais e roda as conferências)

As funções deste arquivo também são usadas por outros programas do projeto.
"""
import sys

from openpyxl import load_workbook

CAMINHO_GUIDE = "data/valuation_guide_3q26.xlsx"
TOLERANCIA = 0.5  # US$ milhões: as abas arredondam de jeitos diferentes

AVISOS = []  # problemas encontrados na fonte; mostrados no fim


def avisar(texto):
    if texto not in AVISOS:
        AVISOS.append(texto)


def rotulo(valor):
    """Transforma o conteúdo de uma célula em texto comparável: 2025 -> '2025'."""
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return " ".join(str(valor).split()).strip()


def abrir(caminho=CAMINHO_GUIDE):
    # data_only=True: lê os valores calculados, e não as fórmulas
    return load_workbook(caminho, data_only=True)


def aba(wb, nome):
    """Acha a aba pelo nome, ignorando espaços sobrando (a planilha tem 'INCOME STATEMENT BY SEGMENT ')."""
    for ws in wb.worksheets:
        if rotulo(ws.title).lower() == rotulo(nome).lower():
            return ws
    raise KeyError(f"Aba não encontrada: '{nome}'")


def cabecalho(ws, titulo):
    """Acha a linha cujo texto na coluna A é `titulo` e devolve {período: número da coluna}.

    Se o mesmo título aparece mais de uma vez na aba (ex.: 'FIRM ORDER BACKLOG'),
    usa a primeira. Períodos repetidos no cabeçalho geram aviso, e o período
    repetido fica marcado como ambíguo (não pode ser lido).
    """
    for linha in ws.iter_rows(min_col=1, max_col=1):
        celula = linha[0]
        if rotulo(celula.value).lower() == titulo.lower():
            colunas, repetidos = {}, set()
            for c in ws[celula.row][1:]:
                p = rotulo(c.value)
                if not p:
                    continue
                if p in colunas:
                    repetidos.add(p)
                colunas[p] = c.column
            for p in repetidos:
                avisar(f"[{ws.title}] o período '{p}' aparece mais de uma vez no cabeçalho "
                       f"'{titulo}' (linha {celula.row}); essas colunas não serão usadas")
                colunas[p] = None
            return celula.row, colunas
    raise KeyError(f"[{ws.title}] cabeçalho não encontrado: '{titulo}'")


def achar_linha(ws, nome, depois_de=1, ate=None):
    """Acha a linha cujo texto na coluna A é `nome`, entre as linhas `depois_de` e `ate`.
    Exige que o nome apareça exatamente uma vez nesse intervalo."""
    ate = ate or ws.max_row
    achadas = [r for r in range(depois_de, ate + 1)
               if rotulo(ws.cell(row=r, column=1).value).lower() == nome.lower()]
    if len(achadas) != 1:
        raise KeyError(f"[{ws.title}] linha '{nome}' encontrada {len(achadas)} vez(es) "
                       f"entre as linhas {depois_de} e {ate} (esperado: 1)")
    return achadas[0]


def numero(valor, onde):
    """Converte o conteúdo da célula em número. Aceita '10.0%' (texto) e avisa."""
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        return float(valor)
    texto = rotulo(valor)
    if texto.endswith("%"):
        try:
            convertido = float(texto[:-1].replace(",", ".")) / 100
        except ValueError:
            raise ValueError(f"{onde}: valor ilegível '{texto}'")
        avisar(f"{onde}: percentual guardado como TEXTO ('{texto}'); convertido para {convertido}")
        return convertido
    raise ValueError(f"{onde}: esperado um número, encontrado '{texto}'")


def ler(ws, titulo_cabecalho, nome_linha, periodo, secao=None, so_tabela=True):
    """Lê um valor procurando: cabeçalho -> (seção) -> linha -> coluna do período.

    `secao`: título de um bloco dentro da aba (ex.: 'EXECUTIVE AVIATION'),
    usado quando o mesmo nome de linha se repete em vários blocos (ex.: 'Revenue').
    `so_tabela`: procura só na tabela do cabeçalho, que termina na primeira
    linha vazia (algumas abas têm várias tabelas com linhas de mesmo nome).
    """
    linha_cab, colunas = cabecalho(ws, titulo_cabecalho)
    periodo = rotulo(periodo)
    if periodo not in colunas:
        raise KeyError(f"[{ws.title}] período '{periodo}' não está no cabeçalho '{titulo_cabecalho}'")
    coluna = colunas[periodo]
    if coluna is None:
        raise KeyError(f"[{ws.title}] período '{periodo}' é ambíguo (repetido no cabeçalho)")
    inicio, fim = linha_cab + 1, None
    if so_tabela and not secao:
        for r in range(inicio, ws.max_row + 1):
            if ws.cell(row=r, column=1).value is None:
                fim = r - 1
                break
    if secao:
        inicio = achar_linha(ws, secao, depois_de=linha_cab + 1) + 1
        # o bloco termina na próxima linha em MAIÚSCULAS sem números (próxima seção)
        for r in range(inicio, ws.max_row + 1):
            t = rotulo(ws.cell(row=r, column=1).value)
            if t and t.isupper() and ws.cell(row=r, column=2).value is None:
                fim = r - 1
                break
    r = achar_linha(ws, nome_linha, depois_de=inicio, ate=fim)
    onde = f"[{ws.title}] '{nome_linha}'{' / ' + secao if secao else ''} / {periodo}"
    return numero(ws.cell(row=r, column=coluna).value, onde)


# ---------------- atalhos para as abas que o modelo usa ----------------
SEGMENTOS = {  # nome no projeto: (nome na aba de receitas, nome do bloco na aba de resultado)
    "comercial": ("Commercial Aviation", "COMMERCIAL AVIATION"),
    "executiva": ("Executive Aviation", "EXECUTIVE AVIATION"),
    "defesa": ("Defense & Security", "DEFENSE AND SECURITY"),
    "servicos": ("Services & Support", "SERVICE AND SUPPORT"),
    "outros": ("Others*", "OTHER"),
}


def receita(wb, segmento, periodo):
    return ler(aba(wb, "REVENUES BY SEGMENT"), "NET REVENUES BY SEGMENT",
               SEGMENTOS[segmento][0], periodo)


def receita_total(wb, periodo):
    return ler(aba(wb, "REVENUES BY SEGMENT"), "NET REVENUES BY SEGMENT", "Total", periodo)


def ebit_segmento(wb, segmento, periodo):
    return ler(aba(wb, "INCOME STATEMENT BY SEGMENT"), "In millions of U.S. Dollars",
               "Adjusted Operating profit before financial income (expense)", periodo,
               secao=SEGMENTOS[segmento][1])


def receita_segmento_resultado(wb, segmento, periodo):
    """A mesma receita, lida da aba de resultado por segmento (para conferir)."""
    return ler(aba(wb, "INCOME STATEMENT BY SEGMENT"), "In millions of U.S. Dollars",
               "Revenue", periodo, secao=SEGMENTOS[segmento][1])


def nao_alocado(wb, periodo):
    return ler(aba(wb, "INCOME STATEMENT BY SEGMENT"), "In millions of U.S. Dollars",
               "Unnallocated operating income (expense)", periodo, so_tabela=False)  # 'Unnallocated' está escrito assim na fonte


def indicador(wb, nome, periodo):
    return ler(aba(wb, "MAIN FINANCIAL INDICATORS"), "MAIN FINANCIAL INDICATORS", nome, periodo)


def carteira(wb, segmento, periodo):
    return ler(aba(wb, "BACKLOG & DELIVERIES"), "FIRM ORDER BACKLOG",
               SEGMENTOS[segmento][0], periodo)


def guidance(wb, nome, periodo):
    return ler(aba(wb, "GUIDANCE"), "FY GUIDANCE", nome, periodo, so_tabela=False)


# ---------------- conferências ----------------
def conferir(wb, periodo):
    """Roda as conferências de consistência para um período. Devolve a lista de problemas."""
    problemas = []
    segs = list(SEGMENTOS)
    soma = sum(receita(wb, s, periodo) for s in segs)
    total = receita_total(wb, periodo)
    if abs(soma - total) > TOLERANCIA:
        problemas.append(f"{periodo}: soma das receitas dos negócios ({soma:.1f}) ≠ total ({total:.1f})")
    for s in segs:
        a, b = receita(wb, s, periodo), receita_segmento_resultado(wb, s, periodo)
        if abs(a - b) > TOLERANCIA:
            problemas.append(f"{periodo}: receita de '{s}' difere entre abas ({a:.1f} x {b:.1f})")
    soma_ebit = sum(ebit_segmento(wb, s, periodo) for s in segs) + nao_alocado(wb, periodo)
    ebit = indicador(wb, "Adjusted EBIT", periodo)
    if abs(soma_ebit - ebit) > TOLERANCIA:
        problemas.append(f"{periodo}: soma dos EBITs dos negócios + não alocado ({soma_ebit:.1f}) "
                         f"≠ EBIT ajustado ({ebit:.1f})")
    return problemas


# ---------------- ficha (programa principal) ----------------
def main():
    caminho = sys.argv[1] if len(sys.argv) > 1 else CAMINHO_GUIDE
    try:
        wb = abrir(caminho)
    except FileNotFoundError:
        print("Arquivo não encontrado:", caminho)
        return
    print("Arquivo:", caminho)

    print("\n=== Receita por negócio (US$ milhões) e margem EBIT ajustada ===")
    print(f"{'Negócio':<12}{'Receita 2025':>14}{'Margem 2025':>13}{'Receita 3T26':>14}{'Margem 3T26':>13}")
    for s in SEGMENTOS:
        linha = f"{s:<12}"
        for p in ("2025", "3Q26"):
            r = receita(wb, s, p)
            m = ebit_segmento(wb, s, p) / r if r else 0
            linha += f"{r:>14,.1f}{m:>13.1%}"
        print(linha)
    for p in ("2025", "3Q26"):
        print(f"Total {p}: {receita_total(wb, p):,.1f}   |   EBIT ajustado: {indicador(wb, 'Adjusted EBIT', p):,.1f}"
              f"   |   EBITDA ajustado: {indicador(wb, 'Adjusted EBITDA', p):,.1f}"
              f"   |   Não alocado: {nao_alocado(wb, p):,.1f}")

    print("\n=== Carteira de pedidos no 3T26 (US$ milhões) ===")
    for s in ("comercial", "executiva", "defesa", "servicos"):
        print(f"{s:<12}{carteira(wb, s, '3Q26'):>12,.1f}")

    print("\n=== Guidance 2026 (versão do 3T26) ===")
    for nome in ("Revenue US$ billion - Low", "Revenue US$ billion - High",
                 "Adjusted EBIT Margin - Low", "Adjusted EBIT Margin - High",
                 "Deliveries - Commercial Aviation - Low", "Deliveries - Commercial Aviation - High",
                 "Deliveries - Executive Aviation - Low", "Deliveries - Executive Aviation - High"):
        print(f"{nome:<42}{guidance(wb, nome, '3Q26'):>10}")

    print("\n=== Conferências de consistência ===")
    for p in ("2024", "2025", "3Q26"):
        problemas = conferir(wb, p)
        print(f"{p}: {'OK' if not problemas else 'PROBLEMAS'}")
        for x in problemas:
            print("   -", x)

    # teste proposital: a aba de entregas tem o cabeçalho com '2Q26' repetido
    try:
        ler(aba(wb, "BACKLOG & DELIVERIES"), "DELIVERIES BY SEGMENT", "Total Deliveries", "2Q26")
    except KeyError as erro:
        print("\n(Leitura bloqueada de propósito:", erro, ")")

    print("\n=== Avisos sobre a fonte ===")
    if not AVISOS:
        print("Nenhum.")
    for a in AVISOS:
        print(" -", a)


if __name__ == "__main__":
    main()