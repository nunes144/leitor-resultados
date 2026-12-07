"""Radar de notícias, etapa D: ler as notícias dos eventos de relevância alta e resumir.

Para cada evento de relevância alta (outputs/radar/eventos.json), baixa o texto de até 2 notícias,
preferindo fontes da lista FONTES_PREFERIDAS, e pede à IA um resumo com fatos, opiniões e premissas
afetadas. A IA tem que copiar o trecho do texto que sustenta cada fato; o código confere se o trecho
existe mesmo no texto. Fato sem trecho conferido aparece com aviso. A IA propõe; o analista decide.

Uso (com a chave GEMINI_API_KEY definida; rode antes o agrupar_eventos.py):
    python src/ler_eventos.py              (todos os eventos de relevância alta)
    python src/ler_eventos.py --limite 2   (só os 2 primeiros, para testar)

Saídas:
    outputs/radar/leitura.json            (resultado completo)
    outputs/radar/leitura_AAAA-MM-DD.md   (para ler; no VS Code: Ctrl+Shift+V)
    outputs/radar/cache_textos.json       (textos baixados: não baixa de novo)
    outputs/radar/cache_leitura.json      (respostas da IA: rodar de novo não gasta cota)
"""
import hashlib
import re
import sys
import time
from datetime import date

from google import genai
from google.genai import types

from extrator import MODELO, extrair_json
from testar_decodificador import decodificar
from testar_links import Paragrafos, abrir
from triagem import DIRECOES, carregar_json, carregar_premissas, salvar_json

CAMINHO_EVENTOS = "outputs/radar/eventos.json"
CAMINHO_SAIDA = "outputs/radar/leitura.json"
CAMINHO_TEXTOS = "outputs/radar/cache_textos.json"
CAMINHO_CACHE = "outputs/radar/cache_leitura.json"
VERSAO_PROMPT = "l1"
LEITURAS_POR_EVENTO = 2     # quantas notícias ler por evento
TENTATIVAS_POR_EVENTO = 5   # quantas notícias tentar baixar, no máximo, por evento
MIN_CARACTERES = 800        # menos que isso = paywall ou página que o leitor não entendeu
MAX_CARACTERES = 12000      # corta textos muito longos
PAUSA_SEGUNDOS = 5
# Fontes tentadas primeiro (basta um pedaço do nome). As outras vêm depois, na ordem do evento.
FONTES_PREFERIDAS = ["Reuters", "InfoMoney", "AEROIN", "Poder Aéreo", "FlightGlobal", "Aviation Week",
                     "Janes", "Leeham", "AeroTime", "Simple Flying", "Defesa Aérea", "DefesaNet",
                     "Exame", "G1", "CNN Brasil", "Valor", "Estadão", "Folha"]

