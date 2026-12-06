import pdfplumber


def ler_paginas(caminho):
    textos = []
    with pdfplumber.open(caminho) as pdf:
        for pagina in pdf.pages:
            textos.append(pagina.extract_text() or "")
    return textos


def paginas_com(textos, palavra):
    achadas = []
    for numero, texto in enumerate(textos, start=1):
        if palavra.lower() in texto.lower():
            achadas.append(numero)
    return achadas