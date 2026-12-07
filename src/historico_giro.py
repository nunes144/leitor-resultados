"""Histórico do capital de giro da Embraer (sem a Eve): a evidência para a premissa mais sensível.

O painel de sensibilidade mostrou que o capital de giro é a premissa que mais mexe no valor. Este
script lê do Valuation Guide (oficial) o balanço trimestral do capital de giro sem a Eve e a carteira
de pedidos, e mostra:
  - os adiantamentos de clientes (contract liabilities) e quanto eles representam da carteira;
  - o capital de giro trimestre a trimestre e quanto caixa ele trouxe (ou consumiu);
  - a comparação entre os 9 primeiros meses de 2025 e de 2026.

A aba WORKING CAPITAL tem os nomes das linhas na coluna B (e não na A, como as outras abas),
por isso a leitura dela é feita aqui, com as mesmas regras: procura pelo nome e exige uma única linha.

Não usa IA. Uso:
    python src/historico_giro.py
"""
import leitor_guide as guide

TITULO_GIRO = "SELECT BALANCE SHEET DATA EMBRAER STAND ALONE"
TRIMESTRES = ["4Q24", "1Q25", "2Q25", "3Q25", "4Q25", "1Q26", "2Q26", "3Q26"]


def ler_giro(ws, nome_linha, periodo):
    """Lê a aba WORKING CAPITAL: cabeçalho e nomes das linhas na coluna B."""
    cab = [r for r in range(1, ws.max_row + 1) if guide.rotulo(ws.cell(row=r, column=2).value) == TITULO_GIRO]
    if len(cab) != 1:
        raise KeyError(f"[WORKING CAPITAL] cabeçalho '{TITULO_GIRO}' encontrado {len(cab)} vez(es)")
    linha_cab = cab[0]
    colunas = [c for c in range(3, ws.max_column + 1) if guide.rotulo(ws.cell(row=linha_cab, column=c).value) == periodo]
    if len(colunas) != 1:
        raise KeyError(f"[WORKING CAPITAL] período '{periodo}' encontrado {len(colunas)} vez(es) no cabeçalho")
    linhas = [r for r in range(linha_cab + 1, linha_cab + 13)
              if guide.rotulo(ws.cell(row=r, column=2).value).lower() == nome_linha.lower()]
    if len(linhas) != 1:
        raise KeyError(f"[WORKING CAPITAL] linha '{nome_linha}' encontrada {len(linhas)} vez(es) no bloco")
    return guide.numero(ws.cell(row=linhas[0], column=colunas[0]).value, f"[WORKING CAPITAL] '{nome_linha}' / {periodo}")


def main():
    wb = guide.abrir()
    ws = guide.aba(wb, "WORKING CAPITAL")
    carteira = {t: guide.ler(guide.aba(wb, "BACKLOG & DELIVERIES"), "FIRM ORDER BACKLOG", "Total Backlog", t)
                for t in TRIMESTRES}
    adiant = {t: ler_giro(ws, "Contract liabilities", t) for t in TRIMESTRES}
    estoques = {t: ler_giro(ws, "Inventories", t) for t in TRIMESTRES}
    giro = {t: ler_giro(ws, "Working Capital (A-B)", t) for t in TRIMESTRES}
    receita = {t: guide.receita_total(wb, t) for t in TRIMESTRES}

    print("=== Embraer sem a Eve, por trimestre (US$ milhões; Valuation Guide 3T26) ===")
    print(f"{'':<42}" + "".join(f"{t:>9}" for t in TRIMESTRES))
    linhas = [("Carteira de pedidos (total)", carteira, ",.0f"),
              ("Adiantamentos de clientes", adiant, ",.0f"),
              ("  adiantamentos / carteira", {t: adiant[t] / carteira[t] for t in TRIMESTRES}, ".1%"),
              ("Estoques", estoques, ",.0f"),
              ("Capital de giro (ativos - passivos)", giro, ",.0f"),
              ("Receita do trimestre", receita, ",.0f")]
    for nome, dados, f in linhas:
        print(f"{nome:<42}" + "".join(f"{format(dados[t], f):>9}" for t in TRIMESTRES))
    entrada = {t: giro[a] - giro[t] for a, t in zip(TRIMESTRES, TRIMESTRES[1:])}
    print(f"{'Caixa trazido pelo giro no trimestre (+)':<42}{'':>9}" + "".join(f"{entrada[t]:>9,.0f}" for t in TRIMESTRES[1:]))

    def periodo(inicio, fim, tris):
        caixa = giro[inicio] - giro[fim]
        rec = sum(receita[t] for t in tris)
        return caixa, rec, adiant[fim] - adiant[inicio], carteira[fim] - carteira[inicio]

    print("\n=== Comparação dos 9 primeiros meses ===")
    for nome, ini, fim, tris in (("9M25 (dez/24 a set/25)", "4Q24", "3Q25", ["1Q25", "2Q25", "3Q25"]),
                                 ("9M26 (dez/25 a set/26)", "4Q25", "3Q26", ["1Q26", "2Q26", "3Q26"])):
        caixa, rec, d_adi, d_cart = periodo(ini, fim, tris)
        print(f"{nome}: giro trouxe {caixa:+,.0f} ({caixa / rec:+.1%} da receita) | "
              f"adiantamentos {d_adi:+,.0f} | carteira {d_cart:+,.0f}")
    caixa25, rec25, *_ = periodo("4Q24", "4Q25", ["1Q25", "2Q25", "3Q25", "4Q25"])
    print(f"Ano de 2025 inteiro: giro trouxe {caixa25:+,.0f} ({caixa25 / rec25:+.1%} da receita)")
    print("\nObservação: no balanço, capital de giro mais negativo = mais dinheiro de clientes e fornecedores "
          "financiando a empresa = entrada de caixa.")
    if guide.AVISOS:
        print("\nAvisos sobre a fonte:")
        for a in guide.AVISOS:
            print(" -", a)


if __name__ == "__main__":
    main()