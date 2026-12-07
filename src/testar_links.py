"""Teste: os links do Google News abrem a notícia original num script Python?

Sem IA e sem custo. Pega uma notícia de cada um dos primeiros eventos de relevância alta,
tenta abrir o link e mostra aonde ele levou e quanto texto de notícia veio.

Uso (rode antes o agrupar_eventos.py):
    python src/testar_links.py
"""
import json
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urlparse

CAMINHO_EVENTOS = "outputs/radar/eventos.json"
QUANTOS = 5


class Paragrafos(HTMLParser):
    """Junta o texto que está dentro de <p> (onde fica o corpo da notícia) e o <title> da página."""

    def __init__(self):
        super().__init__()
        self.dentro_p = 0
        self.no_titulo = False
        self.textos = []
        self.titulo = ""

    def handle_starttag(self, tag, attrs):
        if tag == "p":
            self.dentro_p += 1
        elif tag == "title":
            self.no_titulo = True

    def handle_endtag(self, tag):
        if tag == "p" and self.dentro_p:
            self.dentro_p -= 1
        elif tag == "title":
            self.no_titulo = False

    def handle_data(self, data):
        if self.dentro_p and data.strip():
            self.textos.append(data.strip())
        elif self.no_titulo:
            self.titulo += data.strip()


def abrir(url):
    pedido = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(pedido, timeout=20) as resposta:
        return resposta.geturl(), resposta.status, resposta.read().decode("utf-8", errors="replace")


def main():
    try:
        with open(CAMINHO_EVENTOS, encoding="utf-8") as arquivo:
            eventos = json.load(arquivo)
    except FileNotFoundError:
        print("Não achei", CAMINHO_EVENTOS, "- rode antes: python src/agrupar_eventos.py")
        return
    escolhidas = [e["noticias"][0] for e in eventos if e["relevancia"] == "alta"][:QUANTOS]
    funcionou = 0
    for i, n in enumerate(escolhidas, start=1):
        print(f"\n[{i}] {n['titulo'][:90]} ({n['fonte']})")
        try:
            url_final, status, html = abrir(n["link"])
        except Exception as erro:
            print(f"    erro ao abrir: {erro}")
            continue
        leitor = Paragrafos()
        leitor.feed(html)
        texto = " ".join(leitor.textos)
        dominio = urlparse(url_final).netloc
        print(f"    foi parar em: {dominio}  (status {status})")
        print(f"    título da página: {leitor.titulo[:90]}")
        print(f"    texto em parágrafos: {len(texto)} caracteres")
        print(f"    começo: {texto[:150]}")
        if "news.google.com" not in dominio and len(texto) > 500:
            funcionou += 1
    print(f"\nLinks que abriram a notícia original com texto: {funcionou} de {len(escolhidas)}")


if __name__ == "__main__":
    main()
    