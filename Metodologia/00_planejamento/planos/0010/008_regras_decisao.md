# 008 — Regras de decisão do modelo espacial, fixadas antes do primeiro ajuste

**Data:** 2026-12-04. Estas regras foram escritas e **commitadas antes de qualquer ajuste** do BYM2 (plano 0010, tarefa 8). O commit que as registra é anterior ao primeiro commit com resultado de modelo; o hash está no `detalhamento.md` §8. **Não serão reescritas depois de ver o resultado.** Se uma regra se mostrar mal posta, o problema entra como **desvio**, com justificativa, num arquivo à parte (`008_desvios.md`); a regra original continua valendo para a leitura principal.

As três regras de decisão (H0, H1, classificação) são as do prompt do plano 0010 e da seção 6.6 da dissertação v8.2. O que este arquivo acrescenta é a **operacionalização**: como cada quantidade é calculada. Ela também é fixada agora, para não ser escolhida depois.

## 1. Modelo principal

**Dados:** `04_analises/04.12_insumos_bym2/tab_entrada_modelo.csv`, 19 macrorregiões × 2016–2025 (190 linhas).

**Contagem:** y_it = **média mensal de pacientes arredondada** para o inteiro mais próximo (`round(media_mensal)`; 0,5 arredonda para o par, como o R).

**Offset:** ln(E_it), com E_it = `esperado_media_mensal`, a padronização indireta pelas taxas do Sul por faixa, somadas em 2016–2025.

**Verossimilhança:** binomial negativa, parametrização padrão do INLA (`family = "nbinomial"`), com o prior padrão do parâmetro de tamanho.

**Preditor linear:**

log μ_it = log E_it + α + β_estado(i) + b_i + γ_t

- **α:** intercepto.
- **β_estado:** efeito fixo de estado. Codificação de tratamento, **RS como referência** (β_RS = 0), com o prior padrão do INLA para efeitos fixos. A referência não muda nenhuma quantidade de decisão: elas usam os log-riscos completos.
- **b_i:** BYM2 (`model = "bym2"`, `scale.model = TRUE`, `constr = TRUE`), grafo `04.12/vizinhanca_inla.graph`. Prior PC no desvio-padrão, P(σ > 1) = 0,01; prior PC no parâmetro de mistura, P(φ < 0,5) = 0,5.
- **γ_t:** RW2 no ano (`model = "rw2"`, `scale.model = TRUE`, `constr = TRUE`), com prior PC na precisão: P(σ_γ > 1) = 0,01.

**Execução:**
- `control.compute = list(waic = TRUE, dic = TRUE, cpo = TRUE, config = TRUE)`;
- `num.threads = "1:1"`, para ser reprodutível;
- amostras da posterior: `inla.posterior.sample(1000, ..., seed = 20261204)`.

## 2. Quantidades derivadas

**Log-risco da macrorregião i, média de 2016–2025.** Por amostra da posterior:

ℓ_i = α + β_estado(i) + b_i + (1/10) Σ_t γ_t (+ (1/10) Σ_t δ_it, se houver interação)

ℓ_i é o log da razão entre o observado esperado pelo modelo e o esperado pelas taxas do Sul. **RR_i = exp(ℓ_i)**, relativo ao Sul.

**Desvio-padrão total dos efeitos de área.** Na parametrização BYM2, b_i = σ (√(1−φ) v_i + √φ u*_i), com u* escalado para variância generalizada 1. O desvio-padrão marginal do efeito de área é **σ = 1/√τ_b**, o hiperparâmetro de precisão do BYM2. **σ é a quantidade da regra de H0.**

## 3. Regras de decisão

**H0 (homogeneidade entre macrorregiões): rejeitada se as duas condições valem.**
1. O limite inferior do intervalo de credibilidade de 95% de σ, escala log, quantil 0,025 da posterior marginal, é **maior que 0,05**.
2. O WAIC do modelo principal é **menor** que o do mesmo modelo sem o termo BYM2 (α + β_estado + γ_t, com a mesma família e os mesmos priors).

Se só uma condição vale, H0 **não é rejeitada**, e isso é reportado assim.

**H1 (variação dentro dos estados maior que entre estados).** Em cada uma das 1.000 amostras da posterior, com os 19 valores ℓ_i:

