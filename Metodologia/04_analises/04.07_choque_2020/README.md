# 04.07 — Queda e recuperação de 2020 por macrorregião

**Data:** 2026-12-01; **refeita em 2026-12-03 na definição de caso ampliada** (plano 0007). **Script:** `choque_2020.py`. **Entrada:** cubo municipal, população por faixa etária. **Saída:** figuras e tabelas nesta pasta.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.choque_2020
```

> **Definição de caso:** CID de glaucoma **ou** procedimento específico de glaucoma em BPA individualizado/APAC (lista provisória, revisão clínica pendente). Saídas anteriores (só por CID) em [`_definicao_cid/`](_definicao_cid/README.md); comparação entre definições só na [04.08](../04.08_definicao_caso/README.md). O SIH não muda com a definição; o SIA muda bastante.

## Pergunta

Como cada macrorregião caiu em 2020 e se recuperou depois? Hipótese informada pelo pesquisador: as que não voltaram ao patamar são as de taxa basal mais baixa.

## Método

- Índice anual de registros com base 100 em 2019, por macrorregião de residência, 2017–2025 (2023 incluído: o índice usa contagens, não taxas). **SIA e SIH separados**, porque reagiram de forma oposta a 2020 (04.03). Linhas finas = macrorregiões; linha grossa = mediana; escala log.
- "Não voltou" = índice de 2022 < 100.
- Teste da hipótese: correlação de Spearman entre a taxa padronizada por idade de 2019 (padrão Sul 2010) e o índice de 2022, n = 19. Exploratório: com 19 unidades o poder é baixo.

## Resultados

![Índice 2019 = 100](fig13_indice_2019_macro.png)

| | SIA | SIH |
|---|---|---|
| Mediana do índice 2020 | 110 | 69 |
| Mediana 2021 / 2022 | 124 / 138 | 78 / 86 |
| Macrorregiões abaixo de 100 em 2020 | 5 de 19 | 17 de 19 |
| Não voltaram até 2022 | 5 (PR · Norte, PR · Leste, PR · Oeste, RS · Serra, RS · Norte) | 11 de 19 |
| Spearman taxa 2019 × índice 2022 | −0,60 (p = 0,01) | 0,14 (p = 0,57) |

- **O choque de 2020 é do SIH.** A mediana das internações caiu para 69 e passou de 100 pela primeira vez em 2023, caiu de novo em 2024 e voltou acima de 100 em 2025; 17 das 19 macrorregiões ficaram abaixo de 100 em 2020.
- **No SIA a mediana subiu em 2020** (110) e continuou subindo (138 em 2022, 201 em 2025); 5 macrorregiões caíram em 2020 e as mesmas 5 não tinham voltado em 2022. Três delas são do PR, que antes (só por CID) quase não apareciam no SIA de tratamento.
- **A hipótese da taxa basal vai na direção oposta no SIA.** As macrorregiões de taxa basal mais alta recuperaram **menos** (ρ = −0,60, p = 0,01, n = 19): RS · Serra (taxa 2019 de 3.322, índice 2022 de 62) e PR · Norte (1.083; 68) não voltaram, e as de base baixa cresceram muito (SC · Serra Catarinense: 128; 353; RS · Sul: 294; 790). Isso é compatível com regressão à média e com expansão de oferta onde ela era pequena, mas o dado não separa essas explicações. No SIH a correlação é fraca (0,14) e não se distingue de zero.
- **O índice do SIH por macrorregião é instável:** 9 das 19 macrorregiões tiveram menos de 40 internações em 2019 (RS · Serra: 4; RS · Norte: 7; RS · Missioneira: 9). Entre as 10 com base ≥ 40, 5 não voltaram até 2022.
- Na definição só por CID o ρ do SIA era −0,28 (p = 0,25); a correlação ficou mais forte com o tratamento do PR e do RS incluído.

![Base × recuperação](fig13b_base_x_recuperacao.png)

## Limitações

- O índice compara contagens, então o crescimento contínuo do registro no SIA (mediana 201 em 2025) e o da população entram junto; "voltar a 100" no SIA é um critério frouxo diante dessa tendência.
- Bases pequenas no SIH produzem índices extremos; a mediana é mais robusta que cada linha.
- Recuperação medida em um ano só (2022).
- Correlação exploratória com n = 19, sem correção para comparações múltiplas; regressão à média produz correlação negativa entre base e variação mesmo sem efeito real.
- Rótulos da fig13b reposicionados com `adjustText` (plano 0007, tarefa 8); as duas macrorregiões chamadas "Sul" aparecem como "RS Sul" e "SC Sul".
