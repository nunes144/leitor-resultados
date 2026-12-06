"""Mostra as linhas de um PDF que contêm TODAS as palavras procuradas, com a página.

Não usa IA: só lê o texto do PDF e filtra as linhas. Quem interpreta é você.

Uso:
    python src/procurar_no_pdf.py <arquivo.pdf> <palavra> [outra palavra ...]

Exemplos:
    python src/procurar_no_pdf.py data/entregas_4t25.pdf 2025
    python src/procurar_no_pdf.py data/entregas_4t25.pdf entreg 78
"""
import sys

from leitor_pdf import ler_paginas


def main():
    if len(sys.argv) < 3:
        print("Uso: python src/procurar_no_pdf.py <arquivo.pdf> <palavra> [outra palavra ...]")
        return
    caminho = sys.argv[1]
    palavras = [p.lower() for p in sys.argv[2:]]
    try:
        textos = ler_paginas(caminho)
    except FileNotFoundError:
        print("Arquivo não encontrado:", caminho)
        return

    print(f"Arquivo: {caminho} ({len(textos)} páginas)")
    print(f"Procurando linhas com: {', '.join(palavras)}\n")
    achadas = 0
    for numero, texto in enumerate(textos, start=1):
        for linha in texto.splitlines():
            if all(p in linha.lower() for p in palavras):
                print(f"[página {numero}] {linha.strip()}")
                achadas += 1
    print(f"\n{achadas} linha(s) encontrada(s).")
    if achadas == 0:
        print("Dica: tente menos palavras, ou só o começo delas (ex.: 'entreg' acha 'entregou' e 'entregas').")


if __name__ == "__main__":
    main()
