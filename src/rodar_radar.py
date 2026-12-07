"""Roda o radar de notícias inteiro com um comando.

Etapas: coleta -> triagem -> agrupamento por evento -> leitura com trechos conferidos -> rascunhos de evidência.
A coleta guarda as notícias já vistas, então cada execução trabalha só com as notícias novas.

Uso (com a chave GEMINI_API_KEY definida):
    python src/rodar_radar.py
"""
import json
import os
import subprocess
import sys

PASTA = os.path.dirname(os.path.abspath(__file__))
CAMINHO_NOVAS = "outputs/radar/noticias_novas.json"
ETAPAS = [("Coleta", "coletar_noticias.py"),
          ("Triagem", "triagem.py"),
          ("Agrupamento por evento", "agrupar_eventos.py"),
          ("Leitura dos eventos de relevância alta", "ler_eventos.py"),
          ("Rascunhos de evidência", "sugerir_evidencias.py")]


def main():
    if not os.environ.get("GEMINI_API_KEY"):
        print('Defina a chave antes:  $env:GEMINI_API_KEY = Read-Host "Cole sua chave"')
        return
    for i, (nome, script) in enumerate(ETAPAS, start=1):
        print(f"\n{'=' * 70}\nEtapa {i} de {len(ETAPAS)}: {nome}\n{'=' * 70}")
        resultado = subprocess.run([sys.executable, os.path.join(PASTA, script)])
        if resultado.returncode != 0:
            print(f"\nA etapa '{nome}' terminou com erro. Parei aqui.")
            return
        if script == "coletar_noticias.py":
            with open(CAMINHO_NOVAS, encoding="utf-8") as arquivo:
                if not json.load(arquivo):
                    print("\nNenhuma notícia nova desde a última execução. Nada mais a fazer.")
                    return
    print(f"\n{'=' * 70}\nRadar concluído. Para ler (no VS Code, Ctrl+Shift+V):")
    print("  outputs/radar/eventos_<data>.md   (eventos agrupados)")
    print("  outputs/radar/leitura_<data>.md   (resumos com trechos conferidos)")
    print("  evidencias/rascunhos.json         (rascunhos para conferir e mover para evidencias.json)")


if __name__ == "__main__":
    main()