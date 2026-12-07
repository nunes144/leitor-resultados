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

O projeto tem quatro partes, construídas nesta ordem:

```
PARTE 1  relatórios em PDF ──► IA extrai os números ──► código confere no PDF ──► planilha organizada
                                                          (acerto medido contra um gabarito)
PARTE 2  notícias ──► radar (coleta, triagem, agrupamento, leitura com IA) ──► rascunhos de evidência
                                                                          │ (o analista confere na fonte)
PARTE 3  documentos oficiais (Valuation Guide, releases) ──► evidências ──► premissas
                         ──► modelo por segmento (2026-2030) ──► valuation (DCF, WACC, Eve à parte)
PARTE 4  sensibilidade · DCF reverso · probabilidade dos cenários · múltiplos ──► painel de decisão
```

A Parte 1 é a origem do projeto (e do nome). Ela mostrou que a IA extrai bem os números de um release,
mas só é confiável quando o código confere cada número no documento e o acerto é medido contra um
gabarito. Daí veio a regra que guia o resto: para o modelo da Embraer, a fonte dos números passou a ser
a planilha oficial da empresa (Valuation Guide), lida por código; a IA ficou com o que ela faz melhor,
ler textos (PDFs e notícias), sempre conferida.

## Como rodar

Pré-requisitos: Python 3, ambiente virtual com `openpyxl`, `pdfplumber`, `google-genai` e `googlenewsdecoder`, e o
Valuation Guide da Embraer em `data/` (não vai para o GitHub).

```powershell
.venv\Scripts\Activate.ps1
```

**Leitor de documentos** (Parte 1; usa IA):

```powershell
$env:GEMINI_API_KEY = Read-Host "Cole sua chave"
python src/extrator.py            # a IA extrai 4 indicadores do release (data/embraer_3t26.pdf)
python src/validador.py           # confere cada número no PDF, a coerência e o gabarito
python src/gerar_planilha.py      # grava a planilha organizada em outputs/
```

Para vários períodos (3T26, 2T26, 3T25, 9M26, 9M25) e para testar se a IA responde sempre igual:

```powershell
python src/extrator_multi.py 3    # roda a extração 3 vezes (o número é opcional; padrão: 1)
python src/avaliar.py             # mede o acerto da IA e do validador em cada execução
python src/gerar_planilha_multi.py
```

**O que a extração devolve e como é conferida.** Para cada indicador (receita líquida, EBITDA ajustado,
EBIT ajustado e lucro líquido ajustado), a IA devolve o número como está escrito, o número decimal, a
unidade, a página e a linha inteira da tabela de onde o copiou. O código então confere:

- se a linha citada existe mesmo naquela página do PDF, e se o número está dentro dela;
- se o número decimal bate com o número escrito (formato brasileiro, como 12.066,9);
- se a unidade é "milhões" e se a linha fala em "ajustado" (para não trocar o indicador);
- a coerência entre os campos: margem EBITDA entre 0% e 60%, EBIT menor que o EBITDA, e as margens
  calculadas aparecem no documento;
- o acerto contra o gabarito (`gabarito/gabarito_3t26.json`), com tolerância de 0,1%.

O resultado vai para `outputs/validacao_3t26.json` e para a planilha, que mostra, ao lado de cada número,
a página, o trecho citado e o resultado da validação (exemplo em `exemplos/`).

**Quem vigia o vigia.** O `avaliar.py` não mede só a IA: mede também o validador. Para cada execução do
`extrator_multi.py` (20 valores: 4 indicadores x 5 períodos), compara cada valor com o gabarito
(`gabarito/gabarito_multi.json`) e com o resultado das conferências, e classifica:

| Resultado | Significado |
|---|---|
| acertou | valor certo e nenhuma conferência reclamou |
| acertou, mas sinalizado | valor certo, mas o validador reclamou (falso alarme) |
| errou e foi pego | valor errado, e o validador avisou |
| **errou e passou** | **valor errado que o validador não pegou: o caso perigoso, que tem de ser zero** |
| ausente | a IA não trouxe o campo |

Ele acrescenta uma conferência própria das tabelas com vários períodos: como a IA copia a linha inteira
(5 números, um por coluna), o código confere se o valor escolhido está na coluna do período pedido, e não
na do lado. O relatório vai para `outputs/avaliacao.json`.

**Radar de notícias** (Parte 2; usa IA; a chave fica só na sessão, nunca no código):

```powershell
$env:GEMINI_API_KEY = Read-Host "Cole sua chave"
python src/rodar_radar.py         # coleta, triagem, agrupamento, leitura e rascunhos de evidência
```

**Valuation e decisão** (Partes 3 e 4; não usam IA; rode nesta ordem, com o Excel fechado):

```powershell
python src/gerar_modelo.py        # planilha outputs/modelo_embraer.xlsx (dados oficiais + premissas)
python src/gerar_valuation.py     # acrescenta a aba Valuation (sempre DEPOIS do gerar_modelo)
python src/sensibilidade.py       # quais premissas mais mexem no valor
python src/dcf_reverso.py         # o que o preço de mercado pressupõe
python src/cenarios.py            # valor esperado com as probabilidades dos cenários
python src/multiplos.py           # Embraer x concorrentes (EV/EBIT, EV/EBITDA)
python src/painel_decisao.py      # tudo numa página + situação da decisão
```

