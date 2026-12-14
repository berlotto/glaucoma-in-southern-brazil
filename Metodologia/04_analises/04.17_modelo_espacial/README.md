# 04.17 — Modelo espacial BYM2: primeiro ajuste

> **Nota da cópia (versão final da metodologia):** os hashes de commit citados neste texto são do repositório de trabalho `masters-thesis`, onde está o histórico; esta cópia foi tirada dele (ver `README.md` na raiz).

**Data:** 2026-12-04 (plano 0010, tarefa 8).
**Scripts:**
- `modelo_espacial.py`: insumos, conferências e mapas;
- `bym2.R`: os modelos.

**Ambiente:** R 4.5.3 e R-INLA 25.10.19 (binário Windows do repositório oficial, canal stable), mais `sn` 2.1.3, exigido para amostrar a posterior.

**Regras de decisão:** fixadas e commitadas **antes** do primeiro ajuste em [`00_planejamento/planos/0010/008_regras_decisao.md`](../../00_planejamento/planos/0010/008_regras_decisao.md) (commit `f47dbf7`). A leitura abaixo é **contra essas regras**. Os desvios de implementação, nenhum deles nas regras, estão em `008_desvios.md` no mesmo lugar.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.modelo_espacial                # insumos + R + mapas (código 1 se falhar)
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.modelo_espacial --so-preparar  # só insumos e conferências
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.modelo_espacial --so-figuras   # só os mapas, de saida/
```

O Rscript é chamado por `C:\Program Files\R\R-4.5.3\bin\Rscript.exe`, que pode ser trocado pela variável `RSCRIPT`. A pasta `bin` do R é posta no PATH só do subprocesso; os temporários do R vão para `<DATA_ROOT_DIR>\tmp\r_tmp`.

## Especificação (modelo principal)

**Unidades:** 19 macrorregiões × 2016–2025 (190 células).

**Contagem e verossimilhança:**
- binomial negativa;
- y = **média mensal de pacientes em tratamento arredondada** (04.11);
- offset = ln(E), com E = esperado da média mensal por padronização indireta, pelas taxas do Sul por faixa somadas em 2016–2025 (04.12).

**Preditor:**
- intercepto;
- efeito fixo de estado (referência: RS);
- BYM2 com o grafo da 04.12 (prior PC: P(σ > 1) = 0,01 e P(φ < 0,5) = 0,5);
- RW2 no ano (prior PC: P(σ > 1) = 0,01).

**Posterior:** 1.000 amostras, com semente 20261204 e uma thread.

**RR_i** = exp da média de 2016–2025 dos efeitos (intercepto + estado + área + ano), relativo ao Sul.

## Conferências dos insumos (`tab_conferencias_insumos.csv`), todas passaram

- **Conjunto principal:** é a tabela da 04.12 (190 linhas, sem vazio).
- **Recálculos iguais à 04.12, a 4 casas, nas 190 células:**
  - média mensal e esperado;
  - registros e esperado com H40.0.

  A 04.12 grava com 4 casas, por isso a comparação é exata depois de arredondar o recálculo.
- **Região de saúde (69):**
  - vizinhança simétrica;
  - toda região com vizinho (2 a 8);
  - grafo conexo, com 174 pares;
  - Σ y e Σ E por UF × ano iguais aos das macrorregiões (diferença máxima 1,8e-12).

## Resultado contra as regras (`saida/decisoes.csv`)

**H0 (homogeneidade): rejeitada.**
- σ = 0,535, com IC 95% de 0,384 a 0,761. O limite inferior passa de 0,05.
- WAIC: 2.454,4 com o efeito de área, contra 2.658,3 sem ele.
- O resultado é o mesmo em todas as sensibilidades e na escala de região de saúde.

**Comparações (`saida/comparacao_modelos.csv`):**

| Modelo | WAIC | DIC | LCPO |
|---|---|---|---|
| principal (estado + BYM2 + RW2) | 2.454,4 | 2.453,9 | 6,460 |
| sem efeito de área | 2.658,3 | 2.657,7 | 6,996 |
| sem efeito de estado | 2.454,3 | 2.453,9 | 6,460 |
| Knorr-Held I | 2.454,6 | 2.455,1 | 6,464 |
| Knorr-Held II | 1.929,3 | 1.945,4 | 5,710 |
| Knorr-Held III | 2.355,4 | 2.344,8 | 6,413 |
| **Knorr-Held IV** | **1.920,8** | **1.928,9** | **5,553** |

- **Efeito de estado:** com e sem ele o ajuste é praticamente igual (diferença de WAIC de 0,1). O efeito de estado não melhora o ajuste; o BYM2 absorve a diferença entre estados.
- **Interação espaço-tempo:** vence com folga. O tipo IV (RW1 ⊗ ICAR) é o melhor nos três critérios, seguido do II. As macrorregiões **não** evoluem em paralelo.
- **Superdispersão no tipo IV:** o parâmetro de tamanho da binomial negativa vai de cerca de 10 para cerca de 6.700, quase Poisson. A interação absorve a superdispersão que o modelo aditivo atribuía à verossimilhança.

**H1 (variação dentro dos estados maior que entre eles).** Como a interação venceu, a regra manda usar o melhor modelo, o Knorr-Held IV, na janela de 2016–2025 (`saida/decomposicao_melhor_interacao.csv`).

| Janela (Knorr-Held IV) | Fração explicada pelo estado: mediana (IC 95%) | P(fração < 0,5) |
|---|---|---|
| **2016–2025 (regra)** | **0,462 (0,442–0,482)** | **1,000 → H1 se sustenta** |
| 2016–2018 | 0,558 (0,519–0,595) | 0,002 |
| 2023–2025 | 0,273 (0,248–0,297) | 1,000 |

**Pela regra fixada, H1 se sustenta,** mas a leitura precisa de três ressalvas:
1. **Mediana perto do limite:** a fração fica em 0,46, perto de 0,5. No modelo **aditivo** (o principal), a mediana é 0,481 (IC 0,415 a 0,552), com P(fração < 0,5) = 0,705, e **H1 não se sustentaria**.
2. **A conclusão muda no tempo:** em 2016–2018 o estado explica mais da metade (0,56); em 2023–2025, pouco mais de um quarto (0,27). *(Corrigido no plano 0013, post hoc: a desigualdade dentro dos estados **não** cresceu. As duas variações caem; a de dentro cai até 2019 e fica estável (0,44 → 0,23 por triênio), e a entre estados cai bem mais (0,55 → 0,08). A fração cai porque a variação entre estados quase some. Ver "Análises post hoc (plano 0013)".)*
3. **Intervalo estreito:** o intervalo da fração no tipo IV é mais estreito que no aditivo. *(Corrigido no plano 0013: a explicação anterior, "porque a interação entra na média dos log-riscos", estava errada. Pela restrição de soma zero no tempo, a média da interação em 2016–2025 é zero em toda área e amostra (conferido: |média| ≤ 3e-9). O intervalo encolhe porque a superdispersão some: o tamanho da binomial negativa vai de cerca de 10 para milhares, e com ruído quase Poisson e contagens grandes os log-riscos médios ficam bem determinados.)* O intervalo mede a incerteza do modelo, não a do desenho; com 19 áreas, a fração é sensível à especificação.

**Classificação (modelo principal, `saida/rr_area.csv`):**
- **Registro elevado (4):** PR · Noroeste (RR 2,33), SC · Sul (2,25), SC · Planalto Norte e Nordeste (1,66), PR · Norte (1,33).
- **Registro reduzido (9):** as 6 do RS fora a Metropolitana (RS · Sul é o menor, 0,25), SC · Serra Catarinense, SC · Meio Oeste e PR · Oeste.
- **Sem diferença detectada (6):** RS · Metropolitana, SC · Grande Florianópolis, PR · Leste, SC · Grande Oeste, SC · Foz do Rio Itajaí e SC · Vale do Itajaí (P = 0,94).

![Mapas](fig_mapa_rr_excedencia.png)

## Sensibilidades (mesmo modelo aditivo, uma mudança de cada vez)

| Sensibilidade | σ, q2,5% | H0 | Fração do estado (IC 95%) | P(< 0,5) | H1 | Elevado / reduzido |
|---|---|---|---|---|---|---|
| principal | 0,384 | rejeitada | 0,481 (0,415–0,552) | 0,705 | não | 4 / 9 |
| s1 soma de pacientes-mês | 0,391 | rejeitada | 0,480 (0,401–0,558) | 0,682 | não | 4 / 9 |
| s2a registros com H40.0 | 0,404 | rejeitada | 0,089 (0,035–0,159) | 1,000 | sim | 5 / 7 |
| s2b registros sem H40.0 | 0,453 | rejeitada | 0,155 (0,102–0,218) | 1,000 | sim | 4 / 8 |
| s3 Poisson | 0,385 | rejeitada | 0,433 (0,416–0,448) | 1,000 | sim | 7 / 12 |
| s4a limite inferior do RS (3c) | 0,376 | rejeitada | 0,535 (0,464–0,598) | 0,159 | não | 5 / 10 |
| s4b sem consulta diagnóstica (3d) | 0,390 | rejeitada | 0,455 (0,388–0,522) | 0,915 | não | 4 / 9 |
| região de saúde (69 áreas) | 0,701 | rejeitada | 0,176 (0,150–0,203) | 1,000 | sim | 14 / 46 |

- **H0 é robusta:** rejeitada em todas.
- **H1 não é robusta,** e depende de quatro coisas:
  - **Desfecho:** com **registros**, o estado explica pouco (0,09 a 0,16). A diferença entre estados some nos registros, porque o faturamento por linha inflaciona o RS (04.11).
  - **Escala:** na **região de saúde**, o estado explica 0,18, e a variação dentro dos estados domina.
  - **Família:** a **Poisson** dá intervalo estreito demais. O WAIC dela é 22.959, contra 2.454 da binomial negativa: a superdispersão é real.
  - **Limite inferior do RS:** com ele, a fração passa de 0,5.
- **Classificação estável:** PR · Noroeste, SC · Sul e SC · Planalto Norte e Nordeste são elevadas em todas as sensibilidades.

## Diagnóstico do modelo principal (`saida/diagnostico_resumo.csv`, `saida/diagnostico_celulas.csv`)

- **Verificação preditiva:** 8 das 190 células (4,2%) ficam fora do IC 95% preditivo, perto dos 5% esperados.
- **PIT:** o teste de Kolmogorov-Smirnov contra a uniforme dá p = 0,017, ou seja, alguma falta de calibração. É coerente com a interação espaço-tempo vencer: o modelo aditivo não acompanha trajetórias diferentes.
- **CPO:** nenhuma falha. LCPO = 6,460.
- **Moran dos resíduos de Pearson médios por área:** I = −0,064, com p = 0,51 em 999 permutações. Não sobra autocorrelação espacial (só diagnóstico).

## Limites e o que não foi feito

- **O que está modelado:** é registro de tratamento por APAC, não doença. RR > 1 quer dizer mais pacientes em tratamento registrados do que o esperado pela idade, relativo ao Sul. As 19 áreas dão pouca informação para separar o efeito de estado do componente espacial.
- **Hiperparâmetros por modelo:** `saida/hiperparametros.csv`. Comparações e decisões: `saida/`.
- **Reprodutibilidade entre rodadas (planos 0012, 0019, 0020 e 0021):** o INLA não é determinístico entre rodadas, com a mesma semente e `num.threads = 1:1`. O ajuste muda pouco entre rodadas em parte dos modelos: no aditivo, os hiperparâmetros variam até 0,3% (mediana) e o WAIC, na 3ª casa decimal; no modelo por região de saúde (69 áreas), até 5,7%; no modelo com interação do tipo IV (Knorr-Held IV), ajuste e amostras são idênticos. Com a semente fixa, essa mudança do ajuste se propaga às quantidades calculadas das 1.000 amostras da posterior, que variam na 2ª ou na 3ª casa; a variação não vem de um novo sorteio. P(fração do estado < 0,5) do aditivo foi de 0,705 numa rodada e de 0,691 em outra. A variação é da ordem do erro de Monte Carlo dessa amostragem (erro-padrão de cerca de 0,015, √(p(1−p)/1000)), e as decisões e a classificação dos dois modelos principais foram as mesmas em todas as rodadas; o SC · Vale do Itajaí (P(RR > 1) = 0,941 no aditivo, a 1,2 erro-padrão de 0,95) é a exceção perto do limiar, em que a classe poderia mudar. A outra classe de saída que varia é a posição dos rótulos do Gráfico 19 (`04.07/fig13b`, `adjustText`).
  - Fonte dos números: plano 0020, HEAD × clone publicado `14b6e70` (`planos/0020/002_hiperparametros.txt`; resumo em `planos/0020/000_resumo.md`). Os hiperparâmetros e efeitos fixos vêm do ajuste (`summary.hyperpar`, `summary.fixed`). Maior diferença relativa da mediana: 0,29% no aditivo principal (precisão do termo temporal; Phi 0,11%) e 5,74% (Phi) no modelo de 69 regiões; nos modelos auxiliares, 4,07% (sem efeito de área) e 2,86% (sem efeito de estado); na s4a, 1,11%. WAIC: aditivo −0,006, Knorr-Held II +0,027, Knorr-Held III +0,136. Knorr-Held I, Knorr-Held IV e as outras 5 sensibilidades: 0,00% e WAIC igual; as quantidades amostradas do Knorr-Held IV também são iguais (`decomposicao_melhor_interacao.csv`). A comparação descreve a magnitude; a causa da mudança do ajuste segue como pergunta 16 ao estatístico.
  - As saídas de `saida/` e `saida_posthoc/` são as da rodada citada na dissertação e foram mantidas.
- **Dependências que ficam abertas:** o BYM2 não depende da prevalência nem da revisão clínica da lista. A exclusão do teste de provocação não atinge as APAC.

## Análises post hoc (plano 0013)

> **POST HOC.** Todas as análises desta seção vêm do parecer estatístico (`planos/0012/006_parecer_estatistico.md`), escrito **depois** de ver os resultados. Elas **não mudam a leitura principal**: H0, H1 e a classificação acima continuam decididas pelas regras de `planos/0010/008_regras_decisao.md`. Só qualificam a leitura.

**Especificação** fixada antes do primeiro ajuste em `planos/0013/000_especificacao.md` (commit `bbd98e6`); desvios de implementação em `planos/0013/000_desvios.md`.

**Scripts:**
- `bym2_posthoc.R`: reutiliza as funções do `bym2.R` sem executá-lo;
- `modelo_espacial_posthoc.py`: insumos, chamada do R e figuras;
- `conferencia_externa_posthoc.py`: TabNet.

**Saídas** em `saida_posthoc/`; a pasta `saida/` **não foi tocada**.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.modelo_espacial_posthoc        # ~25 min (11 ajustes + permutações)
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.conferencia_externa_posthoc [--baixar]
```

