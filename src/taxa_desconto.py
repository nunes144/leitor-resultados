"""Taxa de desconto do valuation (WACC), calculada a partir de dados_mercado/dados_mercado.json.

Confere o arquivo de dados de mercado, lê a dívida bruta sem a Eve do Valuation Guide e calcula:
beta realavancado, retorno exigido pelo acionista, custo da dívida e WACC, no caso base e numa
tabela de sensibilidade. Lista também o que ainda falta conferir. Não usa IA.

As funções deste arquivo também serão usadas pelo gerar_modelo.py (aba Valuation).

Uso:
    python src/taxa_desconto.py
"""
import json

from leitor_guide import aba, abrir, ler

CAMINHO_MERCADO = "dados_mercado/dados_mercado.json"
OBRIGATORIOS = ("chave", "rotulo", "valor", "data", "fonte", "observacao", "conferido")
NECESSARIOS_WACC = ("rf", "erp", "crp", "beta_setor_eua", "beta_setor_global",
                    "valor_mercado", "spread_divida", "imposto_marginal")


def carregar_mercado(caminho=CAMINHO_MERCADO):
    """Lê e confere o arquivo. Devolve (valores {chave: valor}, itens, escolhas, erros, pendentes)."""
    with open(caminho, encoding="utf-8") as arquivo:
        dados = json.load(arquivo)
    erros, pendentes, valores, itens = [], [], {}, {}
    for i, item in enumerate(dados.get("itens", []), start=1):
        nome = item.get("chave", f"item nº {i}")
        faltam = [c for c in OBRIGATORIOS if c not in item]
        if faltam:
            erros.append(f"{nome}: faltam os campos {', '.join(faltam)}")
            continue
        if nome in itens:
            erros.append(f"{nome}: chave repetida")
        if not isinstance(item["conferido"], bool):
            erros.append(f"{nome}: 'conferido' deve ser true ou false (sem aspas)")
        valor = item["valor"]
        if valor is None:
            pendentes.append(f"{nome}: sem valor ({item['observacao']})")
        elif not isinstance(valor, (int, float)) or isinstance(valor, bool):
            erros.append(f"{nome}: 'valor' deve ser um número ou null")
        itens[nome] = item
        valores[nome] = valor
    for chave in NECESSARIOS_WACC:
        if valores.get(chave) is None:
            erros.append(f"falta o valor de '{chave}', necessário para o WACC")
    escolhas = dados.get("escolhas", {})
    if escolhas.get("beta_base") not in ("beta_setor_eua", "beta_setor_global"):
        erros.append("escolhas.beta_base deve ser 'beta_setor_eua' ou 'beta_setor_global'")
    for campo in ("fator_risco_pais_base", "fator_risco_pais_sensibilidade"):
        f = escolhas.get(campo)
        if not isinstance(f, (int, float)) or not 0 <= f <= 1:
            erros.append(f"escolhas.{campo} deve ser um número entre 0 e 1")
    return valores, itens, escolhas, erros, pendentes


def divida_bruta_sem_eve(wb, periodo="3Q26"):
    """Dívida bruta da Embraer sem a Eve, lida do Valuation Guide (US$ milhões)."""
    return ler(aba(wb, "NET CASH POSITION"), "NET CASH POSITION", "Embraer gross debt", periodo)


def calcular(v, divida, beta_desalavancado, fator_risco_pais):
    """Calcula a taxa de desconto. Devolve um dicionário com todos os passos da conta."""
    t = v["imposto_marginal"]
    de = divida / v["valor_mercado"]
    beta = beta_desalavancado * (1 + (1 - t) * de)
    ke = v["rf"] + beta * v["erp"] + fator_risco_pais * v["crp"]
    kd = v["rf"] + v["spread_divida"]
    peso_e = v["valor_mercado"] / (v["valor_mercado"] + divida)
    wacc = peso_e * ke + (1 - peso_e) * kd * (1 - t)
    return {"d_e": de, "beta": beta, "ke": ke, "kd": kd, "kd_liquido": kd * (1 - t),
            "peso_acoes": peso_e, "peso_divida": 1 - peso_e, "wacc": wacc}


def main():
    valores, itens, escolhas, erros, pendentes = carregar_mercado()
    if erros:
        print("Problemas no arquivo de dados de mercado (corrija antes de seguir):")
        for e in erros:
            print("  -", e)
        return
    wb = abrir()
    divida = divida_bruta_sem_eve(wb)
    print(f"Dívida bruta sem a Eve (Valuation Guide, 3T26): US$ {divida:,.1f} mi")

    beta_base = valores[escolhas["beta_base"]]
    base = calcular(valores, divida, beta_base, escolhas["fator_risco_pais_base"])
    print("\n=== Caso base ===")
    print(f"Juro sem risco                     {valores['rf']:>8.2%}")
    print(f"Prêmio de risco de mercado         {valores['erp']:>8.2%}")
    rotulo_crp = f"Risco-país x fator ({escolhas['fator_risco_pais_base']:.0%})"
    print(f"{rotulo_crp:<35}{valores['crp'] * escolhas['fator_risco_pais_base']:>8.2%}")
    print(f"Dívida / valor de mercado (D/E)    {base['d_e']:>8.1%}")
    print(f"Beta: {beta_base:.2f} do setor -> realavancado {base['beta']:>6.2f}")
    print(f"Retorno exigido pelo acionista     {base['ke']:>8.2%}")
    print(f"Custo da dívida (antes / depois do imposto)  {base['kd']:.2%} / {base['kd_liquido']:.2%}")
    print(f"Pesos: ações {base['peso_acoes']:.1%}, dívida {base['peso_divida']:.1%}")
    print(f"WACC                               {base['wacc']:>8.2%}")

    print("\n=== Sensibilidade do WACC ===")
    fatores = [escolhas["fator_risco_pais_base"], escolhas["fator_risco_pais_sensibilidade"]]
    print(f"{'Beta do setor':<34}" + "".join(f"{'risco-país ' + format(f, '.0%'):>18}" for f in fatores))
    for chave in ("beta_setor_eua", "beta_setor_global"):
        b = valores[chave]
        linha = f"{chave} ({b:.2f} -> {calcular(valores, divida, b, 1)['beta']:.2f})"
        print(f"{linha:<34}" + "".join(f"{calcular(valores, divida, b, f)['wacc']:>18.2%}" for f in fatores))

    print("\n=== O que ainda falta ===")
    nao_conferidos = [k for k, it in itens.items() if not it["conferido"]]
    print(f"Não conferidos por você: {len(nao_conferidos)} de {len(itens)} ({', '.join(nao_conferidos)})")
    for p in pendentes:
        print("  pendente:", p)


if __name__ == "__main__":
    main()