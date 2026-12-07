"""Múltiplos: a Embraer está cara ou barata em relação às concorrentes?

É uma segunda forma de avaliar, independente do DCF: em vez de projetar o caixa, compara quanto o
mercado paga por US$ 1 de lucro operacional (EBIT ou EBITDA) em empresas parecidas.

  1. Múltiplos de cada concorrente (dados_mercado/concorrentes.json): EV / EBIT e EV / EBITDA dos
     últimos 12 meses.
  2. Múltiplos da Embraer: EV sem Eve (preço de mercado) dividido pelo EBIT e pelo EBITDA de 2026 do
     SEU modelo (cenário base), que é o ano que mais se aproxima dos últimos 12 meses das concorrentes.
  3. Valor por ação da Embraer se ela negociasse no múltiplo mediano (e no menor e no maior) das
     concorrentes, comparado com o preço de mercado e com o seu DCF.

EV sem Eve = valor de mercado - caixa líquido sem Eve - participação na Eve a preço de mercado
(o mesmo caminho da ponte do valuation, ao contrário). Usa as contas do sensibilidade.py. Não usa IA.

Uso:
    python src/multiplos.py
"""
import json
from statistics import median

from sensibilidade import carregar_entradas, projetar, valor_por_acao

CAMINHO_CONCORRENTES = "dados_mercado/concorrentes.json"
CAMINHO_SAIDA = "outputs/multiplos.md"
MULTIPLOS = (("EV / EBIT", "ebit_ltm", 1), ("EV / EBITDA", "ebitda_ltm", 2))  # (nome, campo, índice em projetar)


def carregar_concorrentes():
    with open(CAMINHO_CONCORRENTES, encoding="utf-8") as arquivo:
        lista = json.load(arquivo)["concorrentes"]
    for c in lista:
        for campo in ("ev", "ebitda_ltm", "ebit_ltm"):
            if not isinstance(c.get(campo), (int, float)) or c[campo] <= 0:
                raise SystemExit(f"{c['nome']}: '{campo}' precisa ser um número positivo.")
    return lista


