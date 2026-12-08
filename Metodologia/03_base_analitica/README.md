# 03 — Base analítica

Bases prontas para análise e para o Explorer, **sempre em Parquet**, geradas a partir das saídas das etapas 01 e 02, cada uma com uma conferência que pode falhar. O dicionário de cada coluna fica em [`catalogo_dados/`](catalogo_dados/000_index.md).

## Bases atuais

| Base (em `DATA_ROOT_DIR/processed/`) | Gerada por | Conteúdo | Conferência |
|---|---|---|---|
| `glaucoma_cubo.parquet` (+ `_meta.json`) | `build_glaucoma_cubo.py` | Cubo agregado (842.884 linhas, 2026-12-04, com o SIH de 2026 reextraído no plano 0010; 842.731 no plano 0009): **`origem_caso`** (cid / procedimento / ambos; plano 0007), tipo (pelo CID, H400 separado; "Sem CID de glaucoma (procedimento)" para os registros só por procedimento), CID (`SEM` nesses), sistema, UF, macrorregião de residência, ano, mês, sexo, faixa de idade, raça/cor, caráter, procedimento (303 códigos nomeados pelo SIGTAP); medidas registros, quantidade, valor (R$ nominais), dias | Aborta se os dois extratores discordarem nos registros com CID e procedimento (1.651.963 = 1.651.963, ano a ano), se a parte por CID diferir do CSV (2.828.128) ou se a soma diferir de CID + procedimento (5.297.130) |
| `glaucoma_cubo_mun.parquet` | `build_glaucoma_cubo.py` | O mesmo por município de residência, sem mês, com a coluna **`na_janela`** (plano 0011): `True` até `FIM_JANELA_ANALITICA` (2026-08, `comum/config.py`). 610.779 linhas (610.718 no plano 0010; 610.580 no 0009) | Soma = cubo; os registros fora da janela (218, SIH 2026) são iguais no cubo com mês e no municipal, por fonte e ano |
| `glaucoma_pop_mun.parquet` | `build_glaucoma_cubo.py` | População por município × ano, lida de `raw/ibge_populacao/` (etapa 01); 2023 interpolado (média de 2022 e 2024, coluna `origem`); 2026 ausente | Aborta se faltar CSV ou houver município-ano duplicado |

| `populacao_faixa_mun_ano.parquet` | `build_populacao_idade.py` | População por município × ano × faixa etária (8 faixas do estudo, 2010–2025 com 2023 interpolado; 152.400 linhas): estrutura etária dos censos 2010 e 2022 (bruto IBGE, SIDRA 200 e 9514), interpolada linearmente entre eles e aplicada à população total anual | Aborta se a soma das faixas do censo diferir do total em mais de 0,5% num município (dupla contagem/grupo faltando) ou se a soma das faixas geradas ≠ população total; 2022 = censo exato; 2010 difere do censo em até 3 pessoas por município (inconsistência da própria tabela SIDRA 200) |

