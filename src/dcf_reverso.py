"""DCF reverso: o que o preço de mercado da Embraer está pressupondo?

Em vez de perguntar "quanto vale a ação com as minhas premissas?", pergunta o contrário:
"que premissas fariam o valor por ação ser IGUAL ao preço de mercado?". Responde de três jeitos:

  1. WACC implícito: com todas as premissas do cenário base, que taxa de desconto dá o preço de mercado?
  2. Uma premissa de cada vez: mantendo o resto no base, que valor de 2027-2030 dessa premissa daria
     o preço de mercado? Está dentro da faixa que VOCÊ definiu (pessimista a otimista)?
  3. Tudo junto: andando com TODAS as premissas do base em direção ao otimista, em que fração do
     caminho o valor chega ao preço de mercado?

Usa as mesmas contas do sensibilidade.py (que confere com a aba Valuation). Não usa IA.

Uso:
    python src/dcf_reverso.py
"""
from sensibilidade import TEMPO, TEMPO_TERMINAL, carregar_entradas, projetar, valor_por_acao

CAMINHO_SAIDA = "outputs/dcf_reverso.md"
LIMITES = {"percentual": (-0.5, 0.8), "dinheiro": (-2000.0, 2000.0)}  # faixa de busca da premissa
TOLERANCIA = 0.005                                                    # US$ por ação


def resolver(funcao, alvo, baixo, alto, passos=80):
    """Acha x entre baixo e alto com funcao(x) = alvo (bisseção). Devolve None se não houver solução."""
    f_baixo, f_alto = funcao(baixo) - alvo, funcao(alto) - alvo
    if f_baixo * f_alto > 0:
        return None
    for _ in range(passos):
        meio = (baixo + alto) / 2
        f_meio = funcao(meio) - alvo
        if abs(f_meio) < TOLERANCIA:
            return meio
        if f_baixo * f_meio <= 0:
            alto = meio
        else:
            baixo, f_baixo = meio, f_meio
    return (baixo + alto) / 2


def valor_com_wacc(premissas, h, v, g, wacc):
    """Valor por ação do cenário base com um WACC dado (mesma conta do valor_por_acao)."""
    p = lambda chave, ano: premissas[chave]["2026"] if ano == 0 else premissas[chave]["base"]
    receita, ebit, ebitda = projetar(premissas, h, "base")
    fluxos = []
    for a in range(5):
        fcl = (ebitda[a] - receita[a] * p("inv", a) - ebit[a] * p("imp", a)
               + receita[a] * p("giro", a) + p("outros_caixa", a))
        fluxos.append(fcl - (g["fcl_9m"] + g["juros_9m"]) if a == 0 else fcl)
    cresc = p("g", 4)
    soma_vp = sum(f / (1 + wacc) ** t for f, t in zip(fluxos, TEMPO))
    vp_vt = fluxos[-1] * (1 + cresc) / (wacc - cresc) / (1 + wacc) ** TEMPO_TERMINAL
    return (soma_vp + vp_vt + g["caixa"] + v["participacao_eve"] * v["valor_mercado_eve"]) / g["acoes"]


def com_base(premissas, chave, valor):
    """Cópia das premissas com o valor de 2027-2030 do cenário base trocado numa premissa."""
    copia = dict(premissas)
    copia[chave] = {**premissas[chave], "base": valor}
    return copia


def misturar(premissas, fracao):
    """Todas as premissas do base andam 'fracao' do caminho até o otimista (0 = base, 1 = otimista)."""
    copia = {}
    for chave, item in premissas.items():
        if item["base"] is None:
            copia[chave] = item
        else:
            copia[chave] = {**item, "base": item["base"] + fracao * (item["otimista"] - item["base"])}
    return copia


def fmt(item, valor):
    if item["formato"] == "percentual":
        return f"{valor:.1%}"
    return f"{valor:,.0f}"


