import pdfplumber

CAMINHO_PDF = "data/embraer_3t26.pdf"
PALAVRAS = ["EBITDA", "Receita", "Lucro líquido", "Carteira de pedidos"]


def ler_paginas(caminho):
    textos = []
    with pdfplumber.open(caminho) as pdf:
        for pagina in pdf.pages:
            texto = pagina.extract_text() or ""
            textos.append(texto)
    return textos


def paginas_com(textos, palavra):
    achadas = []
    for numero, texto in enumerate(textos, start=1):
        if palavra.lower() in texto.lower():
            achadas.append(numero)
    return achadas


textos = ler_paginas(CAMINHO_PDF)
print("Total de páginas:", len(textos))

for palavra in PALAVRAS:
    print(palavra, "->", paginas_com(textos, palavra))

with open("outputs/texto_extraido.txt", "w", encoding="utf-8") as arquivo:
    for numero, texto in enumerate(textos, start=1):
        arquivo.write(f"===== PÁGINA {numero} =====\n")
        arquivo.write(texto + "\n\n")

print("Texto salvo em outputs/texto_extraido.txt")
with pdfplumber.open(CAMINHO_PDF) as pdf:
    pagina = pdf.pages[9]          # posição 2 = página 3 do PDF
    tabelas = pagina.extract_tables()
    print("Tabelas encontradas:", len(tabelas))
    if tabelas:
        for linha in tabelas[0]:
            print(linha)