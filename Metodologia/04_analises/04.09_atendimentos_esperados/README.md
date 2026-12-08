# 04.09 — Atendimento registrado em relação ao esperado pela prevalência

**Data:** 2026-12-03 (plano 0007, tarefa 6; nova rodada no mesmo dia com a regra única das APAC, plano 0008, tarefa 4: muda 1–2 pacientes-mês por UF e ano, nenhum número deste README). **Script:** `atendimentos_esperados.py` (pacientes por APAC em `comum/pacientes_apac.py`). **Entrada:** cubo municipal (definição ampliada), população por faixa etária, `raw/sus/sia_glaucoma_procedimento.parquet`, `processed/apac_glaucoma_pacientes_ano.parquet` (`python -m src.apac_glaucoma_laudos`), `prevalencia_referencia.csv`. **Saída:** tabelas e figuras nesta pasta.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.apac_glaucoma_laudos      # pacientes distintos nos laudos AM (validação)
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.atendimentos_esperados
```

> **Prevalência:** perfil por faixa etária do Projeto Glaucoma (Sakata et al., 2007, Tabela 3), desde o plano 0010; a versão plana (3,4% em 40+) está em `_prevalencia_plana/`. A frequência de acompanhamento do PCDT (medida secundária de atendimentos) ainda precisa ser conferida na portaria.

## Atualização do plano 0010 (2026-12-04): prevalência por faixa etária

**A prevalência deixou de ser plana.** Antes eram 3,4% para todas as faixas de 40 anos ou mais. Agora vale o perfil por idade do Projeto Glaucoma (Sakata et al., 2007, Tabela 3), em `prevalencia_referencia.csv`:
- glaucoma primário da faixa × 56/52: 40–49 anos 1,25%; 50–59 3,66%; 60–69 5,67%; 70 ou mais 7,88%;
- zero abaixo de 40 anos;
- sensibilidade: só primário, sem o fator (colunas `*_primario`).

**Conferência da transcrição (plano 0011, tarefa 6):** feita por código contra o PDF do artigo guardado no bruto (`bruto/literatura/sakata_2007_iovs/`, SHA-256 `b8a0e9d7…`), Tabela 3 na p. 4976. `conferir_sakata.py` extrai o texto da página com `pdftotext`, lê as frações casos/examinados de cada faixa e compara com o CSV: 19 de 19 conferências passaram (examinados, ângulo aberto e fechado por faixa, totais 1.636 / 40 / 12, "56 subjects … 3.4%"). Um teste de mutação (60–69 fechado 6 → 5) faz o script sair com código 1. `verificado` = sim e `pagina` = p. 4976 no CSV; nenhum valor de prevalência mudou. Resultado em `tab_conferencia_sakata.csv`.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.bruto.literatura --arquivo <pdf> --id sakata_2007_iovs --origem "…" --referencia "…" --sha256-prefixo b8a0e9d792a7595f
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.conferir_sakata [--registrar]
```

**Conferência:** aplicada aos examinados do estudo, a prevalência devolve 56,000 casos (56 ± 0,5). Ela roda antes de tudo, e o script sai com código 1 se falhar.

**% das pessoas esperadas em tratamento, por idade (plana entre parênteses):**

| Território | 2022 | 2024 | 2025 |
|---|---|---|---|
| PR | 2,98 (3,49) | 3,87 (4,54) | 4,51 (5,29) |
| RS | 2,05 (2,55) | 2,66 (3,31) | 2,83 (3,51) |
| SC | 3,60 (4,13) | 4,01 (4,60) | 4,34 (4,99) |
| Sul | 2,75 (3,28) | 3,42 (4,09) | 3,81 (4,54) |

**Macrorregiões, 2022–2024:** de 1,14% (RS · Sul) a 7,93% (PR · Noroeste), razão de 7,0; com a prevalência plana, iam de 1,44% a 9,58%.

**As seções abaixo** trazem os números com a prevalência por faixa etária desde o plano 0011 (tarefa 3). As saídas da versão plana estão em `_prevalencia_plana/`, e a comparação completa em `00_planejamento/planos/0010/007_prevalencia_faixa_etaria.md`.

## Pergunta

Quanto do cuidado que a epidemiologia faria esperar aparece registrado no SUS? É o denominador externo pedido no plano 0007: em vez de comparar cada macrorregião com a média do Sul (O/E interno, 04.06), comparar com o número de pessoas com glaucoma que ela deveria ter.

## Método

- **Pessoas com glaucoma esperadas** = Σ por faixa etária (população da faixa × prevalência da faixa), por residência e ano.
- **Duas medidas do observado, porque o registro do tratamento difere por estado:**
  1. **Pacientes em tratamento por mês (medida principal):** APAC distintas (`PA_AUTORIZ`) por competência, entre as APAC com algum procedimento da definição ampliada, média mensal do ano. Razão = pacientes em tratamento ÷ pessoas com glaucoma esperadas. É comparável entre estados.
  2. **Atendimentos (a do prompt do plano 0007):** registros do SIA na definição ampliada sem a dispensação 06.04; esperado = pessoas esperadas × f, com f = 2, 3 ou 4 atendimentos por pessoa por ano. **Não serve para SC**, onde o tratamento é faturado justamente como 06.04 (ver abaixo).
- **Validação dos pacientes:** pacientes distintos por ano com laudo de APAC de glaucoma no AM (cartão SUS criptografado; só contagens), comparados com a média mensal de APAC. Existe só para SC e parte do RS: o PR não tem laudo AM de glaucoma desde 2016 (plano 0007, tarefa 3).

