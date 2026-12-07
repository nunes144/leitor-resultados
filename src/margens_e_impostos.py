"""Margens "limpas" e impostos: evidências para três das premissas que mais pesam no valor.

Lê do Valuation Guide (oficial) e mostra:
  1. Aviação Executiva: margem EBIT reportada x margem "limpa" (sem tarifas dos EUA e sem créditos
     tributários pontuais), trimestre a trimestre, e a média dos últimos 12 meses.
  2. Aviação Comercial: margem EBIT por ano desde 2018 e por trimestre desde 2025.
  3. Impostos: quanto a Embraer PAGOU de imposto (caixa) e quanto LANÇOU no resultado (contábil),
     comparados ao EBIT ajustado e ao lucro antes dos impostos.

Não usa IA. Uso:
    python src/margens_e_impostos.py
"""
import leitor_guide as guide

ABA_TARIFAS = "EX. US TARIFFS AND TAX CREDITS"
TRI_TARIFAS = ["2Q25", "3Q25", "4Q25", "1Q26", "2Q26"]
TRI_RECENTES = ["1Q25", "2Q25", "3Q25", "4Q25", "1Q26", "2Q26", "3Q26"]


def ler_b(ws, titulo, nome_linha, periodo):
    """Lê abas que têm os nomes das linhas na coluna B (como a de tarifas). Exige nomes únicos no bloco."""
    cab = [r for r in range(1, ws.max_row + 1) if guide.rotulo(ws.cell(row=r, column=2).value) == titulo]
    if len(cab) != 1:
        raise KeyError(f"[{ws.title}] cabeçalho '{titulo}' encontrado {len(cab)} vez(es)")
    col = [c for c in range(3, ws.max_column + 1) if guide.rotulo(ws.cell(row=cab[0], column=c).value) == periodo]
    if len(col) != 1:
        raise KeyError(f"[{ws.title}] período '{periodo}' encontrado {len(col)} vez(es) em '{titulo}'")
    fim = next((r for r in range(cab[0] + 1, ws.max_row + 2) if ws.cell(row=r, column=2).value is None), ws.max_row + 1)
    linhas = [r for r in range(cab[0] + 1, fim)
              if guide.rotulo(ws.cell(row=r, column=2).value).lower() == nome_linha.lower()]
    if len(linhas) != 1:
        raise KeyError(f"[{ws.title}] linha '{nome_linha}' encontrada {len(linhas)} vez(es) em '{titulo}'")
    return guide.numero(ws.cell(row=linhas[0], column=col[0]).value, f"[{ws.title}] '{nome_linha}' / {periodo}")


def soma(funcao, periodos):
    return sum(funcao(p) for p in periodos)


