# 04.15 — Validação da contagem de pacientes em tratamento

**Data:** 2026-12-04 (plano 0010, tarefa 3). **Script:** `validacao_pacientes.py`.

O desfecho principal (04.11) supõe que **uma APAC distinta por competência = uma pessoa em tratamento naquele mês**. Esta análise mede três riscos dessa suposição e gera contagens alternativas **como sensibilidade**. **A contagem principal não muda**; a troca é decisão do pesquisador.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.validacao_pacientes --workers 4   # código 1 se alguma conferência falhar
```

**Entradas:**
- APAC-mês da 04.11 (`comum/pacientes_apac.apac_mes`);
- procedimentos de cada APAC-mês, da extração por procedimento (`raw/sus/sia_glaucoma_procedimento.parquet`);
- 590 arquivos de laudo AM (RS, SC, PR, 2010–2026) do bruto;
- tabelas publicadas da 04.09, 04.10 e 04.11, usadas só como referência.

O cartão SUS (`AP_CNSPCN`, já criptografado na fonte) vira hash em memória e nunca é gravado; só contagens saem do script.

## Conferências (`tab_conferencias.csv`), todas passaram

| Conferência | Referência independente | Resultado |
|---|---|---|
| 1a. Contagem atual reproduz a 04.11 | `tab_pacientes_macro_2022_2024.csv` e `tab_decomposicao_variancia_pacientes.csv` | ✓ taxa e O/E das 19 macrorregiões (dif. máx. 0,00005); entre estados 29,463% = 29,463% |
| 1b. Contagem atual reproduz a 04.09 | `pct_esperados_em_tratamento` de `tab_esperado_uf_ano.csv` | ✓ dif. máx. 0,00005 p.p. |
| 1c. Contagem atual reproduz a 04.10 | média de 2025 no `projecao_explorer.json` | ✓ diferença ≤ 0,05, a meia unidade da casa decimal gravada no JSON |
| 2. Alternativa ≤ atual em cada célula | contagem atual por município × faixa × mês (373.735 células) | ✓ 0 células acima, em 3c e em 3d |
| 3. APAC só de consulta em 2024 | tabela do README da 04.09 (PR 10.920, RS 2.212, SC 7) | ✓ igual, contando pela UF do arquivo, como a 04.09 |
| 4. Laudos AM lidos | nº de registros do cabeçalho DBF no manifesto do bruto | ✓ 590 de 590 arquivos |

**Sobre a conferência 3:** a tabela da 04.09 conta pela UF do arquivo, que é a do estabelecimento. O efeito da 3d usa a residência, como o desfecho: em 2024, PR 10.902, RS 2.214 e SC 10.

## 3a. Mais de uma APAC por pessoa (laudos AM)

**Laudos usados:** os que têm procedimento principal de glaucoma. O mês é a **competência do laudo** (`AP_CMP`). Para cada UF × competência foram contadas APAC distintas, pessoas distintas e quantas pessoas têm 1, 2 ou 3+ APAC no mês (`tab_3a_apac_por_pessoa_uf_mes.csv`). A tabela anual (`tab_3a_apac_por_pessoa_uf_ano.csv`) soma APAC-mês e pessoa-mês.

**Resultado: em nenhum UF × ano a razão APAC ÷ pessoa passa de 1,05.**
- **SC (2015–2025):** a razão fica entre 1,0001 e 1,0019 no ano.
- **RS (2016–2025):** entre 1,003 e 1,024 no ano; o máximo de um mês é 1,038.
- **PR:** quase não tem laudo AM de glaucoma (77 APAC em 2014–2015).

Pela regra do plano, **a contagem alternativa por pessoa distinta não foi gerada**.

Em todos os anos, nenhuma APAC tem dois cartões, e nenhuma APAC de laudo de glaucoma está sem cartão.

**Armadilha encontrada (contagem pela competência do laudo, não pelo mês do arquivo):**
- **O que acontece:** faltam arquivos AM do RS em alguns meses: 2020-11, 2022-06 a 2022-08 e 2024-04 a 2024-05. O arquivo seguinte traz laudos de várias competências. O de RS 2022-09, por exemplo, tem 9.930 APAC, cerca de quatro meses.
- **Efeito na primeira rodada:** ela contou pelo mês do arquivo. Deu razão acima de 1,05 no RS em 2020 (1,07), 2022 (1,33) e 2024 (1,12). Num único arquivo, a razão chegou a 3,08, porque a mesma pessoa aparecia com a APAC de cada competência. Não era mais de uma APAC por pessoa no mesmo mês.
- **Onde fica o diagnóstico:** a contagem por arquivo, com o número de competências de cada um, está em `tab_3a_arquivos_am.csv`.

## 3b. A mesma APAC com 03.03 e 06.04 (`tab_3b_apac_0303_e_0604_uf_ano.csv`)

**Nenhuma APAC-mês tem procedimentos dos dois regimes**, em nenhum UF e ano de 2014 a 2025. Tratamento (03.03) e dispensação (06.04) são sempre APAC diferentes. A contagem atual já trata cada APAC uma vez; este resultado só descreve a estrutura.

## 3c. Dupla contagem entre regimes no RS (`tab_3c_limite_inferior_uf_ano.csv`, `tab_3c_limite_inferior_macro_ano.csv`)

As APAC 03.03 não têm laudo publicado e, portanto, não têm cartão. Por isso a sobreposição de pessoas entre os regimes não pode ser medida e é tratada como um intervalo, por município de residência × competência:
- A = APAC sem 06.04 (03.03, 03.01, 02.11, 04.05);
- B = APAC com 06.04;
- limite superior = A + B (a contagem atual);
- limite inferior = max(A, B), que supõe sobreposição total.

Para ter a faixa etária, cada célula município × mês do RS recebe o fator max(A, B) ÷ (A + B), igual em todas as faixas.

**RS, redução do limite inferior em relação à contagem atual:**

| Ano | A | B | Atual | Limite inferior | Redução |
|---|---|---|---|---|---|
| 2016 | 6.902 | 2.212 | 9.114 | 8.412 | 7,7% |
| 2017 | 12.009 | 11.745 | 23.754 | 20.417 | 14,0% |
| 2022 | 25.350 | 28.167 | 53.517 | 47.764 | 10,7% |
| 2024 | 36.532 | 35.228 | 71.760 | 63.030 | 12,2% |
| 2025 | 35.421 | 40.779 | 76.200 | 66.196 | 13,1% |

(APAC-mês no ano.)

A redução se concentra onde os dois regimes coexistem no mesmo município: RS · Metropolitana (14% em cada ano de 2022–2024), Norte, Vales, Centro-Oeste e Missioneira (até 11% a 19% em algum ano). Em RS · Sul e Serra quase tudo é 06.04, e a redução fica entre 1% e 2%.

## 3d. APAC só de consulta diagnóstica (`tab_3d_so_consulta_uf_ano.csv`, `tab_3d_so_consulta_macro_ano.csv`)

APAC-mês cujo único procedimento da definição é a consulta 03.01.01.010-2. Em 2024, por residência:

| UF | APAC só de consulta | % das APAC-mês |
|---|---|---|
| PR | 10.902 | 11,4% |
| RS | 2.214 | 3,1% |
| SC | 10 | 0,02% |

## Efeito nos números da dissertação

> **Prevalência:** desde o plano 0011 (tarefa 2) os percentuais usam a prevalência por faixa etária da 04.09 atual (Sakata et al., 2007; plano 0010, tarefa 7). A versão com a prevalência plana (3,4%) está em `_antes_plano0011/`. A variação relativa de cada variante (`pct_mudanca`) ficou **igual até a última casa gravada** nas 54 linhas, como tinha de ser: o denominador não depende da contagem. (`tab_efeito_numeros_dissertacao.csv`, `tab_efeito_macro_2022_2024.csv`)

Cada variante muda uma coisa só: a 3c muda apenas o RS, e a 3d retira as APAC só de consulta nos três estados.

**% das pessoas esperadas em tratamento (04.09, prevalência por faixa etária):**

| UF | Ano | Atual | Limite inferior RS (3c) | Sem consulta (3d) |
|---|---|---|---|---|
| PR | 2022 / 2024 / 2025 | 2,98 / 3,87 / 4,51 | igual | 2,62 / 3,43 / 3,94 |
| RS | 2022 / 2024 / 2025 | 2,05 / 2,66 / 2,83 | 1,83 / 2,34 / 2,46 | 1,99 / 2,58 / 2,75 |
| SC | 2022 / 2024 / 2025 | 3,60 / 4,01 / 4,34 | igual | 3,57 / 4,01 / 4,34 |
| Sul | 2022 / 2024 / 2025 | 2,75 / 3,42 / 3,81 | 2,66 / 3,30 / 3,66 | 2,59 / 3,23 / 3,56 |

**Macrorregiões, 2022–2024 (04.11):**

| Medida | Atual | 3c | 3d |
|---|---|---|---|
| % da variância entre estados | **29,5%** | **36,0%** | **29,1%** |
| Amplitude da taxa padronizada (máx ÷ mín) | 7,1 | 7,7 | 6,7 |
| Menor taxa padronizada | RS · Sul 15,3 | RS · Centro-Oeste 14,2 | RS · Centro-Oeste 15,0 |
| Maior taxa padronizada | PR · Noroeste 109,0 | PR · Noroeste 109,0 | PR · Noroeste 99,8 |

O que muda:
- **3c:** o RS cai e se afasta dos outros dois estados, por isso a parte entre estados sobe. As maiores quedas são em RS · Metropolitana (taxa de 50,2 para 43,1; O/E de 1,21 para 1,08), Norte e Centro-Oeste. O O/E das macrorregiões de SC e PR sobe de 3% a 4%, porque o total do Sul, base do esperado, diminui.
- **3d:** o PR é o que mais cai (Norte de 35,8 para 28,8; Noroeste de 109,0 para 99,8). A parte entre estados quase não muda.

**Ponto de partida das projeções (04.10), média mensal de pacientes em 2025:**

| Território | Atual | 3c | 3d |
|---|---|---|---|
| Sul | 21.590 | 20.756 (−3,9%) | 20.219 (−6,3%) |
| RS | 6.350 | 5.516 (−13,1%) | 6.166 (−2,9%) |
| SC | 5.893 | igual | 5.891 (−0,03%) |
| PR | 9.347 | igual | 8.161 (−12,7%) |

As projeções não foram refeitas.

## Leitura

- **Ameaça 3a, mais de uma APAC por pessoa na dispensação:** não se confirma onde há laudo. Em SC a razão é praticamente 1; no RS, menos de 2,5% de excesso.
- **Ameaças 3c e 3d:** têm efeito da ordem de 10% a 13% no estado afetado, RS e PR respectivamente. A 3c muda a conclusão descritiva da 04.11 sobre a variação entre estados (29,5% → 36,0%).
- **O que vai para o modelo:** as duas contagens entram como sensibilidade no BYM2 (plano 0010, tarefa 8).
- **Fica com o pesquisador:** decidir se a consulta diagnóstica isolada deve sair da contagem principal.

## Atualização (plano 0011, tarefa 2): prevalência por faixa etária

A `tab_efeito_numeros_dissertacao.csv` tinha sido gerada antes da tarefa 7 do plano 0010 e ainda usava a prevalência plana (Sul 2025 atual = 4,54). Regenerada lendo a 04.09 atual:
- **1b:** a contagem atual reproduz `pct_esperados_em_tratamento` da 04.09 (Sul 2025 3,8059; PR 4,5139; RS 2,8276; SC 4,3449);
- **`pct_mudanca`:** igual à versão anterior, texto a texto, nas 54 linhas;
- **sem mudança:** médias mensais do Sul em 2025 (21.590 atual, 20.756 na 3c, 20.219 na 3d) e parte entre estados (29,5%, 36,0% e 29,1%);
- **mudou:** só as 36 linhas de "% das pessoas esperadas" (`valor`, `valor_atual`, `diferenca`); todas as outras tabelas e conferências ficaram iguais.

