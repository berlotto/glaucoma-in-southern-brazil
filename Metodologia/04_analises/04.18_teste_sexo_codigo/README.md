# 04.18 — Teste formal da hipótese secundária: razão homem/mulher por código (H40.1 × H40.2)

> **Nota da cópia (versão final da metodologia):** os hashes de commit citados neste texto são do repositório de trabalho `masters-thesis`, onde está o histórico; esta cópia foi tirada dele (ver `README.md` na raiz).

**Data:** 2026-12-04 (plano 0012, tarefa 1).
**Script:** `teste_sexo_codigo.py`.
**Entrada:**
- cubo municipal (definição por diagnóstico, janela até 2026-08);
- população por sexo × faixa;
- `raw/sus/sia_glaucoma_procedimento.parquet`, para a sensibilidade de pacientes.

**Regras de decisão:** fixadas e commitadas **antes** de qualquer ajuste em [`00_planejamento/planos/0012/001_regras_h2.md`](../../00_planejamento/planos/0012/001_regras_h2.md) (commit `f703fb8`). Desvios de implementação, nenhum na regra, em `0012/001_desvios.md`.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.teste_sexo_codigo     # ~1 min; código 1 se a conferência de partida falhar
```

## Hipótese (seção 4.2 da dissertação)

- **H0:** a razão entre sexos não difere entre os registros codificados como H40.1 (ângulo aberto) e H40.2 (ângulo fechado).
- **H1:** difere na direção da literatura: predomínio masculino no H40.1 (OR de 1,30 a 1,37) e feminino no H40.2 (RR de 0,71 para homens).

## Método

- **Dados:**
  - registros com H401 ou H402, pela regra do cubo e da 04.05 (o principal prevalece);
  - residência no Sul, 2016–2025, sexo masculino ou feminino (nenhum ignorado nesse recorte);
  - **1.296.924 registros:** H40.1 com 546.561 de homens e 695.009 de mulheres; H40.2 com 17.962 de homens e 37.392 de mulheres;
  - contagem por UF × ano × sexo × faixa × código (960 células), com offset ln(população da célula).
- **Modelo principal:**
  - binomial negativa (NB2, `statsmodels`);
  - preditor: código × (sexo + faixa + ano + UF), ou seja, cada código com perfil próprio de idade, ano e estado.
- **Quantidade de interesse:** **I** = exp(β código × sexo) = razão H/M do H40.2 ÷ razão H/M do H40.1, com IC 95% de Wald.
- **Decisão:**
  - H0 rejeitada se o IC de I excluir 1;
  - direção de H1 se I < 1.
- **Sensibilidades, uma mudança de cada vez:**
  - S1: só SC e RS;
  - S2: Poisson;
  - S3: pacientes (APAC distintas por competência, código e sexo da linha escolhida pela regra única de APAC; 645.976 APAC-mês, nenhuma com H40.1 e H40.2 no mesmo mês);
  - S4: 2022–2024;
  - S5: o preditor da proposta original, código × sexo + faixa + ano + UF.

## Conferência de partida (`tab_conferencias.csv`), passou

A razão das taxas padronizadas H/M de 2016–2025 é calculada aqui, por padronização direta escrita no script, e reproduz a 04.05 a 3 casas:
- H40.1: 0,949;
- H40.2: 0,577.

As contagens de homens e de mulheres dos dois códigos são iguais às da 04.05.

## Resultado (`tab_resultados.csv`)

| Análise | I (IC 95%) | H/M H40.1 (IC 95%) | H/M H40.2 (IC 95%) | H0 |
|---|---|---|---|---|
| **Principal** | **0,652 (0,560–0,759)** | **0,895 (0,807–0,993)** | **0,584 (0,522–0,652)** | **rejeitada** |
| S1 só SC e RS | 0,699 (0,606–0,806) | 0,933 (0,849–1,026) | 0,652 (0,587–0,725) | rejeitada |
| S2 Poisson | 0,607 (0,596–0,618) | 0,952 (0,948–0,955) | 0,578 (0,567–0,588) | rejeitada |
| S3 pacientes (APAC-mês) | 0,735 (0,632–0,855) | 0,987 (0,894–1,089) | 0,725 (0,646–0,814) | rejeitada |
| S4 2022–2024 | 0,624 (0,492–0,790) | 0,974 (0,827–1,146) | 0,607 (0,512–0,721) | rejeitada |
| S5 preditor original | 0,519 (0,405–0,663) | 0,971 (0,821–1,149) | 0,504 (0,420–0,604) | rejeitada |
| Literatura (seção 4.2) | — | 1,30–1,37 | 0,71 | — |

![Razão homem/mulher por código](fig_razao_homem_mulher_codigo.png)

## Leitura (escrita depois de conferir os números acima)

**Pela regra fixada, H0 é rejeitada, e a direção é a de H1.** A razão homem/mulher do H40.2 é cerca de 35% menor que a do H40.1: I = 0,652, IC de 0,560 a 0,759. O mesmo vale nas cinco sensibilidades, com I entre 0,52 e 0,74, todas com IC abaixo de 1.

**Mas H1 só se confirma pela metade:**
- **H40.2: há predomínio feminino.** A razão H/M é 0,58 no principal. O valor da literatura (0,71) fica dentro do IC só em S1, S3 e S4.
- **H40.1: não há o predomínio masculino da literatura.** A razão H/M é 0,895 no principal, com IC abaixo de 1. Nas sensibilidades fica entre 0,93 e 0,99, com IC contendo 1 em S1, S3, S4 e S5. Em nenhuma análise o IC chega perto de 1,30–1,37.

O que se sustenta é a **diferença entre os códigos**: o H40.2 é relativamente mais feminino que o H40.1. Isso é compatível com o código carregar algum sinal clínico. O nível de cada código, porém, não reproduz a epidemiologia, e o H40.1 é dominado pela maior procura de mulheres pelo serviço.

## Limites

- **Medidas diferentes.** A literatura dá OR e RR de **prevalência de doença**. Aqui a medida é uma razão de taxas de **registros de atendimento** (e, em S3, de pacientes em tratamento por APAC). As faixas da literatura servem de referência visual, não de teste.
- **Registros repetem a mesma pessoa.** A binomial negativa absorve a sobredispersão, mas não a dependência entre registros da mesma pessoa, e o IC do principal tende a ser estreito demais. A S3 (pacientes) mantém a decisão, com IC mais largo.
- **É o código registrado, não o diagnóstico.**
  - No PR, a APAC de tratamento não tem CID, e os registros com código vêm do SIH, de BPA-I e de APAC com CID. A S1, sem o PR, mantém a decisão.
  - O H40.2 pode ser subcodificado.
- **Associação descritiva** entre sexo e código registrado. Não é causal, e não é a epidemiologia do glaucoma.
