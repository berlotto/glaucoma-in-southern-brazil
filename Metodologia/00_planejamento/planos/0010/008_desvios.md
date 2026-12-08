# 008 — Desvios de implementação em relação a `008_regras_decisao.md`

**Nenhuma regra de decisão foi alterada.** Este arquivo registra o que a execução precisou fazer e as regras não diziam, e o que se mostrou frágil.

## Ambiente

- **INLA 25.10.19, não 26.08.07.** O repositório oficial (canal stable) tem para o Windows o binário 25.10.19. A 26.08.07 só existe como fonte e exige Rtools, que não está instalado.
- **Pacote `sn` 2.1.3.** `inla.posterior.sample` exige esse pacote, que o INLA só sugere. Foi instalado do CRAN.
- **Estratégia de integração.** Ficou o padrão do INLA (auto). Uma versão do script tinha `int.strategy = "eb"` e foi trocada antes da rodada de resultados: as regras não fixavam isso, e o padrão integra sobre os hiperparâmetros.

## Implementação

- **Knorr-Held II a IV.** Ajustados com `generic0` (estrutura de Kronecker), `rankdef` igual ao número de restrições e `extraconstr` com as somas zero. Foi acrescentado `diagonal = 1e-5`, que dá estabilidade numérica a uma matriz de precisão singular; é o procedimento usual no INLA e não muda o modelo.
- **Esperado das contagens alternativas e da região de saúde.** Mesma padronização indireta da 04.12, recalculada para cada contagem. A conferência com a 04.12 foi feita na contagem atual.
- **Sensibilidades e classificação.** As sensibilidades usam o modelo principal aditivo, como a regra §5 diz ("mesmo modelo principal"). A classificação das macrorregiões e os mapas também saem do modelo aditivo, porque a regra de classificação não manda trocar de modelo; só a decomposição de H1 troca.
- **Tolerância da conferência dos insumos.** Ela tinha sido escrita como 1e-6 sem levar em conta que a 04.12 grava com 4 casas, e falhou em 5e-5, a metade da última casa. Foi trocada por igualdade exata depois de arredondar o recálculo a 4 casas; nas 190 células não há diferença nenhuma. A tolerância não foi afrouxada: a comparação ficou exata.

## O que se mostrou frágil, sem mudar a regra

**A regra de H1 depende do modelo escolhido pela comparação 2.**

| Modelo | P(fração < 0,5) | H1 |
|---|---|---|
| Knorr-Held IV (o vencedor, que a regra manda usar) | 1,000 | se sustenta |
| Aditivo | 0,705 | não se sustentaria |
| Knorr-Held IV, 2016–2018 | 0,002 | não se sustentaria |

O intervalo da fração no tipo IV é estreito (0,44 a 0,48) porque a média dos termos de interação entra no log-risco. O resultado está reportado pela regra. A fragilidade é tema para discutir com o estatístico, não motivo para reescrever a regra.

## Acréscimo de 2026-12-05 (plano 0013, post hoc; o texto acima não foi reescrito)

1. **Critério de fronteira da regra §4 não verificado no plano 0010.**
   - **O que faltou:** o `bym2.R` só capturava erro de ajuste (`tryCatch`) e não conferia se o modo do hiperparâmetro estava na fronteira.
   - **Verificação feita agora** (`0013/002`), com critérios fixados antes:
     - `mode.status` = 0;
     - densidade de log(tamanho) na borda da grade cerca de 8e-5 do pico;
     - modo de log(tamanho) de 7,9 (Knorr-Held II) e 8,1 (IV), abaixo de log(1e6).
   - **Resultado: nenhum dos dois modelos estava na fronteira.** A posterior do tamanho é larguíssima (IC de 310 a 416 mil no IV), compatível com quase Poisson.
   - **Com família Poisson:** o Knorr-Held II e o IV dão a mesma fração (0,452 e 0,462) e a mesma classificação.
2. **Priores do `generic0` sem escala (desvio não declarado no plano 0010).**
   - **O desvio:** as matrizes de estrutura do Knorr-Held II a IV entraram sem `inla.scale.model`, então o prior PC P(σ_δ > 1) = 0,01 não tinha a escala que a regra supunha.
   - **Com as estruturas escaladas sob as restrições** (`0013/002`): fração do IV 0,462 e do II 0,453, sem mudança de classificação. O desvio não muda nenhuma decisão.
3. **Correção da explicação do intervalo estreito do Knorr-Held IV** (o parágrafo "O intervalo da fração no tipo IV é estreito… porque a média dos termos de interação entra no log-risco" está errado):
   - pela restrição de soma zero no tempo, a média de δ_it em 2016–2025 é **zero em toda área e amostra**. Conferido nas 1.000 amostras: máximo |média| ≈ 3e-9 (`0013/007`);
   - na janela 2016–2025, a fração do IV só depende do intercepto, do efeito de estado e do componente de área;
   - **o intervalo encolhe porque a superdispersão some** (tamanho da binomial negativa de cerca de 10 no aditivo para milhares no IV): com ruído quase Poisson e contagens grandes, os log-riscos médios ficam determinados com erro pequeno;
   - nas subjanelas (2016–2018, 2023–2025), δ entra de verdade.
