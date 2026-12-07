"""Radar de notícias, etapa C: agrupar as notícias que contam o mesmo evento.

Muitas manchetes contam o mesmo fato (ex.: dezenas de notícias sobre a mesma tarifa).
Este script pega as notícias de relevância alta e média da triagem e pede à IA que as agrupe
por evento, reavaliando a relevância com um critério mais rígido. O código confere que cada
notícia caiu em exatamente um evento: as esquecidas pela IA voltam como eventos separados, com aviso.

Uso (com a chave GEMINI_API_KEY definida; rode antes a triagem):
    python src/agrupar_eventos.py

Saídas:
    outputs/radar/eventos.json            (resultado completo)
    outputs/radar/eventos_AAAA-MM-DD.md   (para ler; no VS Code: Ctrl+Shift+V)
    outputs/radar/cache_eventos.json      (rodar de novo com as mesmas notícias não gasta cota)
"""
import hashlib
from datetime import date

from google import genai
from google.genai import types

from extrator import MODELO, extrair_json
from triagem import CAMINHO_SAIDA as CAMINHO_TRIAGEM
from triagem import DIRECOES, carregar_json, carregar_premissas, salvar_json

CAMINHO_EVENTOS = "outputs/radar/eventos.json"
CAMINHO_CACHE = "outputs/radar/cache_eventos.json"
VERSAO_PROMPT = "g2"
RELEVANCIAS = ["alta", "media"]

INSTRUCOES = """Você ajuda um analista de ações que acompanha a Embraer. Você recebe a lista de premissas
do modelo financeiro dele e uma lista numerada de notícias já triadas (título, fonte e data).
Muitas notícias contam o MESMO evento. Agrupe-as. Responda SOMENTE com JSON válido.

Mesmo evento = mesmo fato. Exemplo: a proposta de uma tarifa, a reação da empresa a ela, a queda das
ações por causa dela e a resposta do governo formam UM evento. Fatos diferentes sobre o mesmo tema
(ex.: contratos com dois países diferentes) são eventos diferentes, MESMO que pareçam parte de uma
tendência: cada país, cliente ou contrato é um evento separado (ex.: compra do KC-390 por Portugal e
compra pela Grécia = dois eventos). Antes de responder, confira que TODOS os números de notícia aparecem.

Para cada evento, devolva:
- "resumo": uma frase em português descrevendo o fato. Não invente nada além do que os títulos dizem.
  Se os títulos se contradizem ou exageram, descreva o que a maioria diz e avise.
- "noticias": lista com os números das notícias do evento. Cada número deve aparecer em exatamente um evento.
- "relevancia":
    "alta" = SOMENTE se o evento traz um fato novo que pode mudar um número projetado: pedido ou
             contrato novo, cancelamento, tarifa, meta ou guidance da empresa, ritmo de entregas ou
             de produção, problema de fornecedor, cliente importante em dificuldade;
    "media" = o resto: reação das ações, opiniões e estimativas de analistas, entrega de avião já
              contratado, acordos pequenos de serviços, contexto do setor.
- "premissas": lista com até 3 itens {"chave": "...", "direcao": "sobe|desce|incerto"}, só com chaves
  da lista, com a direção provável do efeito na PROJEÇÃO.
- "conferir": que fonte primária confirmaria o fato.

Forma da resposta: {"eventos": [{"resumo": "...", "noticias": [1, 4], "relevancia": "...", "premissas": [...], "conferir": "..."}, ...]}
"""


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


def montar_pedido(noticias, premissas):
    lista_premissas = "\n".join(f"- {k}: {v}" for k, v in premissas.items())
    lista_noticias = "\n".join(
        f"[{i}] {n['titulo']} (fonte: {n['fonte'] or '?'}; data: {(n['data'] or '?')[:10]})"
        for i, n in enumerate(noticias, start=1))
    return f"Premissas do modelo:\n{lista_premissas}\n\nNotícias:\n{lista_noticias}"


def validar_eventos(eventos_ia, noticias, premissas):
    """Confere a resposta da IA e devolve a lista final de eventos.

    Cada notícia termina em exatamente um evento: números repetidos ficam só no primeiro evento,
    números inexistentes são descartados e notícias esquecidas viram eventos separados (com aviso).
    """
    total = len(noticias)
    ja_usadas = set()
    eventos = []
    for ev in eventos_ia:
        if not isinstance(ev, dict):
            continue
        problemas = []
        numeros = []
        for x in ev.get("noticias") or []:
            if not isinstance(x, int) or not 1 <= x <= total:
                problemas.append(f"número de notícia inválido: {x}")
            elif x in ja_usadas:
                problemas.append(f"notícia {x} já estava em outro evento")
            else:
                numeros.append(x)
                ja_usadas.add(x)
        if not numeros:
            continue
        relevancia = ev.get("relevancia")
        if relevancia not in RELEVANCIAS:
            problemas.append(f"relevância inválida: '{relevancia}'")
            relevancia = "media"
        lista = ev.get("premissas") if isinstance(ev.get("premissas"), list) else []
        if len(lista) > 3:
            problemas.append("mais de 3 premissas")
        validas = []
        for p in lista:
            if not isinstance(p, dict) or p.get("chave") not in premissas:
                problemas.append(f"premissa inexistente: {p}")
            elif p.get("direcao") not in DIRECOES:
                problemas.append(f"direção inválida em {p.get('chave')}: '{p.get('direcao')}'")
            else:
                validas.append(p)
        eventos.append({"resumo": ev.get("resumo") or noticias[numeros[0] - 1]["titulo"],
                        "relevancia": relevancia, "premissas": validas,
                        "conferir": ev.get("conferir", ""),
                        "noticias": [noticias[x - 1] for x in numeros], "problemas": problemas})
    for x in range(1, total + 1):
        if x not in ja_usadas:
            n = noticias[x - 1]
            t = n["triagem"]
            eventos.append({"resumo": n["titulo"], "relevancia": t["relevancia"],
                            "premissas": t.get("premissas", []), "conferir": t.get("conferir", ""),
                            "noticias": [n], "problemas": ["a IA não colocou esta notícia em nenhum evento"]})
    ordem = {r: i for i, r in enumerate(RELEVANCIAS)}
    eventos.sort(key=lambda e: (ordem[e["relevancia"]], -len(e["noticias"])))
    return eventos