Ficha: [`catalogo_dados/011_glaucoma_cubo.md`](catalogo_dados/011_glaucoma_cubo.md).

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.build_glaucoma_cubo
PYTHONIOENCODING=utf-8 pipenv run python -m src.build_populacao_idade   # população por faixa etária
```

O SIDRA traz o 80+ de 2010 como `...` no agregado "80 anos ou mais"; o script soma os grupos 80–84 até 100+. `-` no SIDRA é zero absoluto. Três municípios criados depois de 2010 (421265, 422000, 431454) usam a estrutura etária de 2022 em todos os anos.

A mesma execução grava `populacao_faixa_sexo_mun_ano.parquet` (304.800 linhas: + sexo), com a estrutura sexo × idade dos arquivos de homens e mulheres dos dois censos (a trava de 0,5% vale para cada sexo; homens = 48,8% da população).

Também em `processed/`: `sia_cobertura_cid.parquet`, gerado pela análise 04.02 (varre todos os registros PA do bruto; ver lá), e `apac_glaucoma_*.parquet` (etapa 02).

**Definição de caso no cubo (plano 0007):** só por CID = `origem_caso ∈ {cid, ambos}` (reproduz a base até 2026-12-02); ampliada = as três. A decisão da revisão clínica (`planos/0007/lista_procedimentos_glaucoma.csv`) é aplicada aqui: procedimento marcado `excluir` deixa de entrar como `procedimento`. O meta registra se a definição é provisória e quantos registros ficaram fora (BPA consolidado sem CID: 2.203; 2.208 até 2026-08 desde o plano 0016).

**Idade no SIH (plano 0009, tarefa 9):** o cubo aplica `processed/sih_idade_unidade_correcao.parquet` (gerado por `python -m src.conferir_idade_sih`, etapa 02). Nos 607 registros de glaucoma do SIH com `COD_IDADE` em dias, meses ou acima de 100 anos, a faixa etária vem da unidade certa; 39 mudam de faixa. O cubo aborta se a tabela faltar ou se alguma chave não casar com exatamente um registro. Os totais não mudam.

**Material de reprodutibilidade (plano 0009), em `catalogo_dados/`:**
- `dicionario_base_analitica.csv` + `exemplo_tabela_modelo.csv`, por `python -m src.dicionario_base_analitica`:
  - 39 variáveis do cubo, da população, da base de pacientes e da tabela de entrada do modelo, com origem no DATASUS/IBGE, tratamento, se a contagem é inteira e quantas vezes a mesma pessoa pode aparecer;
  - 5 linhas reais da tabela do modelo;
  - conferido contra os arquivos.
- `quadro_fontes.csv`, por `python -m src.quadro_fontes`:
  - fontes com endereço, período, variáveis, ferramenta e **data de acesso tirada dos manifestos**;
  - toda fonte tem registro de manifesto (sai com código 0) desde o plano 0014, quando a base territorial do DATASUS (tabela município → macrorregião) entrou no bruto (`src.bruto.base_territorial`); antes ela aparecia como "SEM MANIFESTO".

### Produto derivado simples

`glaucoma_mensal_sexo.py` → `DATA_ROOT_DIR/sus_glaucoma_csv/glaucoma_mensal_por_sexo.csv`: registros por ano, mês e sexo (SIH, SIA, total, total sem H400). Conferido em 2026-11-28: 200 meses, SIH + SIA = total em todas as linhas, soma 2.828.128.

## Base adiada

A base por **município × mês** e **macrorregião × mês** só de glaucoma e população (substituta do antigo dataset central, que juntava a exposição e foi para o doutorado) está **adiada por decisão do usuário (2026-11-29)**. Quando for feita, segue as regras de `02_tratamento` (NaN ≠ zero, taxas SOMA/SOMA) e terá teste próprio.

## Catálogo de dados

| Ficha | Assunto |
|---|---|
| `000_index.md`, `000_mapa_dos_dados.md` | Índice e mapa de todas as bases (inclui as do doutorado) |
| `001_glaucoma_sus.md` | Colunas do CSV detalhado e agregado do extrator SUS |
| `005_dados_auxiliares.md` | Tabelas vendorizadas (municípios, macrorregiões) |
| `006_populacao_ibge.md` | População IBGE |
| `009_bases_brutas.md` | Como ler cada base bruta e suas armadilhas |
| `011_glaucoma_cubo.md` | Cubo de glaucoma do Explorer |

As fichas de exposição (002, 003, 004, 007, 008, 010) estão em `../../doutorado/Metodologia/03_base_analitica/catalogo_dados/`.

## Janela analítica (plano 0011)

O extrator guarda o que o DataSUS publicou, inclusive competências depois do fim da janela analítica (o SIH de 2026-09). O cubo também guarda. As análises leem só até `FIM_JANELA_ANALITICA = (2026, 8)` (`comum/config.py`; função `na_janela_analitica`):
- cubo com mês: filtro por (ano, mês);
- cubo municipal: coluna `na_janela`; `taxas_glaucoma.registros_residencia` lê só `na_janela = True`;
- APAC (`pacientes_apac.apac_mes`): filtro por (ano, mês); desde o plano 0016 tira o SIA de 2026-09, que entrou na base;
- Explorer: `fim_janela_analitica` do `glaucoma_cubo_meta.json`.

Reconstrução de 2026-12-04 (log `_logs/cubo_0011.log`): o cubo com mês é idêntico ao anterior, e o municipal, somado sobre `na_janela`, também (as quatro métricas, diferença 0). Cópias anteriores em `<DATA_ROOT_DIR>\_antes_0011\`.

## Orquestrador `rodar_tudo.py` (plano 0012)

`python -m src.rodar_tudo` roda tudo em ordem de dependência, a partir do que **já foi extraído** (nenhuma competência nova; janela de `comum/config.py`):
- **V, validação sem rede:**
  - bruto: tamanho e registros do cabeçalho DBC = manifesto, nos 1.860 arquivos do escopo;
  - filtrado: prova de leitura das 1.200 competências;
  - `--revalidar-ftp`, opcional.
- **B, base:** filtrado (`extract_sus --so-shards`), extração por procedimento, lista, laudos AM, idade do SIH, população, cubo.
- **A e C, análises e catálogo:** 04.02 a 04.19 (a 04.17 com o `bym2.R`) e o catálogo.

Para na primeira etapa com código ≠ 0. Grava log, versões (Python, pacotes, R, INLA), commit e SHA-256 das saídas em `DATA_ROOT_DIR/_logs/rodar_tudo/<data-hora>/`. Detalhes e opções em `HOW_TO_RUN.md` §22. Fica aqui porque o apelido `src.<modulo>` só enxerga as pastas de etapa.

