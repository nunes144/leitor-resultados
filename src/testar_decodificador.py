"""Teste 2: decodificar os links do Google News e abrir a notícia original.

Sem IA e sem custo. Usa o pacote googlenewsdecoder (não oficial) para descobrir o endereço
original de cada notícia e depois tenta baixar o texto dela.

Uso (instale antes: pip install googlenewsdecoder):
    python src/testar_decodificador.py
"""
import json
import sys
from urllib.parse import urlparse

from testar_links import CAMINHO_EVENTOS, QUANTOS, Paragrafos, abrir

try:
    from googlenewsdecoder import gnewsdecoder
except ImportError:
    sys.exit("Instale antes: pip install googlenewsdecoder")


def decodificar(link):
    resultado = gnewsdecoder(link, interval=1)
    if resultado.get("success", resultado.get("status")):
        return resultado["decoded_url"]
    raise ValueError(resultado.get("message", "falha sem mensagem"))


def main():
    try:
        with open(CAMINHO_EVENTOS, encoding="utf-8") as arquivo:
            eventos = json.load(arquivo)
    except FileNotFoundError:
        print("Não achei", CAMINHO_EVENTOS, "- rode antes: python src/agrupar_eventos.py")
        return
    escolhidas = [e["noticias"][0] for e in eventos if e["relevancia"] == "alta"][:QUANTOS]
    decodificados = 0
    com_texto = 0
    for i, n in enumerate(escolhidas, start=1):
        print(f"\n[{i}] {n['titulo'][:90]} ({n['fonte']})")
        try:
            url_original = decodificar(n["link"])
        except Exception as erro:
            print(f"    não consegui decodificar: {erro}")
            continue
        decodificados += 1
        print(f"    endereço original: {url_original[:110]}")
        try:
            url_final, status, html = abrir(url_original)
        except Exception as erro:
            print(f"    decodificou, mas não consegui abrir: {erro}")
            continue
        leitor = Paragrafos()
        leitor.feed(html)
        texto = " ".join(leitor.textos)
        print(f"    foi parar em: {urlparse(url_final).netloc}  (status {status})")
        print(f"    texto em parágrafos: {len(texto)} caracteres")
        print(f"    começo: {texto[:150]}")
        if len(texto) > 500:
            com_texto += 1
    print(f"\nDecodificados: {decodificados} de {len(escolhidas)}")
    print(f"Abertos com texto de notícia: {com_texto} de {len(escolhidas)}")


if __name__ == "__main__":
    main()
    