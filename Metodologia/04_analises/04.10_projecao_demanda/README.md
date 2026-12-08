# 04.10 — Projeção da demanda até 2050

**Data:** 2026-12-03 (plano 0007, tarefa 7); validação fora da amostra e nova rodada com a regra única das APAC no mesmo dia (plano 0008, tarefas 3 e 4). **Scripts:** `projecao_demanda.py`, `validacao_projecao.py`. **Entrada:** `raw/sus/sia_glaucoma_procedimento.parquet` (pacientes por APAC, `comum/pacientes_apac.py`), cubo de glaucoma, população por faixa (etapa 03), projeção da população do IBGE (revisão 2024, `bruto/ibge/projecao_2024/`), prevalência da 04.09. **Saída:** figuras, tabelas e `projecao_explorer.json` (aba Projeção do Explorer).

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.bruto.ibge --apenas projecao_2024                     # uma vez: espelha a planilha da projeção
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.projecao_demanda                      # alguns minutos (2 unidades × 4 territórios × 3 tetos × 200 réplicas)
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.validacao_projecao                     # validação fora da amostra (4 territórios × 4 modelos × 200 réplicas)
```

> **Unidade adotada como desfecho** (decisão do pesquisador, 2026-12-03, plano 0008): pacientes em tratamento no mês. Confirmação do orientador pendente.

> **Prevalência do teto:** perfil por faixa etária do Projeto Glaucoma (Sakata et al., 2007; 04.09), desde o plano 0010. O teto muda com a prevalência; a série muda com a lista de procedimentos.

## Atualização do plano 0016 (2026-12-06): SIA de 2026 republicado

O DATASUS republicou o SIA de 2025-10 a 2026-08 depois da extração, e ele foi reextraído por decisão do pesquisador. A série de 2014 a 2025 não mudou: a média mensal do Sul em 2025 segue 21.590. Mudaram os 8 meses de 2026, que entram no ajuste: a média mensal do Sul em 2026 foi de 22.878 para 23.283.

**Efeito na projeção (Sul, teto central):**
- **Cobertura:**
  - 2030: 35.968 → **36.701**;
  - 2040: 91.793 → **95.054**;
  - 2050: 204.762 → **214.126**, e a razão ao teto em 2050 foi de 22,4% → **23,4%**.
- **Tendência linear em 2050:** 55.576 → **55.922**.
- **Demográfico:** não muda.

**Por estado, 2050, cobertura:** o PR foi o que mais mudou, de 28.058 para **33.132** (de 8% para 10% do teto). RS e SC quase não mudaram.

**Comparação de modelos:** no PR os quatro seguem empatados (diferença < 1,3), e o menor AIC passou da Gompertz para a logística. No Sul a reta segue com o menor AIC.

**Validação fora da amostra:** idêntica. Ela usa 2014–2025.

Os números abaixo já são os novos. As saídas anteriores estão em `_antes_plano0016/`.

## Atualização do plano 0010 (2026-12-04): teto com prevalência por faixa etária

**O teto mudou.** Pessoas com glaucoma esperadas = população projetada por faixa × prevalência por faixa do Projeto Glaucoma (Sakata et al., 2007, Tabela 3), e não mais 3,4% plano para 40+. A sensibilidade multiplica o perfil por 2,5/3,4 e 4,3/3,4.

**Sul, 2050:**
- **Teto central:** 645.536 → **915.262**.
- **Demográfico e tendência linear:** não mudam de valor (34.493 e 55.576, este último 55.922 desde o plano 0016), porque não usam o teto; a razão ao teto cai para 0,038 e 0,061.
- **Cobertura, teto central:** 190.524 → **204.762**, razão ao teto de 0,295 → **0,224** (214.126 e 0,234 desde o plano 0016).

**RS 2050, cobertura, teto central:** 186.374 (88% do teto) → **254.855 (83%)** (255.028 desde o plano 0016).

**Validação fora da amostra:** a ordem dos modelos não muda; no Sul, a logística vai de 12,7% para 12,4% de MAPE, e a reta segue com 7,1%.

**As seções abaixo** trazem os números com a prevalência por faixa etária desde o plano 0011 (tarefa 3). As saídas da versão plana estão em `_prevalencia_plana/`, e a comparação completa em `00_planejamento/planos/0010/007_prevalencia_faixa_etaria.md`.

## Pergunta

Quantas pessoas o SUS do Sul vai ter em tratamento de glaucoma em 2030, 2040 e 2050, sob dois cenários: (1) só o envelhecimento da população muda; (2) o sistema continua ampliando o atendimento em direção a um teto epidemiológico, como na forma logística (Verhulst) proposta pelo orientador.

## Unidade: pacientes em tratamento por mês, não registros

O prompt do plano 0007 pedia atendimentos com teto = pessoas esperadas × 2, 3 ou 4 atendimentos por ano. Rodando assim, **SC desaparece**: o tratamento em SC é faturado como dispensação de colírio 06.04, que essa unidade exclui (04.09). A projeção de SC dava ~15 mil atendimentos por ano em 2030 para ~70 mil pacientes-mês observados em 2025, e o ajuste logístico de SC não convergia para nada interpretável (r ≈ 0, R² = 0,01).

**Unidade principal:** pacientes em tratamento por APAC num mês (APAC distintas por competência, média do ano), que vale para os dois modos de faturar. **Teto** = pessoas com glaucoma esperadas (prevalência por faixa etária × população projetada por faixa), com **sensibilidade na prevalência**: o perfil por idade multiplicado por 2,5/3,4 e 4,3/3,4 (o IC95% de 2,5% a 4,3% do Projeto Glaucoma); os rótulos 2,5 / 3,4 / 4,3 das tabelas indicam esse fator. A versão por atendimentos (f = 2/3/4) continua sendo gerada, com sufixo `_atendimentos`, só para referência; não ler SC nela.

## Método

- **Série:** mensal, 2014-01 a 2026-08, Sul e cada estado. 2026 tem 8 meses no FTP; a média mensal de 2026 (23.283 no Sul desde o plano 0016; era 22.878) fica acima da de 2025 (21.590), sem sinal de meses finais incompletos. Nenhum total anual de 2026 entra em média ou teto.
- **Cenário demográfico:** taxa de pacientes-mês por faixa etária e UF em 2023–2025 × população projetada pelo IBGE (revisão 2024; grupos quinquenais convertidos para as faixas do estudo). Faixa: as mesmas contas com as taxas de cada ano de 2022 a 2025.
- **Cenário de cobertura (logística com teto fixo):** pacientes(t) = K(t) · c(t) · sazonalidade(mês), c(t) = 1 / (1 + e^(−r(t − t0))). K(t) vem de fora (teto epidemiológico), o que resolve a falta de identificabilidade entre assíntota e ponto de inflexão. Ajuste por idade via K(t), que usa a população projetada por faixa; **não** por sexo. Mínimos quadrados no log com 11 efeitos de mês e **erro AR(1)** estimado junto (Levenberg–Marquardt). Intervalo de 95% por **reamostragem em blocos de 12 meses dos resíduos**, com reajuste em cada réplica (200 réplicas, semente fixa). Meses com resíduo padronizado > 4 no primeiro ajuste são excluídos e listados (`tab_meses_excluidos.csv`: só SC, 2014-01).
- **Refaz o ajuste, não reescala:** cada teto (2,5/3,4/4,3%) é um ajuste próprio.
- **Comparação de forma funcional** (mesma resposta, log, AR(1), teto central): linear, exponencial, logística e Gompertz por AIC e BIC.
- **Território:** ajuste no Sul e em cada estado. Macrorregiões não recebem curva própria (3 parâmetros, 12 anos); o volume de cada estado é distribuído pela participação da macrorregião no cenário demográfico do estado (`tab_projecao_2030_2040_2050.csv`, linhas "distribuído").

## Resultados

![Cenários](fig_projecao_cenarios.png)

Pacientes em tratamento por mês, Sul (`tab_projecao_2030_2040_2050.csv`; teto central 3,4%):

| Ano | Observado / cenário demográfico | Cenário de cobertura (IC 95%) | Teto | Cobertura ÷ teto |
|---|---|---|---|---|
| 2025 (observado) | 21.590 | — | ~567.000 | 3,8% |
| 2030 | 23.451 | 36.701 (31.807–44.011) | 664.165 | 5,5% |
| 2040 | 29.481 | 95.054 (72.721–126.195) | 807.436 | 11,8% |
| 2050 | 34.493 | 214.126 (148.324–301.722) | 915.262 | 23,4% |

**Cenário de tendência linear** (plano 0009, tarefa 11). É o modelo que a validação fora da amostra prefere.
- **Especificação:** o mesmo erro AR(1), a mesma sazonalidade, os mesmos meses excluídos e a mesma reamostragem em blocos, com gerador próprio. As linhas antigas da tabela não mudaram.
- **Teto:** o valor e o intervalo são truncados no teto; nenhum território o atinge até 2050.

| Sul, média mensal | Demográfico | Linear (IC 95%) | Cobertura (IC 95%) |
|---|---|---|---|
| 2030 | 23.451 | 27.847 (25.734–29.962) | 36.701 (31.807–44.011) |
| 2040 | 29.481 | 41.885 (38.352–45.426) | 95.054 (72.721–126.195) |
| 2050 | 34.493 | 55.922 (50.894–60.868) | 214.126 (148.324–301.722) |

- **Linear por estado em 2050:**
  - SC: 18.478 (14.909–23.238);
  - PR: 18.222 (15.104–21.500);
  - **RS inválido.** Ajustada em 2014–2026, a reta fica negativa no começo da série (nível mínimo −43; o RS tinha ~300 pacientes por mês em 2014). No log isso vira resíduos de ln 10⁻⁹, e o ajuste e as réplicas degeneram. Na tabela o RS fica sem intervalo, com `observacao` = inválido; na figura, a linha é pontilhada. Os ajustes da validação, até 2022, são válidos nos quatro territórios.
- **Lado a lado no Sul em 2050:** a reta dá 1,6 vez o cenário demográfico e 26% do cenário de cobertura.
- **As versões anteriores** da figura e da tabela estão em [`_antes_plano0009/`](_antes_plano0009/README.md). A figura foi refeita para 15 cm.

- **O envelhecimento sozinho acrescenta pouco:** +60% de 2025 a 2050 no Sul (21.590 → 34.493).
- **O cenário de cobertura cresce muito mais,** porque extrapola o crescimento de 2014–2025 (r ≈ 0,082 por ano no Sul): 214 mil pacientes por mês em 2050, cerca de 9,9 vezes 2025. Com o teto tão distante (o sistema está em ~3,8% dele), a logística quase não "sente" o teto e se comporta como uma exponencial; a forma em S só apareceria décadas depois.
- **Projetado ÷ teto (a pergunta do orientador):** 5,5% em 2030, 11,8% em 2040 e 23,4% em 2050 no cenário central; de 19% (teto com fator 4,3) a 30% (2,5) em 2050.

![Sensibilidade ao teto](fig_projecao_sensibilidade_teto.png)

- **A projeção quase não depende do teto** até 2040: as três curvas se sobrepõem (2040: 93.331, 95.054 e 96.075). O teto só passa a pesar quando a cobertura se aproxima dele, o que não acontece no horizonte. A incerteza que importa é a do intervalo de reamostragem, não a da prevalência.

**Por estado, 2050, teto central:** RS 255.028 (83% do teto), SC 52.506 (20%), PR 33.132 (10%). O RS chega perto do teto porque cresceu rápido em 2016–2025 (r ≈ 0,19 por ano, de 0,4% para 2,8% dos esperados); a soma dos estados (340.666) passa a do Sul ajustado direto (214.126), porque cada ajuste extrapola a sua própria velocidade. **Não somar estados para obter o Sul.**

**Comparação de modelos** (`tab_comparacao_modelos.csv`, AIC; menor é melhor):

| | Linear | Exponencial | Logística | Gompertz |
|---|---|---|---|---|
| Sul | **−270,3** | −255,5 | −256,6 | −258,1 |
| RS | 146,5 | 93,7 | 93,1 | **89,0** |
| SC | **−132,8** | −130,6 | −130,6 | −130,8 |
| PR | −305,8 | −306,7 | **−307,0** | −306,9 |

- **Os dados não escolhem a logística.** No Sul a reta tem o menor AIC (diferença de ~14 para a logística); no PR e em SC os quatro modelos empatam (diferença < 2,5); só no RS as formas com curvatura ganham da reta. Com o teto tão longe, 12 anos de série não distinguem logística de exponencial. A escolha da logística é teórica (há um teto), não empírica.
- O AR(1) é forte (φ ≈ 0,73 no Sul; 0,90 em SC): ignorá-lo daria intervalos estreitos demais.

## Validação fora da amostra (plano 0008, tarefa 3)

Os quatro modelos, com a mesma especificação e o teto central, ajustados com 2014-01 a 2022-12 e usados para prever 2023-01 a 2025-12 (36 meses que o ajuste não viu). Erro percentual absoluto médio mensal (MAPE), erro da média mensal de 2025 e se o observado de 2025 cai no intervalo de 95% da reamostragem (`tab_validacao_fora_amostra.csv`):

| | Linear | Exponencial | Logística | Gompertz |
|---|---|---|---|---|
| **Sul** — MAPE | **7,1%** | 13,4% | 12,4% | 11,3% |
| Sul — erro de 2025 | −3,7% | +11,8% | +10,5% | +8,3% |
| **RS** — MAPE | **22,1%** | 70,4% | 66,8% | 45,2% |
| RS — erro de 2025 | −16,3% | +97,7% | +91,7% | +57,1% |
| **SC** — MAPE | 23,6% | 20,2% | **19,4%** | 20,2% |
| SC — erro de 2025 | +21,6% | +22,6% | +21,5% | +21,8% |
| **PR** — MAPE | 12,3% | **11,5%** | 11,8% | 11,8% |
| PR — erro de 2025 | −18,6% | −16,6% | −17,6% | −17,6% |

Observado de 2025 (média mensal): Sul 21.590, RS 6.350, SC 5.893, PR 9.347. Dentro do IC 95% da reamostragem em 2025: no Sul, os quatro; no RS, linear e Gompertz; em SC, os quatro; no PR, logística e Gompertz (linear e exponencial ficam abaixo).

![Validação fora da amostra](fig_validacao_fora_amostra.png)

**O que isso diz sobre a escolha da logística:**

- **No Sul, a reta prevê melhor.** O MAPE dela é pouco mais da metade do da logística (7,1% × 12,4%), e ela erra 2025 por −3,7% contra +10,5%. É o mesmo lado que o AIC já apontava no ajuste completo. Logística, exponencial e Gompertz superestimam 2023–2025 porque extrapolam a curvatura de 2014–2022.
- **No RS, as formas com curvatura erram muito** (logística +92% em 2025), embora o AIC do ajuste completo as prefira. O RS cresceu rápido em 2016–2019 e desacelerou depois, e o pico isolado de set/2022 fica logo no fim da janela de ajuste (não passou do limiar de exclusão, |z| > 4). Ajuste com boa aderência dentro da amostra não garantiu boa previsão.
- **Em SC e no PR, os quatro modelos empatam;** todos erram 2025 pelo mesmo lado (SC ~+22%, PR ~−17%). O erro ali é de nível (a série de SC desacelerou; a do PR acelerou em 2024–2025), não de forma.
- **Conclusão:** nenhum dado de 2014–2025 dá suporte empírico à logística como forma da série. Ela continua sendo uma escolha teórica (há um teto), e a validação mostra que, no horizonte de três anos, ela erra mais que a reta no Sul. O cenário de cobertura deve ficar como limite superior de plausibilidade, não como projeção central; a reta é candidata a limite inferior. Os intervalos de 95% da reamostragem cobriram o observado de 2025 no Sul em todos os modelos, mas são largos (logística: 19.229–30.544).
- Ressalvas: um único corte (2022-12) e três anos retidos; a queda do RS em abr–mai/2024, dentro do período retido, coincide com as enchentes no estado (não investigado); o intervalo da reta no RS é degenerado (limite inferior ~237), porque a reta no log trunca o nível perto de zero em réplicas com inclinação negativa.

## Leitura

O que a série sustenta: o número de pacientes em tratamento por APAC cresce de forma contínua desde 2014, e o envelhecimento sozinho explica pouco desse crescimento. O que ela **não** sustenta: o valor de 2050 no cenário de cobertura. Ele depende de a velocidade de expansão de 2014–2025 continuar por 25 anos; o AIC prefere uma reta, e a reta também prevê melhor 2023–2025 no Sul (validação acima).

**Três cenários lado a lado (Sul, 2050):** demográfico 34.493 < linear 55.922 < cobertura 214.126. O demográfico supõe que as taxas por idade param; a reta supõe que o ganho absoluto por ano continua; a logística supõe que a velocidade relativa continua até perto do teto. A validação favorece a reta no horizonte de 3 anos, o que não a torna previsão para 25 anos. A leitura proposta: a cobertura é o **limite superior**, e a reta é o modelo que os dados preferem hoje. Nenhum é previsão.

## Limitações

- O teto vem de um único estudo de prevalência (Piraquara-PR, 2007), aplicado por faixa etária a todo o Sul; com a prevalência por idade, o teto cresce mais rápido que a população (envelhecimento).
- Extrapolação de 12 anos de série para 25 anos à frente.
- A APAC só capta o tratamento nos serviços da política de glaucoma; mudança de política (credenciamento, migração de colírios entre componentes) muda a série sem mudar a doença, como aconteceu em 2014–2016.
- Macrorregiões só por distribuição demográfica, sem dinâmica própria.
- Saídas da unidade secundária (atendimentos, `*_atendimentos.*`): não ler SC; mantidas porque são a especificação original do plano.

## Atualização (plano 0011, tarefa 3): números do corpo com a prevalência por faixa etária

O plano 0010 regenerou as saídas com a prevalência por faixa etária, mas deixou o corpo deste README com os números da prevalência plana, só avisando no topo. Agora o corpo usa os números de `tab_projecao_2030_2040_2050.csv`, `tab_parametros_logistica.csv`, `tab_comparacao_modelos.csv` e `tab_validacao_fora_amostra.csv`, todos atuais. Lista das correções (valor antigo → novo): `00_planejamento/planos/0011/003_numeros_antigos.md`.

**Notas das figuras (plano 0015):** as notas de `fig_projecao_cenarios.png`, `fig_projecao_cenarios_atendimentos.png` e `fig_validacao_fora_amostra.png` diziam "provisória (até a conferência da transcrição)"; agora dizem "prevalência por faixa etária do Projeto Glaucoma (Sakata et al., 2007)". Só o texto mudou: CSVs e JSONs idênticos byte a byte; as figuras de sensibilidade ao teto (sem nota) saíram idênticas; as anteriores estão em `_antes_plano0015/`.
