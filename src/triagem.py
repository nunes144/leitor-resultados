"""Radar de notícias, etapa B: triagem com IA (e relatório para leitura).

Lê as notícias coletadas (outputs/radar/noticias_novas.json), descarta fontes da lista
'fontes_ignoradas' de radar/termos.json e pede à IA, em lotes, que diga para cada notícia:
relevância, premissas possivelmente afetadas (com direção), motivo e o que conferir.
A IA sugere; quem decide é o analista.

Uso (com a chave GEMINI_API_KEY definida):
    python src/triagem.py               (todas as notícias coletadas)
    python src/triagem.py --limite 25   (só as 25 primeiras, para testar)

Saídas:
    outputs/radar/triagem.json            (resultado completo)
    outputs/radar/relatorio_AAAA-MM-DD.md (para ler; no VS Code: Ctrl+Shift+V)
    outputs/radar/cache_triagem.json      (respostas guardadas: rodar de novo não gasta cota)
"""
import hashlib
import json
import os
import sys
import time
from datetime import date

from google import genai
from google.genai import types

from extrator import MODELO, extrair_json

CAMINHO_NOVAS = "outputs/radar/noticias_novas.json"
CAMINHO_TERMOS = "radar/termos.json"
CAMINHO_PREMISSAS = "premissas/premissas_embraer.json"
CAMINHO_CONTEXTO = "premissas/contexto_analista.json"
CAMINHO_SAIDA = "outputs/radar/triagem.json"
CAMINHO_CACHE = "outputs/radar/cache_triagem.json"
VERSAO_PROMPT = "t1"
TAMANHO_LOTE = 25
PAUSA_SEGUNDOS = 5

RELEVANCIAS = ["alta", "media", "baixa", "irrelevante"]
DIRECOES = {"sobe", "desce", "incerto"}

INSTRUCOES = """Você faz a triagem de notícias para um analista de ações que acompanha a Embraer.
Você recebe a lista de premissas do modelo financeiro do analista (com o período e o contexto de
cada uma) e uma lista numerada de notícias (título, fonte e data). Responda SOMENTE com JSON válido.

Para CADA notícia da lista, devolva:
- "n": o número da notícia.
- "relevancia":
    "alta" = pode mudar uma premissa do modelo (contratos e pedidos, cancelamentos, tarifas,
             resultados e metas da empresa, produção, problemas de fornecedores, clientes
             importantes em dificuldade);
    "media" = contexto útil para o analista (setor, concorrentes, demanda, política comercial);
    "baixa" = menciona a Embraer sem efeito nas premissas (entrega de um avião específico,
              rankings, curiosidades, eventos);
    "irrelevante" = não trata da Embraer nem do seu setor, ou é página de rastreamento de voo,
                    foto ou registro de aeronave.
- "premissas": lista com até 3 itens {"chave": "...", "direcao": "sobe|desce|incerto"}, com as
  premissas que a notícia PODE afetar e a direção provável do efeito na PROJEÇÃO. Use só chaves
  da lista. Lista vazia se a relevância for "baixa" ou "irrelevante".
- "motivo": uma frase, em português, explicando a relevância.
- "conferir": que fonte primária confirmaria o fato (por exemplo: comunicado da Embraer, release
  de resultados, comunicado do governo). Vazio se a relevância for "baixa" ou "irrelevante".

Cuidados: você só vê o título. Não invente fatos além dele. Se o título for ambíguo ou a fonte
parecer pouco confiável, prefira relevância "media" e direção "incerto", e diga isso no motivo.

Forma da resposta: {"itens": [{"n": 1, "relevancia": "...", "premissas": [...], "motivo": "...", "conferir": "..."}, ...]}
"""


def carregar_json(caminho, padrao):
    if not os.path.exists(caminho):
        return padrao
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def salvar_json(caminho, dados):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=2)


def periodo(item):
    tem_2026 = item.get("2026") is not None
    tem_depois = any(item.get(c) is not None for c in ("pessimista", "base", "otimista"))
    if tem_2026 and not tem_depois:
        return "vale só para 2026"
    if tem_depois and not tem_2026:
        return "vale para 2027 a 2030"
    return "vale para 2026 a 2030"


