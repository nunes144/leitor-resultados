"""Classificador de notícias: diz qual premissa do modelo um texto afeta, em que direção,
em qual cenário, se é fato ou opinião, e cita o trecho que justifica.

A IA propõe; o código confere (premissa existe? valores válidos? o trecho citado
existe no texto?). Quem decide é o analista.

Uso:
    python src/classificador.py noticias/minha_noticia.txt
    python src/classificador.py --texto "Os EUA propuseram tarifa de 10% sobre aviões do Brasil."
"""
import json
import sys

from google import genai
from google.genai import types

from extrator import MODELO, extrair_json
from validador import normalizar

CAMINHO_PREMISSAS = "premissas/premissas_embraer.json"
VERSAO_PROMPT = "v1"  # mude quando alterar as instruções: invalida o cache da avaliação

EFEITOS = {"sobe", "desce", "misto"}
CENARIOS = {"pessimista", "base", "otimista", "todos"}
TIPOS = {"fato", "opiniao"}
CONFIANCAS = {"alta", "media", "baixa"}

INSTRUCOES = """Você é assistente de um analista de ações que acompanha a Embraer.
Você recebe um texto (notícia, trecho de relatório ou de teleconferência) e a lista
de premissas do modelo financeiro do analista. Responda SOMENTE com um objeto JSON válido.

Escolha a UMA premissa que o fato do texto mais afeta e classifique:
- "premissa": exatamente uma das chaves da lista, ou "nenhuma" se o texto não afeta nenhuma.
- "efeito": "sobe" se o fato empurra o valor da premissa para cima, "desce" se para baixo,
  "misto" se há forças nos dois sentidos.
- "cenario": em qual cenário o fato deve pesar mais.
  "base" = fato que já aconteceu e afeta o caso mais provável;
  "pessimista" = risco que pode ou não se concretizar;
  "otimista" = possibilidade favorável ainda incerta;
  "todos" = vale igualmente para qualquer cenário.
- "tipo": "fato" se algo aconteceu, foi contratado ou foi declarado pela própria empresa
  (uma meta ou declaração da empresa conta como fato: o fato é a declaração);
  "opiniao" se é projeção, previsão ou avaliação de terceiros (bancos, consultorias, imprensa).
- "trecho": copie do texto, SEM alterar nenhuma palavra, o trecho que justifica a classificação.
- "justificativa": uma frase, em português, explicando a ligação entre o fato e a premissa.
- "confianca": "alta", "media" ou "baixa".

Dica de domínio: fatos sobre lucro, custos, preços, tarifas e efeitos pontuais costumam afetar
margens (chaves terminadas em _mg); fatos sobre pedidos, carteira, capacidade de produção e
demanda costumam afetar crescimento (chaves terminadas em _cresc ou _ent26).

Forma da resposta:
{"premissa": "...", "efeito": "...", "cenario": "...", "tipo": "...", "trecho": "...",
 "justificativa": "...", "confianca": "..."}
"""


def carregar_premissas(caminho=CAMINHO_PREMISSAS):
    """Devolve {chave: 'Seção: rótulo (unidade)'} a partir do arquivo de premissas."""
    with open(caminho, encoding="utf-8") as arquivo:
        dados = json.load(arquivo)
    return {item["chave"]: f"{secao['nome']}: {item['rotulo']} ({item['unidade']})"
            for secao in dados["secoes"] for item in secao["itens"]}


def montar_pedido(texto, premissas):
    lista = "\n".join(f"- {chave}: {descricao}" for chave, descricao in premissas.items())
    return f"Premissas do modelo:\n{lista}\n\nTexto a classificar:\n<<<\n{texto}\n>>>"


def chamar_modelo(pedido):
    client = genai.Client()
    resposta = client.models.generate_content(
        model=MODELO,
        contents=pedido,
        config=types.GenerateContentConfig(
            system_instruction=INSTRUCOES,
            response_mime_type="application/json",
            temperature=0,
        ),
    )
    if not resposta.text:
        raise ValueError("resposta vazia (pode ter sido bloqueada)")
    return resposta.text


def validar(resposta, texto, premissas):
    """Confere a resposta da IA. Devolve a lista de problemas (vazia = passou)."""
    if not isinstance(resposta, dict):
        return ["a resposta não é um objeto JSON"]
    problemas = []
    if resposta.get("premissa") not in set(premissas) | {"nenhuma"}:
        problemas.append(f"premissa inexistente: '{resposta.get('premissa')}'")
    for campo, validos in (("efeito", EFEITOS), ("cenario", CENARIOS), ("tipo", TIPOS), ("confianca", CONFIANCAS)):
        if resposta.get(campo) not in validos:
            problemas.append(f"{campo} inválido: '{resposta.get(campo)}'")
    trecho = normalizar(resposta.get("trecho") or "")
    if not trecho:
        problemas.append("não citou trecho")
    elif trecho.lower() not in normalizar(texto).lower():
        problemas.append("o trecho citado NÃO aparece no texto")
    return problemas


def classificar(texto, premissas):
    """Classifica um texto. Devolve (resposta, problemas, bruto)."""
    bruto = chamar_modelo(montar_pedido(texto, premissas))
    try:
        resposta = extrair_json(bruto)
    except ValueError as erro:
        return None, [f"JSON ilegível: {erro}"], bruto
    return resposta, validar(resposta, texto, premissas), bruto


def main():
    args = sys.argv[1:]
    if not args:
        print('Uso: python src/classificador.py <arquivo.txt>   ou   --texto "..."')
        return
    if args[0] == "--texto":
        texto = " ".join(args[1:])
    else:
        try:
            with open(args[0], encoding="utf-8") as arquivo:
                texto = arquivo.read()
        except FileNotFoundError:
            print("Arquivo não encontrado:", args[0])
            return
    premissas = carregar_premissas()
    try:
        resposta, problemas, _ = classificar(texto, premissas)
    except Exception as erro:
        print("Erro ao chamar a API:", erro)
        return
    if resposta is None:
        print("Não consegui ler a resposta:", problemas)
        return
    chave = resposta.get("premissa")
    print(f"Premissa:      {chave}  ({premissas.get(chave, '—')})")
    for campo in ("efeito", "cenario", "tipo", "confianca"):
        print(f"{campo.capitalize():<15}{resposta.get(campo)}")
    print(f"Trecho:        \"{resposta.get('trecho')}\"")
    print(f"Justificativa: {resposta.get('justificativa')}")
    print("\nValidação:", "OK" if not problemas else "REVISAR")
    for p in problemas:
        print("  -", p)


if __name__ == "__main__":
    main()