"""Painel de decisão: junta numa página tudo o que a ferramenta calcula sobre a Embraer e cobra a decisão.

Mostra o que as SUAS premissas dizem, o que o preço de mercado pressupõe e o que ainda falta conferir;
depois compara os números de hoje com os do dia da sua decisão (decisao/decisao_embraer.json) e avisa
se é hora de revisá-la.

  1. Valor por ação: DCF por cenário (risco-país 100% = seu caso base; 50% = sensibilidade) e valor esperado.
  2. O que o preço pressupõe: WACC implícito e probabilidades implícitas.
  3. Múltiplos: Embraer x mediana das concorrentes.
  4. As 5 premissas que mais mexem no valor.
  5. Qualidade dos dados: o que você já conferiu.
  6. Decisão do analista: veredito, preço de entrada, números de hoje x do dia da decisão e gatilhos.
  7. Perguntas para o analista.

Usa as funções dos outros scripts (que conferem com a aba Valuation). Não usa IA. Rode depois de
gerar_modelo.py e gerar_valuation.py, sempre que mudar premissas, dados ou o Valuation Guide.
Exercício didático: não é recomendação de investimento.

Uso:
    python src/painel_decisao.py
"""
import json
from statistics import median

from cenarios import carregar_probabilidades, chance_otimista_implicita, valor_esperado
from dcf_reverso import resolver, valor_com_wacc
from multiplos import carregar_concorrentes
from sensibilidade import CENARIOS, carregar_entradas, projetar, valor_por_acao

CAMINHO_SAIDA = "outputs/painel_decisao.md"
CAMINHO_EVIDENCIAS = "evidencias/evidencias.json"
CAMINHO_MERCADO = "dados_mercado/dados_mercado.json"
CAMINHO_DECISAO = "decisao/decisao_embraer.json"


