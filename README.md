# Leitor de Resultados: apoio à decisão de investimento (caso Embraer)

Ferramenta em Python que transforma **documentos oficiais e notícias** numa **decisão de investimento
justificada**, usando a Embraer (NYSE: EMBJ) como caso. Ela não decide sozinha: organiza as evidências,
calcula o valor da empresa e mostra o que o preço de mercado está pressupondo, para que o analista decida.

> Projeto de estudo. Nada aqui é recomendação de investimento.

## Regras do projeto

1. **A IA sugere, o código confere, o analista decide.** A IA lê notícias e propõe evidências; o código
   confere cada citação no texto original e cada número na fonte; as premissas e a decisão são do analista.
2. **Só fonte oficial vira número no modelo.** Os números da Embraer vêm do Valuation Guide e dos releases
   da empresa. Notícias e opiniões entram como evidência, nunca como número.
3. **Tudo é rastreável.** Cada premissa aponta para as evidências que a justificam; cada evidência tem fonte,
   página e a marca `conferido` (true só depois que o analista viu o fato no documento).
4. **A planilha calcula com fórmulas.** O Excel faz as contas; o Python refaz as mesmas contas e confere.

## O fluxo

```
notícias ──► radar (coleta, triagem, agrupamento, leitura com IA) ──► rascunhos de evidência
                                                                          │ (o analista confere na fonte)
documentos oficiais (Valuation Guide, releases) ──► evidências ──► premissas (pessimista, base, otimista)
                                                                          │
                                                   modelo por segmento (receita, EBIT, 2026-2030)
                                                                          │
                                                   valuation (DCF do caixa livre, WACC, Eve à parte)
                                                                          │
                     sensibilidade · DCF reverso · probabilidade dos cenários · múltiplos
                                                                          │
                                                   painel de decisão (e a decisão registrada)
```

## Como rodar

Pré-requisitos: Python 3, ambiente virtual com `openpyxl`, `google-genai` e `googlenewsdecoder`, e o
Valuation Guide da Embraer em `data/` (não vai para o GitHub).

```powershell
.venv\Scripts\Activate.ps1
```

**Valuation e decisão** (não usam IA; rode nesta ordem, com o Excel fechado):

```powershell
python src/gerar_modelo.py        # planilha outputs/modelo_embraer.xlsx (dados oficiais + premissas)
python src/gerar_valuation.py     # acrescenta a aba Valuation (sempre DEPOIS do gerar_modelo)
python src/sensibilidade.py       # quais premissas mais mexem no valor
python src/dcf_reverso.py         # o que o preço de mercado pressupõe
python src/cenarios.py            # valor esperado com as probabilidades dos cenários
python src/multiplos.py           # Embraer x concorrentes (EV/EBIT, EV/EBITDA)
python src/painel_decisao.py      # tudo numa página + situação da decisão
```

**Radar de notícias** (usa IA; a chave fica só na sessão, nunca no código):

```powershell
$env:GEMINI_API_KEY = Read-Host "Cole sua chave"
python src/rodar_radar.py         # coleta, triagem, agrupamento, leitura e rascunhos de evidência
```

Os relatórios saem em `outputs/` (arquivos `.md`: no VS Code, abra e aperte Ctrl+Shift+V).

## O que cada parte faz

### Radar de notícias (IA)

| Script | O que faz |
|---|---|
| `coletar_noticias.py` | Busca notícias pelos termos de `radar/termos.json`. |
| `triagem.py` | A IA classifica a relevância de cada notícia (alta, média, baixa). |
| `agrupar_eventos.py` | Junta as notícias que falam do mesmo fato num evento; o código garante que cada notícia fique em um só evento. |
| `ler_eventos.py` | Abre os artigos dos eventos mais relevantes; a IA resume e separa fatos, opiniões e o que conferir; o código confere cada citação no texto original. |
| `sugerir_evidencias.py` | Transforma os eventos lidos em rascunhos de evidência (`evidencias/rascunhos.json`), à espera do analista. |
| `rodar_radar.py` | Roda as etapas acima em sequência. |
| `classificador.py`, `avaliar_classificador.py` | Dizem qual premissa uma notícia afeta e medem o acerto contra o registro de evidências. |

