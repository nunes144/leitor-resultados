import json
from google import genai
from google.genai import types
from leitor_pdf import ler_paginas, paginas_com

CAMINHO_PDF = "data/embraer_3t26.pdf"
CAMINHO_SAIDA = "outputs/extracao_3t26.json"
CAMINHO_BRUTO = "outputs/resposta_bruta_3t26.txt"
MODELO = "gemini-3.5-flash-lite"   # use o nome que funcionou no teste

PALAVRAS_CHAVE = ["EBITDA", "Receita líquida", "Net revenue",
                  "Lucro líquido", "Net income"]
CAMPOS = ["receita_liquida", "ebitda_ajustado", "ebit_ajustado",
          "lucro_liquido_ajustado"]

INSTRUCOES = """Você extrai dados de relatórios de resultados de empresas.
Responda SOMENTE com um objeto JSON válido, sem texto antes ou depois.

Extraia, da empresa consolidada e do trimestre mais recente do documento,
estes quatro campos: receita_liquida, ebitda_ajustado, ebit_ajustado,
lucro_liquido_ajustado.

Cada campo deve ser um objeto com:
- "valor_texto": o número exatamente como aparece no documento (ex.: "12.066,9")
- "valor": o mesmo número como decimal com ponto (ex.: 12066.9)
- "unidade": a moeda e a escala conforme o documento (ex.: "R$ milhões", "US$ milhões")
- "pagina": o número da página, conforme a marca [PÁGINA n] do texto
- "trecho": a frase ou linha do documento onde o número aparece, copiada sem alterações
- "observacao": qualquer dúvida (ex.: se havia mais de um valor possível)

Além dos quatro campos, inclua a chave "avisos", com uma lista de textos (pode ser vazia).

Regras:
- Se não encontrar um campo, use null no lugar do objeto e explique em "avisos".
- Nunca estime, calcule nem invente valores. Apenas copie o que está escrito.
- Quando o documento trouxer versão ajustada e não ajustada, extraia a AJUSTADA.
- Extraia na moeda principal em que o documento apresenta os números. Não converta moedas.
"""


def paginas_relevantes(textos):
    numeros = set()
    for palavra in PALAVRAS_CHAVE:
        numeros.update(paginas_com(textos, palavra))
    return sorted(numeros)


def montar_texto(textos, numeros):
    partes = ["Extraia os campos do documento abaixo."]
    for n in numeros:
        partes.append(f"[PÁGINA {n}]\n{textos[n - 1]}")
    return "\n\n".join(partes)


def chamar_modelo(texto):
    client = genai.Client()
    return client.models.generate_content(
        model=MODELO,
        contents=texto,
        config=types.GenerateContentConfig(
            system_instruction=INSTRUCOES,
            response_mime_type="application/json",
            temperature=0,
        ),
    )


def extrair_json(texto):
    inicio = texto.find("{")
    fim = texto.rfind("}")
    if inicio == -1 or fim == -1:
        raise ValueError("A resposta não contém JSON")
    return json.loads(texto[inicio:fim + 1])


def main():
    textos = ler_paginas(CAMINHO_PDF)
    numeros = paginas_relevantes(textos)
    print("Páginas enviadas:", numeros)
    if not numeros:
        print("Nenhuma página relevante encontrada. Confira as palavras-chave.")
        return

    texto = montar_texto(textos, numeros)
    print("Caracteres enviados:", len(texto))

    try:
        resposta = chamar_modelo(texto)
    except Exception as erro:
        print("Erro ao chamar a API:", erro)
        return

    bruto = resposta.text
    if not bruto:
        print("A resposta veio vazia (pode ter sido bloqueada). Tente de novo.")
        return

    uso = getattr(resposta, "usage_metadata", None)
    if uso is not None:
        print("Tokens de entrada:", getattr(uso, "prompt_token_count", "?"),
              "| de saída:", getattr(uso, "candidates_token_count", "?"))

    with open(CAMINHO_BRUTO, "w", encoding="utf-8") as arquivo:
        arquivo.write(bruto)

    dados = extrair_json(bruto)
    with open(CAMINHO_SAIDA, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=2)

    print()
    for campo in CAMPOS:
        item = dados.get(campo)
        if item is None:
            print(f"{campo}: NÃO ENCONTRADO")
        else:
            print(f"{campo}: {item['valor_texto']} {item['unidade']} "
                  f"(página {item['pagina']})")
    print("Avisos:", dados.get("avisos"))


if __name__ == "__main__":
    main()