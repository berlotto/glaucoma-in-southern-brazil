# 000 — Especificação das análises post hoc (commitada antes de qualquer ajuste)

**Data:** 2026-12-05. Este arquivo foi commitado **antes** do primeiro ajuste do plano 0013. Nenhum número do plano 0013 foi visto antes dele. Desvios na execução vão para `0013/000_desvios.md`, sem reescrever este arquivo.

**Todas as análises são post hoc.** A leitura principal (H0, H1, classificação) continua a do plano 0010, pelas regras de `0010/008_regras_decisao.md`.

## Implementação comum

**Scripts:**
- `04.17_modelo_espacial/bym2_posthoc.R`: reutiliza as funções do `bym2.R` sem editá-lo, avaliando só as definições (`ler`, `estrutura_icar`, `estrutura_rw1`, `formula_base`, `ajustar`, `criterios`, `sigma_bym2`, `log_riscos`, `fracao_estado`, `hiper`) e as constantes (`SEMENTE`, `NS`, priores);
- `modelo_espacial_posthoc.py`: prepara os insumos extras, chama o R e faz figuras e tabelas finais.

**Saídas:** `04.17_modelo_espacial/saida_posthoc/`. A pasta `saida/` não é tocada.

**Reprodutibilidade:**
- semente 20261204;
- 1.000 amostras (`inla.posterior.sample(..., seed = 20261204, num.threads = "1:1")`);
- `inla.setOption(num.threads = "1:1")`;
- integração padrão.

**Variação entre rodadas:** o plano 0012 (`005`) mostrou que o ajuste do INLA varia na 3ª casa entre rodadas. Os modelos de referência (aditivo e Knorr-Held IV) são **reajustados** aqui. Toda quantidade que também existe em `saida/` é reportada ao lado do valor de `saida/`, e a diferença é atribuída a essa variação.

**Notação:**
- ℓ_it = intercepto + efeito de estado + componente de área (BYM2) + γ_t (RW2) + δ_it (interação, quando houver), por área e ano;
- ℓ_i(janela) = média de ℓ_it nos anos da janela (como `log_riscos`);
- **variâncias** (populacionais, pesos iguais, como `fracao_estado`):
  - VT = média de (ℓ_i − ℓ̄)²;
  - SQ_entre = média de (m_s(i) − ℓ̄)², com m_s a média do estado;
  - SQ_dentro = média de (ℓ_i − m_s(i))²;
  - fração = SQ_entre ÷ VT.

  "SQ" aqui é a soma de quadrados dividida por N (19). É a mesma escala da fração da regra.

## Tarefa 1 — variância entre e dentro, absoluta

1. **No Knorr-Held IV** (binomial negativa, reajustado como no 0010), em cada uma das 1.000 amostras:
   - por **ano** (2016 a 2025, ℓ_it) e por **triênio** (2016–2018, 2019–2021, 2023–2025, ℓ_i da janela);
   - **o que se calcula:** SQ_entre, SQ_dentro, VT e fração.
2. **Reporte:**
   - mediana e ICr 95% de cada quantidade;
   - P(SQ_dentro de 2023–2025 > SQ_dentro de 2016–2018) e o mesmo para SQ_entre;
   - a razão (2023–2025 ÷ 2016–2018) de cada componente, com ICr.
3. **No aditivo, só por triênio.** Os ℓ_i do aditivo diferem entre janelas só pela média do RW2, que é comum às áreas. **Por construção, SQ_entre e SQ_dentro são iguais em todas as janelas**, e a comparação entre triênios no aditivo não tem informação. Isso é reportado como limitação, com os números.
4. **Descritivo de referência:**
   - o que se calcula: SQ_entre, SQ_dentro e fração do log da taxa padronizada de pacientes da 04.11 (`tab_pacientes_macro_ano.csv`), por ano, 2016–2025, sem modelo;
   - o mesmo para cada triênio, com o log da média das taxas dos três anos.
5. **Conferência (pode falhar):** em toda amostra, ano e triênio, |SQ_entre + SQ_dentro − VT| ≤ 1e-10 × VT. Se falhar, a tarefa para.
6. **Saídas:**
   - `saida_posthoc/t1_variancia_ano.csv`, `t1_variancia_trienio.csv`, `t1_descritivo_0411.csv`;
   - `fig_posthoc_variancia_entre_dentro.png`: trajetória anual dos dois componentes com ICr 95%, e o descritivo em linha fina.