def carregar_premissas():
    """{chave: descrição com seção, rótulo, período e contexto do analista (se houver)}."""
    dados = carregar_json(CAMINHO_PREMISSAS, None)
    if dados is None:
        raise SystemExit(f"Não achei {CAMINHO_PREMISSAS}")
    contexto = {k: v for k, v in carregar_json(CAMINHO_CONTEXTO, {}).items() if not k.startswith("_")}
    descricoes = {}
    for secao in dados["secoes"]:
        for item in secao["itens"]:
            texto = f"{secao['nome']}: {item['rotulo']}; {periodo(item)}"
            if item["chave"] in contexto:
                texto += f". Contexto: {contexto[item['chave']]}"
            descricoes[item["chave"]] = texto
    return descricoes


def montar_pedido(lote, premissas):
    lista_premissas = "\n".join(f"- {k}: {v}" for k, v in premissas.items())
    lista_noticias = "\n".join(
        f"[{i}] {n['titulo']} (fonte: {n['fonte'] or '?'}; data: {(n['data'] or '?')[:10]})"
        for i, n in enumerate(lote, start=1))
    return f"Premissas do modelo:\n{lista_premissas}\n\nNotícias:\n{lista_noticias}"


def chamar_modelo(pedido):
    client = genai.Client()
    resposta = client.models.generate_content(
        model=MODELO,
        contents=pedido,
        config=types.GenerateContentConfig(system_instruction=INSTRUCOES,
                                           response_mime_type="application/json", temperature=0),
    )
    if not resposta.text:
        raise ValueError("resposta vazia (pode ter sido bloqueada)")
    return resposta.text


def validar_item(item, premissas):
    """Confere a resposta da IA para uma notícia. Devolve a lista de problemas."""
    problemas = []
    if item.get("relevancia") not in RELEVANCIAS:
        problemas.append(f"relevância inválida: '{item.get('relevancia')}'")
    lista = item.get("premissas")
    if not isinstance(lista, list):
        return problemas + ["'premissas' não é uma lista"]
    if len(lista) > 3:
        problemas.append("mais de 3 premissas")
    for p in lista:
        if not isinstance(p, dict) or p.get("chave") not in premissas:
            problemas.append(f"premissa inexistente: {p}")
        elif p.get("direcao") not in DIRECOES:
            problemas.append(f"direção inválida em {p.get('chave')}: '{p.get('direcao')}'")
    if item.get("relevancia") in ("baixa", "irrelevante") and lista:
        problemas.append("relevância baixa/irrelevante, mas com premissas")
    return problemas


def chave_cache(noticia):
    return hashlib.sha1(f"{VERSAO_PROMPT}|{noticia['id']}".encode("utf-8")).hexdigest()[:16]


def triar(noticias, premissas, cache, chamar=chamar_modelo):
    """Faz a triagem em lotes, usando o cache. Devolve (resultados, número de chamadas)."""
    pendentes = [n for n in noticias if chave_cache(n) not in cache]
    chamadas = 0
    for inicio in range(0, len(pendentes), TAMANHO_LOTE):
        lote = pendentes[inicio:inicio + TAMANHO_LOTE]
        if chamadas:
            time.sleep(PAUSA_SEGUNDOS)
        chamadas += 1
        print(f"  lote {chamadas}: {len(lote)} notícias...")
        try:
            itens = extrair_json(chamar(montar_pedido(lote, premissas))).get("itens", [])
        except Exception as erro:
            print(f"    erro neste lote ({erro}); ele fica para a próxima execução")
            continue
        por_numero = {it.get("n"): it for it in itens if isinstance(it, dict)}
        for i, n in enumerate(lote, start=1):
            if i in por_numero:
                cache[chave_cache(n)] = por_numero[i]
        salvar_json(CAMINHO_CACHE, cache)
    resultados = []
    for n in noticias:
        item = cache.get(chave_cache(n))
        problemas = validar_item(item, premissas) if item else ["sem resposta da IA"]
        resultados.append({**n, "triagem": item, "problemas": problemas})
    return resultados, chamadas


