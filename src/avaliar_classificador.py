"""Mede o classificador de notícias usando o registro de evidências como gabarito.

Para cada evidência de evidencias/evidencias.json, entrega o RESUMO à IA e compara a
classificação dela com a sua (premissa, efeito, cenário, tipo), campo por campo.

Uso:
    python src/avaliar_classificador.py               (todas as evidências)
    python src/avaliar_classificador.py --limite 3    (só as 3 primeiras, para testar)

As respostas da IA ficam guardadas em outputs/cache_classificador.json: rodar de novo
não gasta a cota da API (a não ser que o resumo ou a versão do prompt mude).
Relatório: outputs/avaliacao_classificador.json
"""
import hashlib
import json
import os
import sys
import time

from classificador import VERSAO_PROMPT, carregar_premissas, classificar, validar

CAMINHO_EVIDENCIAS = "evidencias/evidencias.json"
CAMINHO_CACHE = "outputs/cache_classificador.json"
CAMINHO_RELATORIO = "outputs/avaliacao_classificador.json"
PAUSA_SEGUNDOS = 5  # entre chamadas à API, para não estourar o limite por minuto
CAMPOS = ("premissa", "efeito", "cenario", "tipo")


def carregar_json(caminho, padrao):
    if not os.path.exists(caminho):
        return padrao
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def salvar_json(caminho, dados):
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=2)


def chave_cache(texto):
    return hashlib.sha256(f"{VERSAO_PROMPT}|{texto}".encode("utf-8")).hexdigest()[:16]


def main():
    limite = None
    if "--limite" in sys.argv:
        try:
            limite = int(sys.argv[sys.argv.index("--limite") + 1])
        except (IndexError, ValueError):
            print("Depois de --limite, escreva um número. Ex.: --limite 3")
            return
    premissas = carregar_premissas()
    evidencias = carregar_json(CAMINHO_EVIDENCIAS, {}).get("evidencias", [])[:limite]
    cache = carregar_json(CAMINHO_CACHE, {})
    print(f"Avaliando {len(evidencias)} evidência(s) | prompt {VERSAO_PROMPT}\n")

    resultados, chamadas = [], 0
    for ev in evidencias:
        texto = ev["resumo"]
        chave = chave_cache(texto)
        if chave in cache:
            resposta = cache[chave]
            problemas = validar(resposta, texto, premissas) if resposta else ["sem resposta"]
        else:
            if chamadas:
                time.sleep(PAUSA_SEGUNDOS)
            chamadas += 1
            try:
                resposta, problemas, _ = classificar(texto, premissas)
            except Exception as erro:
                print(f"{ev['id']}: erro na API ({erro}); pulando")
                continue
            cache[chave] = resposta
            salvar_json(CAMINHO_CACHE, cache)
        resposta = resposta or {}
        acertos = {c: resposta.get(c) == ev[c] for c in CAMPOS}
        resultados.append({"id": ev["id"], "gabarito": {c: ev[c] for c in CAMPOS},
                           "ia": {c: resposta.get(c) for c in CAMPOS},
                           "acertos": acertos, "problemas": problemas,
                           "trecho": resposta.get("trecho"), "justificativa": resposta.get("justificativa"),
                           "confianca": resposta.get("confianca")})
        marcas = "  ".join(f"{c}:{'✓' if acertos[c] else '✗'}" for c in CAMPOS)
        print(f"{ev['id']}  {marcas}  {'(REVISAR: ' + '; '.join(problemas) + ')' if problemas else ''}")

    if not resultados:
        print("Nenhum resultado.")
        return
    n = len(resultados)
    print(f"\n=== Acerto por campo ({n} evidências) ===")
    resumo = {}
    for c in CAMPOS:
        certos = sum(r["acertos"][c] for r in resultados)
        resumo[c] = round(certos / n, 3)
        print(f"{c:<10}{certos:>3}/{n}  ({certos / n:.0%})")
    todos = sum(all(r["acertos"].values()) for r in resultados)
    falhas = sum(bool(r["problemas"]) for r in resultados)
    print(f"Os 4 campos certos ao mesmo tempo: {todos}/{n} ({todos / n:.0%})")
    print(f"Respostas reprovadas na validação do código: {falhas}/{n}")
    print(f"Chamadas novas à API nesta execução: {chamadas}")

    print("\n=== Discordâncias (gabarito → IA) ===")
    for r in resultados:
        erradas = [c for c in CAMPOS if not r["acertos"][c]]
        if erradas:
            difs = ", ".join(f"{c}: {r['gabarito'][c]} → {r['ia'][c]}" for c in erradas)
            print(f"{r['id']}: {difs}")
            print(f"      IA justificou: {r['justificativa']}")

    salvar_json(CAMINHO_RELATORIO, {"versao_prompt": VERSAO_PROMPT, "n": n, "acerto_por_campo": resumo,
                                    "todos_certos": todos, "reprovadas_validacao": falhas,
                                    "resultados": resultados})
    print(f"\nRelatório salvo em {CAMINHO_RELATORIO}")


if __name__ == "__main__":
    main()