def main():
    premissas, h, v, escolhas, g = carregar_entradas()
    valor = lambda prem: valor_por_acao(prem, h, v, escolhas, g, cenario="base")
    base, wacc_base, _ = valor(premissas)
    alvo = v["valor_mercado"] / g["acoes"]
    texto = [f"# DCF reverso: o que o preço de US$ {alvo:.2f} por ação pressupõe", "",
             f"Cenário base: US$ {base:.2f} por ação, com WACC de {wacc_base:.2%}.", ""]
    print(f"Preço de mercado (3T26): US$ {alvo:.2f}   |   cenário base: US$ {base:.2f}   |   WACC base: {wacc_base:.2%}")
    conferencia = valor_com_wacc(premissas, h, v, g, wacc_base) - base
    print(f"Conferência das contas (tem que ser 0,00): {conferencia:.2f}")

    # 1. WACC implícito
    cresc = premissas["g"]["base"]
    wacc_implicito = resolver(lambda w: valor_com_wacc(premissas, h, v, g, w), alvo, cresc + 0.002, 0.30)
    print("\n=== 1. WACC implícito (todas as premissas no base) ===")
    if wacc_implicito is None:
        linha = "Nenhum WACC entre g + 0,2% e 30% chega ao preço de mercado."
    else:
        linha = (f"O preço de mercado equivale a descontar o cenário base a {wacc_implicito:.2%} "
                 f"(o seu WACC é {wacc_base:.2%}; diferença de {(wacc_implicito - wacc_base) * 100:+.2f} ponto).")
    print(linha)
    texto += ["## 1. WACC implícito", "", linha, ""]

    # 2. Uma premissa de cada vez
    print("\n=== 2. Uma premissa de cada vez: que valor de 2027-2030 daria o preço de mercado? ===")
    print(f"{'Premissa':<58}{'Base':>9}{'Otimista':>10}{'Precisaria':>12}  Situação")
    texto += ["## 2. Uma premissa de cada vez", "",
              "Mantendo as outras no base, que valor de 2027-2030 desta premissa daria o preço de mercado?", "",
              "| Premissa | Base | Otimista | Precisaria | Situação |", "|---|---|---|---|---|"]
    resultados = []
    for chave, item in premissas.items():
        if item["base"] is None or item["pessimista"] == item["otimista"]:
            continue
        baixo, alto = LIMITES[item["formato"]] if item["formato"] in LIMITES else (0, 1000)
        if chave == "g":
            alto = wacc_base - 0.002
        necessario = resolver(lambda x: valor(com_base(premissas, chave, x))[0], alvo, baixo, alto)
        if necessario is None:
            situacao, ordem = "não chega ao preço nem no limite da busca", 3
        else:
            lo, hi = sorted((item["pessimista"], item["otimista"]))
            if lo <= necessario <= hi:
                situacao, ordem = "DENTRO da sua faixa", 0
            elif abs(necessario - item["otimista"]) < abs(necessario - item["pessimista"]):
                situacao, ordem = "ALÉM do seu otimista", 1
            else:
                situacao, ordem = "além do seu pessimista (?)", 2
        resultados.append((ordem, item, necessario, situacao))
    for ordem, item, necessario, situacao in sorted(resultados, key=lambda x: x[0]):
        prec = fmt(item, necessario) if necessario is not None else "—"
        print(f"{item['nome'][:57]:<58}{fmt(item, item['base']):>9}{fmt(item, item['otimista']):>10}{prec:>12}  {situacao}")
        texto.append(f"| {item['nome']} | {fmt(item, item['base'])} | {fmt(item, item['otimista'])} | {prec} | {situacao} |")

    # 3. Tudo junto
    fracao = resolver(lambda f: valor(misturar(premissas, f))[0], alvo, 0.0, 3.0)
    print("\n=== 3. Todas as premissas juntas, do base em direção ao otimista ===")
    if fracao is None:
        linha = "Mesmo com todas as premissas 3 vezes além do caminho até o otimista, o valor não chega ao preço."
    else:
        linha = (f"O preço de mercado equivale a andar {fracao:.0%} do caminho entre o seu base e o seu otimista "
                 f"em TODAS as premissas ao mesmo tempo (0% = base, 100% = otimista).")
    print(linha)
    texto += ["", "## 3. Todas as premissas juntas", "", linha, "",
              "Não é recomendação: mostra o que o preço pressupõe, dadas as SUAS premissas e a SUA taxa de desconto."]
    with open(CAMINHO_SAIDA, "w", encoding="utf-8") as arquivo:
        arquivo.write("\n".join(texto))
    print(f"\nRelatório salvo em {CAMINHO_SAIDA} (no VS Code: Ctrl+Shift+V)")


if __name__ == "__main__":
    main()