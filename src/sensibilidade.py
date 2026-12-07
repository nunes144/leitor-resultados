"""Painel de sensibilidade por premissa: quais premissas mais mexem no valor por ação.

Refaz em Python as mesmas contas da planilha (aba Modelo + aba Valuation) e, partindo do cenário
base, troca UMA premissa de cada vez pelo valor dela no cenário pessimista e no otimista (os SEUS
limites, de premissas_embraer.json). Mostra quanto o valor por ação muda em cada caso, da premissa
que mais pesa para a que menos pesa (gráfico "tornado").

Conferência: o valor por ação de cada cenário calculado aqui tem que ser IGUAL ao da aba Valuation
(bloco 4). Se não for, a cópia das contas em Python está errada e o painel não vale.

Não usa IA. Uso:
    python src/sensibilidade.py
"""
import json

import leitor_guide as guide
from taxa_desconto import calcular, carregar_mercado, divida_bruta_sem_eve

CAMINHO_PREMISSAS = "premissas/premissas_embraer.json"
CAMINHO_MANUAIS = "dados_manuais/dados_manuais.json"
CAMINHO_SAIDA = "outputs/sensibilidade_premissas.md"
CENARIOS = ("pessimista", "base", "otimista")
TEMPO = [0.125, 0.75, 1.75, 2.75, 3.75]   # mesma convenção da aba Valuation (meio de período)
TEMPO_TERMINAL = 4.25
VARIACAO_SO_2026 = 0.05                     # premissas que só valem para 2026: ±5%


# ---------------- entradas ----------------
def carregar_entradas():
    wb = guide.abrir()
    with open(CAMINHO_PREMISSAS, encoding="utf-8") as arquivo:
        premissas = {i["chave"]: {**i, "nome": f"{s['nome']}: {i['rotulo']}"}
                     for s in json.load(arquivo)["secoes"] for i in s["itens"]}
    with open(CAMINHO_MANUAIS, encoding="utf-8") as arquivo:
        manuais = json.load(arquivo)
    h = {}
    for seg in ("comercial", "executiva", "defesa", "servicos", "outros"):
        h[f"rec_{seg}"] = guide.receita(wb, seg, "2025")
        h[f"ebit_{seg}"] = guide.ebit_segmento(wb, seg, "2025")
    for seg in ("comercial", "executiva"):
        h[f"entregas_{seg}"] = manuais[f"entregas_{seg}_2025"]["valor"]
    valores, _, escolhas, erros, _ = carregar_mercado()
    if erros:
        raise SystemExit("Problemas em dados_mercado.json: " + "; ".join(erros))
    g = {"divida": divida_bruta_sem_eve(wb),
         "caixa": guide.indicador(wb, "Net cash w/o Eve*", "3Q26"),
         "acoes": guide.ler(guide.aba(wb, "INCOME STATEMENT"), "CONSOLIDATED STATEMENTS OF INCOME",
                            "Basic", "3Q26", so_tabela=False),
         "fcl_9m": sum(guide.indicador(wb, "Adjusted free cash flow w/o EVE", t) for t in ("1Q26", "2Q26", "3Q26")),
         "juros_9m": -sum(guide.ler(guide.aba(wb, "CASH FLOW"), "CONSOLIDATED STATEMENTS OF CASH FLOWS",
                                    "Interest paid", t, so_tabela=False) for t in ("1Q26", "2Q26", "3Q26"))}
    return premissas, h, valores, escolhas, g


# ---------------- as mesmas contas da planilha ----------------
def premissa(premissas, chave, cenario, ano, troca):
    """Valor da premissa no ano (0 = 2026, 1..4 = 2027..2030), com uma troca opcional."""
    if troca and troca[0] == chave and troca[1] == ano:
        return troca[2]
    item = premissas[chave]
    return item["2026"] if ano == 0 else item[cenario]


def projetar(premissas, h, cenario, troca=None):
    """Receita, EBIT e EBITDA de 2026 a 2030 (mesma lógica da aba Modelo)."""
    p = lambda chave, ano: premissa(premissas, chave, cenario, ano, troca)
    receita, ebit = [0.0] * 5, [0.0] * 5
    for seg, pref in (("comercial", "com"), ("executiva", "exe")):
        entregas, preco = h[f"entregas_{seg}"], h[f"rec_{seg}"] / h[f"entregas_{seg}"]
        for ano in range(5):
            entregas = p(f"{pref}_ent26", 0) if ano == 0 else entregas * (1 + p(f"{pref}_cresc", ano))
            preco = preco * (1 + p(f"{pref}_reaj", ano))
            receita[ano] += entregas * preco
            ebit[ano] += entregas * preco * p(f"{pref}_mg", ano)
    for seg, pref in (("defesa", "def"), ("servicos", "ser"), ("outros", "out")):
        rec = h[f"rec_{seg}"]
        for ano in range(5):
            rec = rec * (1 + p(f"{pref}_cresc", ano))
            receita[ano] += rec
            ebit[ano] += p("out_ebit", ano) if seg == "outros" else rec * p(f"{pref}_mg", ano)
    for ano in range(5):
        ebit[ano] += p("nao_alocado", ano)
    ebitda = [ebit[a] + receita[a] * p("da", a) for a in range(5)]
    return receita, ebit, ebitda


