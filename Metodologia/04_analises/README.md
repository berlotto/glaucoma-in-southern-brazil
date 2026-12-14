# 04 — Análises

Uma subpasta por análise, numerada na ordem em que foi feita (`04.NN_nome/`). Cada uma contém:

- `README.md`: pergunta, dados usados, método, resultado principal, limitações, data e comando;
- o(s) script(s) (`python -m src.analises.<script>`);
- a cópia versionada do relatório (HTML autocontido) ou o Markdown com o resultado.

Todas as análises são lidas e listadas pelo Explorer (aba Análises, fase 4 do plano 0006), que é o ponto único de consulta.

## Regras

- Somente leitura sobre as bases (`DATA_ROOT_DIR`); nunca escrevem no bruto.
- Sementes fixas quando houver sorteio.
- O texto interpretativo só é escrito **depois** de conferido com os números calculados.
- Descritivo, ecológico: associação não é causa, e registro não é incidência.
- Nome de script único entre todas as análises (mestrado e doutorado), por causa do apelido `src.analises`.
- **Gráficos no padrão do orientador:** `from src.common.estilo_graficos import aplicar_estilo, ...` (fundo branco, grade #F0F0F0, vermelho #C03B04 e azul #1849D7, título em negrito à esquerda, legenda sem moldura, milhar com ponto). Figuras em PNG (200 dpi) na pasta da análise, citadas no README por caminho relativo (`![](fig1.png)`): aparecem no GitHub e na aba Análises do Explorer.

## Índice

| Nº | Análise | Pergunta | Data |
|---|---|---|---|
| [04.01](04.01_janela_dados/README.md) | Janela de dados | Desde quando há glaucoma identificável no DataSUS e quanto o extrator confere com o FTP | 2026-11-07 |
| [04.02](04.02_qualidade_registro/README.md) | Qualidade do registro (Bloco 0) | Fração de códigos inespecíficos; cobertura do campo CID no SIA; completude de sexo, idade e raça/cor | 2026-12-01 |
| [04.03](04.03_serie_crua/README.md) | Série crua (Bloco 1) | Degraus, picos e o efeito de 2020 na série mensal SIA e SIH; mudança de codificação ao longo do tempo | 2026-12-01; refeita 2026-12-03 |
| [04.04](04.04_taxas_idade/README.md) | Taxas por idade (Bloco 2) | Taxa bruta × padronizada por idade por estado; taxa específica por faixa etária | 2026-12-01; refeita 2026-12-03 |
| [04.05](04.05_validade/README.md) | Testes de validade (Bloco 3) | Razão homem/mulher por código; taxa de procedimentos × referências internacionais | 2026-12-01; refeita 2026-12-03 |
| [04.06](04.06_desigualdade/README.md) | Desigualdade territorial (Bloco 4) | Mapa da taxa padronizada por macrorregião (2010–2012 × 2022–2024); boxplot por estado; razão observado/esperado | 2026-12-01; refeita 2026-12-03 |
| [04.07](04.07_choque_2020/README.md) | Choque de 2020 (Bloco 5) | Queda e recuperação por macrorregião, índice 2019 = 100, SIA e SIH | 2026-12-01; refeita 2026-12-03 |
| [04.08](04.08_definicao_caso/README.md) | Definição de caso (plano 0007) | Só por CID × ampliada (CID ou procedimento) por estado, macrorregião e ano; o que fica de fora | 2026-12-03 |
| [04.09](04.09_atendimentos_esperados/README.md) | Atendimento esperado (plano 0007) | Pacientes em tratamento por APAC e atendimentos em relação ao esperado pela prevalência | 2026-12-03 |
| [04.10](04.10_projecao_demanda/README.md) | Projeção da demanda (planos 0007 e 0008) | Pacientes em tratamento até 2050: cenário demográfico × logística com teto epidemiológico; validação fora da amostra (2023–2025) | 2026-12-03 |
| [04.11](04.11_pacientes_macrorregiao/README.md) | Pacientes por macrorregião (plano 0008) | Desfecho principal: pacientes em tratamento por macrorregião, ano e faixa etária; taxas padronizadas, O/E, decomposição da variância | 2026-12-03 |
| [04.12](04.12_insumos_bym2/README.md) | Insumos do BYM2 (plano 0008) | Vizinhança entre as 19 macrorregiões, tabela de entrada do modelo, ambiente (nenhum modelo ajustado) | 2026-12-03 |
| [04.13](04.13_area_estudo/README.md) | Área de estudo (plano 0009) | Mapa de referência das 19 macrorregiões com escala, norte, SIRGAS 2000 e localização; quadro com municípios, regiões de saúde, população 2022 e 60+ | 2026-12-03 |
| [04.14](04.14_fluxo_selecao/README.md) | Fluxograma de seleção (planos 0009 e 0010) | Registros e pacientes em cada etapa da seleção, com a soma fechando e conferência contra o bruto e o extrator | 2026-12-04 |
| [04.15](04.15_validacao_pacientes/README.md) | Validação da contagem de pacientes (plano 0010) | APAC por pessoa nos laudos AM, APAC com 03.03 e 06.04, limite inferior do RS, contagem sem consulta diagnóstica; efeito nos números da dissertação | 2026-12-04 |
| [04.16](04.16_deslocamento/README.md) | Deslocamento até o tratamento (plano 0010) | % tratado na própria macrorregião (APAC e SIH), matriz origem × destino, distância; dispensação de SC centralizada | 2026-12-04 |
| [04.17](04.17_modelo_espacial/README.md) | Modelo espacial BYM2 (plano 0010) | Primeiro ajuste: RR por macrorregião, comparação com Knorr-Held, sensibilidades, região de saúde, diagnóstico; leitura contra as regras fixadas antes | 2026-12-04 |
| [04.18](04.18_teste_sexo_codigo/README.md) | Teste formal da hipótese secundária (plano 0012) | Razão homem/mulher H40.1 × H40.2 em binomial negativa com regras fixadas antes; H0 rejeitada na direção de H1 (I = 0,65), mas sem predomínio masculino no H40.1; 5 sensibilidades |
| [04.19](04.19_oferta_cnes/README.md) | Oftalmologistas e serviços habilitados no CNES (plano 0012) | Vínculos, distintos e ETI por macrorregião e ano (2016–2025), habilitações 0506/0503/0504; reprodução exata do TabNet; Spearman com a taxa de pacientes (ETI 0,25); só para a discussão |
| [04.20](04.20_descritiva_distribuicao/README.md) | Estatística descritiva e distribuição por macrorregião (plano 0022) | Descritivas por macrorregião (2016–2025) e entre as 19 (2022–2024) da taxa de pacientes, da taxa de registros e da % dos esperados em tratamento; Shapiro–Wilk nas escalas original e log (conferido com o R), Q–Q, superdispersão por Poisson; não é teste de pressuposto de modelo | 2026-12-13 |

**Material de reprodutibilidade (plano 0009, 2026-12-03):**
- [`formulas_implementadas.md`](formulas_implementadas.md): cada medida exatamente como o código calcula, e as divergências em relação à dissertação v7.
- [`rastreabilidade_dissertacao.csv`](rastreabilidade_dissertacao.csv): figura, tabela ou quadro da dissertação (numeração da v11.3 desde o plano 0016) → legenda como está no .docx → script → comando → saída → SHA-256 (figuras) → commit, mais as versões dos pacotes (`python -m src.common.rastreabilidade <dissertacao.docx>`; sai com código 1 se a numeração do .docx não for a da lista). Conferência dos números da v9: `python -m src.common.conferencia_v9` → `00_planejamento/planos/0011/004_conferencia_v9.csv`.
- **Mapas:** todos com escala, norte, SIRGAS 2000 e fonte, por `comum/cartografia.py`. As versões antigas ficam em `_sem_escala/`.
- **Fluxograma de seleção (04.14):** não gerado. A 1ª conferência falhou (`00_planejamento/planos/0009/004_fluxo_selecao.md`).

**Definição de caso (plano 0007, 2026-12-03):** 04.03–04.07 foram refeitas na definição ampliada (CID de glaucoma ou procedimento específico em BPA individualizado/APAC), com 2023 interpolado. As saídas anteriores, só por CID, ficam em `_definicao_cid/` dentro de cada análise, como procedência; a comparação entre as definições aparece só na 04.08. Para comparar estados, prefira pacientes em tratamento (04.09, 04.11) a contagens de registros: PR e SC faturam o mesmo tratamento de jeitos diferentes.

**Desfecho principal (plano 0008, decisão do pesquisador em 2026-12-03):** paciente em tratamento no mês (APAC distinta por competência, definição ampliada, residência), na hipótese principal, no modelo espacial e na projeção. A taxa de registros fica nas análises descritivas e como sensibilidade.

Funções comuns das análises de taxa: `comum/taxas_glaucoma.py` (registros por residência, população, padronização direta e indireta com IC de Byar, malha das macrorregiões).

As análises de ozônio e UV (lacunas do OMI, atribuição espacial, ozônio por estado e no mundo, 27 UFs, anomalias, ozônio/UV × glaucoma) estão em `../../doutorado/Metodologia/04_analises/`.

## Conferência das figuras antes de cada versão da dissertação (plano 0016)

**Toda versão nova da dissertação passa por `conferir_figuras_dissertacao.py` antes de circular:**

```bash
python Metodologia/04_analises/conferir_figuras_dissertacao.py <dissertacao.docx> [--saida resultado.csv]
```

- **O que faz:** só lê o .docx. Para cada imagem embutida, pega a legenda que a precede e compara o SHA-256 da imagem com os PNG desta pasta.
- **Quando sai com código 1:** quando uma imagem
  - não corresponde a nenhum PNG atual;
  - corresponde a uma versão guardada (`_antes_*`, `_definicao_*` ou outra pasta com `_`);
  - está sob um número cujo arquivo ou SHA-256 no CSV de rastreabilidade não é o encontrado.

  Também sai com código 1 quando uma figura do CSV falta no .docx.
- **Requisitos:** usa só a biblioteca padrão. `--pngs` aponta para outra pasta `04_analises` (como a da cópia em `versao_final_metodologia/`).
- **Ordem quando a dissertação muda de numeração ou de figura:**
  1. ajustar `ELEMENTOS` em `comum/rastreabilidade.py`;
  2. rodar `python -m src.common.rastreabilidade <docx>`;
  3. rodar a conferência.
- **Prova (plano 0016, tarefa 1):**
  - v11.2: código 1 nos Gráficos 1, 2, 4, 6, 7, 8 (sem PNG correspondente: geração antiga da 04.02) e 9, 10, 19, 20, 21 (versões em `_antes_plano0011/` e `_antes_plano0015/`);
  - v11.3: código 0, com 33 de 33 imagens conferidas;
  - números trocados no CSV (Gráficos 20 e 21): código 1.