**Os modelos de referência foram reajustados** e variam em relação a `saida/` (INLA não determinístico; ver "Reprodutibilidade entre rodadas" em "Limites").

| Pergunta (parecer) | Resultado post hoc | Muda a leitura? |
|---|---|---|
| A queda da fração vem de mais desigualdade dentro dos estados? (tarefa 1) | **Não.** No Knorr-Held IV, de 2016–2018 para 2023–2025, a variação dentro dos estados cai para 0,52× (P(subiu) = 0) e a entre estados para 0,15×. Por ano, a de dentro cai até 2019 e fica estável. | **Sim:** "a desigualdade dentro dos estados cresceu" estava errado (corrigido acima) |
| Tamanho da binomial negativa na fronteira? (tarefa 2) | Não, pelos critérios fixados; a posterior é larguíssima (quase Poisson). Com Poisson, fração de 0,462 (IV) e 0,452 (II). | Não |
| Priores do `generic0` sem escala (tarefa 2) | Escalados: fração de 0,462 (IV) e 0,453 (II). | Não |
| Fração em outras especificações (tarefa 3) | KH II 0,453; sem efeito de estado 0,470 (aditivo, P = 0,82) e 0,462 (IV); sem os anos de implantação 0,465; janela 2018–2025 0,399 | Não: sempre abaixo de 0,5; P > 0,95 só com interação |
| KH IV × KH II (tarefa 3) | ΔWAIC = −8,4, EP = 20,0: **indistinguíveis**. IV − aditivo = −533,6 (EP 31,5) | Não (o II dá a mesma fração) |
| Magnitude de H0 (tarefa 4) | MRR 1,67 (1,44–2,07) no aditivo; 1,71 no IV | Acrescenta a magnitude |
| Patamar nulo da fração (tarefa 4) | Permutação: mediana 0,08, q95 0,32 com 19 áreas (observada 0,46); 0,02 e 0,09 com 69 (observada 0,18) | O estado explica bem mais que o acaso |
| Ponderação pela população (tarefa 4) | 0,393, contra 0,461 com pesos iguais | Por habitante, a parte do estado é menor |
| Diagnóstico do KH IV (tarefa 5) | O Moran por ano tira a autocorrelação que o aditivo deixa (aditivo com p < 0,05 em 7 de 10 anos; IV em nenhum). O PIT do IV é concentrado no meio (KS p = 0,002), compatível com sobreajuste (p.eff ≈ 108). | Reforça que o aditivo é mal especificado |
| Classificação sob o KH IV (tarefa 5) | 7 elevadas e 12 reduzidas; as 13 do aditivo mantêm a classe. **Robustas** (dois modelos e todas as sensibilidades): elevadas PR · Noroeste, SC · Sul, SC · Planalto Norte e Nordeste; reduzidas RS · Vales, Norte, Missioneira e Centro-Oeste, SC · Meio Oeste e Serra Catarinense | O texto deve se apoiar nas 9 robustas |
| RS 2016 e PR · Norte 2023 (tarefa 6) | A extração = TabNet do SIA nos 48 meses de cada caso. RS 2016–2017 é implantação real no SIA; a queda do PR · Norte vem de estabelecimentos de Londrina | Não há erro de extração |

**Figuras:** `fig_posthoc_variancia_entre_dentro.png` (trajetória anual dos componentes) e `fig_posthoc_pit.png` (PIT e PIT aleatorizado, nos dois modelos).

