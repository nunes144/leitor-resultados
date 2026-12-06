import json
import sys
import time
from google import genai
from google.genai import types
from leitor_pdf import ler_paginas, paginas_com
from extrator import MODELO, montar_texto, extrair_json

CAMINHO_PDF = "data/embraer_3t26.pdf"
PALAVRAS_PAGINAS = ["Principais Indicadores", "EBITDA ajustado"]
TEMPERATURA = 0
PAUSA_SEGUNDOS = 5

INSTRUCOES = """Você extrai dados de relatórios de resultados de empresas.
Responda SOMENTE com um objeto JSON válido, sem texto antes ou depois.

Localize a tabela de indicadores financeiros principais (em geral intitulada
"Principais Indicadores Financeiros"). Extraia, para CADA um destes períodos:
3T26, 2T26, 3T25, 9M26 e 9M25, estes quatro campos: receita_liquida,
ebitda_ajustado, ebit_ajustado, lucro_liquido_ajustado.
Identifique cada período pelo cabeçalho da coluna, nunca por suposição.

O JSON deve ter esta forma:
{"periodos": {"3T26": {"receita_liquida": {...}, "ebitda_ajustado": {...},
 "ebit_ajustado": {...}, "lucro_liquido_ajustado": {...}}, "2T26": {...},
 "3T25": {...}, "9M26": {...}, "9M25": {...}}, "avisos": []}

Cada campo é um objeto com:
- "valor_texto": o número exatamente como aparece (ex.: "12.066,9")
- "valor": o mesmo número como decimal com ponto (ex.: 12066.9)
- "unidade": a moeda e a escala conforme o documento (ex.: "R$ milhões")
- "pagina": o número da página, conforme a marca [PÁGINA n] do texto
- "trecho": a LINHA INTEIRA da tabela em que o número aparece, copiada sem
  alterações, incluindo os números de todas as colunas

Regras:
- Se não encontrar um campo, use null no lugar do objeto e explique em "avisos".
- Nunca estime, calcule nem invente valores. Apenas copie o que está escrito.
- Extraia as linhas AJUSTADAS. Não converta moedas.
"""


def chamar_modelo(texto):
    client = genai.Client()
    return client.models.generate_content(
        model=MODELO,
        contents=texto,
        config=types.GenerateContentConfig(
            system_instruction=INSTRUCOES,
            response_mime_type="application/json",
            temperature=TEMPERATURA,
        ),
    )


def main():
    repeticoes = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    textos = ler_paginas(CAMINHO_PDF)

    numeros = set()
    for palavra in PALAVRAS_PAGINAS:
        numeros.update(paginas_com(textos, palavra))
    numeros = sorted(numeros)
    print("Páginas enviadas:", numeros)
    if not numeros:
        print("Nenhuma página relevante encontrada.")
        return
    texto = montar_texto(textos, numeros)

    for i in range(1, repeticoes + 1):
        print(f"\n--- Execução {i} de {repeticoes} ---")
        try:
            resposta = chamar_modelo(texto)
        except Exception as erro:
            print("Erro ao chamar a API:", erro)
            continue
        bruto = resposta.text
        if not bruto:
            print("Resposta vazia. Pulando esta execução.")
            continue
        with open(f"outputs/resposta_bruta_multi_run{i}.txt", "w",
                  encoding="utf-8") as arquivo:
            arquivo.write(bruto)
        try:
            dados = extrair_json(bruto)
        except ValueError as erro:
            print("Não consegui ler o JSON:", erro)
            continue
        with open(f"outputs/extracao_multi_run{i}.json", "w",
                  encoding="utf-8") as arquivo:
            json.dump(dados, arquivo, ensure_ascii=False, indent=2)
        uso = getattr(resposta, "usage_metadata", None)
        if uso is not None:
            print("Tokens de entrada:", getattr(uso, "prompt_token_count", "?"),
                  "| de saída:", getattr(uso, "candidates_token_count", "?"))
        print(f"Salvo em outputs/extracao_multi_run{i}.json")
        if i < repeticoes:
            time.sleep(PAUSA_SEGUNDOS)


if __name__ == "__main__":
    main()