# 04.02 — Qualidade do registro (os gates antes de tudo)

**Data:** 2026-12-01. **Scripts:** `cobertura_cid_sia.py` (varredura de todos os registros PA do bruto → `processed/sia_cobertura_cid.parquet`, ~2h15) e `qualidade_registro.py` (figuras e tabelas). **Entrada:** cubo de glaucoma; bruto DataSUS (610 arquivos PA de RS, SC e PR, 2010-01 a 2026-08).

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.cobertura_cid_sia --workers 2
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.qualidade_registro
```

> ## ⚠️ Resultado que muda o desenho
> **Nas APAC de tratamento de glaucoma, o CID está preenchido no arquivo PA em 0% no Paraná (todos os anos), ~50% no Rio Grande do Sul e ~99% em Santa Catarina (2016 em diante).** O extrator identifica glaucoma pelo CID do PA, então **2.272.950 registros de tratamento específico de glaucoma (colírios e acompanhamento por APAC) nunca entraram na base**, contra 2,81 milhões de registros do SIA que entraram. O preenchimento é "tudo ou nada" por macrorregião (fig. 2e), isto é, prática de faturamento de cada serviço.
> **Consequência:** as diferenças entre estados e macrorregiões em 04.04, 04.05 e 04.06 (SC alto, PR baixo) medem em grande parte o preenchimento do CID, não o acesso. Qualquer mapa de desigualdade com a base atual mede preenchimento de formulário. Ver "Implicações".

## Perguntas

1. Que fração dos registros usa códigos inespecíficos? Se passar de metade em boa parte do território, a estratificação por subtipo não se sustenta.
2. O campo CID está preenchido no SIA? A cobertura varia entre macrorregiões? (O gate mais importante: se varia, mapas de desigualdade medem preenchimento.)
3. Sexo, idade e raça/cor estão completos?

## Método

- **Item 1:** H40 (sem subtipo), H40.0, H40.8 e H40.9 ÷ total de registros, por macrorregião de residência × ano (heatmap 0–100%); versão sem H40.0.
- **Item 2:** o extrator só guarda registros com CID de glaucoma, então nele a cobertura seria 100% por definição. `cobertura_cid_sia.py` lê **todos os registros** (1.277.185.843 na janela até 2026-08 desde o plano 0016; eram 1.273.001.287 antes da republicação do SIA no FTP) dos arquivos PA vigentes do bruto (mesmo leitor de DBF da etapa 02; temporários no H:, conferência do nº de registros contra o cabeçalho e o manifesto) e conta por UF, ano, mês, **macrorregião do estabelecimento** (o BPA consolidado não tem residência), **instrumento** (`PA_DOCORIG`) e grupo de procedimento: `glaucoma` (28 procedimentos específicos: tratamento/acompanhamento de glaucoma e colírios 06.04, pela lista de nomes SIGTAP do cubo), `oftalmologia` (02.11.06, 04.05, 03.03.05) e `outros`. CID preenchido = `PA_CIDPRI` não vazio e não só zeros. **Conferência independente:** os registros com CID de glaucoma no PA, por ano, são iguais aos do cubo do extrator (ex.: 2015, 121.448 = 121.448; SC 2016-01, 4.658 = 4.658).
- **Item 3:** sexo (≠ ignorado/"I"), faixa etária (≠ não informado) e raça/cor (≠ "sem informação") nos registros de glaucoma, por sistema, macrorregião × ano.

## Resultados

### Item 1 — códigos inespecíficos

![Inespecíficos](fig1_inespecificos_macro_ano.png)

- 41,2% dos registros no Sul (15,9% sem H40.0). **Acima de 50% em 151 de 314 macrorregião-anos** (células com ≥ 30 registros); em 8 das 19 macrorregiões isso ocorre na maioria dos anos.
- Gradiente territorial (média de 2019–2025): **PR 73–99%** nas quatro macrorregiões; RS de 7% (Missioneira) a 83% (Sul); **SC abaixo de 30%** em todas.
- SIH: 74–86% inespecíficos em todos os anos. SIA: 82–90% em 2012–2014 (era do H40.0), 28–36% de 2019 em diante.
- **A estratificação por subtipo não se sustenta no PR, em parte do RS e em nenhum lugar antes de ~2016.** Ver também `fig1b` (sem H40.0).

### Item 2 — cobertura do campo CID no SIA

![CID nas APAC de glaucoma por estado](fig2d_cid_apac_glaucoma_uf.png)

![CID nas APAC de glaucoma por macrorregião](fig2e_cid_apac_glaucoma_macro_ano.png)

| Instrumento (`PA_DOCORIG`) | % dos registros do SIA | % com CID |
|---|---|---|
| C — BPA consolidado | 22,8 | 0,0 (por desenho) |
| I — BPA individualizado | 62,5 | 32,8 |
| P — APAC principal | 8,0 | 95,9 |
| S — APAC secundária | 4,4 | 53,1 |
| B — RAAS, atenção psicossocial (03.01.08) | 2,2 | 0,0 (o CID vai em `PA_CIDPRI` = "0000"; aparece em `PA_CIDCAS`) |
| A — RAAS, atenção domiciliar (03.01.05; só 2012–2016) | 0,03 | 38,9 |

**Tabela 5 por instrumento** (plano 0009, tarefa 8): `cobertura_por_instrumento.py` → `tab5_cobertura_por_instrumento.csv`, com uma linha por `PA_DOCORIG`, o nome do instrumento e a coluna "campo de diagnóstico no instrumento" (separa 0% por construção de 0% por falta de preenchimento).
- **Nomes de A e B:** vêm dos procedimentos que esses instrumentos carregam em dois arquivos inspecionados (SC 2014-06 e 2024-06). Em B, `PA_CIDPRI` é sempre "0000" e `PA_CIDCAS` vem preenchido em 14% e 27% dos registros.
- **Conferências que passaram:** a soma das participações dá 100%; o total de 1.277.185.843 (plano 0016; antes 1.273.001.287) é igual à soma de `registros_dbf` do manifesto do bruto. Comando: `python -m src.analises.cobertura_por_instrumento`.

- **Todos os registros ambulatoriais:** 30,5% com CID no Sul (30,6% antes do plano 0016); entre macrorregião-anos, de 14,5% a 67,9% (`fig2`). Oftalmológicos: 44,6% (44,7% antes do SIA republicado, plano 0016; conferido no plano 0018), de 0% a 98,5% (`fig2b`). A participação do BPA consolidado varia entre macrorregiões (`fig2c`).
- **Procedimentos específicos de glaucoma em APAC** (o que o extrator deveria capturar): CID preenchido em **2012–2014: 0%** nos três estados; depois **PR 0% em todos os anos**, **RS 17% (2016) → 57% (2025)**, **SC 82% (2015) → 99–100%** (`tab2_cid_apac_glaucoma_uf_ano.csv`). Nas macrorregiões é tudo ou nada: RS · Serra, Sul e Vales 100%; RS · Metropolitana 28–44% (2017 em diante); as quatro do PR 0%.
- No total, **2.278.462 registros de APAC de tratamento de glaucoma sem CID** contra 1.543.226 com CID, até 2026-08 (2.272.950 antes do SIA republicado, plano 0016; conferido no plano 0018).
- As APAC em geral têm CID em 95,9%: o buraco é específico dessas APAC de glaucoma, e não do instrumento.

### Item 3 — completude de sexo, idade e raça/cor

![Raça/cor por sistema](fig3b_raca_informada_sistema_ano.png)

| Sistema | Sexo | Idade | Raça/cor | Pior macrorregião-ano (raça/cor) |
|---|---|---|---|---|
| SIA | 99,99% | 100% | 68,0% | 0% |
| SIH | 100% | 100% | 73,2% | 3,7% |

- Sexo e idade completos (o código de sexo "I" aparece só em 2026, 170 registros).
- **Raça/cor:** no SIA, 36–45% informada em 2016–2022, 93,6% em 2023 e **100% de 2024 em diante**; no SIH, 46–72% até 2022 e 100% de 2024. Conferido nos códigos brutos: o código 99 (sem informação) deixa de ser usado, e a proporção entre as raças informadas fica estável (brancos 86,5% em 2022 e 88,2% em 2025). É mudança de preenchimento, não erro.
- **Análise por raça/cor só é defensável a partir de 2023–2024**; antes disso o "sem informação" domina e varia por macrorregião (`fig3_raca_informada_*`).

## Implicações

1. **A base atual subestima o glaucoma de forma desigual entre estados e macrorregiões.** Comparar taxas entre territórios com ela é comparar preenchimento de CID. As análises 04.04 (diferenças entre estados), 04.05 (procedimentos por estado) e 04.06 (mapas, boxplot, O/E) ficam condicionadas a isso.
2. **Caminho proposto (decisão do usuário):** identificar o registro também pelo **procedimento** — os 28 procedimentos específicos de glaucoma, que não precisam de CID para serem de glaucoma —, além do CID. É a "detecção por procedimento" que estava bloqueada no plano 0001 (tarefa 005) por falta de lista validada; a lista agora existe e pode ser revisada clinicamente. Alternativa complementar: buscar o CID nos arquivos de laudo das APAC (tipos AM/AQ… do SIA), já espelhados no bruto.
3. Subtipos de glaucoma: só a partir de ~2016 e fora do PR.
4. Raça/cor: só a partir de 2023–2024.

## Limitações

- A macrorregião do item 2 é a do estabelecimento (o BPA consolidado não tem residência); nos itens 1 e 3, a de residência.
- A lista de procedimentos específicos de glaucoma vem dos nomes SIGTAP ("GLAUCOMA" no nome, ou colírio oftálmico 06.04 presente nos registros de glaucoma) e precisa de revisão clínica antes de virar critério de caso.
- A varredura cobre só o arquivo PA; não foi conferido se o CID ausente está em outro arquivo da mesma APAC.

## Atualização (plano 0011, tarefa 1): janela analítica até 2026-08

`qualidade_registro.py` passou a ler só a janela analítica (`comum/config.py`, `FIM_JANELA_ANALITICA`). Antes, o SIH de 2026-09 (218 registros) entrava em 2026. Mudou só o que envolve 2026:
- `tab1_inespecificos_sistema_ano.csv`, SIH 2026: 1.524 → 1.531 registros com CID; inespecíficos 76,6% → 76,5% (o 1.524 era anterior à reextração do plano 0010);
- `tab1_inespecificos_macro_ano.csv`: RS · Centro-Oeste 2026, 6,7 → 6,8;
- `tab3_completude_resumo.csv`, raça no SIH em todo o período (2010–2026): 73,20% → 73,21% (continua 73,2%);
- `fig1b`, coluna de 2026.

Nenhum número de 2010–2025 mudou. Versões anteriores em `_antes_plano0011/`.