## Por que a medida de atendimentos não serve para comparar estados

APAC de glaucoma em 2024 por tipo de procedimento (APAC × mês):

| Conteúdo da APAC | PR | RS | SC |
|---|---|---|---|
| só consulta diagnóstica (03.01) | 10.920 | 2.212 | 7 |
| consulta + tratamento (03.01 + 03.03) | 16.212 | 7.700 | 0 |
| tratamento (03.03) | 68.737 | 26.611 | 156 |
| dispensação de colírio (06.04) | 0 | 35.228 | 64.159 |

Em SC quase toda APAC é dispensação 06.04 (componente especializado, com laudo no AM); no PR quase toda é procedimento 03.03; o RS usa os dois. Sem a 06.04, SC tem 8.653 atendimentos em 2024 para 134 mil pessoas esperadas (O/E = 0,02), o que mede o modo de faturar, não o acesso.

## Resultados

**Pacientes em tratamento por APAC, % das pessoas com glaucoma esperadas** (`tab_esperado_uf_ano.csv`, coluna `pct_esperados_em_tratamento`):

| Ano | PR | RS | SC | Sul |
|---|---|---|---|---|
| 2014 | 2,3 | 0,4 | 0,6 | 1,1 |
| 2016 | 2,7 | 0,4 | 2,8 | 1,7 |
| 2019 | 3,4 | 1,6 | 3,1 | 2,6 |
| 2022 | 3,0 | 2,0 | 3,6 | 2,8 |
| 2024 | 3,9 | 2,7 | 4,0 | 3,4 |
| 2025 | 4,5 | 2,8 | 4,3 | 3,8 |

- **Num mês típico de 2025, cerca de 21.600 pessoas estavam em tratamento de glaucoma por APAC no Sul, 3,8% das ~567 mil esperadas pela prevalência.** Os três estados ficam próximos (2,8% a 4,5%), ao contrário das taxas de registros, que variavam muito.
- A proporção sobe em todos os estados desde 2014, com maior velocidade no RS (0,4% → 2,8%).
- A proporção baixa **não é** "cobertura de 4%": parte das pessoas com glaucoma não tem diagnóstico, parte é atendida na saúde suplementar, parte trata fora da APAC (colírio comprado, Farmácia Popular, consulta sem APAC), e a prevalência vem de um único estudo de base populacional (Piraquara-PR).

![Pacientes em tratamento por macrorregião](fig_pacientes_tratamento_macro.png)

**Por macrorregião, 2022–2024** (`tab_oe_externo_macro_2022_2024.csv`): de 1,1% (RS · Sul e RS · Centro-Oeste) a 7,9% (PR · Macrorregional Noroeste). Acima de 4,5%: PR · Noroeste (7,9%), SC · Sul (6,8%), SC · Planalto Norte e Nordeste (4,6%). Abaixo de 2%: RS · Sul, RS · Centro-Oeste, RS · Norte (1,2%), PR · Oeste (1,4%), RS · Serra (1,5%), SC · Serra Catarinense (1,5%), RS · Vales (1,6%) e SC · Meio Oeste (1,9%).

- **O RS · Sul muda de lugar conforme a medida:** tem o maior O/E interno de registros (04.06, 2,04) e o menor percentual de pacientes em tratamento (1,1%). Boa parte do volume de registros dele é H40.0 (sem o suspeito, o O/E interno cai para 0,33), não paciente em tratamento contínuo.

**Validação** (`tab_pacientes_apac.csv`): em SC, 2022, a média mensal de APAC (4.546) corresponde a 82% dos pacientes distintos com laudo AM no ano (5.563): cada paciente aparece em parte dos meses, como esperado. No RS (2022: 4.459 por mês contra 3.757 distintos com laudo) a média mensal passa os pacientes com laudo porque inclui as APAC de procedimento 03.03, que não têm laudo AM. Os laudos por paciente-ano (SC ~9,5; RS ~7,5) são compatíveis com dispensação quase mensal.

**Atendimentos (medida secundária):** O/E com f = 3, Sul, de 0,04 (2010) a 0,22 (2025); por macrorregião de 0,00 (SC · Meio Oeste) a 0,58 (PR · Noroeste). Em SC o valor não tem leitura (acima). Figuras: `fig_oe_externo_macro.png`, `fig_oe_externo_uf_ano.png`.

## Limitações

- Prevalência de um único estudo (Piraquara-PR, 2007), aplicada por faixa etária de 10 anos (70 ou mais numa faixa só) a todo o Sul; sem variação por sexo nem por região.
- A APAC só capta quem é tratado nos serviços credenciados da política de glaucoma; tratamento fora dela não aparece.
- APAC distintas por mês contam pacientes-mês; um paciente com duas APAC no mesmo mês (raro) conta duas vezes.
- Lista de procedimentos sem revisão clínica, que ficou fora do escopo do mestrado (decisão do pesquisador, plano 0011): a definição com os 28 procedimentos é a do trabalho, e o que ela pode incluir indevidamente é limitação; o teste de provocação não aparece em APAC.

**Notas das figuras (plano 0015):** as notas de `fig_pacientes_tratamento_macro.png` e `fig_oe_externo_macro.png` diziam "prevalência … provisória"; agora dizem "prevalência por faixa etária do Projeto Glaucoma (Sakata et al., 2007; zero abaixo de 40 anos)". Só o texto mudou: CSVs idênticos byte a byte; as figuras anteriores estão em `_antes_plano0015/`.
