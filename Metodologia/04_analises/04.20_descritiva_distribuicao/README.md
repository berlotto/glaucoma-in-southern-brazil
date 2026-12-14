# 04.20 — Estatística descritiva e distribuição por macrorregião

> **Nota da cópia (versão final da metodologia):** os hashes de commit citados neste texto são do repositório de trabalho `masters-thesis`, onde está o histórico; esta cópia foi tirada dele (ver `README.md` na raiz).

**Data:** 2026-12-13 (plano 0022, tarefa 2). **Script:** `descritiva_distribuicao.py`. **Especificação, registrada antes de rodar:** `00_planejamento/planos/0022/000_especificacao.md` (commit `293db25`).

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.descritiva_distribuicao [--docx <dissertacao.docx>]   # código 1 se alguma conferência falhar
```

## Pergunta

Como cada macrorregião se comporta ao longo de 2016–2025, e que forma tem a distribuição entre as 19 macrorregiões em 2022–2024? A resposta fundamenta escolhas que a dissertação já faz: mediana e intervalo interquartil, correlação de Spearman, escala logarítmica e modelo de contagem com binomial negativa.

**Isto não é teste de pressuposto de nenhum modelo.** O modelo espacial (04.17) é de contagem, com verossimilhança binomial negativa e offset do esperado. A normalidade das taxas entre macrorregiões não é pressuposto dele.

## Variáveis (nada recalculado por outro caminho)

| Variável | Por ano, 2016–2025 | 2022–2024 |
|---|---|---|
| (a) taxa padronizada por idade de pacientes em tratamento num mês típico, por 100 mil | 04.11, `tab_pacientes_macro_ano.csv` | 04.11, `tab_pacientes_macro_2022_2024.csv` (taxa do triênio) |
| (b) taxa padronizada por idade de registros, definição ampliada, por 100 mil hab.-ano | mesma função da 04.06 (`taxas_glaucoma.taxas`), agrupada também por ano | 04.06, `tab10` |
| (c) % das pessoas com glaucoma esperadas que estão em tratamento | — | 04.09, `tab_oe_externo_macro_2022_2024.csv` |

## Método

- **Descritivas por macrorregião, 2016–2025, (a) e (b)** (`tab_descritiva_macro_ano.csv`): n de anos, média, desvio-padrão amostral, mediana, quartis (interpolação linear, igual ao tipo 7 do R), mínimo, máximo, coeficiente de variação (DP ÷ média × 100) e variação de 2016 para 2025.
- **Descritivas entre as 19 macrorregiões, 2022–2024, (a), (b) e (c)** (`tab_descritiva_entre_macros.csv`): média, DP, mediana, intervalo interquartil, mínimo, máximo, razão máximo/mínimo, CV, assimetria (G1 ajustado) e curtose em excesso (G2 ajustado).
- **Distribuição** (`tab_distribuicao.csv`, `fig_qq_macrorregioes.png`): Shapiro–Wilk entre as 19 macrorregiões, na escala original e na logarítmica (log natural), com assimetria e curtose em cada escala, e gráfico Q–Q 3 × 2.
- **Sem Shapiro–Wilk por macrorregião ao longo dos anos:** são 10 valores por macrorregião, com tendência e autocorrelação, e o teste não seria interpretável.
- **Superdispersão** (`tab_superdispersao.csv`): regressão de Poisson das contagens anuais por macrorregião e ano, 2016–2025 (190 linhas da `04.12/tab_entrada_modelo.csv`), com offset do log do esperado e efeitos fixos de macrorregião e de ano (162 gl). A razão de dispersão é o χ² de Pearson ÷ gl, e 1 corresponde à equidispersão de Poisson. Também se reporta desviância ÷ gl.

## Resultados

### Entre as 19 macrorregiões, 2022–2024

| | (a) Pacientes, por 100 mil | (b) Registros, por 100 mil | (c) % dos esperados |
|---|---|---|---|
| Média (DP) | 39,1 (25,7) | 1.214,4 (657,0) | 2,87 (1,88) |
| Mediana (Q1–Q3) | 34,4 (20,2–46,1) | 1.033,2 (676,6–1.587,4) | 2,55 (1,48–3,41) |
| Intervalo interquartil | 25,9 | 910,8 | 1,93 |
| Mínimo – máximo | 15,3 (RS · Sul) – 109,0 (PR · Noroeste) | 542,1 (RS · Vales) – 2.487,8 (RS · Sul) | 1,14 (RS · Sul) – 7,93 (PR · Noroeste) |
| Razão máximo/mínimo | 7,10 | 4,59 | 6,97 |
| CV | 65,6% | 54,1% | 65,6% |
| Assimetria; curtose em excesso | 1,60; 2,33 | 0,83; −0,65 | 1,58; 2,25 |

### Forma da distribuição (Shapiro–Wilk, n = 19)

| Variável | Escala | W | p | Assimetria | Curtose em excesso |
|---|---|---|---|---|---|
| (a) | original | 0,822 | 0,0025 | 1,60 | 2,33 |
| (a) | log | 0,947 | 0,348 | 0,53 | −0,50 |
| (b) | original | 0,864 | 0,0113 | 0,83 | −0,65 |
| (b) | log | 0,913 | 0,083 | 0,32 | −1,33 |
| (c) | original | 0,822 | 0,0025 | 1,58 | 2,25 |
| (c) | log | 0,945 | 0,328 | 0,52 | −0,51 |

![Gráficos Q–Q](fig_qq_macrorregioes.png)

**Leitura (só o que os números mostram):**
- Na escala original, as três variáveis têm assimetria à direita. Em (a) e (c), uma ou duas macrorregiões ficam muito acima das demais (PR · Noroeste e SC · Sul), e o Shapiro–Wilk dá p = 0,0025. Em (b), p = 0,011.
- No log, a assimetria cai para 0,3–0,5, e o Shapiro–Wilk não rejeita a normalidade (p de 0,08 a 0,35). Com n = 19, o teste tem pouco poder; isso não prova normalidade no log. Mostra só que os dados são compatíveis com ela.
- Nas três variáveis, a média fica acima da mediana (39,1 e 34,4; 1.214,4 e 1.033,2; 2,87 e 2,55), e os extremos pesam: a razão máximo/mínimo vai de 4,6 a 7,1. É o padrão que justifica descrever as macrorregiões por mediana e IQR, compará-las por correlação de postos (Spearman) e usar escala logarítmica nos mapas e razões.
- Em (b), no log, a curtose em excesso é −1,33: a distribuição é achatada, sem concentração no centro, e o Q–Q mostra um salto entre as oito macrorregiões de menor taxa e as demais.
- (a) e (c) têm quase a mesma forma (W 0,822 e 0,822; assimetria 1,60 e 1,58). As duas dividem os mesmos pacientes por denominadores ajustados por idade: padronização direta em (a), e o esperado pela prevalência por faixa etária em (c). A ordem das macrorregiões nos extremos é a mesma.
- RS · Sul tem a maior taxa de registros (2.487,8) e a menor de pacientes (15,3). Registros e pacientes não medem a mesma coisa entre estados (modo de faturamento, ver 04.09 e 04.11).

### Superdispersão (Poisson com offset, efeitos de macrorregião e ano)

| Contagem | Média | χ² de Pearson ÷ gl | Desviância ÷ gl |
|---|---|---|---|
| Pacientes-mês por ano (soma dos 12 meses) | 9.151 | 446,5 | 486,3 |
| Registros por ano | 21.083 | 2.272,0 | 2.419,4 |
| Média mensal de pacientes arredondada (contagem do modelo espacial; informativa) | 763 | 37,2 | 40,5 |

**Leitura:**
- Em todas as contagens, a variância residual fica muito acima da média que o Poisson supõe, mesmo com um efeito por macrorregião e um por ano. É o que justifica a binomial negativa.
- A razão depende da unidade de contagem: a soma dos 12 meses conta a mesma pessoa até 12 vezes. Por isso a linha que se refere ao modelo espacial é a da média mensal arredondada (37,2), que também está muito acima de 1.

### Por macrorregião, 2016–2025 (`tab_descritiva_macro_ano.csv`)

- **Maior coeficiente de variação:**
  - (a) SC · Serra Catarinense 69,8%, RS · Serra 57,8%, RS · Sul 57,2%;
  - (b) SC · Serra Catarinense 87,5%, RS · Sul 80,8%, RS · Metropolitana 51,3%.
- **Maior variação de 2016 para 2025:**
  - (a) RS · Serra +5.369%, RS · Sul +3.631%, SC · Serra Catarinense +1.556%;
  - (b) RS · Sul +8.098%, SC · Serra Catarinense +3.015%, RS · Missioneira +1.078%.
- **Por que essas variações são tão grandes:** elas vêm de bases quase nulas em 2016. Em (a), RS · Serra tem 0,5 em 2016 e 24,7 em 2025, e RS · Sul, 0,5 e 19,2. Nas macrorregiões do RS, 2016 é o ano de implantação do faturamento (conferência externa da 04.17); em SC · Serra Catarinense, 2017 é o ano já tratado à parte no modelo espacial. Variação percentual sobre base próxima de zero não é comparável entre macrorregiões, e o CV mistura tendência com oscilação.
- **Mais estáveis:** SC · Vale do Itajaí (CV 3,6% em (a), 5,4% em (b)) e SC · Foz do Rio Itajaí (7,5% em (a)).

## Conferências (`tab_conferencias.csv`), todas passaram

| Conferência | Resultado |
|---|---|
| (b) 2022–2024 pela mesma função = 04.06 `tab10` (2 casas) | ✓ 19/19 |
| Valores de 2022–2024 usados = 04.11, 04.06 e 04.09 e a tabela consolidada | ✓ 19/19 em (a), (b) e (c) |
| Registros por macrorregião e ano = 04.12; pacientes-mês da 04.11 = 04.12 | ✓ 190/190 e 190/190 |
| Tabela consolidada da dissertação, achada pela rastreabilidade (Reg. 2022–24, Pac., % esp.), arredondada como no documento | ✓ 57/57 (Tabela 11 na v11.10 de SHA `281a837f…`; Tabela 13 na de SHA `2aa6b114…`) |
| Shapiro–Wilk: `scipy.stats.shapiro` = `shapiro.test` do R 4.5.3 até a 4ª casa, W e p | ✓ 6/6 |

**Tabela consolidada da dissertação (planos 0023 e 0024):** a opção `--docx` acha a tabela consolidada por macrorregião pelo CSV de rastreabilidade (arquivo `04.06_desigualdade/tab_macrorregioes_consolidada.csv`), como o `comum/conferencia_dissertacao.py`, e não por um número fixo. Até a v11.10 sem a seção descritiva ela era a Tabela 11; na v11.10 com a seção descritiva é a 13, e as Tabelas 11 e 12 e o Gráfico 15 são desta análise. Antes do plano 0024, o número 11 estava fixo no código, e a opção parava com erro no .docx novo. Rodada na v11.10 de SHA-256 `2aa6b114…`: ✓ Tabela 13, 57/57 (`00_planejamento/planos/0024/001_saida_0420_docx.txt`). Nenhuma outra saída mudou.

## Limitações

- n = 19: testes de normalidade com pouco poder; o p descreve compatibilidade, não prova forma.
- As taxas de 2022–2024 são do triênio (soma sobre soma), não média das taxas anuais.
- 2023 tem população interpolada; 2016 coincide com a implantação do faturamento no RS.
- Registro e paciente em tratamento são uso de serviço, não incidência nem prevalência.
