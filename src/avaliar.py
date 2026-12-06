import glob
import json
import re
import sys
from leitor_pdf import ler_paginas
from validador import validar_campo, normalizar

CAMINHO_PDF = "data/embraer_3t26.pdf"
CAMINHO_GABARITO = "gabarito/gabarito_multi.json"
PERIODOS = ["3T26", "2T26", "3T25", "9M26", "9M25"]   # ordem das colunas neste PDF
CAMPOS = ["receita_liquida", "ebitda_ajustado", "ebit_ajustado",
          "lucro_liquido_ajustado"]
PADRAO_NUMERO = re.compile(r"\(?-?\d[\d.]*,\d+\)?")
TOLERANCIA = 0.001


def checar_coluna(periodo, item):
    # se o trecho é a linha inteira (5 números), o valor deve estar na coluna do período
    try:
        numeros = PADRAO_NUMERO.findall(normalizar(item["trecho"]))
        if len(numeros) != len(PERIODOS):
            return ["o trecho não traz a linha inteira: não dá para confirmar a coluna"]
        esperado = numeros[PERIODOS.index(periodo)]
        if normalizar(item["valor_texto"]) != esperado:
            return [f"valor da coluna errada (na linha, {periodo} seria {esperado})"]
    except (KeyError, TypeError):
        pass
    return []

def avaliar_execucao(dados, gabarito, textos):
    contagem = {"acertou": 0, "acertou_mas_sinalizado": 0,
                "errou_e_pego": 0, "errou_e_passou": 0, "ausente": 0}
    erros = []
    periodos = dados.get("periodos") or {}
    for periodo in PERIODOS:
        for campo in CAMPOS:
            esperado = gabarito[periodo][campo]
            item = (periodos.get(periodo) or {}).get(campo)
            try:
                obtido = float(item["valor"])
            except (KeyError, TypeError, ValueError):
                contagem["ausente"] += 1
                erros.append(f"{periodo}/{campo}: campo ausente ou ilegível")
                continue
            problemas = validar_campo(campo, item, textos) + checar_coluna(periodo, item)
            certo = abs(obtido - esperado) <= TOLERANCIA * abs(esperado)
            if certo and not problemas:
                contagem["acertou"] += 1
            elif certo:
                contagem["acertou_mas_sinalizado"] += 1
                erros.append(f"{periodo}/{campo}: FALSO ALARME ({'; '.join(problemas)})")
            elif problemas:
                contagem["errou_e_pego"] += 1
                erros.append(f"{periodo}/{campo}: ERROU ({obtido} x {esperado}), "
                             f"validador PEGOU ({'; '.join(problemas)})")
            else:
                contagem["errou_e_passou"] += 1
                erros.append(f"{periodo}/{campo}: ERROU ({obtido} x {esperado}) "
                             "e o validador NÃO PEGOU")
    return contagem, erros


def main():
    arquivos = sys.argv[1:] or sorted(glob.glob("outputs/extracao_multi_run*.json"))
    if not arquivos:
        print("Nenhuma extração encontrada. Rode o extrator_multi.py antes.")
        return
    textos = ler_paginas(CAMINHO_PDF)
    with open(CAMINHO_GABARITO, encoding="utf-8") as arquivo:
        gabarito = json.load(arquivo)

    total = len(PERIODOS) * len(CAMPOS)
    soma = {}
    relatorio = {}
    for caminho in arquivos:
        with open(caminho, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        contagem, erros = avaliar_execucao(dados, gabarito, textos)
        relatorio[caminho] = {"contagem": contagem, "ocorrencias": erros}
        certos = contagem["acertou"] + contagem["acertou_mas_sinalizado"]
        print(f"\n{caminho}: {certos}/{total} valores corretos")
        for chave, valor in contagem.items():
            soma[chave] = soma.get(chave, 0) + valor
            print(f"   {chave}: {valor}")
        for linha in erros:
            print("   *", linha)

    print("\n=== TOTAL de todas as execuções ===")
    for chave, valor in soma.items():
        print(f"{chave}: {valor}")
    with open("outputs/avaliacao.json", "w", encoding="utf-8") as arquivo:
        json.dump(relatorio, arquivo, ensure_ascii=False, indent=2)
    print("\nRelatório salvo em outputs/avaliacao.json")


if __name__ == "__main__":
    main()