### Dados oficiais e evidências

| Script | O que faz |
|---|---|
| `leitor_guide.py` | Lê o Valuation Guide procurando linhas pelo NOME (não pela posição), com conferências. |
| `historico_caixa.py` | Caixa livre sem a Eve em 2024 e 2025, linha a linha. |
| `historico_giro.py` | Carteira de pedidos e capital de giro por trimestre (evidência da premissa mais sensível). |
| `margens_e_impostos.py` | Margens "limpas" (sem tarifas e créditos pontuais) e impostos pagos em caixa. |
| `procurar_no_pdf.py`, `extrator_modelo.py`, `campos_modelo.py` | Procuram e conferem números nos releases em PDF. |

### Valuation e decisão

| Script | O que faz |
|---|---|
| `gerar_modelo.py` | Monta a planilha: dados oficiais, premissas por cenário e projeção por segmento (2026-2030). |
| `taxa_desconto.py` | WACC a partir de `dados_mercado.json` (beta do setor realavancado, risco-país, custo da dívida). |
| `gerar_valuation.py` | Aba Valuation, só com fórmulas: WACC, ponte para o valor por ação (caixa, Eve), DCF por cenário e sensibilidade WACC x crescimento. |
| `sensibilidade.py` | Refaz o DCF em Python (confere com a planilha) e troca uma premissa por vez (gráfico tornado). |
| `dcf_reverso.py` | WACC implícito no preço, valor que cada premissa precisaria ter e fração do caminho até o otimista. |
| `cenarios.py` | Valor esperado com as probabilidades do analista e probabilidades implícitas no preço. |
| `multiplos.py` | EV/EBIT e EV/EBITDA da Embraer x Textron, General Dynamics e Bombardier. |
| `painel_decisao.py` | Junta tudo, mostra a qualidade dos dados e compara os números de hoje com os do dia da decisão. |

### Arquivos que o analista edita

| Arquivo | Conteúdo |
|---|---|
| `premissas/premissas_embraer.json` | As premissas (2026 e pessimista, base e otimista para 2027-2030), cada uma com justificativa. |
| `premissas/probabilidades.json` | Probabilidade de cada cenário. |
| `evidencias/evidencias.json` | Registro de evidências: fato, premissa afetada, efeito, fonte, página e `conferido`. |
| `dados_mercado/dados_mercado.json` | Juros, prêmios de risco, beta, valor de mercado e as escolhas do WACC. |
| `dados_mercado/concorrentes.json` | Múltiplos das concorrentes. |
| `decisao/decisao_embraer.json` | A decisão registrada: veredito, números do dia, margem de segurança e gatilhos de revisão. |

## Resultado atual (data-base 3T26, decisão de 07/12/2026)

| | Valor |
|---|---|
| Preço de mercado | US$ 17,08 por ação |
| DCF (pessimista / base / otimista) | US$ 4,33 / 13,76 / 25,88 |
| Valor esperado (20% / 60% / 20%) | US$ 14,30 (16% abaixo do preço) |
| Com metade do risco-país | US$ 16,74 (2% abaixo) |
| WACC (seu) x WACC implícito no preço | 11,1% x 9,3% |
| EV/EBIT: Embraer x concorrentes x DCF | 13,0x x 16,5x x 10,3x |
| Premissa que mais pesa | crescimento da carteira de pedidos |

**Decisão (exercício didático): neutro, com viés negativo.** Não comprar ao preço atual (sem margem de
segurança em nenhuma lente); não apostar contra (com metade do risco-país o preço fica justo). Preço de
entrada: US$ 12,15. Gatilhos de revisão: decisão sobre a tarifa dos EUA (jan/2027) e resultado do 4T26
(mar/2027): carteira de pedidos e margem da Aviação Comercial.

## Limitações

- Parte das evidências, os dados de mercado e os múltiplos ainda não foram conferidos na fonte (o painel
  mostra quantos).
- Os múltiplos das concorrentes vêm de um agregador, com datas diferentes e EBIT contábil.
- Os cenários movem todas as premissas juntas; os extremos são mais severos do que cada premissa isolada.
- `data/` (documentos oficiais) e `outputs/` (resultados) não vão para o GitHub.