def escrever_relatorio(resultados, ignoradas, premissas, caminho):
    nomes = {k: v.split(";")[0] for k, v in premissas.items()}
    setas = {"sobe": "↑", "desce": "↓", "incerto": "?"}
    grupos = {r: [] for r in RELEVANCIAS + ["sem triagem"]}
    for r in resultados:
        t = r["triagem"] or {}
        grupos[t.get("relevancia") if t.get("relevancia") in RELEVANCIAS else "sem triagem"].append(r)
    linhas = [f"# Radar de notícias da Embraer: {date.today().isoformat()}", "",
              "Triagem feita por IA a partir dos TÍTULOS. É uma sugestão: confira cada fato na fonte primária antes de usar.", "",
              "| Relevância | Notícias |", "|---|---|"]
    linhas += [f"| {g} | {len(itens)} |" for g, itens in grupos.items()]
    linhas += [f"| fontes ignoradas (filtro) | {ignoradas} |", ""]
    titulos = {"alta": "Alta: pode mudar premissas", "media": "Média: contexto útil",
               "baixa": "Baixa", "irrelevante": "Irrelevantes", "sem triagem": "Sem triagem (erro ou falta de resposta)"}
    for g in ["alta", "media"]:
        linhas += [f"## {titulos[g]} ({len(grupos[g])})", ""]
        for r in grupos[g]:
            t = r["triagem"]
            prem = ", ".join(f"{setas.get(p.get('direcao'), '?')} {nomes.get(p.get('chave'), p.get('chave'))}"
                             for p in t.get("premissas", []) if isinstance(p, dict)) or "—"
            linhas += [f"### {r['titulo']}",
                       f"*{r['fonte']} · {(r['data'] or '')[:10]}* · [abrir notícia]({r['link']})", "",
                       f"- **Premissas:** {prem}",
                       f"- **Motivo:** {t.get('motivo', '')}",
                       f"- **Conferir em:** {t.get('conferir', '') or '—'}"]
            if r["problemas"]:
                linhas.append(f"- ⚠️ **Validação:** {'; '.join(r['problemas'])}")
            linhas.append("")
    for g in ["baixa", "irrelevante", "sem triagem"]:
        linhas += [f"## {titulos[g]} ({len(grupos[g])})", ""]
        linhas += [f"- {r['titulo']} *({r['fonte']})*" for r in grupos[g]]
        linhas.append("")
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as arquivo:
        arquivo.write("\n".join(linhas))
    return {g: len(itens) for g, itens in grupos.items()}


def main():
    limite = None
    if "--limite" in sys.argv:
        try:
            limite = int(sys.argv[sys.argv.index("--limite") + 1])
        except (IndexError, ValueError):
            print("Depois de --limite, escreva um número. Ex.: --limite 25")
            return
    noticias = carregar_json(CAMINHO_NOVAS, [])
    if not noticias:
        print("Nenhuma notícia em", CAMINHO_NOVAS, "- rode antes: python src/coletar_noticias.py")
        return
    ignorar = [f.lower() for f in carregar_json(CAMINHO_TERMOS, {}).get("fontes_ignoradas", [])]
    filtradas = [n for n in noticias if not any(f in (n["fonte"] or "").lower() for f in ignorar)]
    ignoradas = len(noticias) - len(filtradas)
    filtradas = filtradas[:limite]
    premissas = carregar_premissas()
    cache = carregar_json(CAMINHO_CACHE, {})
    print(f"Notícias: {len(noticias)} coletadas, {ignoradas} de fontes ignoradas, {len(filtradas)} para triagem")

    resultados, chamadas = triar(filtradas, premissas, cache)
    salvar_json(CAMINHO_SAIDA, resultados)
    caminho_relatorio = f"outputs/radar/relatorio_{date.today().isoformat()}.md"
    contagem = escrever_relatorio(resultados, ignoradas, premissas, caminho_relatorio)

    print(f"\nChamadas à API: {chamadas}")
    print("Resultado:", ", ".join(f"{g}: {q}" for g, q in contagem.items()))
    com_problema = sum(bool(r["problemas"]) for r in resultados)
    print(f"Respostas com problema na validação: {com_problema}")
    print(f"\nRelatório: {caminho_relatorio}  (no VS Code, abra e aperte Ctrl+Shift+V)")
    print("\nRelevância alta:")
    for r in resultados:
        if (r["triagem"] or {}).get("relevancia") == "alta":
            print(f"  - {r['titulo'][:100]} ({r['fonte']})")


if __name__ == "__main__":
    main()