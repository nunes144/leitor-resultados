"""Probabilidade dos cenários: quanto vale a ação, em média, com as SUAS probabilidades?

Junta os três cenários num número só (o valor esperado) e faz a pergunta de volta:
que probabilidades o preço de mercado está pressupondo?

  1. Valor por ação de cada cenário (risco-país 100%, que é o seu caso base, e 50%, a sensibilidade).
  2. Valor esperado = soma de (probabilidade x valor) com as probabilidades de premissas/probabilidades.json,
     e a diferença em relação ao preço de mercado.
  3. Probabilidades implícitas: para cada chance do pessimista, que chance do otimista faria o valor
     esperado ser IGUAL ao preço de mercado? (o resto fica com o base)

Usa as mesmas contas do sensibilidade.py (que confere com a aba Valuation). Não usa IA.

Uso:
    python src/cenarios.py
"""
import json

from sensibilidade import CENARIOS, carregar_entradas, valor_por_acao

CAMINHO_PROBABILIDADES = "premissas/probabilidades.json"
CAMINHO_SAIDA = "outputs/cenarios.md"
CHANCES_PESSIMISTA = (0.0, 0.10, 0.20, 0.25, 0.30, 0.40)


def carregar_probabilidades():
    with open(CAMINHO_PROBABILIDADES, encoding="utf-8") as arquivo:
        dados = json.load(arquivo)
    prob = {c: dados[c] for c in CENARIOS}
    if any(p < 0 for p in prob.values()):
        raise SystemExit("Probabilidade negativa em probabilidades.json.")
    if abs(sum(prob.values()) - 1) > 1e-6:
        raise SystemExit(f"As probabilidades somam {sum(prob.values()):.2f}; têm que somar 1.")
    return prob, dados.get("justificativa", "")


def valor_esperado(prob, valores):
    return sum(prob[c] * valores[c] for c in CENARIOS)


def chance_otimista_implicita(p_pess, valores, mercado):
    """Chance do otimista que faz o valor esperado = mercado, dada a chance do pessimista.

    mercado = p_pess*V_pess + (1 - p_pess - p_ot)*V_base + p_ot*V_ot  ->  resolve para p_ot.
    Devolve None se não couber entre 0 e 1 - p_pess.
    """
    vp, vb, vo = valores["pessimista"], valores["base"], valores["otimista"]
    p_ot = (mercado - p_pess * vp - (1 - p_pess) * vb) / (vo - vb)
    return p_ot if 0 <= p_ot <= 1 - p_pess else None


def main():
    premissas, h, v, escolhas, g = carregar_entradas()
    prob, justificativa = carregar_probabilidades()
    mercado = v["valor_mercado"] / g["acoes"]
    f_sens = escolhas["fator_risco_pais_sensibilidade"]
    versoes = {"risco-país 100% (seu caso base)": 1.0, f"risco-país {f_sens:.0%} (sensibilidade)": f_sens}

    texto = [f"# Probabilidade dos cenários (preço de mercado: US$ {mercado:.2f} por ação)", "",
             f"Suas probabilidades: pessimista {prob['pessimista']:.0%}, base {prob['base']:.0%}, "
             f"otimista {prob['otimista']:.0%}.", "", f"Justificativa: {justificativa}", ""]
    for nome, fator in versoes.items():
        valores = {c: valor_por_acao(premissas, h, v, escolhas, g, cenario=c, fator_crp=fator)[0] for c in CENARIOS}
        esperado = valor_esperado(prob, valores)
        diferenca = esperado / mercado - 1

        print(f"\n=== {nome} ===")
        for c in CENARIOS:
            print(f"  {c:<11} US$ {valores[c]:6.2f}   x {prob[c]:>4.0%}")
        print(f"  valor esperado: US$ {esperado:.2f}  |  mercado: US$ {mercado:.2f}  |  diferença: {diferenca:+.0%}")

        texto += [f"## {nome}", "",
                  "| Cenário | Valor por ação | Probabilidade | Contribuição |", "|---|---|---|---|"]
        texto += [f"| {c} | US$ {valores[c]:.2f} | {prob[c]:.0%} | US$ {prob[c] * valores[c]:.2f} |" for c in CENARIOS]
        texto += [f"| **Valor esperado** | **US$ {esperado:.2f}** | 100% | |", "",
                  f"Diferença em relação ao mercado: **{diferenca:+.0%}** "
                  f"({'acima' if diferenca > 0 else 'abaixo'} do preço).", "",
                  "Probabilidades que o preço de mercado pressupõe (o resto fica com o base):", "",
                  "| Chance do pessimista | Chance do otimista necessária | Chance do base |", "|---|---|---|"]
        print("  Probabilidades implícitas no preço (o resto fica com o base):")
        for p_pess in CHANCES_PESSIMISTA:
            p_ot = chance_otimista_implicita(p_pess, valores, mercado)
            if p_ot is None:
                print(f"    pessimista {p_pess:>4.0%} -> impossível com estes três cenários")
                texto.append(f"| {p_pess:.0%} | impossível | — |")
            else:
                print(f"    pessimista {p_pess:>4.0%} -> otimista {p_ot:>4.0%}  (base {1 - p_pess - p_ot:.0%})")
                texto.append(f"| {p_pess:.0%} | {p_ot:.0%} | {1 - p_pess - p_ot:.0%} |")
        texto.append("")

    texto.append("Não é recomendação: mostra o que o preço pressupõe, dadas as SUAS premissas, "
                 "a SUA taxa de desconto e as SUAS probabilidades.")
    with open(CAMINHO_SAIDA, "w", encoding="utf-8") as arquivo:
        arquivo.write("\n".join(texto))
    print(f"\nTabela salva em {CAMINHO_SAIDA} (no VS Code: Ctrl+Shift+V)")


if __name__ == "__main__":
    main()