def main():
    premissas, h, v, escolhas, g = carregar_entradas()
    concorrentes = carregar_concorrentes()
    usados = [c for c in concorrentes if c["usar"]]
    if not usados:
        raise SystemExit("Nenhuma concorrente com 'usar': true.")

    eve = v["participacao_eve"] * v["valor_mercado_eve"]
    ev_embraer = v["valor_mercado"] - g["caixa"] - eve
    mercado = v["valor_mercado"] / g["acoes"]
    dcf_base = valor_por_acao(premissas, h, v, escolhas, g, cenario="base")[0]
    projecao = projetar(premissas, h, "base")   # (receita, ebit, ebitda) de 2026 a 2030
    print(f"EV da Embraer sem Eve: {v['valor_mercado']:,.0f} - {g['caixa']:,.0f} (caixa líquido) "
          f"- {eve:,.0f} (Eve) = US$ {ev_embraer:,.0f} mi")

    texto = [f"# Múltiplos: Embraer x concorrentes (preço de mercado: US$ {mercado:.2f} por ação)", "",
             f"EV da Embraer sem Eve: US$ {ev_embraer:,.0f} mi (valor de mercado {v['valor_mercado']:,.0f} "
             f"- caixa líquido {g['caixa']:,.0f} - Eve {eve:,.0f}).", "",
             "## 1. Múltiplos de cada empresa", "",
             "| Empresa | EV / EBIT | EV / EBITDA | Data | Usada | Conferido |", "|---|---|---|---|---|---|"]
    print(f"\n{'Empresa':<38}{'EV/EBIT':>9}{'EV/EBITDA':>11}  data        usada")
    for c in concorrentes:
        m_ebit, m_ebitda = c["ev"] / c["ebit_ltm"], c["ev"] / c["ebitda_ltm"]
        print(f"{c['nome'][:37]:<38}{m_ebit:>8.1f}x{m_ebitda:>10.1f}x  {c['data']}  {'sim' if c['usar'] else 'não'}")
        texto.append(f"| {c['nome']} | {m_ebit:.1f}x | {m_ebitda:.1f}x | {c['data']} | "
                     f"{'sim' if c['usar'] else 'não'} | {'sim' if c['conferido'] else 'NÃO'} |")

    resumo = []
    for nome, campo, indice in MULTIPLOS:
        valores = sorted(c["ev"] / c[campo] for c in usados)
        lucro_2026, lucro_2027 = projecao[indice][0], projecao[indice][1]
        embraer_2026, embraer_2027 = ev_embraer / lucro_2026, ev_embraer / lucro_2027
        por_acao = {rotulo: (m * lucro_2026 + g["caixa"] + eve) / g["acoes"]
                    for rotulo, m in (("menor", valores[0]), ("mediana", median(valores)), ("maior", valores[-1]))}
        desconto = embraer_2026 / median(valores) - 1
        resumo.append((nome, valores, lucro_2026, embraer_2026, embraer_2027, por_acao, desconto))
    print(f"{'Embraer (2026 do seu modelo, base)':<38}{resumo[0][3]:>8.1f}x{resumo[1][3]:>10.1f}x")

    texto += ["", "## 2. Embraer x mediana das concorrentes", "",
              "| Múltiplo | Mediana das concorrentes | Embraer 2026 (base) | Embraer 2027 (base) | Diferença (2026) |",
              "|---|---|---|---|---|"]
    print("\n=== Embraer x mediana das concorrentes ===")
    for nome, valores, lucro, e26, e27, _, desconto in resumo:
        print(f"  {nome:<12} mediana {median(valores):5.1f}x | Embraer 2026 {e26:5.1f}x, 2027 {e27:5.1f}x | "
              f"{'desconto' if desconto < 0 else 'prêmio'} de {abs(desconto):.0%}")
        texto.append(f"| {nome} | {median(valores):.1f}x | {e26:.1f}x | {e27:.1f}x | {desconto:+.0%} |")

    texto += ["", "## 3. Valor por ação da Embraer no múltiplo das concorrentes", "",
              "Valor = (múltiplo x lucro de 2026 do seu modelo + caixa líquido + Eve) / ações.", "",
              "| Múltiplo | Lucro 2026 (US$ mi) | No menor | Na mediana | No maior |", "|---|---|---|---|---|"]
    print("\n=== Valor por ação no múltiplo das concorrentes (lucro de 2026 do seu modelo, base) ===")
    for nome, _, lucro, _, _, por_acao, _ in resumo:
        print(f"  {nome:<12} menor US$ {por_acao['menor']:6.2f} | mediana US$ {por_acao['mediana']:6.2f} | "
              f"maior US$ {por_acao['maior']:6.2f}")
        texto.append(f"| {nome} | {lucro:,.0f} | US$ {por_acao['menor']:.2f} | US$ {por_acao['mediana']:.2f} | "
                     f"US$ {por_acao['maior']:.2f} |")
    print(f"  Para comparar: mercado US$ {mercado:.2f} | seu DCF (base) US$ {dcf_base:.2f}")
    texto += ["", f"Para comparar: preço de mercado US$ {mercado:.2f}; seu DCF (cenário base) US$ {dcf_base:.2f}.", "",
              "Cuidados: (1) os múltiplos das concorrentes vêm de um agregador, com datas diferentes, e usam o "
              "EBIT contábil; o da Embraer usa o EBIT ajustado do seu modelo. (2) Nenhuma concorrente é igual: a "
              "Embraer é a única com aviação comercial. (3) O lucro de 2026 da Embraer tem margens altas na "
              "Defesa e na Executiva, que o seu cenário base não repete em 2027. Não é recomendação."]
    with open(CAMINHO_SAIDA, "w", encoding="utf-8") as arquivo:
        arquivo.write("\n".join(texto))
    print(f"\nTabela salva em {CAMINHO_SAIDA} (no VS Code: Ctrl+Shift+V)")


if __name__ == "__main__":
    main()