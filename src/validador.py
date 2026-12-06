import json
import os
from leitor_pdf import ler_paginas

CAMINHO_PDF = "data/embraer_3t26.pdf"
CAMINHO_JSON = "outputs/extracao_3t26.json"
CAMINHO_GABARITO = "gabarito/gabarito_3t26.json"
CAMINHO_RELATORIO = "outputs/validacao_3t26.json"

CAMPOS = ["receita_liquida", "ebitda_ajustado", "ebit_ajustado",
          "lucro_liquido_ajustado"]
CAMPOS_AJUSTADOS = ["ebitda_ajustado", "ebit_ajustado",
                    "lucro_liquido_ajustado"]


def normalizar(texto):
    # junta espaços e quebras de linha numa só (o PDF quebra linhas à toa)
    return " ".join(str(texto).split())


def para_decimal(texto):
    # converte '12.066,9' (formato brasileiro) em 12066.9
    t = normalizar(texto)
    negativo = (t.startswith("(") and t.endswith(")")) or t.startswith("-")
    t = t.strip("()-").replace(".", "").replace(",", ".")
    numero = float(t)
    return -numero if negativo else numero


def validar_campo(nome, item, textos):
    if item is None:
        return ["campo não encontrado pelo modelo"]
    try:
        pagina = int(item["pagina"])
        trecho = normalizar(item["trecho"])
        valor_texto = normalizar(item["valor_texto"])
        valor = float(item["valor"])
    except (KeyError, TypeError, ValueError):
        return ["campos obrigatórios ausentes ou inválidos"]

    if not 1 <= pagina <= len(textos):
        return [f"a página {pagina} não existe no documento"]

    problemas = []
    texto_pagina = normalizar(textos[pagina - 1])
    if trecho not in texto_pagina:
        problemas.append("o trecho citado NÃO aparece na página indicada")
    if valor_texto not in trecho:
        problemas.append("o valor_texto não está dentro do trecho citado")
    try:
        if abs(para_decimal(valor_texto) - valor) > 1e-6:
            problemas.append("o valor decimal não bate com o valor_texto")
    except ValueError:
        problemas.append("o valor_texto não é um número legível")
    unidade = str(item.get("unidade", ""))
    if "milh" not in unidade.lower():
        problemas.append(f"unidade estranha: '{unidade}'")
    if nome in CAMPOS_AJUSTADOS and "ajustad" not in trecho.lower():
        problemas.append("o trecho não menciona 'ajustado': confira o indicador")
    return problemas


def validar_coerencia(dados, texto_completo):
    try:
        receita = float(dados["receita_liquida"]["valor"])
        ebitda = float(dados["ebitda_ajustado"]["valor"])
        ebit = float(dados["ebit_ajustado"]["valor"])
    except (KeyError, TypeError, ValueError):
        return ["não deu para checar a coerência (faltam campos)"]
    if receita <= 0:
        return ["a receita não é positiva"]

    problemas = []
    margem_ebitda = ebitda / receita
    margem_ebit = ebit / receita
    if not 0 < margem_ebitda < 0.6:
        problemas.append(f"margem EBITDA fora do esperado: {margem_ebitda:.1%}")
    if ebit > ebitda:
        problemas.append("o EBIT é maior que o EBITDA (estranho)")
    for nome, margem in [("EBITDA", margem_ebitda), ("EBIT", margem_ebit)]:
        texto_margem = f"{margem * 100:.1f}".replace(".", ",") + "%"
        if texto_margem not in texto_completo:
            problemas.append(f"AVISO: a margem {nome} calculada ({texto_margem}) "
                             "não aparece no documento; confira")
    return problemas


def comparar_gabarito(dados, gabarito, tol=0.001):
    resultado = {}
    for campo in CAMPOS:
        esperado = gabarito.get(campo)
        item = dados.get(campo)
        if esperado is None:
            resultado[campo] = "gabarito não preenchido"
            continue
        if item is None:
            resultado[campo] = "ERRO: o modelo não encontrou o campo"
            continue
        try:
            obtido = float(item["valor"])
        except (KeyError, TypeError, ValueError):
            resultado[campo] = "ERRO: valor ilegível"
            continue
        if abs(obtido - esperado) <= tol * abs(esperado):
            resultado[campo] = "ACERTOU"
        else:
            resultado[campo] = f"ERROU (modelo {obtido} x gabarito {esperado})"
    return resultado


def main():
    textos = ler_paginas(CAMINHO_PDF)
    texto_completo = normalizar(" ".join(textos)).replace(" %", "%")
    with open(CAMINHO_JSON, encoding="utf-8") as arquivo:
        dados = json.load(arquivo)

    relatorio = {"campos": {}, "coerencia": [], "gabarito": None}

    print("=== VALIDAÇÃO POR CÓDIGO ===")
    for campo in CAMPOS:
        problemas = validar_campo(campo, dados.get(campo), textos)
        relatorio["campos"][campo] = problemas
        print(f"{campo}: {'OK' if not problemas else 'REVISAR'}")
        for p in problemas:
            print("   -", p)

    coerencia = validar_coerencia(dados, texto_completo)
    relatorio["coerencia"] = coerencia
    print("coerência entre campos:", "OK" if not coerencia else "REVISAR")
    for p in coerencia:
        print("   -", p)

    if os.path.exists(CAMINHO_GABARITO):
        with open(CAMINHO_GABARITO, encoding="utf-8") as arquivo:
            gabarito = json.load(arquivo)
        comparacao = comparar_gabarito(dados, gabarito)
        relatorio["gabarito"] = comparacao
        print("\n=== COMPARAÇÃO COM O GABARITO ===")
        for campo, resultado in comparacao.items():
            print(f"{campo}: {resultado}")
    else:
        print("\n(Sem gabarito ainda: crie gabarito/gabarito_3t26.json)")

    with open(CAMINHO_RELATORIO, "w", encoding="utf-8") as arquivo:
        json.dump(relatorio, arquivo, ensure_ascii=False, indent=2)
    print("\nRelatório salvo em", CAMINHO_RELATORIO)


if __name__ == "__main__":
    main()