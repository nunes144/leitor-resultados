"""Radar de notícias, etapa A: coleta.

Busca no Google News (formato RSS) cada termo de radar/termos.json, junta os resultados,
remove repetidas e as já coletadas antes, e salva as novas para a triagem com IA.
Não usa IA.

Uso:
    python src/coletar_noticias.py            (só as notícias novas)
    python src/coletar_noticias.py --tudo     (ignora a memória do que já foi coletado)
"""
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

CAMINHO_TERMOS = "radar/termos.json"
PASTA_SAIDA = "outputs/radar"
CAMINHO_NOVAS = os.path.join(PASTA_SAIDA, "noticias_novas.json")
CAMINHO_VISTAS = os.path.join(PASTA_SAIDA, "vistas.json")
PAUSA_SEGUNDOS = 1  # entre buscas, para não sobrecarregar o Google News
IDIOMAS = {  # parâmetros do Google News para cada idioma
    "pt": {"hl": "pt-BR", "gl": "BR", "ceid": "BR:pt-419"},
    "en": {"hl": "en-US", "gl": "US", "ceid": "US:en"},
}


def montar_url(termo, idioma, dias):
    parametros = dict(IDIOMAS[idioma])
    parametros["q"] = f"{termo} when:{dias}d"  # 'when:14d' = últimos 14 dias
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(parametros)


def baixar(url):
    pedido = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (radar-noticias; projeto de estudo)"})
    with urllib.request.urlopen(pedido, timeout=20) as resposta:
        return resposta.read()


def limpar_html(texto):
    sem_tags = re.sub(r"<[^>]+>", " ", texto or "")
    return " ".join(html.unescape(sem_tags).split())


def ler_rss(conteudo, termo, idioma):
    """Transforma o RSS em uma lista de notícias (dicionários)."""
    raiz = ET.fromstring(conteudo)
    noticias = []
    for item in raiz.iter("item"):
        titulo = (item.findtext("title") or "").strip()
        fonte_el = item.find("source")
        fonte = (fonte_el.text or "").strip() if fonte_el is not None else ""
        # o Google News põe " - Fonte" no fim do título; tiramos para comparar repetidas
        if fonte and titulo.endswith(" - " + fonte):
            titulo = titulo[: -len(" - " + fonte)].strip()
        try:
            data = parsedate_to_datetime(item.findtext("pubDate")).astimezone(timezone.utc)
        except (TypeError, ValueError):
            data = None
        noticias.append({
            "titulo": titulo,
            "fonte": fonte,
            "data": data.isoformat() if data else None,
            "link": (item.findtext("link") or "").strip(),
            "resumo": limpar_html(item.findtext("description")),
            "termo": termo,
            "idioma": idioma,
        })
    return noticias


def identificador(noticia):
    """Mesma notícia = mesmo título (ignorando maiúsculas, pontuação e espaços)."""
    base = re.sub(r"[^a-z0-9à-ú]+", " ", noticia["titulo"].lower()).strip()
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:12]


def carregar_json(caminho, padrao):
    if not os.path.exists(caminho):
        return padrao
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def salvar_json(caminho, dados):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=2)


def coletar(config, vistas, ignorar_vistas=False, baixar_fn=baixar):
    """Roda todas as buscas. Devolve (notícias novas, contagem por busca)."""
    dias = config.get("dias", 14)
    limite = datetime.now(timezone.utc) - timedelta(days=dias)
    novas, ids_rodada, contagem = [], set(), []
    for i, busca in enumerate(config["buscas"]):
        termo, idioma = busca["termo"], busca.get("idioma", "pt")
        if idioma not in IDIOMAS:
            contagem.append((termo, idioma, f"idioma desconhecido: {idioma}"))
            continue
        if i:
            time.sleep(PAUSA_SEGUNDOS)
        try:
            lidas = ler_rss(baixar_fn(montar_url(termo, idioma, dias)), termo, idioma)
        except Exception as erro:
            contagem.append((termo, idioma, f"erro: {erro}"))
            continue
        adicionadas = 0
        for n in lidas:
            if n["data"] and datetime.fromisoformat(n["data"]) < limite:
                continue
            n["id"] = identificador(n)
            if n["id"] in ids_rodada or (n["id"] in vistas and not ignorar_vistas):
                continue
            ids_rodada.add(n["id"])
            novas.append(n)
            adicionadas += 1
        contagem.append((termo, idioma, f"{len(lidas)} encontradas, {adicionadas} novas"))
    novas.sort(key=lambda n: n["data"] or "", reverse=True)
    return novas, contagem


def main():
    ignorar_vistas = "--tudo" in sys.argv
    config = carregar_json(CAMINHO_TERMOS, None)
    if not config:
        print("Não achei", CAMINHO_TERMOS)
        return
    vistas = carregar_json(CAMINHO_VISTAS, {})
    novas, contagem = coletar(config, vistas, ignorar_vistas)

    print(f"Buscas (últimos {config.get('dias', 14)} dias):")
    for termo, idioma, resultado in contagem:
        print(f"  [{idioma}] {termo:<28} {resultado}")
    salvar_json(CAMINHO_NOVAS, novas)
    agora = datetime.now(timezone.utc).isoformat()
    for n in novas:
        vistas[n["id"]] = agora
    salvar_json(CAMINHO_VISTAS, vistas)

    print(f"\nNotícias novas: {len(novas)}  (salvas em {CAMINHO_NOVAS})")
    for n in novas[:10]:
        print(f"  {(n['data'] or '')[:10]}  {n['fonte'][:20]:<20}  {n['titulo'][:90]}")
    if len(novas) > 10:
        print(f"  ... e mais {len(novas) - 10}")


if __name__ == "__main__":
    main()