def main():
    wb = guide.abrir()
    tar = guide.aba(wb, ABA_TARIFAS)
    ler_tar = lambda linha, p: ler_b(tar, "EXECUTIVE AVIATION", linha, p)

    print("=== 1. Aviação Executiva: margem reportada x margem limpa (US$ milhões) ===")
    print(f"{'':<44}" + "".join(f"{p:>9}" for p in TRI_TARIFAS + ['3Q26']))
    rec = {p: ler_tar("Revenue", p) for p in TRI_TARIFAS}
    ebit = {p: ler_tar("Adjusted EBIT", p) for p in TRI_TARIFAS}
    tarifa = {p: ler_tar("Tariffs", p) for p in TRI_TARIFAS}
    credito = {p: ler_tar("Tax credits", p) for p in TRI_TARIFAS}
    limpo = {p: ler_tar("Adjusted EBIT Ex. Tariffs and Tax credits", p) for p in TRI_TARIFAS}
    # 3T26: não está na aba de tarifas (as tarifas estavam suspensas); vem da aba por negócio
    rec["3Q26"] = guide.receita_segmento_resultado(wb, "executiva", "3Q26")
    ebit["3Q26"] = guide.ebit_segmento(wb, "executiva", "3Q26")
    tarifa["3Q26"], credito["3Q26"], limpo["3Q26"] = 0.0, 0.0, ebit["3Q26"]
    todos = TRI_TARIFAS + ["3Q26"]
    for nome, dados, f in (("Receita", rec, ",.1f"), ("EBIT ajustado reportado", ebit, ",.1f"),
                           ("  tarifas dos EUA", tarifa, ",.1f"), ("  créditos tributários pontuais", credito, ",.1f"),
                           ("EBIT limpo (sem tarifas e créditos)", limpo, ",.1f")):
        print(f"{nome:<44}" + "".join(f"{format(dados[p], f):>9}" for p in todos))
    print(f"{'Margem reportada':<44}" + "".join(f"{ebit[p] / rec[p]:>9.1%}" for p in todos))
    print(f"{'Margem limpa':<44}" + "".join(f"{limpo[p] / rec[p]:>9.1%}" for p in todos))
    u12 = ["4Q25", "1Q26", "2Q26", "3Q26"]
    print(f"Últimos 12 meses (4T25 a 3T26): reportada {soma(ebit.get, u12) / soma(rec.get, u12):.1%}, "
          f"limpa {soma(limpo.get, u12) / soma(rec.get, u12):.1%}")
    print("Obs.: no 3T26 não havia tarifa (suspensa desde fev/2026) e a aba de tarifas não traz o trimestre; "
          "considerado sem ajustes.")

    print("\n=== 2. Aviação Comercial: margem EBIT ajustada ===")
    anos = [str(a) for a in range(2018, 2026)]
    margem = lambda p: guide.ebit_segmento(wb, "comercial", p) / guide.receita_segmento_resultado(wb, "comercial", p)
    print("Por ano:      " + "  ".join(f"{a}: {margem(a):.1%}" for a in anos))
    print("Por trimestre:" + "  ".join(f"{t}: {margem(t):.1%}" for t in TRI_RECENTES))
    t9 = ["1Q26", "2Q26", "3Q26"]
    m9 = soma(lambda p: guide.ebit_segmento(wb, "comercial", p), t9) / \
        soma(lambda p: guide.receita_segmento_resultado(wb, "comercial", p), t9)
    print(f"9M26: {m9:.1%}   |   melhor ano desde 2018: {max(margem(a) for a in anos):.1%}")

    print("\n=== 3. Impostos (US$ milhões) ===")
    fluxo = guide.aba(wb, "CASH FLOW")
    pagos = lambda p: -guide.ler(fluxo, "CONSOLIDATED STATEMENTS OF CASH FLOWS",
                                 "Income tax and social contribution paid", p, so_tabela=False)
    res = guide.aba(wb, "INCOME STATEMENT")
    contabil = lambda p: -guide.ler(res, "CONSOLIDATED STATEMENTS OF INCOME", "Income tax", p, so_tabela=False)
    antes_ir = lambda p: guide.ler(res, "CONSOLIDATED STATEMENTS OF INCOME",
                                   "PROFIT (LOSS) BEFORE TAXES ON INCOME", p, so_tabela=False)
    ebit_aj = lambda p: guide.indicador(wb, "Adjusted EBIT", p)
    periodos = {"2024": ["1Q24", "2Q24", "3Q24", "4Q24"], "2025": ["1Q25", "2Q25", "3Q25", "4Q25"], "9M26": t9}
    print(f"{'':<12}{'Pago (caixa)':>14}{'EBIT ajust.':>13}{'Pago/EBIT':>11}{'Contábil':>11}{'Lucro a.IR':>12}{'Alíquota contábil':>19}")
    for nome, tris in periodos.items():
        p_, e_, c_, l_ = (soma(pagos, tris), soma(ebit_aj, tris), soma(contabil, tris), soma(antes_ir, tris))
        aliq = f"{c_ / l_:.0%}" if l_ > 0 else "n.d."
        print(f"{nome:<12}{p_:>14,.1f}{e_:>13,.1f}{p_ / e_:>11.1%}{c_:>11,.1f}{l_:>12,.1f}{aliq:>19}")
    print("Obs.: 'Contábil' negativo = crédito de imposto no resultado. A alíquota contábil oscila muito "
          "(impostos diferidos, câmbio); o que o valuation usa é o imposto PAGO.")
    if guide.AVISOS:
        print("\nAvisos sobre a fonte:")
        for a in guide.AVISOS:
            print(" -", a)


if __name__ == "__main__":
    main()