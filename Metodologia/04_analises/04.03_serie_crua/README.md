# 04.03 — A série crua, antes de qualquer taxa

**Data:** 2026-12-01; **refeita em 2026-12-03 na definição de caso ampliada** (plano 0007); tabela de volumes mensais acrescentada no mesmo dia (plano 0008, tarefa 7). **Script:** `serie_crua.py`. **Entrada:** `processed/glaucoma_cubo.parquet` (etapa 03). **Saída:** figuras e tabelas nesta pasta.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.serie_crua
```

> **Definição de caso:** CID de glaucoma **ou** procedimento SIGTAP específico de glaucoma em BPA individualizado/APAC (`origem_caso` ∈ cid, procedimento, ambos; lista provisória de 28 procedimentos, revisão clínica pendente). As saídas anteriores, só por CID, estão em [`_definicao_cid/`](_definicao_cid/README.md) como procedência; a comparação entre as definições está só na [04.08](../04.08_definicao_caso/README.md).

## Pergunta

Antes de calcular qualquer taxa: a série mensal de registros tem degraus administrativos (mudança de tabela, portaria, entrada ou saída de serviço), o buraco de 2020, ou mudança de prática de codificação?

## Método

- **Item 4:** contagem mensal de registros, **SIA e SIH em painéis separados** (nunca somados), com média móvel centrada de 12 meses. Detecção automática, descritiva (não é teste estatístico), com limiar de 1,5×:
  - **degrau**: a mediana dos 6 meses a partir do mês t difere da mediana dos 6 meses anteriores por um fator ≥ 1,5 (persiste);
  - **pico/vale**: o mês t difere por ≥ 1,5×, mas os meses seguintes voltam (não persiste).
- **Item 5:** composição mensal por grupo de CID (área empilhada, 100% do mês), por sistema: H40.1; H40.2; secundários e congênito (H40.3–H40.6, H42, Q15.0); inespecíficos sem o suspeito (H40, H40.8, H40.9); suspeito (H40.0); e, novo, **sem CID de glaucoma (identificado pelo procedimento)**. Lista as mudanças ≥ 10 pontos percentuais de um ano para o outro.

## Resultados

![Série mensal SIA e SIH](fig4_serie_mensal_sih_sia.png)

**Degraus e picos no SIA** (lista completa, com o SIH, em `tab4_degraus_picos.csv`):

| Sistema | Mês | Tipo | Valor | Mediana dos 6 meses anteriores | Razão |
|---|---|---|---|---|---|
| SIA | 2010-07 | degrau ↑ | 4.480 | 2.551 | 1,76 |
| SIA | 2011-03 | degrau ↑ | 8.689 | 5.598 | 1,55 |
| SIA | 2012-01 | **degrau ↓** | 4.345 | 9.605 | 0,45 |
| SIA | 2022-09 | pico | 50.707 | 31.031 | 1,63 |
| SIH | 2014-12 | degrau ↓ | 41 | 65 | 0,64 |
| SIH | 2017-07 | degrau ↑ | 113 | 67 | 1,69 |
| SIH | 2020-04, 2020-07 | vales | 40, 38 | 102, 95 | 0,39, 0,40 |
| SIH | 2021-06 | degrau ↑ | 129 | 85 | 1,53 |

- **2010–2012 no SIA continua instável:** degraus em julho de 2010 e março de 2011 e queda para 45% do nível anterior em janeiro de 2012. Na definição só por CID a queda de 2012 era para 31% e havia um degrau de volta em outubro de 2012; com os registros identificados pelo procedimento, esse degrau de volta deixa de aparecer, o que é compatível com o CID ter deixado de ser preenchido nas APAC a partir de 2012 enquanto o atendimento seguia (ver 04.02). A causa de cada degrau não foi investigada.
- **2020:** o "buraco" aparece **só no SIH** (mar–dez/2020 31,7% abaixo de mar–dez/2019; abril–maio 36,6% abaixo). No SIA, mar–dez/2020 ficou 3,2% acima de 2019 e abril–maio 8,4% abaixo. Não há explicação testada para a diferença entre os sistemas.
- **Setembro de 2022 no SIA** (50.707, 1,63× a mediana anterior) é um pico isolado de um mês.
- O SIH tem poucos registros por mês (dezenas a ~200), então vales e picos de 1,5× aparecem com frequência por ruído; só os degraus que persistem merecem investigação. O SIH não muda com a definição ampliada.

![Composição por CID](fig5_composicao_cid_mensal.png)

**Composição anual do SIA** (% dos registros; tabela completa em `tab5_composicao_cid_anual_sia.csv`):

| Ano | H40.1 | H40.2 | Secundários e congênito | Inespecíficos sem suspeito | Suspeito H40.0 | Sem CID de glaucoma (procedimento) |
|---|---|---|---|---|---|---|
| 2010 | 43,2 | 4,3 | 1,0 | 35,1 | 2,4 | 13,9 |
| 2011 | 45,9 | 2,4 | 0,5 | 15,1 | 30,1 | 6,0 |
| 2012 | 7,1 | 0,8 | 0,3 | 4,6 | 33,8 | 53,4 |
| 2014 | 3,8 | 0,4 | 0,2 | 9,2 | 31,3 | 55,1 |
| 2016 | 21,9 | 0,8 | 0,4 | 7,9 | 13,5 | 55,5 |
| 2019 | 28,0 | 1,2 | 1,0 | 8,6 | 6,2 | 55,0 |
| 2022 | 33,7 | 1,5 | 1,6 | 6,4 | 11,8 | 45,1 |
| 2025 | 34,5 | 1,5 | 1,4 | 7,2 | 13,9 | 41,6 |

- **De 2012 em diante, 42% a 56% dos registros do SIA não têm CID de glaucoma**: entram pela definição ampliada, pelo procedimento. A fatia sem CID salta de 6,0% (2011) para 53,4% (2012) e cai devagar desde 2019 (55,0% → 41,6% em 2025), à medida que o RS passa a preencher o CID (04.02).
- **Mudança de prática de codificação:** o suspeito (H40.0) passa de 2,4% (2010) a 30,1% (2011) e ~31–35% até 2015, e cai para 13,5% em 2016; o H40.1 vai de 45,9% (2011) a 7,1% (2012) e volta a 21,9% (2016). Mudanças ≥ 10 p.p. de um ano para o outro: 2011, 2012, 2015 e 2016 (`tab5_mudancas_bruscas_composicao.csv`).
- De 2019 em diante a composição do SIA é estável (H40.1 28–35%; suspeito 6–14%; sem CID 42–55%).
- **No SIH o código é quase sempre inespecífico** (H40, H40.8, H40.9: 74–86% dos registros conforme o ano); o subtipo não é informativo no SIH.

### Volume mensal por ano (plano 0008, tarefa 7)

Média mensal de registros por ano, SIA e SIH, nas duas definições de caso (`tab4b_volume_mensal_ano.csv`; mesmo universo das figuras 4 e 5, o cubo inteiro; 12 meses em todos os anos). Para o texto, no lugar das medianas da detecção de degraus:

| Ano | SIA ampliada | SIA só CID | SIH |
|---|---|---|---|
| 2010 | 3.997 | 3.442 | 37 |
| 2011 | 8.921 | 8.388 | 34 |
| 2012 | 7.588 | 3.533 | 31 |
| 2013 | 13.256 | 6.582 | 38 |
| 2014 | 18.142 | 8.144 | 51 |
| 2015 | 20.428 | 10.121 | 51 |
| 2016 | 20.176 | 8.978 | 68 |
| 2017 | 25.855 | 11.515 | 86 |
| 2018 | 27.496 | 12.939 | 118 |
| 2019 | 28.583 | 12.865 | 120 |
| 2020 | 29.775 | 15.624 | 86 |
| 2021 | 32.180 | 17.268 | 110 |
| 2022 | 33.827 | 18.580 | 105 |
| 2023 | 39.738 | 22.491 | 125 |
| 2024 | 44.014 | 23.937 | 112 |
| 2025 | 51.262 | 29.959 | 140 |

O SIH é igual nas duas definições (a ampliada só acrescenta registros do SIA). Em 2012 a definição só por CID cai à metade (3.533 contra 8.388 em 2011) enquanto a ampliada cai pouco (7.588): é o "buraco" de 2012, que era o CID deixando de ser preenchido.

## Implicações

- O subtipo de glaucoma não é conhecido em quase metade do SIA (registros sem CID). Séries de subtipo (ângulo aberto × fechado) só podem usar a parte com CID, que é seletiva por estado (o PR quase não preenche).
- Qualquer tendência que atravesse 2010–2015 mistura volume com mudança de codificação e de faturamento; usar sensibilidade sem H40.0 e sem dispensação (ver 04.04 e o plano geral §8).
- O efeito de 2020 não pode ser presumido igual nos dois sistemas.

## Limitações

- Limiar de 1,5× e janela de 6 meses são escolhas descritivas; outros valores marcam outros meses.
- Série do Sul inteiro: degraus de uma só macrorregião podem não aparecer aqui (ver a aba Qualidade do Explorer, quebras por macrorregião).
- Mudança de município entre macrorregiões não é modelada (a regionalização é tratada como fixa).
- Lista de procedimentos sem revisão clínica, que ficou fora do escopo do mestrado (decisão do pesquisador, plano 0011): a definição com os 28 procedimentos é a do trabalho, e o que ela pode incluir indevidamente é limitação. O teste de provocação de glaucoma (02.11.06.020-8), por exemplo, tem 62,6% dos registros com outro CID (sobretudo Z01.0, exame de olhos); o efeito de tirá-lo está na sensibilidade da 04.08.

## Atualização (plano 0011, tarefa 1): janela analítica até 2026-08

O script passou a ler só a janela analítica (`comum/config.py`, `FIM_JANELA_ANALITICA`). A nota da figura 4 já dizia "2026 até agosto", mas o painel do SIH ia até 2026-09 desde o plano 0010. Agora os dois painéis param em 2026-08. Mudou só 2026:
- `fig4_serie_mensal_sih_sia.png` e `fig5_composicao_cid_mensal.png`: sem o mês 2026-09 do SIH;
- `tab5_composicao_cid_anual_sih.csv`, 2026: H40.1 19,2 → 19,1; H40.2 2,1 → 2,2; secundários 2,4 → 2,2; inespecíficos 75,8 → 76,0.

Nenhum número de 2010–2025 mudou. Versões anteriores em `_antes_plano0011/`.