def valor_por_acao(premissas, h, v, escolhas, g, cenario, troca=None, beta=None, fator_crp=None):
    """Mesma lógica da aba Valuation. Devolve (valor por ação, WACC, parte do valor terminal)."""
    p = lambda chave, ano: premissa(premissas, chave, cenario, ano, troca)
    beta = v[escolhas["beta_base"]] if beta is None else beta
    fator_crp = escolhas["fator_risco_pais_base"] if fator_crp is None else fator_crp
    wacc = calcular(v, g["divida"], beta, fator_crp)["wacc"]
    receita, ebit, ebitda = projetar(premissas, h, cenario, troca)
    fluxos = []
    for a in range(5):
        fcl = (ebitda[a] - receita[a] * p("inv", a) - ebit[a] * p("imp", a)
               + receita[a] * p("giro", a) + p("outros_caixa", a))
        fluxos.append(fcl - (g["fcl_9m"] + g["juros_9m"]) if a == 0 else fcl)
    soma_vp = sum(f / (1 + wacc) ** t for f, t in zip(fluxos, TEMPO))
    cresc = p("g", 4)
    vp_vt = fluxos[-1] * (1 + cresc) / (wacc - cresc) / (1 + wacc) ** TEMPO_TERMINAL
    eve = v["participacao_eve"] * v["valor_mercado_eve"]
    valor = (soma_vp + vp_vt + g["caixa"] + eve) / g["acoes"]
    return valor, wacc, vp_vt / (soma_vp + vp_vt)


# ---------------- painel ----------------
def main():
    premissas, h, v, escolhas, g = carregar_entradas()
    calc = lambda **kw: valor_por_acao(premissas, h, v, escolhas, g, **kw)[0]

    print("=== Conferência com a aba Valuation (bloco 4) ===")
    for cen in CENARIOS:
        print(f"  {cen:<11} US$ {calc(cenario=cen):6.2f} por ação  (tem que ser igual ao da planilha)")
    base = calc(cenario="base")
    mercado = v["valor_mercado"] / g["acoes"]
    print(f"  valor de mercado por ação (3T26): US$ {mercado:.2f}")

    linhas = []
    for chave, item in premissas.items():
        if item["pessimista"] is not None:
            # muda o valor de 2027-2030 do cenário base para o do pessimista e o do otimista
            valores = []
            for c in ("pessimista", "otimista"):
                p_troca = dict(premissas)
                p_troca[chave] = {**item, "base": item[c]}
                valores.append(valor_por_acao(p_troca, h, v, escolhas, g, cenario="base")[0])
            faixa = f"{fmt(item, item['pessimista'])} a {fmt(item, item['otimista'])}"
        else:
            # premissas que só valem para 2026: ±5%
            base26 = item["2026"]
            valores = [calc(cenario="base", troca=(chave, 0, base26 * (1 - VARIACAO_SO_2026))),
                       calc(cenario="base", troca=(chave, 0, base26 * (1 + VARIACAO_SO_2026)))]
            faixa = f"{fmt(item, base26 * 0.95)} a {fmt(item, base26 * 1.05)} (±5%)"
        linhas.append((item["nome"], chave, faixa, valores[0], valores[1]))
    # dados de mercado: as mesmas alternativas da sensibilidade do WACC
    linhas.append(("Beta do setor (EUA 0,87 x mundo 1,17)", "beta", "0,87 a 1,17",
                   calc(cenario="base", beta=v["beta_setor_eua"]), calc(cenario="base", beta=v["beta_setor_global"])))
    f_sens = escolhas["fator_risco_pais_sensibilidade"]
    linhas.append(("Risco-país aplicado (100% x 50%)", "crp", f"100% a {f_sens:.0%}",
                   calc(cenario="base", fator_crp=1.0), calc(cenario="base", fator_crp=f_sens)))

    linhas.sort(key=lambda x: -abs(x[4] - x[3]))
    texto = [f"# Sensibilidade do valor por ação (cenário base: US$ {base:.2f}; mercado: US$ {mercado:.2f})", "",
             "Cada linha troca UMA premissa do cenário base pelo valor dela no pessimista e no otimista "
             "(premissas só de 2026: ±5%). Ordenado pela amplitude.", "",
             "| # | Premissa | Faixa testada | Valor com o 1º | Valor com o 2º | Amplitude |",
             "|---|---|---|---|---|---|"]
    print(f"\n=== Sensibilidade por premissa (cenário base: US$ {base:.2f}) ===")
    print(f"{'#':>2}  {'Premissa':<62}{'1º valor':>10}{'2º valor':>10}{'Amplitude':>11}")
    for i, (rotulo, chave, faixa, a, b) in enumerate(linhas, start=1):
        print(f"{i:>2}  {rotulo[:61]:<62}{a:>10.2f}{b:>10.2f}{abs(b - a):>11.2f}")
        texto.append(f"| {i} | {rotulo} (`{chave}`) | {faixa} | US$ {a:.2f} | US$ {b:.2f} | US$ {abs(b - a):.2f} |")
    total = sum(abs(b - a) for *_, a, b in linhas)
    top = sum(abs(b - a) for *_, a, b in linhas[:5])
    print(f"\nAs 5 primeiras somam {top / total:.0%} da amplitude total.")
    with open(CAMINHO_SAIDA, "w", encoding="utf-8") as arquivo:
        arquivo.write("\n".join(texto + ["", f"As 5 primeiras somam {top / total:.0%} da amplitude total."]))
    print(f"Tabela salva em {CAMINHO_SAIDA} (no VS Code: Ctrl+Shift+V)")


def fmt(item, valor):
    if item["formato"] == "percentual":
        return f"{valor:.1%}"
    if item["formato"] == "inteiro":
        return f"{valor:.0f}"
    return f"{valor:,.0f}"


if __name__ == "__main__":
    main()