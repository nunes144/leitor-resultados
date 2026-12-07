"""Ponte entre o radar e o modelo: transforma a leitura dos eventos em rascunhos de evidência.

Lê outputs/radar/leitura.json e, para cada evento lido que tem premissa sugerida e pelo menos um
trecho conferido (✓), cria um rascunho por premissa, no mesmo formato de evidencias/evidencias.json.
Os rascunhos vão para evidencias/rascunhos.json e NUNCA entram sozinhos no modelo: você confere o
fato na fonte primária, escolhe o cenário e move o rascunho para evidencias.json.

O rascunho sai com cenario "a_definir" de propósito: se ele for movido sem essa decisão,
o gerar_modelo.py recusa montar a planilha.

Uso:
    python src/sugerir_evidencias.py
"""
import hashlib
from datetime import date

from triagem import carregar_json, salvar_json

CAMINHO_LEITURA = "outputs/radar/leitura.json"
CAMINHO_EVIDENCIAS = "evidencias/evidencias.json"
CAMINHO_RASCUNHOS = "evidencias/rascunhos.json"
EFEITO = {"sobe": "sobe", "desce": "desce", "incerto": "misto"}
LEIA_ME = ("Rascunhos de evidência sugeridos pelo radar de notícias (src/sugerir_evidencias.py). "
           "NÃO entram no modelo. Para aproveitar um rascunho: (1) confira o fato na fonte primária e troque "
           "'fonte_primaria' pelo documento real e 'pagina' pela página; (2) escolha o 'cenario' (pessimista, "
           "base, otimista ou todos); (3) revise resumo, efeito e por_que_importa; (4) troque o 'id' pelo "
           "próximo E### livre e mude 'conferido' para true; (5) recorte o rascunho daqui e cole em "
           "evidencias.json. Mantenha o campo 'origem': é ele que impede o radar de sugerir o mesmo rascunho "
           "de novo. Para recusar um rascunho, mude 'status' para 'descartado' e deixe-o aqui.")


def origem(resultado, chave):
    """Identificador estável do rascunho: notícias lidas + premissa."""
    urls = "|".join(sorted(n["url"] for n in resultado["lidas"]))
    return hashlib.sha1(f"{urls}|{chave}".encode("utf-8")).hexdigest()[:10]


def montar_rascunho(resultado, premissa, numero, codigo):
    evento, leitura = resultado["evento"], resultado["leitura"]
    fatos_ok = [f for f in leitura["fatos"] if f.get("verificado")]
    opinioes_ok = [o for o in leitura["opinioes"] if o.get("verificado")]
    trechos = " | ".join(f'"{i.get("trecho", "")}"' for i in (fatos_ok + opinioes_ok)[:3])
    datas = [(n.get("data") or "")[:10] for n in evento["noticias"] if n.get("data")]
    porque = premissa.get("porque", "")
    if premissa["direcao"] == "incerto":
        porque += " (Direção incerta segundo a IA: decida entre sobe, desce ou misto.)"
    fontes = "; ".join(f"{n['fonte']}: {n['url']}" for n in resultado["lidas"])
    return {
        "id": f"R{numero:03d}",
        "status": "pendente",
        "data": max(datas) if datas else date.today().isoformat(),
        "tipo": "fato" if fatos_ok else "opiniao",
        "resumo": leitura["resumo"],
        "premissa": premissa["chave"],
        "efeito": EFEITO[premissa["direcao"]],
        "cenario": "a_definir",
        "por_que_importa": porque.strip(),
        "fonte_primaria": f"A CONFERIR: {leitura.get('conferir') or 'fonte oficial'}",
        "pagina": None,
        "fonte_secundaria": f"Radar de notícias. Lidas: {fontes}. Trechos conferidos no texto: {trechos}",
        "conferido": False,
        "origem": codigo,
    }


def main():
    leitura = carregar_json(CAMINHO_LEITURA, [])
    if not leitura:
        print("Nenhuma leitura em", CAMINHO_LEITURA, "- rode antes: python src/ler_eventos.py")
        return
    evidencias = carregar_json(CAMINHO_EVIDENCIAS, {"evidencias": []}).get("evidencias", [])
    arquivo = carregar_json(CAMINHO_RASCUNHOS, {"rascunhos": []})
    rascunhos = arquivo.get("rascunhos", [])
    conhecidas = {e.get("origem") for e in evidencias} | {r.get("origem") for r in rascunhos}
    numeros = [int(r["id"][1:]) for r in rascunhos if str(r.get("id", ""))[:1] == "R" and str(r["id"])[1:].isdigit()]
    proximo = max(numeros, default=0) + 1

    novos, sem_trecho, repetidos = [], [], 0
    for resultado in leitura:
        lei = resultado.get("leitura")
        if not lei or not lei.get("premissas"):
            continue
        if not any(i.get("verificado") for i in lei["fatos"] + lei["opinioes"]):
            sem_trecho.append(resultado["evento"]["resumo"])
            continue
        for premissa in lei["premissas"]:
            codigo = origem(resultado, premissa["chave"])
            if codigo in conhecidas:
                repetidos += 1
                continue
            novos.append(montar_rascunho(resultado, premissa, proximo, codigo))
            conhecidas.add(codigo)
            proximo += 1

    salvar_json(CAMINHO_RASCUNHOS, {"_leia_me": LEIA_ME, "rascunhos": rascunhos + novos})
    pendentes = sum(r.get("status") == "pendente" for r in rascunhos + novos)
    print(f"Rascunhos novos: {len(novos)}  (já existiam: {repetidos})")
    for r in novos:
        print(f"  {r['id']}  {r['premissa']:<12} {r['efeito']:<6} {r['resumo'][:80]}")
    if sem_trecho:
        print(f"\nEventos sem nenhum trecho conferido (não viraram rascunho): {len(sem_trecho)}")
        for resumo in sem_trecho:
            print(f"  - {resumo[:100]}")
    print(f"\nRascunhos pendentes em {CAMINHO_RASCUNHOS}: {pendentes}")


if __name__ == "__main__":
    main()