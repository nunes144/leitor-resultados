"""Mostra as linhas de um PDF que contêm TODAS as palavras procuradas, com a página.

Não usa IA: só lê o texto do PDF e filtra as linhas. Quem interpreta é você.

Uso:
    python src/procurar_no_pdf.py <arquivo.pdf> <palavra> [outra palavra ...] [--contexto N]

--contexto N mostra também N linhas antes e N depois de cada linha encontrada,
para você ler a frase inteira (as frases do PDF costumam ocupar várias linhas).

Exemplos:
    python src/procurar_no_pdf.py data/entregas_4t25.pdf entreg 78
    python src/procurar_no_pdf.py data/embraer_3t26.pdf kc-390 --contexto 4
"""
import sys

from leitor_pdf import ler_paginas


def ler_argumentos(args):
    """Separa o arquivo, as palavras e o número de linhas de contexto."""
    contexto = 0
    if "--contexto" in args:
        i = args.index("--contexto")
        try:
            contexto = int(args[i + 1])
        except (IndexError, ValueError):
            raise SystemExit("Depois de --contexto, escreva um número. Ex.: --contexto 3")
        args = args[:i] + args[i + 2:]
    if len(args) < 2:
        raise SystemExit("Uso: python src/procurar_no_pdf.py <arquivo.pdf> <palavra> [outra palavra ...] [--contexto N]")
    return args[0], [p.lower() for p in args[1:]], contexto


def main():
    caminho, palavras, contexto = ler_argumentos(sys.argv[1:])
    try:
        textos = ler_paginas(caminho)
    except FileNotFoundError:
        print("Arquivo não encontrado:", caminho)
        return

    print(f"Arquivo: {caminho} ({len(textos)} páginas)")
    print(f"Procurando linhas com: {', '.join(palavras)}" + (f"  (contexto: {contexto} linhas)" if contexto else ""))
    achadas = 0
    for numero, texto in enumerate(textos, start=1):
        linhas = [l.strip() for l in texto.splitlines()]
        for i, linha in enumerate(linhas):
            if not all(p in linha.lower() for p in palavras):
                continue
            achadas += 1
            if not contexto:
                print(f"[página {numero}] {linha}")
                continue
            print(f"\n----- página {numero} -----")
            for j in range(max(0, i - contexto), min(len(linhas), i + contexto + 1)):
                marca = ">>" if j == i else "  "
                print(f"{marca} {linhas[j]}")
    print(f"\n{achadas} linha(s) encontrada(s).")
    if achadas == 0:
        print("Dica: tente menos palavras, ou só o começo delas (ex.: 'entreg' acha 'entregou' e 'entregas').")


if __name__ == "__main__":
    main()
