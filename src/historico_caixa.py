"""Histórico do caixa da Embraer (sem a Eve), lido do Valuation Guide: base para o valuation.

Mostra, para 2024 e 2025, a ponte oficial do EBITDA até o fluxo de caixa livre e as proporções
que servem de ponto de partida para as premissas do valuation (investimento, impostos, capital de giro).
Também mostra a posição atual: caixa líquido sem a Eve, número de ações e a meta de caixa livre de 2026.

Não usa IA. Tudo vem do Valuation Guide, lido pelos nomes das abas e linhas (leitor_guide.py).

Uso:
    python src/historico_caixa.py
"""
from leitor_guide import (AVISOS, TOLERANCIA, aba, abrir, achar_linha, cabecalho, guidance, indicador, ler,
                          receita_total)

PERIODOS = ("2024", "2025")
PONTE = "EBITDA TO FREE CASH FLOW"
LINHAS_PONTE = {  # nome no projeto: nome da linha na aba
    "ebitda": "Embraer consolidated reported EBITDA",
    "giro": "Working Capital",
    "giro_cambio": "Working Capital forex variance and LTI³",
    "imobilizado": "Net additions to PP&E",
    "intangivel": "Intangible",
    "impostos": "Inc. tax and social contrib.",
    "juros": "Interest paid",
    "fcl_consolidado": "Embraer consolidated adj. free cash flow",
    "fcl_eve": "Eve free cash flow",
    "fcl_sem_eve": "Embraer stand-alone free cash flow",
}


def ler_periodo(wb, p):
    ponte = aba(wb, PONTE)
    d = {k: ler(ponte, PONTE, nome, p) for k, nome in LINHAS_PONTE.items()}
    capex = aba(wb, "R&D & CAPEX")
    d["capex_sem_eve"] = ler(capex, "CAPEX & R&D", "Capex", p)
    d["intangivel_sem_eve"] = ler(capex, "CAPEX & R&D", "Net add to intangible", p)
    d["receita"] = receita_total(wb, p)
    d["ebit_aj"] = indicador(wb, "Adjusted EBIT", p)
    d["ebitda_aj"] = indicador(wb, "Adjusted EBITDA", p)
    d["fcl_sem_eve_indicadores"] = indicador(wb, "Adjusted free cash flow w/o EVE", p)
    d["da"] = ler(aba(wb, "CASH FLOW"), "CONSOLIDATED STATEMENTS OF CASH FLOWS",
                  "Depreciation and amortization expenses", p)
    return d


def conferencias(d, p):
    problemas = []
    soma = sum(d[k] for k in ("ebitda", "giro", "giro_cambio", "imobilizado", "intangivel", "impostos", "juros"))
    if abs(soma - d["fcl_consolidado"]) > TOLERANCIA:
        problemas.append(f"{p}: soma das linhas da ponte ({soma:.1f}) ≠ caixa livre consolidado ({d['fcl_consolidado']:.1f})")
    if abs(d["fcl_consolidado"] - d["fcl_eve"] - d["fcl_sem_eve"]) > TOLERANCIA:
        problemas.append(f"{p}: consolidado − Eve ≠ caixa livre sem a Eve")
    if abs(d["fcl_sem_eve"] - d["fcl_sem_eve_indicadores"]) > TOLERANCIA:
        problemas.append(f"{p}: caixa livre sem a Eve difere entre abas "
                         f"({d['fcl_sem_eve']:.1f} x {d['fcl_sem_eve_indicadores']:.1f})")
    return problemas


