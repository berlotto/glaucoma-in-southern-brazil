# 04.08 — Definição de caso: só por CID × ampliada (CID ou procedimento)

**Data:** 2026-12-03 (plano 0007, tarefa 2; sensibilidade sem o teste de provocação, plano 0008, tarefa 5). **Script:** `comparacao_definicoes.py`. **Entrada:** `processed/glaucoma_cubo_mun.parquet` (coluna `origem_caso`), `processed/glaucoma_cubo_meta.json`. **Saída:** tabelas e figuras nesta pasta.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.extract_sia_procedimento --workers 2   # ~2 h, só quando a lista de procedimentos mudar
PYTHONIOENCODING=utf-8 pipenv run python -m src.build_glaucoma_cubo
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.comparacao_definicoes
```

**Esta é a única análise que compara as duas definições.** As demais (04.03–04.07, 04.09, 04.10) usam a definição ampliada; as saídas antigas, só por CID, ficam em `_definicao_cid/` de cada análise, como procedência.

## Pergunta

Quanto muda o número de registros de glaucoma, por estado, macrorregião e ano, quando o caso passa a ser identificado pelo CID **ou** pelo procedimento específico de glaucoma, e o que fica de fora mesmo assim?

## Definições

| Definição | Regra | Valores de `origem_caso` no cubo |
|---|---|---|
| **Só por CID** (anterior) | CID principal ou secundário H40, H42 ou Q15.0 (SIH e SIA) | `cid`, `ambos` |
| **Ampliada** (atual) | a anterior **ou** um dos 28 procedimentos de `comum/procedimentos_glaucoma.py`, em BPA individualizado ou APAC (instrumento I, P ou S) | `cid`, `procedimento`, `ambos` |

- `ambos` = tem CID de glaucoma e procedimento da lista; `procedimento` = só o procedimento (o campo `cid` vale `SEM`).
- **Fica fora:** o BPA consolidado (instrumento C), que não tem residência nem paciente (não pode ir para uma macrorregião nem ser deduplicado), e qualquer procedimento que a revisão clínica marcar como `excluir`.
- **A lista é provisória.** Os 28 procedimentos foram escolhidos por correspondência de texto no nome SIGTAP; a decisão clínica, procedimento a procedimento, está pendente (`00_planejamento/planos/0007/lista_procedimentos_glaucoma.csv` e a aba "Definição de caso" do Explorer). Enquanto houver linha sem decisão, todos os não excluídos entram.

## Conferências (podem falhar)

- **Duas extrações independentes:** o extrator por CID (`extract_sus`) e o extrator por procedimento (`extract_sia_procedimento`) leem os mesmos arquivos PA. Os registros com CID de glaucoma **e** procedimento da lista têm de ser os mesmos nos dois, ano a ano; `build_glaucoma_cubo` aborta se não forem. Resultado: iguais, 1.651.963 registros.
- **Cada parte do extrator por procedimento** confere a contagem do cabeçalho DBF contra o manifesto do bruto e as contagens por (instrumento, CID de glaucoma) contra a varredura independente da 04.02: 610 arquivos, nenhuma divergência.
- **A definição só por CID é reproduzível:** filtrando `origem_caso ∈ {cid, ambos}` o cubo devolve os registros do extrator por CID (conferido no cubo): 2.828.128 em 2026-12-03; 2.828.353 desde o plano 0010.

## Resultados

Registros por estado de residência, todos os anos (2010–2026-08; `tab_comparacao_uf_ano.csv`). Desde o plano 0011 a tabela para em 2026-08 de fato: antes o SIH de 2026-09 (218 registros) entrava em 2026. Os totais de RS e do Sul também passam a incluir os 7 registros do SIH de 2026 reextraídos no plano 0010 (o README ainda mostrava os de antes). Nenhum número de 2010–2025 mudou.

| UF | Só por CID | Ampliada | Ampliada ÷ só CID |
|---|---|---|---|
| PR | 355.290 | 2.104.046 | 5,92 |
| RS | 1.251.517 | 1.923.493 | 1,54 |
| SC | 1.213.296 | 1.258.912 | 1,04 |
| **Sul** | **2.820.103** | **5.286.451** | **1,87** |

![Razão por estado](fig_razao_definicoes_uf.png)

| Ano | PR | RS | SC | Sul |
|---|---|---|---|---|
| 2012 | 3,56 | 1,15 | 1,27 | 2,13 |
| 2016 | 7,14 | 1,36 | 1,08 | 2,24 |
| 2019 | 12,24 | 1,88 | 1,03 | 2,21 |
| 2022 | 10,95 | 1,64 | 1,01 | 1,82 |
| 2025 | 8,21 | 1,46 | 1,00 | 1,71 |

(razão ampliada ÷ só CID)

- **O PR é o estado mais afetado:** de 2016 em diante a definição ampliada tem de 7 a 12 vezes os registros da definição só por CID. É o reflexo direto do CID a 0% nas APAC do PR (04.02).
- **O RS fica entre 1,15 e 1,9** e cai desde 2019, à medida que o CID passa a ser preenchido.
- **SC quase não muda** (1,00–1,08 desde 2016): o tratamento em SC é faturado como dispensação 06.04, que vem sempre com CID.
- **Por macrorregião** (`tab_comparacao_macro_ano.csv`, `fig_razao_definicoes_macro.png`), média da razão em 2016–2025: PR · Noroeste 66, PR · Norte 55, PR · Leste 22; todas as de SC e o RS · Sul ficam entre 1,0 e 1,14; RS · Metropolitana 2,3, RS · Serra 2,2.

![Razão por macrorregião](fig_razao_definicoes_macro.png)

**De onde vêm os registros recuperados** (`tab_recuperados_procedimento.csv`, todos os anos):

| Procedimento | PR | RS | SC | Total |
|---|---|---|---|---|
| 03.03.05.001-2 Acompanhamento e avaliação de glaucoma (fundoscopia e tonometria) | 802.752 | 197.934 | 25.145 | 1.025.831 |
| 03.01.01.010-2 Consulta para diagnóstico/reavaliação de glaucoma | 273.357 | 82.813 | 10.857 | 367.027 |
| 03.03.05.016-0 Tratamento 1ª + 2ª linha, binocular | 157.542 | 33.167 | 1.379 | 192.088 |
| 02.11.06.020-8 Teste de provocação de glaucoma | 3.451 | 176.678 | 2.862 | 182.991 |
| 03.03.05.018-7 Tratamento 1ª + 3ª linha, binocular | 120.074 | 43.608 | 1.194 | 164.876 |
| demais procedimentos da lista | | | | 533.535 |
| **Total recuperado (residência no Sul)** | | | | **2.466.348** |

- **O teste de provocação de glaucoma pesa no RS** (176.678 registros) e tem 62,6% dos seus registros com **outro** CID (sobretudo Z01.0, exame dos olhos): é o candidato mais claro a sair na revisão clínica. Se sair, o RS perde boa parte do acréscimo.

**O que fica fora** (`tab_fora_da_definicao.csv`): 2.203 registros de procedimento da lista sem CID de glaucoma no BPA consolidado (todos do teste de provocação; 2.219 desde o plano 0016, contando o SIA de 2026-09, ou 2.208 até 2026-08); nenhum em outros instrumentos; nenhum por exclusão clínica (a revisão ainda não foi feita).

## Sensibilidade: quanto muda sem o teste de provocação (plano 0008, tarefa 5)

**Só informa; a definição não mudou.** Tirar o 02.11.06.020-8 da lista remove os registros que entraram **só** por ele (`origem_caso = procedimento`): 176.678 no RS, 2.862 em SC e 3.451 no PR (2010–2026); desde o plano 0016, com o SIA de 2026 republicado, 176.678, 2.869 e 3.520. As medidas de 2022–2024 abaixo não mudaram. Os registros desse procedimento que têm CID de glaucoma continuam. Efeito nas medidas principais de 2022–2024 (`tab_sensibilidade_sem_teste_provocacao.csv`; a coluna "ampliada" reproduz a 04.04/04.06):

| Medida | Ampliada | Sem o teste | Diferença |
|---|---|---|---|
| Registros RS | 571.100 | 509.671 | −10,8% |
| Registros SC / PR | 392.317 / 451.098 | 390.227 / 449.645 | −0,5% / −0,3% |
| Registros Sul | 1.414.515 | 1.349.543 | −4,6% |
| Taxa padronizada RS (por 100 mil) | 1.213,5 | 1.063,6 | −12,4% |
| Taxa padronizada SC / PR | 1.375,2 / 1.014,5 | 1.367,7 / 1.011,0 | −0,6% / −0,4% |
| Taxa padronizada Sul | 1.170,2 | 1.110,4 | −5,1% |
| Amplitude entre macrorregiões (máx ÷ mín), Sul | 4,59 | 4,59 | 0% (SC: 3,84 → 3,75) |
| % da variância entre estados (04.06) | 2,4% | 6,9% | +4,6 p.p. |
| O/E RS · Sul (IC 95%) | 2,04 (2,03–2,05) | 2,13 (2,12–2,14) | +4,6% |
| Pacientes em tratamento (04.09/04.11) | — | — | não muda: o teste não aparece em APAC (0 linhas) |

Leitura:
- O teste de provocação pesa só no RS: −12% na taxa padronizada, que se aproxima da do PR (1.064 × 1.011) e se afasta da de SC (1.368).
- A parte da variância entre estados sobe de 2,4% para 6,9% e segue pequena.
- O O/E de RS · Sul **sobe** sem o teste, porque o teste pesa menos em RS · Sul do que no Sul como um todo (o esperado cai mais que o observado). O excesso de registros de RS · Sul não vem dele (ver a 04.11: em pacientes por APAC, RS · Sul tem O/E 0,37).
- A medida principal (pacientes em tratamento) não depende dessa decisão.
- A tela da lista no Explorer mostra este efeito ao lado da linha do procedimento (`sensibilidade_explorer.json`).

## O que a definição ampliada não resolve

O mesmo tratamento é registrado de jeitos diferentes: no PR como procedimento 03.03 (uma linha por paciente-mês, colírio embutido), em SC como dispensação 06.04 (uma linha por frasco, com laudo no AM), no RS dos dois jeitos. A definição ampliada põe os três estados na base, mas **contagem de registros continua não comparável entre estados**. A unidade comparável é o paciente em tratamento por mês (APAC distintas por competência), usada na [04.09](../04.09_atendimentos_esperados/README.md) e na [04.10](../04.10_projecao_demanda/README.md).

## Limitações

- Lista de critério textual, sem revisão clínica, que ficou fora do escopo do mestrado (plano 0011); o que ela pode incluir indevidamente é limitação, medida pela sensibilidade sem o teste de provocação (acima), que pesa sobretudo no RS.
- Procedimentos de glaucoma fora da lista (trabeculectomia, iridotomia, trabeculoplastia, etc.) seguem entrando só com CID de glaucoma.
- O CID ausente não pode ser recuperado pelo laudo da APAC (plano 0007, tarefa 3): no PR não há laudo AM de glaucoma desde 2016.

## Atualização (plano 0011, tarefa 1): janela analítica até 2026-08

- **O problema:** a tabela dava Sul 2026 ampliada = 418.645, e o fluxograma (04.14) dá 418.427. A diferença, 218, é o SIH de 2026-09, que entrou na base no plano 0010 e deveria ficar fora das análises. O cubo municipal não tem mês, então a 04.08 não tinha como cortá-lo.
- **A correção:** `comum/config.py` tem agora `FIM_JANELA_ANALITICA = (2026, 8)`. O cubo municipal ganhou a coluna `na_janela`, e `taxas_glaucoma.registros_residencia` lê só `na_janela = True`. O SIH de 2026-09 continua no cubo.
- **Conferência (`tab_conferencias.csv`), contra a 04.14, que corta a janela pelo cubo com mês, no próprio código:**
  - Sul, residência no Sul, 2010–2026, ampliada: 5.286.451 = 5.286.451;
  - Sul 2026: 418.427 = 418.427;
  - Sul 2010–2025: 4.868.024 = 4.868.024.
- **O que mudou:** só as linhas de 2026 das duas tabelas (SIH: 1.749 → 1.531 no Sul). As figuras omitem 2026 e não mudam. Versão anterior em `_antes_plano0011/`.