def escrever_relatorio(eventos, total_noticias, premissas, caminho):
    nomes = {k: v.split(";")[0] for k, v in premissas.items()}
    setas = {"sobe": "↑", "desce": "↓", "incerto": "?"}
    linhas = [f"# Radar de eventos da Embraer: {date.today().isoformat()}", "",
              f"{total_noticias} notícias de relevância alta e média agrupadas em {len(eventos)} eventos.",
              "Agrupamento e relevância feitos por IA a partir dos TÍTULOS. É uma sugestão: confira cada fato na fonte primária.", ""]
    titulos = {"alta": "Alta: pode mudar premissas", "media": "Média: contexto útil"}
    for g in RELEVANCIAS:
        grupo = [e for e in eventos if e["relevancia"] == g]
        linhas += [f"## {titulos[g]} ({len(grupo)} eventos)", ""]
        for e in grupo:
            fontes = list(dict.fromkeys(n["fonte"] or "?" for n in e["noticias"]))
            prem = ", ".join(f"{setas.get(p['direcao'], '?')} {nomes.get(p['chave'], p['chave'])}"
                             for p in e["premissas"]) or "—"
            linhas += [f"### {e['resumo']}",
                       f"**{len(e['noticias'])} notícia(s)** · fontes: {', '.join(fontes[:5])}"
                       + (f" e mais {len(fontes) - 5}" if len(fontes) > 5 else ""), "",
                       f"- **Premissas:** {prem}",
                       f"- **Conferir em:** {e['conferir'] or '—'}"]
            if e["problemas"]:
                linhas.append(f"- ⚠️ **Validação:** {'; '.join(e['problemas'])}")
            linhas.append("- **Manchetes:**")
            for n in e["noticias"][:5]:
                linhas.append(f"    - [{n['titulo']}]({n['link']}) *({n['fonte']})*")
            if len(e["noticias"]) > 5:
                linhas.append(f"    - ... e mais {len(e['noticias']) - 5} (lista completa em eventos.json)")
            linhas.append("")
    with open(caminho, "w", encoding="utf-8") as arquivo:
        arquivo.write("\n".join(linhas))


def main():
    triagem = carregar_json(CAMINHO_TRIAGEM, [])
    if not triagem:
        print("Nenhuma triagem em", CAMINHO_TRIAGEM, "- rode antes: python src/triagem.py")
        return
    ordem = {r: i for i, r in enumerate(RELEVANCIAS)}
    noticias = [n for n in triagem if (n.get("triagem") or {}).get("relevancia") in RELEVANCIAS
                and not n.get("problemas")]
    noticias.sort(key=lambda n: ordem[n["triagem"]["relevancia"]])
    premissas = carregar_premissas()
    print(f"Notícias de relevância alta e média: {len(noticias)}")

    chave = hashlib.sha1((VERSAO_PROMPT + "|" + "|".join(n["id"] for n in noticias)).encode("utf-8")).hexdigest()[:16]
    cache = carregar_json(CAMINHO_CACHE, {})
    if chave in cache:
        print("Resposta já estava no cache: 0 chamadas à API")
        texto = cache[chave]
    else:
        print("Pedindo o agrupamento à IA (1 chamada; pode levar até 1 minuto)...")
        try:
            texto = chamar_modelo(montar_pedido(noticias, premissas))
            extrair_json(texto)
        except Exception as erro:
            print(f"Erro na chamada ou resposta ilegível: {erro}")
            return
        cache[chave] = texto
        salvar_json(CAMINHO_CACHE, cache)

    eventos = validar_eventos(extrair_json(texto).get("eventos", []), noticias, premissas)
    salvar_json(CAMINHO_EVENTOS, eventos)
    caminho_relatorio = f"outputs/radar/eventos_{date.today().isoformat()}.md"
    escrever_relatorio(eventos, len(noticias), premissas, caminho_relatorio)

    altas = [e for e in eventos if e["relevancia"] == "alta"]
    print(f"\n{len(noticias)} notícias -> {len(eventos)} eventos "
          f"(alta: {len(altas)}, média: {len(eventos) - len(altas)})")
    print(f"Eventos com aviso de validação: {sum(bool(e['problemas']) for e in eventos)}")
    print(f"\nRelatório: {caminho_relatorio}  (no VS Code, abra e aperte Ctrl+Shift+V)")
    print("\nEventos de relevância alta (número de notícias):")
    for e in altas:
        aviso = "[aviso] " if e["problemas"] else ""
        print(f"  [{len(e['noticias']):>2}] {aviso}{e['resumo'][:110]}")


if __name__ == "__main__":
    main()