Os relatórios saem em `outputs/` (arquivos `.md`: no VS Code, abra e aperte Ctrl+Shift+V).

## O que cada parte faz

### Parte 1: leitor de documentos (IA)

| Script | O que faz |
|---|---|
| `main.py` | Primeiro teste: lê o PDF do release e mostra as linhas com palavras-chave (EBITDA, receita, lucro, carteira). |
| `teste_gemini.py` | Testa a conexão com a IA (Gemini). |
| `leitor_pdf.py` | Lê o texto de cada página do PDF e acha as páginas que contêm um termo. |
| `extrator.py` | Manda à IA só as páginas relevantes do release e recebe os 4 indicadores em JSON, cada um com página e trecho citado. |
| `validador.py` | Confere cada número no PDF (trecho, página, valor, unidade, "ajustado"), a coerência entre os campos e o gabarito. |
| `gerar_planilha.py` | Grava a planilha: indicador, valor, unidade, página, trecho citado e resultado da validação. |
| `extrator_multi.py` | Extrai os 4 indicadores em 5 períodos (temperatura 0) e pode repetir a extração N vezes, para medir se a IA é consistente. |
| `avaliar.py` | Mede, em cada execução, o acerto da IA e do validador (acertos, falsos alarmes, erros pegos e erros que passaram) e confere se cada valor veio da coluna certa. |
| `gerar_planilha_multi.py` | Planilha comparativa dos 5 períodos. |
| `procurar_no_pdf.py` | Sem IA: mostra as linhas do PDF com as palavras procuradas, com a página (para o analista conferir). |

### Parte 2: radar de notícias (IA)

| Script | O que faz |
|---|---|
| `coletar_noticias.py` | Busca notícias pelos termos de `radar/termos.json`. |
| `triagem.py` | A IA classifica a relevância de cada notícia (alta, média, baixa). |
| `agrupar_eventos.py` | Junta as notícias que falam do mesmo fato num evento; o código garante que cada notícia fique em um só evento. |
| `ler_eventos.py` | Abre os artigos dos eventos mais relevantes; a IA resume e separa fatos, opiniões e o que conferir; o código confere cada citação no texto original. |
| `sugerir_evidencias.py` | Transforma os eventos lidos em rascunhos de evidência (`evidencias/rascunhos.json`), à espera do analista. |
| `rodar_radar.py` | Roda as etapas acima em sequência. |
| `testar_links.py`, `testar_decodificador.py` | Testes que levaram ao decodificador de links do Google News. |
| `classificador.py`, `avaliar_classificador.py` | Dizem qual premissa uma notícia afeta e medem o acerto contra o registro de evidências. |

### Parte 3: dados oficiais, evidências e valuation

| Script | O que faz |
|---|---|
| `leitor_guide.py` | Lê o Valuation Guide procurando linhas pelo NOME (não pela posição), com conferências. |
| `historico_caixa.py` | Caixa livre sem a Eve em 2024 e 2025, linha a linha. |
| `historico_giro.py` | Carteira de pedidos e capital de giro por trimestre (evidência da premissa mais sensível). |
| `margens_e_impostos.py` | Margens "limpas" (sem tarifas e créditos pontuais) e impostos pagos em caixa. |
| `gerar_modelo.py` | Monta a planilha: dados oficiais, premissas por cenário e projeção por segmento (2026-2030). |
| `taxa_desconto.py` | WACC a partir de `dados_mercado.json` (beta do setor realavancado, risco-país, custo da dívida). |
| `gerar_valuation.py` | Aba Valuation, só com fórmulas: WACC, ponte para o valor por ação (caixa, Eve), DCF por cenário e sensibilidade WACC x crescimento. |

### Parte 4: análise e decisão

| Script | O que faz |
|---|---|
| `sensibilidade.py` | Refaz o DCF em Python (confere com a planilha) e troca uma premissa por vez (gráfico tornado). |
| `dcf_reverso.py` | WACC implícito no preço, valor que cada premissa precisaria ter e fração do caminho até o otimista. |
| `cenarios.py` | Valor esperado com as probabilidades do analista e probabilidades implícitas no preço. |
| `multiplos.py` | EV/EBIT e EV/EBITDA da Embraer x Textron, General Dynamics e Bombardier. |
| `painel_decisao.py` | Junta tudo, mostra a qualidade dos dados e compara os números de hoje com os do dia da decisão. |

### Pastas e arquivos

| Pasta | Conteúdo |
|---|---|
| `data/` | Documentos oficiais da Embraer: releases em PDF e Valuation Guide (não vão para o GitHub). |
| `gabarito/` | Valores corretos, conferidos à mão, para medir a extração da IA (Parte 1): `gabarito_3t26.json` (um período) e `gabarito_multi.json` (cinco períodos). |
| `exemplos/` | Exemplo da planilha gerada pela Parte 1 (`embraer_3t26.xlsx`). |
| `radar/` | Termos de busca e fontes ignoradas do radar. |
| `dados_manuais/` | Números que não estão no Valuation Guide (ex.: entregas de 2025), com fonte. |
| `outputs/` | Tudo o que os scripts geram: planilhas e relatórios (não vai para o GitHub). |

Arquivos que o analista edita:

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
| WACC do analista x WACC implícito no preço | 11,1% x 9,3% |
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