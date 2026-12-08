# 04.11 — Pacientes em tratamento por macrorregião, ano e faixa etária

**Data:** 2026-12-03 (plano 0008, tarefa 4). **Script:** `pacientes_macrorregiao.py`. **Entrada:** `raw/sus/sia_glaucoma_procedimento.parquet` (`python -m src.extract_sia_procedimento`), população por faixa (etapa 03), laudos AM (`processed/apac_glaucoma_pacientes_macro_ano.parquet`, `python -m src.apac_glaucoma_laudos`), tabela da 04.09. **Saída:** tabelas e figuras nesta pasta, `pacientes_explorer.json` (seletor de medida do Explorer) e a base mensal `processed/glaucoma_pacientes_mun_faixa_mes.parquet`.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.apac_glaucoma_laudos --workers 3      # só se os laudos mudarem (conferência 3)
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.atendimentos_esperados      # 04.09 antes (conferência 1)
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.pacientes_macrorregiao      # termina com código 1 se alguma conferência falhar
```

> **Desfecho principal da dissertação** (decisão do pesquisador, 2026-12-03): paciente em tratamento no mês. Esta análise é o insumo da hipótese principal e do modelo espacial (04.12). **Provisório:** a lista de procedimentos ainda depende da revisão clínica.

## O que é medido

- **Paciente em tratamento no mês** = APAC distinta (`PA_AUTORIZ`) numa competência, entre as que têm algum procedimento da definição ampliada, atribuída ao município de residência (`comum/pacientes_apac.py`).
- **Regra única para linhas divergentes** da mesma APAC na mesma competência: fica a linha de menor idade e, empatando, a de menor código de município. Na base, **0** APAC-mês têm idade (ou faixa) divergente e **162 de 2.121.926** têm município divergente. Antes valia a primeira linha do arquivo.
- **Pacientes-mês** = soma dos meses do ano; **média mensal** = pacientes-mês ÷ meses com dado (12 em 2014–2025).
- **Taxas** por 100 mil habitantes (média mensal ÷ população): bruta e **padronizada por idade** (direta, padrão Sul 2010, 8 faixas). Lê-se como "quantos estão em tratamento num mês típico, por 100 mil".
- **Esperado e O/E**, por padronização indireta:
  - na tabela por ano, a referência são as taxas do Sul por faixa somadas em 2016–2025, de modo que o O/E anual carrega a tendência do Sul;
  - no mapa de 2022–2024, a referência são as taxas do Sul do mesmo período.
- **IC 95% de Byar** sobre a média mensal (≈ pessoas em tratamento), não sobre os pacientes-mês. A mesma pessoa aparece até 12 vezes no ano, e tratar pacientes-mês como Poisson independente estreitaria o intervalo cerca de √12 vezes.
- **Janela analítica 2016–2025; 2014–2015 só descritivo.** Há APAC de glaucoma desde 2012, mas poucas fora do PR (em 2012, média mensal de 146 no RS e 71 em SC). Por isso 2012–2013 ficam só na base mensal.
- **Limitação da medida:** só o tratamento faturado por APAC. Ficam de fora a consulta em BPA individualizado e quem trata fora da APAC (fora da política, saúde suplementar, compra direta).

## Conferências (`tab_conferencias.csv`)

| Conferência | Resultado |
|---|---|
| 1. Soma da base por UF × ano = pacientes por mês da 04.09 | ✓ 42 células, diferença máxima 0,00003 |
| 2. Base × recontagem independente do arquivo da extração (UF pelo prefixo do código do município, sem a regra única e sem a tabela de municípios) | ✓ 45 células; diferença total de 17 pacientes-mês (máx. 4 numa célula), abaixo das 162 APAC-mês com município divergente |
| 3. SC: média mensal por macrorregião ≤ pacientes distintos no ano nos laudos AM | **✗ falhou em 3 de 96 células:** SC-4215 Foz do Rio Itajaí 2017 (315 > 311), SC-4218 Serra Catarinense 2015 (4 > 1) e 2017 (6,1 > 6) |

A conferência 3 falhou e **não foi afrouxada**. As três células são pequenas ou ficam no limite (315 contra 311 é +1%), e há duas explicações possíveis que esta análise não separa:
- o município de residência na APAC (produção) e no laudo AM pode divergir;
- uma APAC de tratamento pode não ter laudo AM no mesmo ano. Nas outras 93 células, a média mensal fica abaixo dos pacientes distintos, como deve.

Antes de usar SC-4218 em 2015–2017, vale olhar os registros. Na janela do modelo, só 2017 é afetado.

**Investigação (plano 0009, tarefa 10;** `investigacao_sc_laudos.py`, `python -m src.analises.investigacao_sc_laudos`**).** Releitura dos 147 arquivos AM de SC; reproduz os pacientes distintos da conferência original nas 88 células de 2014–2025. As APAC das três células foram classificadas pelo número (`PA_AUTORIZ` = `AP_AUTORIZ`) em `tab_conferencia_sc_investigacao.csv`:

| Célula | APAC | Laudo no ano, mesma macro | H1 laudo nos 3 meses antes | H2 laudo em outra macro | H3 sem registro AM |
|---|---|---|---|---|---|
| SC-4215 2017 | 1.905 | 1.146 | 0 | 0 | 759 |
| SC-4218 2015 | 45 | 2 | 0 | 0 | 43 |
| SC-4218 2017 | 37 | 21 | 0 | 0 | 16 |

- **H1 (laudo publicado no ano anterior) não explica nenhuma APAC.**
  - Com a janela "ano + 3 meses" aplicada a todas as células (`tab_conferencia_sc_janela.csv`), falham 2 de 88 em vez de 3.
  - SC-4215 2017 passa (332 ≥ 315), mas não por H1.
  - A janela **não foi adotada**, e a falha continua registrada.
- **H2 também não explica nenhuma.**
- **A causa é H3:** APAC sem nenhum registro AM com o mesmo número.
  - É comum em SC no começo da série. Pela mediana entre as macrorregiões da % de APAC sem laudo AM de glaucoma: 51% em 2015, 24% em 2016, 27% em 2017, 11% em 2018, 8% em 2019 e menos de 2% de 2021 em diante.
  - **A conferência 3 é uma referência fraca em 2015–2018.** Ela falha onde essa % é alta e a margem é pequena.

## Resultados

**Média mensal de pacientes por estado** (`pacientes_explorer.json`):

| Ano | PR | RS | SC | Sul |
|---|---|---|---|---|
| 2016 | 4.663 | 760 | 2.799 | 8.221 |
| 2019 | 6.353 | 3.368 | 3.530 | 13.252 |
| 2022 | 5.946 | 4.460 | 4.546 | 14.952 |
| 2025 | 9.347 | 6.350 | 5.893 | 21.590 |

Taxa padronizada do Sul: 24,0 por 100 mil em 2016, 37,3 em 2022 e 50,9 em 2025.

![Mapa](fig_mapa_pacientes_macro.png)

> Mapa refeito no plano 0009 (tarefa 2) com escala, norte, SIRGAS 2000, fonte da malha e classes na legenda; versão anterior em [`_sem_escala/`](_sem_escala/README.md). Nenhum número mudou.

**2022–2024, por macrorregião** (`tab_pacientes_macro_2022_2024.csv`):
- **Taxa padronizada:** de 15,3 por 100 mil em RS · Sul a 109,0 em PR · Macrorregional Noroeste, uma amplitude de 7,1 vezes no Sul.
- **O/E:** de 0,37 em RS · Sul e RS · Centro-Oeste a 2,59 no PR · Noroeste, com SC · Sul em 2,22.
- **Nenhum estado é homogêneo.** O PR tem o Noroeste (109) e o Oeste (19); SC vai de 21 a 91; o RS tem a Metropolitana em 50 e o resto entre 15 e 29.

![Boxplot](fig_boxplot_pacientes_por_estado.png)

**Decomposição descritiva da variância** do log da taxa padronizada (`tab_decomposicao_variancia_pacientes.csv`):

| | Entre estados | Dentro dos estados | Mediana RS / SC / PR |
|---|---|---|---|
| Pacientes, 2016–2018 | 46,1% | 53,9% | 9,0 / 35,1 / 42,8 |
| **Pacientes, 2022–2024** | **29,5%** | **70,5%** | 19,7 / 40,7 / 35,1 |
| *Registros (04.06), 2022–2024* | *2,4%* | *97,6%* | — |

**Referência cruzada com a 04.06, só para leitura; a 04.06 não foi refeita.**
- **Contando pacientes, a diferença entre estados volta a pesar:** 29,5% da variância em 2022–2024, contra 2,4% contando registros. Os registros escondiam essa parte: o RS tem mais linhas por paciente do que SC e PR (regime de faturamento, plano 0007).
- **A maior parte da variação continua dentro dos estados.**
- **O caso mais forte é RS · Sul:** O/E de 2,04 em registros (04.06) e de 0,37 em pacientes. O excesso de registros ali não corresponde a mais gente em tratamento por APAC (ver a sensibilidade sem o teste de provocação na 04.08).
- **Entre 2016–2018 e 2022–2024, a parte entre estados caiu** (de 46% para 29%). É sobretudo o RS se aproximando dos outros: a mediana do RS passou de 9,0 para 19,7.

## Limitações

- Mede tratamento faturado por APAC, não doença; desigualdade aqui é de acesso ao tratamento registrado (e de onde há serviço credenciado), não de prevalência.
- A idade é a do registro; a faixa do mesmo paciente pode mudar de um ano para o outro.
- Decomposição descritiva com 19 unidades (4 no PR): sem inferência.
- Lista de procedimentos sem revisão clínica, que ficou fora do escopo do mestrado (decisão do pesquisador, plano 0011): a definição com os 28 procedimentos é a do trabalho, e o que ela pode incluir indevidamente é limitação; o teste de provocação não aparece em APAC, então não afeta esta medida (04.08).