INSTRUCOES = """Você lê notícias para um analista de ações que acompanha a Embraer. Você recebe a descrição
de um evento, a lista de premissas do modelo financeiro do analista e o texto de 1 ou 2 notícias sobre o
evento, numeradas. Os textos foram copiados das páginas e podem ter lixo (menus, rodapés, avisos): ignore-o.
Use SOMENTE o que está nos textos. Responda SOMENTE com JSON válido.

Devolva:
- "resumo": 2 a 3 frases em português com o essencial do evento.
- "fatos": até 6 itens {"fato": "...", "fonte": 1, "trecho": "..."}.
    Fato = algo que aconteceu ou foi anunciado oficialmente (contrato assinado, valor, quantidade,
    data, decisão de governo). "fato" é uma frase em português. "fonte" é o número do texto.
    "trecho" é uma cópia LITERAL de um pedaço curto do texto (até 30 palavras), no idioma original,
    sem reticências e sem mudar nenhuma palavra, que sustenta o fato.
- "opinioes": até 4 itens {"opiniao": "...", "quem": "...", "fonte": 1, "trecho": "..."}.
    Opinião = estimativa, previsão ou avaliação de alguém (analista, executivo, jornalista, governo).
    "quem" é quem disse. "trecho" segue a mesma regra dos fatos.
- "premissas": até 3 itens {"chave": "...", "direcao": "sobe|desce|incerto", "porque": "..."},
    só com chaves da lista, com a direção provável do efeito na PROJEÇÃO e uma frase de explicação.
- "divergencias": se os textos se contradizem, ou não confirmam o evento descrito, explique. Senão, "".
- "conferir": que fonte primária confirmaria os fatos principais.

Forma da resposta: {"resumo": "...", "fatos": [...], "opinioes": [...], "premissas": [...], "divergencias": "", "conferir": "..."}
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


def prioridade(noticia):
    fonte = (noticia["fonte"] or "").lower()
    for i, preferida in enumerate(FONTES_PREFERIDAS):
        if preferida.lower() in fonte:
            return i
    return len(FONTES_PREFERIDAS)


def baixar_texto(noticia, cache_textos):
    """Decodifica o link do Google News, baixa a página e devolve {"url", "texto"}. Usa o cache."""
    if noticia["link"] in cache_textos:
        return cache_textos[noticia["link"]]
    try:
        url = decodificar(noticia["link"])
        _, _, html = abrir(url)
    except Exception as erro:
        return {"url": None, "texto": "", "erro": str(erro)[:200]}
    leitor = Paragrafos()
    leitor.feed(html)
    resultado = {"url": url, "texto": " ".join(leitor.textos)[:MAX_CARACTERES]}
    cache_textos[noticia["link"]] = resultado
    salvar_json(CAMINHO_TEXTOS, cache_textos)
    return resultado


def escolher_e_baixar(evento, cache_textos):
    """Tenta as notícias do evento (fontes preferidas primeiro) até ler LEITURAS_POR_EVENTO delas."""
    lidas, falhas = [], []
    for n in sorted(evento["noticias"], key=prioridade)[:TENTATIVAS_POR_EVENTO]:
        if len(lidas) >= LEITURAS_POR_EVENTO:
            break
        r = baixar_texto(n, cache_textos)
        if len(r["texto"]) >= MIN_CARACTERES:
            lidas.append({"titulo": n["titulo"], "fonte": n["fonte"], "url": r["url"], "texto": r["texto"]})
        else:
            motivo = r.get("erro") or f"só {len(r['texto'])} caracteres (paywall?)"
            falhas.append(f"{n['fonte']}: {motivo}")
    return lidas, falhas


def normalizar(texto):
    for de, para in [("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"), ("–", "-"), ("—", "-"), ("\u00a0", " ")]:
        texto = texto.replace(de, para)
    return " ".join(texto.lower().split())


def trecho_confere(trecho, texto):
    """True se o trecho (ou cada pedaço dele, se a IA usou reticências) está no texto."""
    if not isinstance(trecho, str):
        return False
    pedacos = [normalizar(p).strip(" .,;:\"'") for p in re.split(r"\.\.\.|…", trecho)]
    pedacos = [p for p in pedacos if len(p) >= 3]
    alvo = normalizar(texto)
    return bool(pedacos) and all(p in alvo for p in pedacos)


def validar_leitura(resposta, lidas, premissas):
    """Marca cada fato e opinião como verificado (trecho achado no texto) ou não; confere premissas."""
    problemas = []

    def conferir_itens(itens):
        conferidos = []
        for item in itens if isinstance(itens, list) else []:
            if not isinstance(item, dict):
                continue
            fonte = item.get("fonte")
            ok_fonte = isinstance(fonte, int) and 1 <= fonte <= len(lidas)
            item["verificado"] = ok_fonte and trecho_confere(item.get("trecho"), lidas[fonte - 1]["texto"])
            conferidos.append(item)
        return conferidos

    fatos = conferir_itens(resposta.get("fatos"))
    opinioes = conferir_itens(resposta.get("opinioes"))
    validas = []
    for p in resposta.get("premissas") if isinstance(resposta.get("premissas"), list) else []:
        if not isinstance(p, dict) or p.get("chave") not in premissas:
            problemas.append(f"premissa inexistente: {p}")
        elif p.get("direcao") not in DIRECOES:
            problemas.append(f"direção inválida em {p.get('chave')}: '{p.get('direcao')}'")
        else:
            validas.append(p)
    return {"resumo": resposta.get("resumo", ""), "fatos": fatos, "opinioes": opinioes,
            "premissas": validas[:3], "divergencias": resposta.get("divergencias", ""),
            "conferir": resposta.get("conferir", ""), "problemas": problemas}


def montar_pedido(evento, lidas, premissas):
    lista_premissas = "\n".join(f"- {k}: {v}" for k, v in premissas.items())
    textos = "\n\n".join(f"Texto [{i}] ({n['fonte']}): {n['titulo']}\n{n['texto']}"
                         for i, n in enumerate(lidas, start=1))
    return f"Evento: {evento['resumo']}\n\nPremissas do modelo:\n{lista_premissas}\n\n{textos}"


def escrever_relatorio(resultados, premissas, caminho):
    nomes = {k: v.split(";")[0] for k, v in premissas.items()}
    setas = {"sobe": "↑", "desce": "↓", "incerto": "?"}
    lidos = [r for r in resultados if r["leitura"]]
    linhas = [f"# Leitura dos eventos de relevância alta: {date.today().isoformat()}", "",
              f"{len(lidos)} de {len(resultados)} eventos lidos. Resumos feitos por IA a partir do texto das notícias.",
              "✓ = o código achou o trecho citado no texto da notícia. ⚠️ = não achou: confira antes de usar.",
              "Mesmo com ✓, a notícia não é fonte primária: confira o fato na fonte indicada.", ""]
    for r in resultados:
        ev, lei = r["evento"], r["leitura"]
        linhas += [f"## {ev['resumo']}", ""]
        if not lei:
            linhas += [f"*Não consegui ler nenhuma notícia deste evento ({len(ev['noticias'])} no total).*", ""]
            linhas += [f"- {f}" for f in r["falhas"]] + [""]
            continue
        fontes = ", ".join(f"[{n['fonte']}]({n['url']})" for n in r["lidas"])
        linhas += [f"*{len(ev['noticias'])} notícia(s) no evento · lidas: {fontes}*", "", lei["resumo"], "", "**Fatos**"]
        for f in lei["fatos"]:
            marca = "✓" if f["verificado"] else "⚠️"
            linhas.append(f"- {marca} {f.get('fato', '')}  \n  > \"{f.get('trecho', '')}\" *(texto {f.get('fonte')})*")
        if not lei["fatos"]:
            linhas.append("- —")
        linhas += ["", "**Opiniões**"]
        for o in lei["opinioes"]:
            marca = "✓" if o["verificado"] else "⚠️"
            linhas.append(f"- {marca} **{o.get('quem', '?')}:** {o.get('opiniao', '')}")
        if not lei["opinioes"]:
            linhas.append("- —")
        linhas += ["", "**Premissas**"]
        for p in lei["premissas"]:
            linhas.append(f"- {setas[p['direcao']]} {nomes.get(p['chave'], p['chave'])}: {p.get('porque', '')}")
        if not lei["premissas"]:
            linhas.append("- —")
        linhas.append("")
        if lei["divergencias"]:
            linhas += [f"**Divergências:** {lei['divergencias']}", ""]
        linhas += [f"**Conferir em:** {lei['conferir'] or '—'}", ""]
        if lei["problemas"]:
            linhas += [f"⚠️ **Validação:** {'; '.join(lei['problemas'])}", ""]
    with open(caminho, "w", encoding="utf-8") as arquivo:
        arquivo.write("\n".join(linhas))


def main(chamar=chamar_modelo):
    limite = None
    if "--limite" in sys.argv:
        try:
            limite = int(sys.argv[sys.argv.index("--limite") + 1])
        except (IndexError, ValueError):
            print("Depois de --limite, escreva um número. Ex.: --limite 2")
            return
    eventos = [e for e in carregar_json(CAMINHO_EVENTOS, []) if e["relevancia"] == "alta"][:limite]
    if not eventos:
        print("Nenhum evento de relevância alta em", CAMINHO_EVENTOS, "- rode antes: python src/agrupar_eventos.py")
        return
    premissas = carregar_premissas()
    cache_textos = carregar_json(CAMINHO_TEXTOS, {})
    cache = carregar_json(CAMINHO_CACHE, {})
    resultados, chamadas = [], 0
    for i, evento in enumerate(eventos, start=1):
        print(f"[{i}/{len(eventos)}] {evento['resumo'][:90]}")
        lidas, falhas = escolher_e_baixar(evento, cache_textos)
        print(f"    notícias lidas: {len(lidas)}" + (f"  (falhas: {len(falhas)})" if falhas else ""))
        leitura = None
        if lidas:
            chave = hashlib.sha1((VERSAO_PROMPT + "|" + evento["resumo"] + "|" +
                                  "|".join(n["url"] for n in lidas)).encode("utf-8")).hexdigest()[:16]
            if chave not in cache:
                if chamadas:
                    time.sleep(PAUSA_SEGUNDOS)
                chamadas += 1
                try:
                    texto = chamar(montar_pedido(evento, lidas, premissas))
                    extrair_json(texto)
                    cache[chave] = texto
                    salvar_json(CAMINHO_CACHE, cache)
                except Exception as erro:
                    print(f"    erro na IA ({erro}); este evento fica para a próxima execução")
            if chave in cache:
                leitura = validar_leitura(extrair_json(cache[chave]), lidas, premissas)
                ok = sum(f["verificado"] for f in leitura["fatos"])
                print(f"    fatos: {len(leitura['fatos'])} ({ok} com trecho conferido)")
        resultados.append({"evento": evento, "lidas": [{k: n[k] for k in ("titulo", "fonte", "url")} for n in lidas],
                           "falhas": falhas, "leitura": leitura})
    salvar_json(CAMINHO_SAIDA, resultados)
    caminho_relatorio = f"outputs/radar/leitura_{date.today().isoformat()}.md"
    escrever_relatorio(resultados, premissas, caminho_relatorio)
    fatos = [f for r in resultados if r["leitura"] for f in r["leitura"]["fatos"]]
    print(f"\nChamadas à API: {chamadas}")
    print(f"Eventos lidos: {sum(bool(r['leitura']) for r in resultados)} de {len(resultados)}")
    print(f"Fatos com trecho conferido: {sum(f['verificado'] for f in fatos)} de {len(fatos)}")
    print(f"\nRelatório: {caminho_relatorio}  (no VS Code, abra e aperte Ctrl+Shift+V)")


if __name__ == "__main__":
    main()