fração = var( ℓ̄_estado(i) ) ÷ var( ℓ_i )

- ℓ̄_estado(i) é a média simples dos ℓ das macrorregiões do mesmo estado, atribuída a cada macrorregião;
- var é a variância populacional sobre as 19 macrorregiões, sem ponderação, como a decomposição descritiva da 04.11.

**H1 se sustenta se P(fração < 0,5) > 0,95**, com P estimada como a proporção das 1.000 amostras. Reportam-se a mediana e o intervalo de 95% (quantis 0,025 e 0,975) da fração.

**Classificação de cada macrorregião,** com P(RR_i > 1) = proporção das amostras com ℓ_i > 0:
- **registro elevado** se P(RR_i > 1) > 0,95;
- **registro reduzido** se P(RR_i > 1) < 0,05;
- **sem diferença detectada** nos demais casos.

**Interação espaço-tempo.** Se o melhor modelo da comparação 2 (§4) tiver interação, a decomposição de H1 usa a média dos log-riscos de 2016–2025 desse modelo, como acima. Mostra também o primeiro triênio (2016–2018) e o último (2023–2025), com ℓ_i calculado só nesses anos. A regra de decisão de H1 é a da janela 2016–2025.

## 4. Comparações (WAIC, DIC, LCPO)

LCPO = −média(log CPO). Menor é melhor nos três critérios. **O WAIC decide**; DIC e LCPO são reportados. Se o WAIC e os outros dois discordarem, isso é dito.

1. **Com × sem o efeito fixo de estado**, ambos com BYM2 e RW2.
2. **Aditivo × interação espaço-tempo de Knorr-Held, tipos I a IV,** somando δ_it ao modelo principal:
   - I: iid em área × ano;
   - II: RW1 no tempo, independente entre áreas;
   - III: iid no tempo, ICAR entre áreas;
   - IV: RW1 ⊗ ICAR.

   Todos com prior PC na precisão, P(σ_δ > 1) = 0,01. Os tipos II a IV levam as restrições de soma zero usuais (por área, por ano ou ambas), via `extraconstr`. Um modelo que não converge (INLA com erro ou modo de hiperparâmetro na fronteira) é reportado como "não ajustado", **sem troca de especificação**.

## 5. Sensibilidades

Mesmo modelo principal, uma mudança de cada vez, cada uma com a decisão sobre H0 e H1 pelas mesmas regras:

1. **Soma anual de pacientes-mês** como contagem (`pacientes_mes`), com offset ln(`esperado_pacientes_mes`).
2. **Registros como desfecho**, com offset ln(`esperado_registros`):
   - com H40.0;
   - sem H40.0 (esperado recalculado do mesmo jeito, sem o código).
3. **Poisson** no lugar da binomial negativa.
4. **Contagens alternativas da tarefa 3** (04.15), arredondadas e com o esperado recalculado pela mesma padronização indireta:
   - limite inferior do RS (3c);
   - sem a consulta diagnóstica (3d).

   A contagem por pessoa distinta (3a) **não existe**, porque a razão ficou abaixo de 1,05 em todo UF × ano.

## 6. Escala de região de saúde

**Insumos:** vizinhança e tabela de entrada por região de saúde (69 regiões), com as mesmas conferências da 04.12:
- matriz simétrica;
- toda região com vizinho;
- grafo conexo.

Se o grafo não for conexo ou houver região isolada, isso é reportado, e a região isolada fica no modelo sem vizinhos (o BYM2 do INLA trata componentes desconexos com `scale.model`).

**Modelo:** o principal, com a mesma especificação e o esperado recalculado na nova escala pelas taxas do Sul de 2016–2025.

**H0 e classificação:** mesmas regras. **H1:** a fração é calculada com as regiões de saúde no lugar das macrorregiões.

## 7. Diagnóstico (não decide nada; é reportado)

- **Verificação preditiva da posterior:** observado × replicado por área, com o p-valor preditivo P(y_rep ≤ y_obs) por célula.
- **PIT** (`cpo$pit`) e LCPO; células com falha numérica de CPO (`cpo$failure > 0`) são contadas.
- **Resíduos de Pearson** por área e ano.
- **Moran global** dos resíduos de Pearson médios por área, com a matriz binária da 04.12 e teste por permutação (999 permutações, semente fixa). **Só como diagnóstico.**