## Tarefa 2 — fronteira do tamanho e priores escalados

**a. Fronteira (regra §4 do 0010)** no Knorr-Held II e no IV. "Na fronteira" se qualquer critério falhar:
1. `m$mode$mode.status ≠ 0`;
2. a densidade marginal posterior de θ = log(tamanho) **no extremo superior** da grade calculada pelo INLA é ≥ 1% da densidade máxima (marginal truncada na borda);
3. o modo de θ passa de log(1e6).

Reportam-se o modo, a mediana e os quantis do tamanho e de θ.

**Poisson:** o Knorr-Held II e o IV são reajustados com família Poisson e comparados com a binomial negativa, com as quantidades padrão (definidas abaixo).

**b. Priores escalados:** o Knorr-Held II e o IV são reajustados com R_kh escalada por `inla.scale.model(R_kh, constr = list(A = C_kh, e = 0))`. É a escala da matriz de estrutura do produto de Kronecker com as restrições do modelo, para que a média geométrica das variâncias marginais sob as restrições seja 1. O prior PC P(σ_δ > 1) = 0,01 fica o mesmo. Mesmas quantidades.

**Quantidades padrão de cada modelo** (usadas também nas tarefas 3 e 5):
- WAIC, DIC, LCPO, `p.eff` (WAIC e DIC);
- fração (mediana, ICr 95%, P(< 0,5)) em 2016–2025, 2016–2018 e 2023–2025;
- classificação: P(RR > 1) com o ℓ_i de 2016–2025, limiares 0,95 e 0,05; nº de elevadas e reduzidas.

**Registro:** acréscimos datados em `0010/008_desvios.md` (critério não verificado no 0010 e o resultado agora; priores sem escala), sem reescrever o que já está lá.

## Tarefa 3 — outras especificações

Quantidades padrão em:
1. Knorr-Held II (binomial negativa);
2. sem efeito fixo de estado: aditivo (BYM2 + RW2) e Knorr-Held IV (BYM2 + RW2 + δ). A fração continua definida pela partição em estados, só que agora o estado não entra no preditor;
3. Knorr-Held IV com **y = NA** nas células de implantação: as 7 macrorregiões do RS em 2016 e SC-4218 (Serra Catarinense) em 2016, 2017 e 2018. O INLA prediz essas células sem usá-las no ajuste;
4. Knorr-Held IV na **janela 2018–2025**:
   - reajustado só com esses anos (RW1/RW2, Kronecker e restrições refeitos para 8 anos; E mantido);
   - fração em 2018–2025 e em 2023–2025 (2016–2018 não existe nessa janela).

**Também:**
- **erro-padrão da diferença de WAIC** pelas contribuições pontuais (`m$waic$local.waic`): EP = √(n · var(d_i)), com d_i a diferença célula a célula, para Knorr-Held IV × II e Knorr-Held IV × aditivo;
- **`p.eff`** de todos os modelos ajustados no plano.

## Tarefa 4 — referências para H0 e H1

1. **MRR = exp(0,954 · σ)**, com σ o desvio-padrão total do BYM2 (1 ÷ √precisão), mediana e ICr 95% pela marginal transformada, no aditivo e no Knorr-Held IV. 0,954 = √2 · Φ⁻¹(0,75).
2. **Patamar nulo da fração:**
   - 1.000 permutações dos rótulos de estado entre as 19 macrorregiões, mantendo 4 (PR), 7 (RS) e 8 (SC), semente 20261204;
   - em cada uma, a fração calculada com os ℓ_i **medianos** (2016–2025) do Knorr-Held IV;
   - reporta-se a distribuição (mediana, quantil de 95%), a fração observada com os mesmos ℓ_i medianos e a proporção de permutações ≥ observada;
   - o mesmo na **região de saúde** (69 áreas), com os ℓ_i medianos do modelo aditivo da região de saúde (como no 0010), mantendo o nº de regiões por estado.
3. **Ponderação, sensibilidade:**
   - fração do Knorr-Held IV (2016–2025, em cada amostra) com pesos w_i = população de 2022 da macrorregião (04.11) ÷ total;
   - média geral e médias de estado ponderadas: VT_w = Σ w_i (ℓ_i − ℓ̄_w)², SQ_entre_w = Σ w_i (m_s,w − ℓ̄_w)².