def main():
    wb = abrir()
    dados = {p: ler_periodo(wb, p) for p in PERIODOS}

    print("=== Ponte oficial: EBITDA -> caixa livre (consolidado, US$ milhões) ===")
    print(f"{'':<44}" + "".join(f"{p:>10}" for p in PERIODOS))
    for k, nome in LINHAS_PONTE.items():
        print(f"{nome[:43]:<44}" + "".join(f"{dados[p][k]:>10,.1f}" for p in PERIODOS))

    print("\n=== Conferências ===")
    for p in PERIODOS:
        problemas = conferencias(dados[p], p)
        print(f"{p}: {'OK' if not problemas else 'PROBLEMAS'}")
        for x in problemas:
            print("   -", x)

    print("\n=== Embraer sem a Eve: de onde veio o caixa livre (US$ milhões) ===")
    print(f"{'':<44}" + "".join(f"{p:>10}" for p in PERIODOS))
    linhas = [
        ("EBITDA ajustado (exclui despesas da Eve)", lambda d: d["ebitda_aj"]),
        ("(-) Investimento sem Eve (imob. + intang.)", lambda d: -(d["capex_sem_eve"] + d["intangivel_sem_eve"])),
        ("(-) Impostos pagos", lambda d: d["impostos"]),
        ("(+/-) Capital de giro (com var. cambial)", lambda d: d["giro"] + d["giro_cambio"]),
        ("(-) Juros pagos", lambda d: d["juros"]),
    ]
    for nome, f in linhas:
        print(f"{nome:<44}" + "".join(f"{f(dados[p]):>10,.1f}" for p in PERIODOS))
    soma = {p: sum(f(dados[p]) for _, f in linhas) for p in PERIODOS}
    print(f"{'= Soma':<44}" + "".join(f"{soma[p]:>10,.1f}" for p in PERIODOS))
    print(f"{'Caixa livre sem a Eve (oficial)':<44}" + "".join(f"{dados[p]['fcl_sem_eve']:>10,.1f}" for p in PERIODOS))
    print(f"{'Diferença (Eve e itens não separados)':<44}"
          + "".join(f"{dados[p]['fcl_sem_eve'] - soma[p]:>10,.1f}" for p in PERIODOS))

    print("\n=== Proporções (ponto de partida para as premissas) ===")
    print(f"{'':<44}" + "".join(f"{p:>10}" for p in PERIODOS))
    proporcoes = [
        ("D&A / receita", lambda d: d["da"] / d["receita"]),
        ("Investimento sem Eve / receita", lambda d: (d["capex_sem_eve"] + d["intangivel_sem_eve"]) / d["receita"]),
        ("Impostos pagos / EBIT ajustado", lambda d: -d["impostos"] / d["ebit_aj"]),
        ("Capital de giro (entrada de caixa) / receita", lambda d: (d["giro"] + d["giro_cambio"]) / d["receita"]),
        ("Caixa livre sem Eve / receita", lambda d: d["fcl_sem_eve"] / d["receita"]),
        ("Caixa livre sem Eve / EBITDA ajustado", lambda d: d["fcl_sem_eve"] / d["ebitda_aj"]),
    ]
    for nome, f in proporcoes:
        print(f"{nome:<44}" + "".join(f"{f(dados[p]):>10.1%}" for p in PERIODOS))

    print("\n=== Posição mais recente (3T26) ===")
    print(f"Caixa líquido sem a Eve (US$ milhões): {indicador(wb, 'Net cash w/o Eve*', '3Q26'):,.1f}")
    acoes = ler(aba(wb, "INCOME STATEMENT"), "CONSOLIDATED STATEMENTS OF INCOME", "Basic", "3Q26", so_tabela=False)
    print(f"Número médio de ações no 3T26 (milhões): {acoes:,.1f}")
    try:
        meta = f"{guidance(wb, 'Free Cash Flow US$ million - Low', '3Q26'):,.0f}"
    except ValueError as erro:
        meta = f"(não consegui ler: {erro})"
    ws = aba(wb, "GUIDANCE")
    _, colunas = cabecalho(ws, "FY GUIDANCE")  # o máximo é texto ('or higher'), então lemos a célula direto
    texto_alto = ws.cell(row=achar_linha(ws, "Free Cash Flow US$ million - High"), column=colunas["3Q26"]).value
    print(f"Meta de caixa livre 2026 (guidance do 3T26, US$ milhões): mínimo {meta}, máximo: '{texto_alto}'")

    print("\n=== Avisos sobre a fonte ===")
    for a in AVISOS or ["Nenhum."]:
        print(" -", a)


if __name__ == "__main__":
    main()