def ler_json(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def principais_premissas(premissas, h, v, escolhas, g, quantas=5):
    """As premissas de 2027-2030 que mais mexem no valor (troca do base pelo pessimista e pelo otimista)."""
    linhas = []
    for chave, item in premissas.items():
        if item["pessimista"] is None or item["pessimista"] == item["otimista"]:
            continue
        valores = []
        for c in ("pessimista", "otimista"):
            copia = dict(premissas)
            copia[chave] = {**item, "base": item[c]}
            valores.append(valor_por_acao(copia, h, v, escolhas, g, cenario="base")[0])
        linhas.append((abs(valores[1] - valores[0]), item, valores))
    return sorted(linhas, key=lambda x: -x[0])[:quantas]


def situacao_decisao(decisao, mercado, esperado, esperado_50):
    """Compara os números de hoje com os do dia da decisão. Devolve (preço de entrada, avisos)."""
    entrada = esperado * (1 - decisao["margem_de_seguranca"])
    tol, antes = decisao["tolerancia_revisao"], decisao["na_decisao"]
    avisos = []
    if mercado <= entrada:
        avisos.append(f"O preço (US$ {mercado:.2f}) chegou ao preço de entrada (US$ {entrada:.2f}): "
                      "há margem de segurança. Revise a decisão (possível compra).")
    elif mercado <= esperado:
        avisos.append(f"O preço (US$ {mercado:.2f}) está abaixo do valor esperado (US$ {esperado:.2f}), "
                      "mas ainda sem a margem de segurança.")
    if esperado_50 < mercado * (1 - tol):
        avisos.append(f"Mesmo com metade do risco-país o valor esperado (US$ {esperado_50:.2f}) ficou bem abaixo "
                      "do preço: o viés negativo ficou mais forte. Revise a decisão (possível venda).")
    for nome, hoje, dia in (("preço", mercado, antes["preco"]), ("valor esperado", esperado, antes["valor_esperado"])):
        if abs(hoje / dia - 1) > tol:
            avisos.append(f"O {nome} mudou {hoje / dia - 1:+.0%} desde a decisão (US$ {dia:.2f} -> US$ {hoje:.2f}). "
                          "Revise a decisão.")
    return entrada, avisos


def fmt(item, valor):
    if item["formato"] == "percentual":
        return f"{valor:.1%}"
    return f"{valor:,.0f}"


def main():
    premissas, h, v, escolhas, g = carregar_entradas()
    prob, _ = carregar_probabilidades()
    decisao = ler_json(CAMINHO_DECISAO)
    mercado = v["valor_mercado"] / g["acoes"]
    f_sens = escolhas["fator_risco_pais_sensibilidade"]
    t = [f"# Painel de decisão: Embraer (preço de mercado US$ {mercado:.2f} por ação, data-base 3T26)", "",
         f"**Decisão do analista ({decisao['data']}): {decisao['veredito']}.** {decisao['acao']}", "",
         "Ferramenta de apoio e exercício didático: mostra o que as SUAS premissas implicam. "
         "Não é recomendação de investimento.", ""]

    # 1. Valor por ação
    tabela = {}
    for rotulo, fator in (("100% (caso base)", 1.0), (f"{f_sens:.0%} (sensibilidade)", f_sens)):
        valores = {c: valor_por_acao(premissas, h, v, escolhas, g, cenario=c, fator_crp=fator)[0] for c in CENARIOS}
        tabela[rotulo] = (valores, valor_esperado(prob, valores))
    t += ["## 1. Valor por ação (DCF)", "",
          f"Probabilidades: pessimista {prob['pessimista']:.0%}, base {prob['base']:.0%}, otimista {prob['otimista']:.0%}.", "",
          "| Risco-país | Pessimista | Base | Otimista | Valor esperado | x mercado |", "|---|---|---|---|---|---|"]
    for rotulo, (valores, esperado) in tabela.items():
        t.append(f"| {rotulo} | US$ {valores['pessimista']:.2f} | US$ {valores['base']:.2f} | "
                 f"US$ {valores['otimista']:.2f} | **US$ {esperado:.2f}** | {esperado / mercado - 1:+.0%} |")
    valores_base, esperado_base = tabela["100% (caso base)"]
    esperado_50 = tabela[f"{f_sens:.0%} (sensibilidade)"][1]

    # 2. O que o preço pressupõe
    wacc_base = valor_por_acao(premissas, h, v, escolhas, g, cenario="base")[1]
    wacc_impl = resolver(lambda w: valor_com_wacc(premissas, h, v, g, w), mercado, premissas["g"]["base"] + 0.002, 0.30)
    p_ot = chance_otimista_implicita(prob["pessimista"], valores_base, mercado)
    texto_wacc = "—" if wacc_impl is None else f"{wacc_impl:.2%}"
    texto_p_ot = "uma chance impossível" if p_ot is None else f"{p_ot:.0%} de chance"
    t += ["", "## 2. O que o preço de mercado pressupõe", "",
          f"- **Taxa de desconto:** o preço equivale a descontar o seu cenário base a {texto_wacc} "
          f"(o seu WACC é {wacc_base:.2%}).",
          f"- **Probabilidades:** mantendo {prob['pessimista']:.0%} de chance para o pessimista, o preço exige "
          f"{texto_p_ot} para o otimista (você atribui {prob['otimista']:.0%}).",
          f"- **Assimetria:** do preço atual, o pessimista leva a {valores_base['pessimista'] / mercado - 1:+.0%} "
          f"e o otimista a {valores_base['otimista'] / mercado - 1:+.0%}."]

    # 3. Múltiplos
    usados = [c for c in carregar_concorrentes() if c["usar"]]
    eve = v["participacao_eve"] * v["valor_mercado_eve"]
    ev_embraer = v["valor_mercado"] - g["caixa"] - eve
    ebit_2026 = projetar(premissas, h, "base")[1][0]
    med = median(c["ev"] / c["ebit_ltm"] for c in usados)
    ev_dcf = valores_base["base"] * g["acoes"] - g["caixa"] - eve
    t += ["", "## 3. Múltiplos (EV / EBIT; EBIT de 2026 do seu modelo)", "",
          "| | EV / EBIT |", "|---|---|",
          f"| Mediana das concorrentes ({', '.join(c['nome'].split(' (')[0] for c in usados)}) | {med:.1f}x |",
          f"| Embraer ao preço de mercado | {ev_embraer / ebit_2026:.1f}x |",
          f"| Embraer no seu DCF (base) | {ev_dcf / ebit_2026:.1f}x |", "",
          f"Na mediana das concorrentes, a ação valeria US$ {(med * ebit_2026 + g['caixa'] + eve) / g['acoes']:.2f}."]

    # 4. Principais premissas
    top = principais_premissas(premissas, h, v, escolhas, g)
    t += ["", "## 4. As 5 premissas que mais mexem no valor (2027-2030)", "",
          "| Premissa | Pessimista | Base | Otimista | Valor por ação (pess. a otim.) |", "|---|---|---|---|---|"]
    for amplitude, item, (vp, vo) in top:
        t.append(f"| {item['nome']} | {fmt(item, item['pessimista'])} | {fmt(item, item['base'])} | "
                 f"{fmt(item, item['otimista'])} | US$ {vp:.2f} a {vo:.2f} |")

    # 5. Qualidade dos dados
    evid = ler_json(CAMINHO_EVIDENCIAS)["evidencias"]
    merc = ler_json(CAMINHO_MERCADO)["itens"]
    conc = carregar_concorrentes()
    com_evid = {e["premissa"] for e in evid}
    sem_evid = [i["nome"] for i in premissas.values() if i["chave"] not in com_evid]
    conferidos = lambda lista: sum(1 for x in lista if x["conferido"])
    t += ["", "## 5. Qualidade dos dados", "",
          "| O quê | Conferido por você |", "|---|---|",
          f"| Evidências das premissas | {conferidos(evid)} de {len(evid)} |",
          f"| Dados de mercado (juros, beta, prêmios, valor de mercado) | {conferidos(merc)} de {len(merc)} |",
          f"| Múltiplos das concorrentes | {conferidos(conc)} de {len(conc)} |",
          f"| Premissas com pelo menos uma evidência | {len(premissas) - len(sem_evid)} de {len(premissas)} |"]

    # 6. Decisão do analista
    entrada, avisos = situacao_decisao(decisao, mercado, esperado_base, esperado_50)
    antes = decisao["na_decisao"]
    t += ["", f"## 6. Decisão do analista ({decisao['data']})", "",
          f"**{decisao['veredito']}.** {decisao['acao']}", "", decisao["resumo"], "",
          "| | No dia da decisão | Hoje |", "|---|---|---|",
          f"| Preço de mercado | US$ {antes['preco']:.2f} | US$ {mercado:.2f} |",
          f"| Valor esperado (risco-país 100%) | US$ {antes['valor_esperado']:.2f} | US$ {esperado_base:.2f} |",
          f"| Valor esperado (risco-país {f_sens:.0%}) | US$ {antes['valor_esperado_risco_pais_50']:.2f} | "
          f"US$ {esperado_50:.2f} |", "",
          f"**Preço de entrada** (valor esperado com margem de segurança de {decisao['margem_de_seguranca']:.0%}): "
          f"**US$ {entrada:.2f}**.", "",
          "**Situação hoje:** " + (" ".join(avisos) if avisos else
                                   "nada mudou o bastante para revisar a decisão."), "",
          "**Gatilhos de revisão:**", "",
          "| Quando | Evento | Premissa | Se favorável | Se desfavorável |", "|---|---|---|---|---|"]
    for gat in decisao["gatilhos"]:
        t.append(f"| {gat['data_prevista']} | {gat['evento']} | `{gat['premissa']}` | "
                 f"{gat['se_favoravel']} | {gat['se_desfavoravel']} |")

    # 7. Perguntas
    _, item1, (vp1, vo1) = top[0]
    t += ["", "## 7. Perguntas para o analista", "",
          f"1. **{item1['nome']}** é a premissa que mais pesa (US$ {vp1:.2f} a {vo1:.2f} por ação). "
          f"Você acredita mais no base ({fmt(item1, item1['base'])}) ou em outro valor? Que evidência mudaria isso?",
          f"2. O preço pressupõe um WACC de {texto_wacc}. "
          f"O que justificaria uma taxa tão abaixo dos seus {wacc_base:.2%} (menos risco-país, beta menor)?",
          f"3. O preço exige {'—' if p_ot is None else f'{p_ot:.0%}'} de chance para o otimista. "
          "Qual evento recente tornaria o otimista tão provável?",
          f"4. A Embraer vale {ev_embraer / ebit_2026:.1f}x o EBIT, contra {med:.1f}x das concorrentes. "
          "Esse desconto é justo (aviação comercial, Brasil) ou exagerado?",
          f"5. Faltam conferir {len(evid) - conferidos(evid)} evidências e {len(merc) - conferidos(merc)} dados de "
          "mercado. Algum deles, se estiver errado, mudaria a conclusão?", "",
          "Detalhes: outputs/sensibilidade_premissas.md, dcf_reverso.md, cenarios.md e multiplos.md."]

    with open(CAMINHO_SAIDA, "w", encoding="utf-8") as arquivo:
        arquivo.write("\n".join(t))
    print(f"Preço de mercado: US$ {mercado:.2f}")
    for rotulo, (valores, esperado) in tabela.items():
        print(f"Risco-país {rotulo:<20} base US$ {valores['base']:6.2f} | valor esperado US$ {esperado:6.2f} "
              f"({esperado / mercado - 1:+.0%})")
    print(f"WACC implícito: {texto_wacc} (seu: {wacc_base:.2%})")
    print(f"EV/EBIT: Embraer {ev_embraer / ebit_2026:.1f}x | concorrentes {med:.1f}x | seu DCF {ev_dcf / ebit_2026:.1f}x")
    print(f"\nDecisão ({decisao['data']}): {decisao['veredito']} | preço de entrada: US$ {entrada:.2f}")
    print("Situação hoje: " + (" ".join(avisos) if avisos else "nada mudou o bastante para revisar a decisão."))
    print(f"\nPainel salvo em {CAMINHO_SAIDA} (no VS Code: Ctrl+Shift+V)")


if __name__ == "__main__":
    main()