## Tarefa 5 — diagnóstico do Knorr-Held IV e classificação

1. **Para o Knorr-Held IV, os diagnósticos que o 0010 fez para o aditivo:**
   - verificação preditiva célula a célula (y_rep por amostra, binomial negativa com o tamanho da amostra; IC 95%; p preditivo);
   - PIT (`cpo$pit`) com histograma;
   - CPO e LCPO;
   - falhas de CPO;
   - resíduos de Pearson (μ = E · exp(η) ajustado; variância μ + μ²/tamanho, com a média do tamanho).
2. **PIT aleatorizado para contagens** (Czado, Gneiting e Held, 2009), nos dois modelos:
   - fórmula: u_i = (PIT_i − CPO_i) + v_i · CPO_i, v_i ~ U(0,1), semente 20261204, já que PIT − CPO = P(Y < y_i | y₋ᵢ);
   - reportam-se o KS contra a uniforme e o histograma.
3. **Moran por ano:**
   - I de Moran dos resíduos de Pearson das 19 macrorregiões, ano a ano, nos dois modelos, com a matriz de vizinhança do 0010;
   - 999 permutações (semente 20261204), p unilateral (I ≥ observado).
4. **Classificação sob o Knorr-Held IV:**
   - P(RR > 1) com ℓ_i de 2016–2025, limiares 0,95 e 0,05;
   - cruzamento com o aditivo de `saida/rr_area.csv`, a versão da v9.
5. **Saída:** `t5_classificacao.csv`, por macrorregião, com RR, ICr 95% e P(RR > 1) nos dois modelos. Marca quais são elevadas ou reduzidas em ambos **e** em todas as sensibilidades de macrorregião do 0010 (s1, s2a, s2b, s3, s4a, s4b, de `saida/rr_area.csv`).

## Tarefa 6 — conferência externa

**1. RS em 2016.**
- **Referência:** TabNet do SIA, por local de atendimento: quantidade apresentada e aprovada, RS, por mês, de 2015 a 2018, dos procedimentos de glaucoma 03.03.05 e 06.04 da lista do plano 0007.
- **Comparação:** soma de `pa_qtdpro` (quantidade produzida/apresentada) do arquivo de extração por procedimento, pela UF do arquivo, nos mesmos procedimentos e meses.
- **Critério, fixado antes:**
  - a extração reproduz o TabNet se a razão mensal ficar em [0,98, 1,02] em todos os meses;
  - fora disso, a diferença é investigada;
  - se indicar erro de extração, a tarefa para.
- **A pergunta:** o salto de 2016 para 2017 existe no próprio SIA publicado?
- **Se o TabNet não estiver acessível:** laudos AM do RS de 2016 (pacientes distintos por mês).

**2. PR · Macrorregional Norte, 2021 a 2024.**
- **Série mensal:** APAC-mês por residência (04.11) e por estabelecimento.
- **Bruto, arquivo a arquivo:**
  - arquivos PA do PR por competência, com partes, versão no manifesto e republicação;
  - registros no DBF = manifesto;
  - APAC de glaucoma por estabelecimento (`mun_estab`, CNES do PA) para ver se um prestador parou.
- **TabNet:** a mesma quantidade por mês para a macrorregião de atendimento, se o filtro existir; senão, para os municípios dos estabelecimentos.
- **Diagnóstico:** arquivo faltando, competência republicada ou mudança de estabelecimento.

**Se alguma conferência indicar erro de extração, para antes de corrigir.**

## Tarefa 7 — documentação

- **Docstring de `modelo_espacial.py`:** igualdade a 4 casas.
- **Intervalo estreito do Knorr-Held IV:**
  - conferir nas amostras que a média de δ_it em 2016–2025 é zero para toda área. Critério: |média| ≤ 1e-6 em toda amostra e área, ou o limite numérico do `diagonal = 1e-5`, que será reportado;
  - corrigir a explicação no README da 04.17 e em `0010/008_desvios.md` (acréscimo datado).
- **README da 04.17:** "a desigualdade dentro dos estados cresceu" passa a ser o que a tarefa 1 mostrar.
- **`CLAUDE.md`:** consulta ao estatístico humano pendente, com as perguntas e as respostas das tarefas 1 a 6.
