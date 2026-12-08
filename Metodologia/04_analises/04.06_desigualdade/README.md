# 04.06 — Desigualdade territorial

**Data:** 2026-12-01; **refeita em 2026-12-03 na definição de caso ampliada, segundo período 2022–2024 com 2023 interpolado** (plano 0007). **Script:** `desigualdade_territorial.py` (funções comuns em `comum/taxas_glaucoma.py`). **Entrada:** cubo municipal, população por faixa etária, malhas municipais do IBGE (`processed/malhas_ibge/`) dissolvidas por macrorregião. **Saída:** figuras e tabelas nesta pasta.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.desigualdade_territorial
```

> **Definição de caso:** CID de glaucoma **ou** procedimento específico de glaucoma em BPA individualizado/APAC (lista provisória, revisão clínica pendente). Saídas anteriores (só por CID, 2022 + 2024) em [`_definicao_cid/`](_definicao_cid/README.md); a comparação entre as definições está só na [04.08](../04.08_definicao_caso/README.md). **Os resultados desta análise mudaram de sentido com a definição** (ver item 11).
>
> **O que continua confundindo:** o PR registra o tratamento como procedimento 03.03 (um registro por paciente-mês) e SC como dispensação 06.04 (uma linha por frasco). Taxas de registros entre macrorregiões de estados diferentes ainda misturam o modo de faturar. A comparação por pacientes em tratamento está na [04.09](../04.09_atendimentos_esperados/README.md).

## Perguntas

- **Item 10:** como a taxa padronizada por idade se distribui entre as 19 macrorregiões no início (2010–2012) e no fim (2022–2024) do período?
- **Item 11:** a variação entre macrorregiões de um mesmo estado supera a variação entre estados?
- **Item 12:** onde há mais ou menos registros do que o esperado pela estrutura etária (razão observado/esperado)?

## Método

- Unidade: macrorregião de saúde de **residência** (PR 4, RS 7, SC 8). Segundo período 2022–2024 (2023 com população interpolada). Taxa do período = soma dos registros ÷ soma dos habitantes-ano.
- **Item 10:** padronização direta, população-padrão Sul 2010, 8 faixas; mesma escala nos dois mapas.
- **Item 11:** boxplot das 19 taxas por estado nos dois períodos (escala log). Decomposição da variância do log das taxas: soma de quadrados entre estados ÷ total.
- **Item 12:** padronização indireta. Esperado = Σ (população da macrorregião na faixa × taxa do Sul na faixa), 2022–2024; O/E = observado ÷ esperado; IC 95% de Byar. Painéis com todos os registros e sem o suspeito (H40.0). Escala divergente em log, centrada em 1. Conferência: no Sul, Σ observado = Σ esperado = 1.414.515.

## Resultados

![Taxa padronizada por macrorregião](fig10_mapa_taxa_padronizada_macro.png)

> **Mapas refeitos no plano 0009** (tarefa 2). Mudou a apresentação: SIRGAS 2000 / Brazil Polyconic, escala gráfica, norte, fonte da malha (IBGE 2022), legenda com a definição das classes e tamanho para 15 cm. As versões anteriores estão em [`_sem_escala/`](_sem_escala/README.md). Depois da correção da idade do SIH (plano 0009, tarefa 9), as tabelas mudam no máximo na 5ª casa decimal, e nenhum número deste README muda.

Taxa padronizada por 100 mil hab.-ano (`tab10_taxa_padronizada_macro.csv`), ordenada pelo segundo período:

| Macrorregião | 2010–2012 | 2022–2024 |
|---|---|---|
| RS · Vales | 18 | 542 |
| RS · Norte | 54 | 564 |
| SC · Serra Catarinense | 6 | 578 |
| RS · Centro-Oeste | 133 | 661 |
| PR · Macrorregião Oeste | 504 | 676 |
| SC · Meio Oeste | 7 | 677 |
| PR · Macrorregional Norte | 1.204 | 692 |
| PR · Macrorregional Leste | 382 | 741 |
| RS · Missioneira | 98 | 952 |
| SC · Foz do Rio Itajaí | 39 | 1.033 |
| SC · Grande Florianópolis | 184 | 1.072 |
| RS · Metropolitana | 145 | 1.224 |
| SC · Vale do Itajaí | 132 | 1.358 |
| SC · Planalto Norte e Nordeste | 13 | 1.552 |
| SC · Grande Oeste | 63 | 1.622 |
| RS · Serra | 288 | 2.024 |
| SC · Sul | 12 | 2.218 |
| PR · Macrorregional Noroeste | 478 | 2.398 |
| RS · Sul | 200 | 2.488 |

- **O PR deixou de ser a região "sem glaucoma".** Na definição só por CID, o PR · Norte tinha 12 por 100 mil em 2022–2024 e o PR · Leste 45; agora têm 692 e 741, e o PR · Noroeste (2.398) é a segunda taxa mais alta do Sul. A "inversão do mapa" entre os períodos, descrita na versão anterior, era em boa parte o CID deixando de ser preenchido nas APAC do PR (04.02).
- Ainda há mudança grande no tempo: SC sai de 6–184 em 2010–2012 para 578–2.218 em 2022–2024 (entrada da dispensação 06.04 a partir de 2014–2015, 04.03).
- A amplitude entre macrorregiões em 2022–2024 é de ~4,6 vezes (542 a 2.488), contra ~200 vezes na definição só por CID.

![Boxplot por estado](fig11_boxplot_macro_por_estado.png)

Decomposição da variância do log das taxas padronizadas (`tab11_decomposicao_variancia.csv`):

| Período | Entre estados | Dentro dos estados | Medianas RS / SC / PR | Máx ÷ mín dentro de RS / SC / PR |
|---|---|---|---|---|
| 2010–2012 | 58% | 42% | 133 / 26 / 491 | 15,7 / 32,9 / 3,2 |
| 2022–2024 | 2% | 98% | 952 / 1.215 / 716 | 4,6 / 3,8 / 3,5 |

- **Em 2022–2024, quase toda a variação está dentro dos estados (98%)**, e as medianas dos três estados ficam próximas (716 a 1.215). Na definição só por CID era o contrário (64% entre estados), mas aquela diferença entre estados era sobretudo o preenchimento do CID. A hipótese de que a variação dentro dos estados supera a entre estados **se sustenta** na definição ampliada, com a ressalva do modo de faturar (acima) e de que a definição é provisória.
- Dentro de cada estado a variação é de 3,5 a 4,6 vezes entre a macrorregião mais baixa e a mais alta.
- Com 19 unidades (4 no PR) a decomposição é descritiva, sem inferência.

![Observado/esperado](fig12_mapa_observado_esperado.png)

O/E 2022–2024 (`tab12_observado_esperado_2022_2024.csv`): de **0,46** (RS · Norte e RS · Vales) a **2,05** (PR · Macrorregional Noroeste). Acima de 1,5: PR · Noroeste (2,05), RS · Sul (2,04), SC · Sul (1,93), RS · Serra (1,57). Abaixo de 0,6: RS · Norte (0,46), RS · Vales (0,46), SC · Serra Catarinense (0,49), RS · Centro-Oeste (0,51), PR · Oeste (0,55), PR · Norte (0,59), SC · Meio Oeste (0,59).

- **Cada estado tem macrorregiões acima e abaixo do esperado**; não há mais um estado inteiro abaixo.
- **O suspeito (H40.0) muda o RS · Sul:** sem ele, o O/E cai de 2,04 para 0,33. O RS · Sul registra muito H40.0; nas demais o padrão se mantém.
- Os IC 95% são estreitíssimos (ex.: 2,03–2,05) porque as contagens são grandes; eles só refletem variação de Poisson e não incluem sobredispersão nem erro de registro. Não interpretar "significância" aqui.
- O/E não é risco de doença: mede registro de atendimento em relação ao esperado pela idade.

## Tabela consolidada por macrorregião (plano 0009, tarefa 3)

`tabela_macrorregioes_consolidada.py` → `tab_macrorregioes_consolidada.csv` (+ `.md`), comando `python -m src.analises.tabela_macrorregioes_consolidada`.
- **De onde vêm as colunas:** cada coluna é **lida** da tabela de origem, e nada é recalculado:
  - Nº: 04.13;
  - taxas de registros: tab10;
  - O/E de registros: tab12;
  - pacientes: 04.11 `tab_pacientes_macro_2022_2024.csv`;
  - % esperados em tratamento: 04.09 `tab_oe_externo_macro_2022_2024.csv`.
- **Conferência célula a célula:** o script relê o texto das origens pelo código da macrorregião e confere 266 células (✓).
- **Única coluna derivada:** pacientes/mês = soma das médias mensais dos 3 anos ÷ 3.
- **Ressalvas de leitura:**
  - **Pacientes/mês** é média de 2022–2024.
  - **O IC do O/E de pacientes** é o da 04.11, calculado sobre a soma dos 3 anos, e supõe independência entre os anos ([formulas_implementadas.md](../formulas_implementadas.md)).
  - **A % de esperados** usa a prevalência por faixa etária (Sakata et al., 2007; 04.09, desde o plano 0010). Até o plano 0011 a tabela trazia a prevalência plana de 3,4% (versão em `_antes_plano0011/`).

| UF | Nº | Macrorregião | Taxa reg. 2010–12 | Taxa reg. 2022–24 | O/E reg. (IC 95%) | O/E reg. sem H40.0 | Pacientes/mês | Taxa pac. | O/E pac. (IC 95%) | % esperados em tratamento |
|---|---|---|---|---|---|---|---|---|---|---|
| PR | 4 | Macrorregiao Oeste | 504 | 676 | 0,55 (0,55–0,56) | 0,37 | 514 | 19,4 | 0,47 (0,44–0,49) | 1,4 |
| PR | 3 | Macrorregional Leste | 382 | 741 | 0,65 (0,64–0,65) | 0,72 | 2.342 | 34,4 | 0,84 (0,82–0,86) | 2,6 |
| PR | 2 | Macrorregional Noroeste | 478 | 2.398 | 2,05 (2,04–2,06) | 2,29 | 2.906 | 109,0 | 2,59 (2,54–2,65) | 7,9 |
| PR | 1 | Macrorregional Norte | 1.204 | 692 | 0,59 (0,59–0,60) | 0,66 | 1.002 | 35,8 | 0,85 (0,82–0,88) | 2,6 |
| RS | 11 | Centro-Oeste | 133 | 661 | 0,51 (0,50–0,52) | 0,45 | 241 | 16,2 | 0,37 (0,34–0,40) | 1,1 |
| RS | 10 | Metropolitana | 145 | 1.224 | 1,06 (1,06–1,07) | 1,14 | 3.441 | 50,2 | 1,21 (1,18–1,23) | 3,7 |
| RS | 9 | Missioneira | 98 | 952 | 0,77 (0,76–0,78) | 0,85 | 391 | 28,7 | 0,66 (0,63–0,70) | 2,1 |
| RS | 8 | Norte | 54 | 564 | 0,46 (0,45–0,46) | 0,51 | 325 | 17,1 | 0,40 (0,38–0,43) | 1,2 |
| RS | 7 | Serra | 288 | 2.024 | 1,56 (1,55–1,57) | 1,73 | 337 | 19,7 | 0,48 (0,45–0,51) | 1,5 |
| RS | 6 | Sul | 200 | 2.488 | 2,04 (2,03–2,05) | 0,33 | 237 | 15,3 | 0,37 (0,34–0,39) | 1,1 |
| RS | 5 | Vales | 18 | 542 | 0,46 (0,46–0,47) | 0,49 | 311 | 22,2 | 0,53 (0,50–0,56) | 1,6 |
| SC | 16 | Foz do Rio Itajai | 39 | 1.033 | 0,89 (0,88–0,90) | 0,99 | 361 | 39,3 | 0,95 (0,89–1,01) | 2,9 |
| SC | 15 | Grande Florianopolis | 184 | 1.072 | 0,93 (0,92–0,94) | 1,04 | 663 | 39,0 | 0,95 (0,91–0,99) | 2,9 |
| SC | 14 | Grande Oeste | 63 | 1.622 | 1,38 (1,37–1,39) | 1,47 | 611 | 55,6 | 1,32 (1,26–1,38) | 4,0 |
| SC | 18 | Meio Oeste | 7 | 677 | 0,59 (0,58–0,60) | 0,66 | 210 | 25,1 | 0,61 (0,56–0,66) | 1,9 |
| SC | 13 | Planalto Norte e Nordeste | 13 | 1.552 | 1,34 (1,33–1,35) | 1,49 | 1.104 | 62,3 | 1,52 (1,47–1,57) | 4,6 |
| SC | 19 | Serra Catarinense | 6 | 578 | 0,49 (0,47–0,50) | 0,54 | 80 | 20,8 | 0,49 (0,43–0,56) | 1,5 |
| SC | 12 | Sul | 12 | 2.218 | 1,93 (1,92–1,94) | 2,15 | 1.302 | 91,3 | 2,22 (2,15–2,29) | 6,8 |
| SC | 17 | Vale do Itajai | 132 | 1.358 | 1,15 (1,14–1,16) | 1,02 | 586 | 42,1 | 1,02 (0,97–1,07) | 3,1 |

Decomposição da variância do log da taxa padronizada entre as 19 macrorregiões, 2022–2024: entre estados 2,4% em registros (04.06, tab11) e 29,5% em pacientes em tratamento (04.11).

## Limitações

- Regionalização tratada como fixa no período.
- Registro de atendimento, não prevalência; diferenças entre macrorregiões misturam oferta de serviço, regime de faturamento (procedimento 03.03 × dispensação 06.04) e uso do H40.0 (04.02, 04.03).
- Lista de procedimentos sem revisão clínica, que ficou fora do escopo do mestrado (decisão do pesquisador, plano 0011): a definição com os 28 procedimentos é a do trabalho, e o que ela pode incluir indevidamente é limitação; o teste de provocação de glaucoma (02.11.06.020-8), concentrado no RS (176.678 dos 182.991 registros recuperados), é o caso mais claro, e o efeito de tirá-lo está na sensibilidade da 04.08.
- Taxas de municípios não foram mapeadas aqui (instáveis em municípios pequenos; suavização prevista no plano geral §8).

## Atualização (plano 0011, tarefa 3): coluna "% esperados" da 04.09 atual

- **A tabela consolidada estava desatualizada:** a coluna "% esperados em tratamento" era da 04.09 com a prevalência plana. O README da 04.06 mostrava esses valores (ex.: PR · Noroeste 9,6; RS · Sul 1,4).
- **Primeira execução: a conferência célula a célula falhou, e foi correto.** O plano 0010 inseriu a coluna `casos_esperados_primario` na 04.09, e a releitura por posição (coluna 14) passou a cair em `oe_f4`. O valor montado pelo nome estava certo; a referência apontava para a coluna errada.
- **Correção:** posição 15, mais uma trava nova: o script confere o nome do cabeçalho na posição lida e para se a origem mudar de forma. Nenhuma tolerância mudou.
- **Conferência do plano:** RS · Sul (4309) = 1,1378 e PR · Noroeste (4106) = 7,9313, iguais a `04.09/tab_oe_externo_macro_2022_2024.csv`. As 266 células conferem.
- **Só a coluna % esperados mudou** (19 valores). Versão anterior em `_antes_plano0011/`.

