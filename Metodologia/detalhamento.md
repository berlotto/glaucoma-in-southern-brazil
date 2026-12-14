# Detalhamento técnico da metodologia

> **Nota da cópia (versão final da metodologia):** os hashes de commit citados neste texto são do repositório de trabalho `masters-thesis`, onde está o histórico; esta cópia foi tirada dele (ver `README.md` na raiz).

> **Para quem é:** integrantes do projeto e outras IAs que precisam entender, sem ler o código, o que este repositório faz: cada etapa, com entrada, processamento, saída, conferência e comando.
> **Regra de atualização:** este documento é atualizado a cada **checkpoint importante** (etapa concluída, base nova, mudança de regra, decisão metodológica, correção de dado). Cada atualização entra no [histórico](#8-histórico-de-checkpoints) com data e commit. O registro passo a passo de tudo fica no [`CHANGELOG.md`](CHANGELOG.md); aqui fica o estado vigente.
> **Última atualização:** 2026-12-14 (plano 0026: dissertação de referência v11.11; rastreabilidade e conferidor pela v11.11; item 9b da 04.05; antes, plano 0025: conferências só de leitura antes do enxugamento)

Sumário: [1. Estudo](#1-o-estudo) · [2. Ambiente](#2-ambiente-e-convenções-técnicas) · [3. Fluxo](#3-fluxo-de-dados) · [4. Etapas](#4-etapas) · [5. Números de referência](#5-números-de-referência) · [6. Limitações e pendências](#6-limitações-conhecidas-e-pendências) · [7. Doutorado](#7-o-que-não-é-do-mestrado-doutorado) · [8. Histórico](#8-histórico-de-checkpoints) · [9. Como atualizar](#9-como-atualizar-este-documento)

---

## 1. O estudo

| Item | Valor |
|---|---|
| Pergunta (provisória) | Como os registros de glaucoma no SUS se distribuem no espaço (macrorregiões de saúde e municípios de RS, SC, PR) e no tempo (2010–2026), segundo as características dos registros, em contagens e em taxas por população do IBGE? Ver [`00_planejamento/README.md`](00_planejamento/README.md) |
| Desenho | Ecológico, descritivo, espaço-temporal, dados secundários |
| Unidade principal | Macrorregião de saúde × mês (19 macrorregiões). Município × mês para detalhe e mapas (1.191 municípios) |
| Desfecho principal (desde 2026-12-03, plano 0008) | **Paciente em tratamento no mês**: APAC distinta (`PA_AUTORIZ`) por competência com procedimento da definição ampliada, por residência (`comum/pacientes_apac.py`; 04.11). Usado na hipótese principal, no BYM2 e na projeção. Motivo: o regime de faturamento difere por estado (03.03 por paciente-mês no PR, 06.04 por frasco em SC), então registros não comparam estados (04.09). **Limitação:** só o tratamento faturado por APAC (fica de fora a consulta em BPA-I e quem trata fora da APAC); não é incidência nem prevalência |
| Desfecho descritivo e de sensibilidade | **Registro de atendimento no SUS** (linha do SIH = internação; linha do SIA = procedimento ou dispensação). **Não é incidência, prevalência nem pessoa**: uma pessoa gera muitos registros, quem é atendido fora do SUS não aparece, mudanças de faturamento mudam a contagem |
| Definição de registro de glaucoma | CID-10 com prefixo `H40` (inclui `H400`, suspeito), `H42` ou `Q150`, no diagnóstico principal ou secundário. CID sem ponto, como o DataSUS grava |
| Período | 2010-01 a 2026-08 (último mês publicado no FTP) |
| Fora do escopo | Exposição a ozônio, UV e clima (foi para o doutorado em 2026-11-29); detecção só por procedimento (lista SIGTAP sem validação clínica) |

## 2. Ambiente e convenções técnicas

| Item | Valor |
|---|---|
| Sistema | Windows 11; Git Bash ou PowerShell |
| Python | 3.11.9, um ambiente Pipenv na raiz (`Pipfile`). Bibliotecas centrais: `pysus` 2.6.5, `pyreaddbc`, `pandas`, `numpy`, `pyarrow` ≥ 25, `geopandas`, `requests`, `python-dotenv` |
| Node | 22; Explorer em React 18 + Vite 5, `d3` 7, `hyparquet`, `marked` 12.0.2 |
| Configuração | `.env` na raiz: `DATA_ROOT_DIR` (hoje `<DATA_ROOT_DIR>`), `MAX_CPU_THREADS`, `MIN_FREE_MEMORY_GB`. `Metodologia/05_explorer/.env`: `EXPLORER_DATA_DIR` = `<DATA_ROOT_DIR>\processed` |
| Execução | Sempre da raiz: `PYTHONIOENCODING=utf-8 pipenv run python -m src.<modulo>`. Referência completa de comandos e flags: [`HOW_TO_RUN.md`](HOW_TO_RUN.md) |

**Onde o código mora.** Nas pastas numeradas de `Metodologia/`. O pacote `src/` na raiz contém só apelidos (o Python não importa pastas que começam com número): `src.<m>` procura em `01_extracao/`, `02_tratamento/`, `03_base_analitica/`; `src.common.<m>` em `comum/`; `src.bruto.<m>` em `01_extracao/bruto/`; `src.analises.<m>` em cada `04_analises/*/`. O mesmo vale para as pastas do doutorado. Consequência: **nome de módulo único** entre todas essas pastas.

**Onde os dados moram.** Fora do repositório, em `DATA_ROOT_DIR`. Nada de dado é versionado. Mapa completo: [`README.md`](README.md#onde-estão-os-dados).

**Repositório público (versão final).** A cópia `versao_final_metodologia/` (montada por `python -m src.common.montar_versao_final`, fora do histórico deste repositório) foi publicada pelo pesquisador, com a própria conta, em 2026-12-06: <https://github.com/berlotto/glaucoma-in-southern-brazil>, commit `14b6e7069fc9570bb6a0f39855efcec00b156dbf` (árvore `9785ba6f367235b95f07b3e4307f18f64b10b0fb`; o primeiro envio, `d88eeae`, tem a mesma árvore e foi reescrito só para trocar o autor). Commit de origem neste repositório: `2ce7452516e15827f879c6dc98187b612ed2a4cb` (plano 0018). Commits e push no repositório público são do pesquisador. O plano 0017 (publicação pelo Claude Code) foi substituído por essa publicação manual. Registro: `00_planejamento/planos/0019/001_publicacao.md`.

**Convenções que valem para todo o código:**
1. **Ausência não é zero.** "A fonte não cobriu" = `NaN`/`null`; zero só quando a fonte cobriu e não houve registro.
2. **Vazio é erro.** Arquivo ausente ou consulta vazia levanta exceção; nunca vira competência com zero registros (lição do [plano 0003](00_planejamento/planos/0003_correcao_extrator_sus.md)).
3. **Taxas agregadas são SOMA/SOMA** (registros ÷ habitantes-ano), nunca média de taxas.
4. **Conferência que pode falhar:** toda saída é comparada com uma referência independente (cabeçalho DBF do arquivo original, soma do CSV de origem). Limiar nunca é afrouxado para o dado passar.
5. **Bruto imutável:** a fonte original fica byte a byte, só leitura, com SHA-256; tudo é derivado dela.
6. **Temporários** vão para `DATA_ROOT_DIR`, nunca para o `%TEMP%` do C:.
7. **Gráficos no padrão do orientador** (skill `dissertacao-univille-ppgsma`): `comum/estilo_graficos.py` nas figuras das análises e as mesmas cores no Explorer (`05_explorer/src/lib/palette.js`): fundo branco, grade #F0F0F0, vermelho #C03B04 e azul #1849D7, título em negrito à esquerda, legenda sem moldura, milhar com ponto, rampa branco → vermelho em mapas de calor.

## 3. Fluxo de dados

```
 FTP DataSUS (SIH, SIA, SIGTAP, CNES)     API SIDRA e malhas do IBGE
          │ E01.1                                 │ E01.2
          ▼                                       ▼
   bruto/datasus/ (.dbc, imutável)          bruto/ibge/ (JSON, GeoJSON)
          │                                       │
          │ E01.4 extract_sus                     │ E01.5 extract_populacao_ibge (API SIDRA)
          ▼                                       ▼
   raw/sus/ (CSV detalhado + shards)        raw/ibge_populacao/{uf}.csv
          │                                       │
          ├── E02.1 auditar_sus (confere com o FTP)
          ├── E02.2 sus_glaucoma_csv (exportação adicional, a partir do bruto)
          ▼                                       │
   E03.1 build_glaucoma_cubo ◄────────────────────┘
          ▼
   processed/glaucoma_cubo.parquet, glaucoma_cubo_mun.parquet, glaucoma_pop_mun.parquet
          │
          ├──► E04.x análises (Metodologia/04_analises/)
          └──► E05 Explorer (API + painel) ◄── lê também 04_analises/ (aba Análises)
```

## 4. Etapas

Formato de cada bloco: **Objetivo · Entrada · Processamento · Saída · Conferência · Comando · Estado**.

### E00 — Planejamento (`00_planejamento/`)
- **Conteúdo:** [`PLANO_GERAL.md`](00_planejamento/PLANO_GERAL.md) (problema, pergunta, objetivos, desenho, fontes, variáveis, plano de análise proposto, limitações, ética), [`tasks.md`](00_planejamento/tasks.md) (checklist por etapa), planos de trabalho numerados (`planos/0001` pipeline, `0002` dataset central, `0003` correção do extrator SUS, `0004` bases brutas, `0006` reorganização), `duvidas/`.
- **Estado:** plano reescrito em 2026-11-29 para o escopo de glaucoma; pergunta provisória; plano de análise proposto, nenhum método rodado. O plano antigo (ozônio/UV) está em `doutorado/Metodologia/00_planejamento/`.

### E01.1 — Bruto DataSUS (`01_extracao/bruto/datasus.py`)
- **Objetivo:** ter a cópia exata do que o DataSUS publicou, para que toda contagem possa ser refeita e conferida.
- **Entrada:** `ftp.datasus.gov.br/dissemin/publicos/{SIHSUS,SIASUS,CNES}` (arquivos de RS, SC e PR, todos os tipos e anos; `Auxiliar/` e `Doc/` inteiros) e `ftp2.datasus.gov.br/.../tup/downloads` (SIGTAP).
- **Processamento:** espelha o caminho do FTP; para cada arquivo confere tamanho local = tamanho no FTP, cabeçalho DBF válido e lê o nº de registros do cabeçalho; grava SHA-256; marca como só leitura. Arquivo republicado (tamanho ou data diferentes) vira versão nova em `_republicados/<data>/`, sem tocar no original.
- **Saída:** `DATA_ROOT_DIR/bruto/datasus/` (~104 GB, ~20 mil `.dbc`) + `manifest.jsonl` (só acréscimo: `caminho`, `arquivo`, `url`, `tamanho`, `sha256`, `baixado_em`, `sistema`, `data_ftp`, `registros_dbf`).
- **Armadilhas registradas:** nomes em caixa variável; competências partidas em `a`/`b` (20 arquivos PA de 2025–2026, as duas partes têm de ser lidas); `ABO*.dbc` em Visual FoxPro. Ficha: [`catalogo_dados/009_bases_brutas.md`](03_base_analitica/catalogo_dados/009_bases_brutas.md).
- **Comando:** `python -m src.bruto.datasus` (`--listar`, `--sistema`, `--conferir`).
- **Estado:** completo para RS/SC/PR.

### E01.2 — Bruto IBGE (`01_extracao/bruto/ibge.py`)
- **Entrada:** API SIDRA (tabelas 6579 estimativas, 200 censos 1970–2010 por sexo × idade, 9514 censo 2022 por sexo × idade) e API de malhas v3.
- **Processamento:** guarda cada resposta como veio; confere status 200, JSON válido, cabeçalho + dados; SHA-256. Resposta com bytes diferentes numa execução nova vira versão em `_republicados/`.
- **Saída:** `bruto/ibge/sidra/…json`, `bruto/ibge/malhas/*.geojson`, `manifest.jsonl`.
- **Comando:** `python -m src.bruto.ibge`.

### E01.3 — Auditoria do bruto (`01_extracao/bruto/auditoria.py`)
- **Processamento:** confere que todo arquivo do manifesto existe, tem o tamanho registrado e é só leitura; procura órfãos e `.part`; SHA-256 por amostra fixa (semente 42) ou completo (`--sha`).
- **Saída:** `bruto/_auditoria/<data>/inventario.csv` e `resumo.md`; código de saída 1 se houver problema.
- **Comando:** `python -m src.bruto.auditoria`.

### E01.4 — Extração do glaucoma (`01_extracao/extract_sus.py`)
- **Objetivo:** separar, de cada competência, os registros de glaucoma com as variáveis do estudo.
- **Entrada:** arquivos SIH grupo **RD** (internações) e SIA grupo **PA** (produção ambulatorial) de RS, SC e PR, 2010-01 a 2026-08, via catálogo do `pysus` com plano B direto do FTP.
- **Processamento:**
  1. Para cada competência (UF × ano × mês × sistema), baixa todas as partes do arquivo e lê o DBF.
  2. Filtra por CID com prefixo `H40`, `H42` ou `Q150` em: SIH `DIAG_PRINC`, `DIAG_SECUN`; SIA `PA_CIDPRI` (ou `PA_CID`), `PA_CIDSEC`. `cid_grupo` = grupo do CID principal se ele casar; senão o do secundário.
  3. Município de residência: SIH `MUNIC_RES`, SIA `PA_MUNPCN` (6 dígitos). Sem `PA_MUNPCN` a competência falha.
  4. Traduz sexo e raça/cor; calcula faixa etária (`0-17`, `18-29`, …, `80+ anos`); enriquece com nome e coordenadas do município.
  5. Grava o shard da competência e registra no manifesto **só com prova de leitura** (partes do FTP e linhas brutas > 0). Arquivo ausente ou catálogo vazio levanta `ArquivoDataSUSAusente`.
  6. As 2 últimas competências são sempre refeitas (atraso de faturamento); o resto só com `--force`.
  7. Recombina todos os shards nos CSVs canônicos.
- **Saída:** `raw/sus/sih_sia_glaucoma_detalhado.csv` (um registro por linha; colunas em [`catalogo_dados/001_glaucoma_sus.md`](03_base_analitica/catalogo_dados/001_glaucoma_sus.md)), `raw/sus/sih_sia_glaucoma_agregado.csv`, `raw/sus/_shards/*.parquet`, `raw/sus/manifest.json`.
- **Conferência:** nº de registros de cada competência comparado com o cabeçalho DBF do arquivo no FTP (E02.1).
- **Comando:** `python -m src.extract_sus` (`--uf`, `--fonte SIH|SIA`, `--start-date`, `--end-date`, `--force`).
- **Estado:** 1.200/1.200 competências com prova (2026-11-08); **2.828.128 registros** (SIA 2.810.857, SIH 17.271). **Plano 0010 (2026-12-04):** as 8 competências do SIH de 2026 republicadas no FTP (PR 06–08, RS 05–08, SC 08) foram relidas com `--revalidar-ftp` (bruto = extrator em todas); o SIH de 2026-09 entrou. Agora **2.828.353 registros** (2.828.135 até 2026-08; SIH 17.278 até 2026-08 + 218 de 2026-09). **Plano 0016 (2026-12-06):** o SIA de 2025-10 a 2026-08 (21 competências) também foi republicado no FTP. Ele foi baixado de novo para o bruto, em `_republicados/2026-12-06/`, sem tocar nos originais, e relido com `--revalidar-ftp`. O SIA de 2026-09 entrou. Agora são **2.860.004 registros** (2.828.796 até 2026-08). Nenhum número de 2010–2025 mudou. Comando: `python -m src.extract_sus --fonte SIH --start-ano 2010 --end-ano 2026 --revalidar-ftp` (o período inteiro, porque os CSVs canônicos saem dos shards do escopo pedido).

### E01.5 — População (`01_extracao/extract_populacao_ibge.py`)
- **Entrada:** API SIDRA: tabela 6579 (var. 9324, estimativas anuais); 2010 da tabela 200 (censo 2010); 2022 da tabela 9514 (censo 2022).
- **Processamento:** uma consulta por UF; valores `-`, `..`, `...`, `X` não são números; sem manifesto (barato, refaz tudo). 2023 sem estimativa nem censo: fica ausente.
- **Saída:** `raw/ibge_populacao/{uf}.csv` (município × ano). Ficha: [`catalogo_dados/006_populacao_ibge.md`](03_base_analitica/catalogo_dados/006_populacao_ibge.md).
- **Comando:** `python -m src.extract_populacao_ibge`.
- **Estado:** 2010–2022 e 2024–2025 no SIDRA; **2023 interpolado** (média de 2022 e 2024, `comum/populacao_ibge.py::populacao_total`, coluna `origem` = "interpolado 2022–2024"; plano 0007, tarefa 4) e usado por E03.1, E03.4 e todas as análises; 2026 sem população; 2022 é contagem bruta do censo (~3,9% abaixo das estimativas).
- **Projeções (revisão 2024):** não estão no SIDRA (a tabela 7358 é a revisão 2018); a planilha do FTP do IBGE (`Projecao_da_Populacao_2024/`, UF × sexo × grupo quinquenal, 2000–2070) foi espelhada em `bruto/ibge/projecao_2024/` (`python -m src.bruto.ibge --apenas projecao_2024`, validada com openpyxl). Usada só pela projeção 04.10.

### E01.7 — Extração por procedimento (`01_extracao/extract_sia_procedimento.py`)
- **Objetivo:** a definição de caso ampliada (plano 0007): achar os registros de glaucoma que vêm **sem** CID de glaucoma.
- **Entrada:** os 610 arquivos PA do bruto (RS/SC/PR, 2010-01 a 2026-08).
- **Processamento:** lê cada DBF em blocos de 500 mil linhas (memmap) e guarda todo registro cujo `PA_PROC_ID` está entre os 28 procedimentos de `comum/procedimentos_glaucoma.py`, de **qualquer instrumento** e **qualquer CID**, com instrumento (`PA_DOCORIG`), CIDs, residência, município do estabelecimento, sexo, idade, raça/cor, quantidade, valor, número da APAC (`PA_AUTORIZ`) e a marca `cid_glaucoma`.
- **Saída:** `raw/sus/sia_glaucoma_procedimento.parquet` (4.123.168 registros, 2.471.205 sem CID de glaucoma; desde o plano 0016, 4.178.519 registros, 4.128.761 até 2026-08, e 2.503.452 sem CID, 2.476.798 até 2026-08) e partes em `raw/sus/_proc_glaucoma/`.
- **Conferência (por arquivo; aborta se falhar):** contagem do cabeçalho DBF = manifesto do bruto; contagens por (instrumento, CID de glaucoma) = varredura independente da 04.02 (`processed/sia_cobertura_cid.parquet`). 610/610 conferidos, 0 erros.
- **Comando:** `python -m src.extract_sia_procedimento --workers 2` (~1h50; `--uf`, `--limite`). Refazer só se a lista de procedimentos mudar.

### E01.6 — Tabelas de referência (`comum/data/`)
- `municipios_sul.csv`: 1.191 municípios (código IBGE, nome, UF, lat/lon).
- `regioes_saude_sul.csv`: município → região e macrorregião de saúde (FTP do DataSUS). Chave de macrorregião usada em todo o projeto: `<UF>-<código>` (ex.: `RS-4313`).
- Atualizadas só sob demanda; versionadas com `git add -f` (o `.gitignore` ignora `*.csv`).

### E02.3 — Lista de procedimentos para revisão clínica (`02_tratamento/lista_procedimentos_glaucoma.py`)
- Gera `00_planejamento/planos/0007/lista_procedimentos_glaucoma.csv` (28 procedimentos × nome, grupo e subgrupo SIGTAP, instrumentos, CIDs compatíveis, registros por UF e instrumento, % com CID de glaucoma / outro CID / sem CID, por UF, outros CIDs mais usados, `decisao`, `justificativa`), preservando as decisões já gravadas. Lê só a janela analítica (plano 0018; o arquivo de procedimentos traz o SIA de 2026-09): 4.128.761 registros, BPA consolidado 2.208 = excluídos da etapa D da 04.14, BPA-I e APAC sem CID 2.474.590 = saída da etapa D; teste de provocação com outro CID em 62,6%. `comum/procedimentos_glaucoma.py::procedimentos_definicao()` lê a decisão: entra todo procedimento não marcado `excluir`; a definição é **provisória** enquanto houver linha vazia ou `duvida` (estado em 2026-12-03: as 28 vazias). Comando: `python -m src.lista_procedimentos_glaucoma`.

### E02.4 — Laudos de APAC de glaucoma (`02_tratamento/apac_glaucoma_laudos.py`)
- Varre os arquivos AM (laudos de APAC de medicamentos) de RS/SC/PR e conta laudos com procedimento principal de glaucoma e **pacientes distintos** por UF e ano (`AP_CNSPCN`, cartão SUS criptografado; só contagens são gravadas) e, desde o plano 0008, por macrorregião de residência (`AP_MUNPCN`) e ano. Saída: `processed/apac_glaucoma_laudos_mes.parquet`, `apac_glaucoma_pacientes_ano.parquet`, `apac_glaucoma_pacientes_macro_ano.parquet` (conferência da 04.11). Rodada de 2026-12-03 (590 arquivos, 3 processos): contagens por UF iguais às anteriores; 4 pares paciente × município fora do Sul. Achado (plano 0007, tarefa 3): o CID ausente no PA **não** está no laudo; o PR não tem laudo AM de glaucoma desde 2016. Comando: `python -m src.apac_glaucoma_laudos`.

### E02.5 — Unidade da idade no SIH (`02_tratamento/conferir_idade_sih.py`, plano 0009)
- **Entrada:** os 600 arquivos RD do bruto (RS/SC/PR, 2010-01 a 2026-08) e o manifesto do extrator.
- **Processamento:** seleciona glaucoma (H40/H42/Q150 no diagnóstico principal ou secundário) e conta `COD_IDADE` (2 dias, 3 meses, 4 anos, 5 acima de 100).
- **Saída:**
  - `planos/0009/009_idade_sih*.csv`, só contagens;
  - `processed/sih_idade_unidade_correcao.parquet`, com a chave de cada registro e a faixa correta.
- **Conferência:**
  - DBF = manifesto;
  - glaucoma por competência = extrator, exceto as 8 de 2026 lidas em outra versão (§6);
  - `COD_IDADE` em todos os arquivos.
- **Resultado:** 607 de 17.278 registros fora de anos; 39 mudam de faixa. A correção é aplicada no E03.1.
- **Comando:** `python -m src.conferir_idade_sih --workers 3`.

### E02.1 — Auditoria do extrator (`02_tratamento/auditar_sus.py`)
- **Entrada:** manifesto e CSVs de `raw/sus/`, cabeçalhos DBF do FTP/bruto, inventário anterior à correção (`planos/0003/manifesto_antes.csv`).
- **Processamento:** compara, por competência, o que o extrator gravou com o nº de registros do arquivo original; lista divergências e o antes × depois.
- **Saída:** `planos/0003/antes_depois.csv`, `planos/0003/auditoria.json`.
- **Comando:** `python -m src.auditar_sus`.
- **Estado:** correção concluída em 2026-11-08 (644 competências que estavam como zero foram refeitas).

### E02.2 — Exportação CSV completa (`02_tratamento/sus_glaucoma_csv.py`)
- **Objetivo:** CSV legível de todo o glaucoma do bruto, **para uso fora do projeto**. Não é base do Explorer nem das análises.
- **Entrada:** `bruto/datasus/` (SIH RD, RJ, SP; SIA PA, BI e 12 tipos de APAC/RAAS), todos os anos.
- **Processamento:** descomprime cada `.dbc` num temporário em `DATA_ROOT_DIR/_tmp_sus_glaucoma_csv/`, lê o DBF de largura fixa com `numpy.memmap`, confere tamanho e nº de registros contra cabeçalho e manifesto, filtra o CID em **todos** os campos de diagnóstico, harmoniza colunas, nomeia procedimento (SIGTAP), município, sexo e raça/cor; CNS vira `paciente_hash` (CNS, CPF e nascimento não são gravados).
- **Saída:** `sus_glaucoma_csv/_partes/<tipo>/*.csv` → `sih_glaucoma.csv`, `sia_glaucoma.csv`.
- **Estado:** **incompleto** (3.053 de 10.288 arquivos; a 1ª execução encheu o C: com temporários, corrigido). Os dois CSVs finais na pasta ainda são do teste de 2015. Retomável; não prioritário.

### E03.1 — Cubo de glaucoma (`03_base_analitica/build_glaucoma_cubo.py`)
- **Objetivo:** base agregada em Parquet que alimenta o Explorer e as análises.
- **Entrada:** `raw/sus/sih_sia_glaucoma_detalhado.csv` (por CID, E01.4); `raw/sus/sia_glaucoma_procedimento.parquet` (por procedimento, E01.7); a decisão da lista (E02.3); `comum/data/regioes_saude_sul.csv`; tabelas SIGTAP do bruto (2008, 2010, 2015, 2020 e a mais recente); `raw/ibge_populacao/{RS,SC,PR}.csv` (E01.5).
- **Processamento:**
  1. `cid` = CID principal se for de glaucoma, senão o secundário (`cid_posicao` registra qual).
  2. `tipo` derivado do CID: H400 Suspeito · H401 Ângulo aberto · H402 Ângulo fechado · H403–H406 Secundário · H408 Outros · H409/H40 Não especificado · H42x Glaucoma em outra doença · Q150 Congênito.
  3. `macrorregiao` = macrorregião do município de **residência** (`<UF>-<código>`); fora do Sul ou ignorado = `fora do Sul / ignorado`. `uf` é a da **competência**.
  4. `proc` = `PROC_REA` (SIH) ou `PA_PROC_ID` (SIA), nomeado pelo SIGTAP mais recente que o contém.
  5. Métricas: `registros` (linhas), `qtd_proc` (SIA `PA_QTDPRO`), `valor_rs` (SIA `PA_VALPRO`, SIH `VAL_TOT`, R$ nominais), `dias_perm` (SIH).
  6. **`origem_caso`** (plano 0007): `cid` (CID de glaucoma, procedimento fora da lista), `ambos` (CID de glaucoma e procedimento da lista), `procedimento` (procedimento da lista sem CID de glaucoma, instrumento BPA-I ou APAC; `cid` = `SEM`). O BPA consolidado sem CID fica fora e é contado no meta. Definição só por CID = `origem_caso ∈ {cid, ambos}`; ampliada = as três.
  7. Agrega por todas as dimensões (com mês) e, separadamente, por município de residência (sem mês).
- **Idade do SIH (plano 0009):**
  - aplica a tabela do E02.5 por chave (UF, competência, município, internação, saída, procedimento, CID, idade);
  - aborta se a tabela faltar ou se as 607 chaves não casarem 1 a 1;
  - 39 registros mudam de faixa;
  - os totais não mudam.
- **Saída (`processed/`, 2026-12-03, refeita no plano 0009):** `glaucoma_cubo.parquet` (842.884 linhas desde o plano 0010, com o SIH de 2026 reextraído; 842.731 no plano 0009; eram 842.738 antes da correção da idade; + dimensão `origem_caso`; antes 580.189; dimensões fonte, uf, macrorregiao, ano, mes, cid, cid_posicao, tipo, sexo, faixa_etaria, raca_cor, carater, proc) + `glaucoma_cubo_meta.json` (rótulos de CID, macrorregião e procedimento); `glaucoma_cubo_mun.parquet` (610.779 linhas desde o plano 0011, com a coluna `na_janela`: `True` até `FIM_JANELA_ANALITICA` = 2026-08 de `comum/config.py`; o SIH de 2026-09 fica no cubo e fora das análises; 610.718 linhas no plano 0010; 610.580 no plano 0009; eram 610.591 antes da correção da idade e 352.086 antes do plano 0007; município × as mesmas dimensões, sem mês); `glaucoma_pop_mun.parquet` (19.050 pares município × ano, 2010–2025 com 2023 interpolado; 2026 e os 3 municípios sem população em 2010 ficam ausentes).
- **Conferência:** aborta se os registros com CID de glaucoma e procedimento da lista diferirem entre os dois extratores em qualquer ano (1.651.963 = 1.651.963), se a parte `cid`+`ambos` diferir do CSV (2.828.353 = 2.828.353 desde o plano 0010; antes 2.828.128), se a soma do cubo diferir de CID + procedimento (plano 0016: 2.860.004 + 2.501.233 = 5.361.237; plano 0010: 2.828.353 + 2.469.002 = 5.297.355; antes 2.828.128 + 2.469.002 = 5.297.130), se faltar algum CSV de população ou se houver município-ano duplicado.
- **Janela analítica (plano 0011):** as análises leem só até `FIM_JANELA_ANALITICA` (`comum/config.py`); o build confere que os registros fora da janela (218, SIH 2026-09) são iguais no cubo com mês e no municipal, por fonte e ano.
- **Comando:** `python -m src.build_glaucoma_cubo`. Ficha: [`catalogo_dados/011_glaucoma_cubo.md`](03_base_analitica/catalogo_dados/011_glaucoma_cubo.md).

### E03.2 — Série mensal por sexo (`03_base_analitica/glaucoma_mensal_sexo.py`)
- **Entrada:** CSV detalhado do extrator. **Saída:** `sus_glaucoma_csv/glaucoma_mensal_por_sexo.csv` (ano, mês, sexo; SIH, SIA, total, total sem H400). **Conferência:** SIH + SIA = total em toda linha; soma 2.828.128 na última geração (2026-11-28, antes da reextração do SIH de 2026 no plano 0010; não foi refeito). Produto simples para uso externo.

### E03.4 — População por faixa etária (`03_base_analitica/build_populacao_idade.py`)
- **Entrada:** estrutura etária dos censos 2010 (SIDRA 200) e 2022 (SIDRA 9514) por município, do bruto do IBGE; população total anual de E01.5.
- **Processamento:** soma os grupos do SIDRA nas 8 faixas do estudo (0–17 com 0–4, 5–9, 10–14, 15, 16, 17; 18–29 com 18, 19, 20–24, 25–29; quinquenais até 79; 80+ com 80–84 até 100+, porque o agregado "80 anos ou mais" de 2010 vem como `...`); proporção por faixa em cada censo; interpolação linear entre 2010 e 2022 (2022 em diante = estrutura de 2022); × população total do ano. Municípios sem censo 2010 (421265, 422000, 431454) usam 2022.
- **Saída:** `processed/populacao_faixa_mun_ano.parquet` (152.400 linhas: 16 anos 2010–2025 × 8 faixas, com 2023 interpolado; sem 2026). E `processed/populacao_faixa_sexo_mun_ano.parquet` (304.800 linhas, + sexo), pela estrutura sexo × idade dos arquivos de homens e mulheres dos dois censos; homens = 48,8%.
- **Conferência:** aborta se as faixas de um censo diferirem do total do município em mais de 0,5% (dupla contagem) ou se a soma das faixas geradas ≠ população total. 2022 = censo exato; em 2010, 734 municípios diferem do total do SIDRA em 1–3 pessoas (inconsistência da própria tabela).
- **Comando:** `python -m src.build_populacao_idade`.

### E03.3 — Base município × mês e macrorregião × mês (adiada)
- Substituta, só com glaucoma e população, do antigo dataset central (que juntava a exposição e foi para o doutorado). **Adiada por decisão do usuário (2026-11-29).** Seguirá as convenções da §2 e terá teste próprio.

### E04 — Análises (`04_analises/`)
Uma pasta por análise (`04.NN_nome/`) com README (pergunta, dados, método, resultado, limitações, data, comando), script(s) e relatório. Somente leitura sobre as bases; sementes fixas; texto interpretativo só depois de conferido com os números.

**Dissertação de referência (desde o plano 0026, 2026-12-14): v11.11**, arquivo `dissertacao-glaucoma-sul-v11.11.docx` na pasta `Projeto/` do pesquisador (fora do repositório; só lida; SHA-256 `c5ec82cf…` na conferência do plano 0026). As versões anteriores ficam em `Projeto/versoes_anteriores_dissertacao/`. A numeração de tabelas, gráficos, figuras e quadros em `04_analises/rastreabilidade_dissertacao.csv` e as seções lidas por `comum/conferencia_dissertacao.py` seguem a v11.11. Nela, a seção 7 vai de 7.1 a 7.18 (as antigas 7.2–7.19), o conteúdo da antiga 7.1 está na 6.9, o cronograma saiu e a tabela do Apêndice B é a Tabela 24. Antes de cada versão nova: `conferir_figuras_dissertacao.py <docx>` e `python -m src.common.conferencia_dissertacao <docx>`, os dois com código 0.

| Nº | Análise | Entrada | Saída | Estado |
|---|---|---|---|---|
| 04.01 | Janela de dados do DataSUS | bruto/FTP, extrator | `janela_dados.html` | 2026-11-07; feita antes da correção do extrator, não regenerada; contém seções de UV/ozônio (do doutorado) ainda não separadas |
| 04.02 | Qualidade do registro (Bloco 0): inespecíficos por macrorregião × ano; cobertura do campo CID no SIA; completude de sexo, idade, raça/cor; Tabela 5 por instrumento (`cobertura_por_instrumento.py`, plano 0009: A e B = RAAS; total = manifesto do bruto) | cubo; **todos os registros PA do bruto** (`cobertura_cid_sia.py` → `processed/sia_cobertura_cid.parquet`) | figuras e tabelas na pasta | 2026-12-01 |
| 04.03 | Série crua (Bloco 1): degraus e picos mensais SIA e SIH; composição por CID (+ "sem CID de glaucoma"); média mensal por ano nas duas definições (`tab4b`) | cubo | idem; antigas em `_definicao_cid/` | 2026-12-01; refeita 2026-12-03 (ampliada); `tab4b` plano 0008 |
| 04.04 | Taxas (Bloco 2): bruta × padronizada por idade por estado; específica por faixa; projeção do IBGE 2024 (total, 60+, pico) para a revisão de literatura (`projecao_ibge_60mais.py`, conferida contra os totais publicados de Região Sul e Brasil) | cubo municipal; E03.4; projeção IBGE 2024 | idem | refeita 2026-12-03; tabela IBGE plano 0008 |
| 04.05 | Validade (Bloco 3): razão homem/mulher padronizada por código; procedimentos × referências internacionais em pares equivalentes (`referencias_internacionais.csv`, 4 PMIDs conferidos no PubMed); item 9b (plano 0026): internações SIH com cirurgia da Tabela 14 e parte do SIH nas taxas cirúrgicas (`tab9b_sobreposicao_internacao_cirurgia.csv`; Sul 2.496 de 4.102, 60,8%; SIH 37,1% das trabeculectomias) | cubo municipal; E03.4 por sexo | idem; fig9 anterior em `_antes_plano0008/` | refeita 2026-12-03; fig9 plano 0008 |
| 04.06 | Desigualdade (Bloco 4): taxa padronizada por macrorregião (2010–2012 × 2022–2024); variância entre/dentro dos estados; O/E | cubo municipal; E03.4; malhas IBGE | idem | refeita 2026-12-03 |
| 04.07 | 2020 (Bloco 5): índice 2019 = 100 por macrorregião, SIA e SIH; Spearman taxa basal × recuperação | cubo municipal; E03.4 | idem | refeita 2026-12-03 |
| 04.08 | Definição de caso: só CID × ampliada por UF, macrorregião e ano; recuperados por procedimento; fora da definição; sensibilidade sem o teste de provocação (só reporta) | cubo municipal (`origem_caso`); E01.7 | tabelas, figuras, `sensibilidade_explorer.json` | 2026-12-03 (única comparação entre definições) |
| 04.09 | Esperado pela prevalência: pacientes em tratamento por APAC (APAC distintas por mês, `comum/pacientes_apac.py`) ÷ pessoas esperadas; atendimentos sem 06.04 ÷ pessoas × f (2/3/4) | E01.7; cubo; E03.4; E02.4; `prevalencia_referencia.csv` (**provisória**) | idem | 2026-12-03 |
| 04.10 | Projeção até 2050: cenário demográfico × logística com teto × **tendência linear** (plano 0009; mesmo AR(1) e reamostragem; inválida no RS, onde a reta cruza zero na janela de ajuste) (K = pessoas esperadas), AR(1), reamostragem em blocos, AIC/BIC de 4 formas; validação fora da amostra (ajuste até 2022-12, previsão 2023–2025, MAPE; `validacao_projecao.py`) | E01.7; E03.4; projeção IBGE 2024 | idem + `projecao_explorer.json`, `tab_validacao_fora_amostra.csv` | 2026-12-03 (prevalência provisória; unidade adotada, confirmação do orientador pendente) |
| 04.11 | **Desfecho principal:** pacientes em tratamento por município × faixa × mês (base em `processed/glaucoma_pacientes_mun_faixa_mes.parquet`); por macrorregião × ano: média mensal, taxa bruta e padronizada, O/E (Byar sobre a média mensal), decomposição da variância 2022–2024. Conferências: × 04.09; × recontagem independente do arquivo da extração; SC × laudos AM (**falhou em 3 de 96 células**, reportado; investigação do plano 0009 em `investigacao_sc_laudos.py`: causa = APAC sem laudo AM com o mesmo número, comum em SC 2015–2018) | E01.7; E03.4; E02.4; 04.09 | tabelas, figuras, `pacientes_explorer.json` | 2026-12-03 |
| 04.13 | Área de estudo (plano 0009): mapa de referência das 19 macrorregiões com escala em EPSG:5880, norte, SIRGAS 2000, fonte (malha IBGE 2022, identificada pelos bytes) e localização; quadro com municípios, regiões de saúde, população do Censo 2022, % 60+ e, desde o plano 0022, área geodésica (elipsoide GRS80, `pyproj.Geod`, soma das malhas municipais) e densidade. Conferências: municípios por UF = feições da malha; população = total publicado do Censo 2022 e SIDRA 9514; um município, uma macrorregião; área de PR e SC a menos de 0,1% da área oficial do IBGE; área e densidade das 19 macrorregiões e do total = Tabela 4 da v11.10. RS fica 13.112,4 km² (−4,65%) abaixo da área oficial: as lagoas dos Patos e Mirim não pertencem a município (sem conferência numérica, servidores do IBGE inacessíveis) | malhas do bruto; 04.12; E03.4 | `fig_mapa_referencia_macrorregioes.png`, `tab_macrorregioes_referencia.csv` | 2026-12-13 |
| 04.14 | Fluxograma de seleção (planos 0009/0010): registros e pacientes por etapa, soma fechando; janela 2010-01 a 2026-08. Conferências: bruto = extrator (1.200 competências × fonte × UF), CID = CSV, procedimento = cubo, total = cubo | manifestos do bruto e do extrator; E01.7; cubo; `pacientes_apac` | `tab_fluxo_selecao.csv`, `fig_fluxo_selecao.png` | 2026-12-04 |
| 04.15 | Validação da contagem de pacientes (plano 0010): APAC por pessoa nos laudos AM por competência do laudo (razão ≤ 1,024; nenhuma acima de 1,05), APAC com 03.03 e 06.04 (nenhuma), limite inferior do RS (−11% a −15%), sem consulta diagnóstica; efeito nos números da dissertação. Contagem principal inalterada | 590 arquivos AM do bruto; E01.7; 04.09–04.11 | tabelas `tab_3*`, `tab_efeito_*` | 2026-12-04 |
| 04.16 | Deslocamento (plano 0010): % na própria macrorregião, matriz origem × destino, distância geodésica entre centroides; `PA_UFMUN`/`MUNIC_MOV` conferidos no CNES (100%); `MUNIC_MOV` lido do RD do bruto; **dispensação 06.04 de SC lançada num único estabelecimento (Florianópolis): local não identificável** | E01.7; 360 RD do bruto; CNES ST 2024-06; malha IBGE | tabelas, 3 figuras | 2026-12-04 |
| 04.17 | **Primeiro ajuste do BYM2** (plano 0010): BN, média mensal arredondada, offset do esperado, estado + BYM2 + RW2; Knorr-Held I–IV; sensibilidades; região de saúde (69); diagnóstico. Regras fixadas antes (`planos/0010/008_regras_decisao.md`, `f47dbf7`). H0 rejeitada; Knorr-Held IV vence; H1 sustentada pela regra (fração do estado 0,46), não no aditivo (0,48, P = 0,70) **Post hoc (plano 0013, não muda a leitura):** a variação dentro dos estados caiu (razão 0,52; estável desde 2019) e a entre estados caiu mais (0,15) — "a desigualdade dentro dos estados cresceu" estava errado; sem fronteira; Poisson/priores escalados/KH II/sem estado/sem implantação dão fração 0,45–0,47; MRR 1,7; 3 elevadas e 6 reduzidas robustas; extração = TabNet (RS 2016, PR · Norte 2023). | 04.12; 04.15; cubo; E03.4 | `saida/*.csv`, `fig_mapa_rr_excedencia.png` | 2026-12-04; R 4.5.3, INLA 25.10.19 |
| 04.18 | **Teste da hipótese secundária** (plano 0012): registros H40.1/H40.2, residência no Sul, 2016–2025, UF × ano × sexo × faixa × código; binomial negativa código × (sexo + faixa + ano + UF), offset ln(pop); regras commitadas antes (`planos/0012/001_regras_h2.md`, `f703fb8`). Conferência de partida = 04.05 (0,949; 0,577). I = 0,652 (0,560–0,759): H0 rejeitada, direção de H1; H/M H40.1 0,895 (sem predomínio masculino), H40.2 0,584; decisão igual em 5 sensibilidades | `python -m src.analises.teste_sexo_codigo` |
| 04.19 | **Oferta no CNES** (plano 0012, descritiva): PF e HB do bruto, dez/2016–2025, prova de leitura 60/60; CBO 225265 (223144 sem vínculos); habilitações 0506 (glaucoma) e 0503/0504; vínculos, distintos, ETI por macrorregião; TabNet reproduzido exatamente com o critério `CPFUNICO`; 2022–2024: ETI 5,3–19,6 por 100 mil, Spearman com a taxa de pacientes 0,25 (vínculos 0,48) | `python -m src.analises.oferta_cnes` |
| 04.20 | **Descritiva e distribuição por macrorregião** (plano 0022; especificação commitada antes, `293db25`): descritivas por macrorregião em 2016–2025 da taxa padronizada de pacientes (04.11) e de registros (função da 04.06), e entre as 19 em 2022–2024 dessas duas e da % dos esperados em tratamento (04.09); Shapiro–Wilk nas escalas original e log (n = 19; conferido com o `shapiro.test` do R), Q–Q; superdispersão por Poisson com offset e efeitos de macrorregião e ano (χ² de Pearson ÷ gl). Não é teste de pressuposto de modelo. Conferências: 04.06, 04.09, 04.11, 04.12 e tabela consolidada da dissertação, achada pelo CSV de rastreabilidade desde o plano 0024 (57/57: Tabela 11 na v11.10 de SHA `281a837f…`, Tabela 13 na de SHA `2aa6b114…`) | saídas da 04.06, 04.09, 04.11, 04.12; cubo e população (taxas_glaucoma) | `tab_descritiva_*.csv`, `tab_distribuicao.csv`, `tab_superdispersao.csv`, `fig_qq_macrorregioes.png` | 2026-12-13 |
| 04.12 | Insumos do BYM2 (sem ajuste): vizinhança rainha entre as 19 macrorregiões com fronteiras interestaduais (simétrica, ≥ 1 vizinho, conexa; 40 pares, 10 interestaduais), grafo no formato INLA, tabela de entrada macrorregião × ano 2016–2025 (pacientes e registros com esperado por padronização indireta), ambiente (R 4.5.3 sem INLA) | malhas IBGE; 04.11; cubo municipal; E03.4 | `tab_entrada_modelo.csv`, `vizinhanca_inla.graph`, figura | 2026-12-03 |

**Definição de caso nas análises:** `comum/taxas_glaucoma.py::registros_residencia(..., definicao="ampliada")` (padrão); `"cid"` reproduz as saídas anteriores. **Unidade comparável entre estados:** o tratamento é faturado como procedimento 03.03 no PR (uma linha por paciente-mês) e como dispensação 06.04 em SC (uma linha por frasco); contagens de registros entre estados misturam isso. Para comparar pessoas, usar pacientes em tratamento por mês (04.09, 04.10, 04.11). **Regra única de APAC (plano 0008):** se a mesma APAC tem linhas divergentes numa competência, fica a de menor idade e, empatando, a de menor código de município (0 APAC-mês com idade divergente; 162 de 2.121.926 com município divergente).

Funções comuns das análises de taxa: `comum/taxas_glaucoma.py` (padronização direta com padrão Sul 2010; O/E com referência Sul no mesmo período e IC de Byar; malha das macrorregiões dissolvida das malhas municipais). Conferência: Σ observado = Σ esperado no Sul (1.414.515 em 2022–2024, definição ampliada).

**Varredura da cobertura do CID no SIA (`04.02/cobertura_cid_sia.py`).** O extrator só guarda registros com CID de glaucoma, então a cobertura do campo CID precisa do denominador completo: lê cada arquivo PA vigente do bruto (RS/SC/PR, 2010–2026; 610 arquivos) com o mesmo leitor de DBF do E02.2 (temporário em `DATA_ROOT_DIR/_tmp_cobertura_cid/`, memmap liberado antes de apagar), confere o nº de registros com o cabeçalho e o manifesto, e conta registros por UF, ano, mês, **macrorregião do estabelecimento** (`PA_UFMUN`; o BPA consolidado não tem residência), **instrumento** (`PA_DOCORIG`: C = BPA consolidado, sem CID por desenho; I = BPA individualizado; P/S = APAC), grupo de procedimento (específico de glaucoma, oftalmológico, outros) e CID preenchido / CID de glaucoma. Conferência independente: os registros com CID de glaucoma no PA, por ano, = cubo do extrator (ex.: 2015, 121.448; SC 2016-01, 4.658). Execução completa em 2026-12-01: 610 arquivos, 1.273.001.287 registros, 0 erros, ~2h15 com 2 processos. Plano 0016: 45 arquivos refeitos (42 PA republicados e os 3 de 2026-09). Agora são 613 arquivos e 1.290.037.957 registros, sendo 1.277.185.843 na janela até 2026-08. As análises leem só a janela.

### E05 — Explorer (`05_explorer/`)
- **Objetivo:** ponto único de consulta dos dados e das análises.
- **Entrada:** os três Parquets de E03.1, `glaucoma_cubo_meta.json`, `comum/data/regioes_saude_sul.csv`, malhas do IBGE (baixadas na 1ª vez, cache em `processed/malhas_ibge/`) e as pastas de `04_analises/`.
- **Processamento (servidor, `server/glaucomaPlugin.js`):** carrega os cubos em memória com códigos inteiros por dimensão (recarrega se o arquivo mudar); aplica filtros `f_<dim>=a|b`; rotas:
  - `matriz`: soma da medida em linha × coluna (inclusive `ano_mes`, com eixo completo para que mês sem registro apareça como lacuna); célula sem linha no cubo = `null`;
  - `territorio`: soma por município, macrorregião ou UF de residência; taxa = SOMA(medida dos anos com população) ÷ SOMA(habitantes-ano) × 100 mil; anos sem população fora do numerador e do denominador e declarados na resposta; residência fora do Sul contada à parte; filtro de mês reportado como ignorado (o cubo municipal não tem mês);
  - `unidade`: série anual (soma, população, taxa) e perfil de uma unidade;
  - `populacao`: população por UF e macrorregião × ano;
  - `territorio?desfecho=pacientes` (plano 0008): pacientes em tratamento por macrorregião ou UF a partir do JSON da 04.11; média mensal e taxa = Σ médias mensais ÷ Σ habitantes-ano × 100 mil nos anos escolhidos com dado e população; filtros de característica do registro declarados como ignorados; município recusado;
  - `pacientes` e `sensibilidade`: JSON da 04.11 e da 04.08; `procedimentos`, `cobertura`, `projecao` (plano 0007);
  - `analises/lista` e `analises/arquivo`: lê `04_analises/*/` (README, HTML, MD), recusando caminhos fora dessa pasta.
- **Saída:** painel em http://localhost:5173 com 9 abas (Visão geral, Mapa, Características, Tempo, Macrorregiões e municípios, População, Tabela dinâmica, Qualidade, Análises) e filtros globais. Detalhes: [`05_explorer/README.md`](05_explorer/README.md).
- **Comando:** `cd Metodologia/05_explorer && npm install && npm run dev`.

## 5. Números de referência

Valores que qualquer reprocessamento deve reproduzir (ou explicar por que mudou):

| Grandeza | Valor | Onde se confere |
|---|---|---|
| Registros no CSV detalhado (por CID) | 2.860.004 (plano 0016; 2.828.796 até 2026-08; plano 0010: 2.828.353; antes 2.828.128) | `build_glaucoma_cubo` (aborta se diferir) |
| Registros no cubo, definição ampliada | 5.361.237 = 2.860.004 por CID + 2.501.233 só por procedimento (plano 0016; 5.303.386 até 2026-08; plano 0010: 5.297.355; antes 5.297.130) | `build_glaucoma_cubo`; Explorer, Visão geral |
| Registros com CID de glaucoma e procedimento da lista (`ambos`) | 1.651.963 (iguais nos dois extratores, ano a ano) | `build_glaucoma_cubo` |
| Extração por procedimento | 4.178.519 registros (4.128.761 até 2026-08), 2.503.452 sem CID de glaucoma (2.476.798 até 2026-08); BPA consolidado sem CID até 2026-08: 2.208, fora (plano 0016; antes 4.123.168, 2.471.205 e 2.203) | E01.7; 04.08 `tab_fora_da_definicao.csv` |
| Residência no Sul: só CID / ampliada | 2.820.096 / 5.286.444 (PR 355.290 → 2.104.046; RS 1.251.510 → 1.923.486; SC 1.213.296 → 1.258.912) | 04.08 `tab_comparacao_uf_ano.csv` |
| SIA / SIH (só CID) | 2.810.857 / 17.271 (ampliada: 5.279.859 / 17.271) | API `matriz?linhas=fonte&colunas=total` |
| Registros com residência no Sul / fora ou ignorada | 2.820.096 / 8.032 | API `territorio` (soma das unidades + `fora_do_sul`) |
| Suspeito (H400) | 717.034 (25,4%) | Visão geral; sem H400 = 2.111.094 |
| Competências com prova de leitura | 1.200 (600 SIH + 600 SIA) | `raw/sus/manifest.json`, `auditar_sus` |
| Linhas do cubo / do cubo municipal | 842.884 / 610.779 (plano 0011, com `na_janela`; 842.884 / 610.718 no plano 0010; 842.731 / 610.580 no plano 0009) | log do `build_glaucoma_cubo` |
| Municípios / macrorregiões | 1.191 / 19 | `comum/data/` |
| Anos sem população | 2026 (2023 interpolado) | API `populacao` |
| Taxa do Sul, 2010–2025 | ampliada 1.031,3; só CID 546,6 registros por 100 mil hab.-ano | `taxas_glaucoma.registros_residencia` ÷ população |
| Códigos inespecíficos (H40, H40.0, H40.8, H40.9) | 41,2% dos registros (15,9% sem H40.0); > 50% em 151 de 314 macrorregião-anos | 04.02 |
| Raça/cor informada | SIA 68,0%, SIH 73,2% (100% a partir de 2024 nos dois) | 04.02 |
| Taxa padronizada por idade 2025 (padrão Sul 2010, ampliada) | RS 1.530, SC 1.661, PR 1.312 por 100 mil hab.-ano | 04.04 `tab6_taxas_uf_ano.csv` |
| Razão homem/mulher padronizada 2016–2025 | H40.1 0,95; H40.2 0,58 | 04.05 |
| Trabeculectomias / cirurgias incisionais (Sul, 2022–2024) | 6,1 / 7,3 por 100 mil hab.-ano (piso: só com CID de glaucoma) | 04.05 |
| O/E por macrorregião 2022–2024 (ampliada) | 0,46 (RS Norte, RS Vales) a 2,05 (PR Noroeste); variância entre estados 2% (só CID: 64%) | 04.06 |
| Pacientes em tratamento por APAC por mês, Sul | 14.952 (2022), 21.590 (2025) = 2,75% e 3,81% das pessoas esperadas com a prevalência por idade (plano 0010; eram 3,3% e 4,5% com 3,4% plano; transcrição da Tabela 3 conferida no PDF, p. 4976, plano 0011) | 04.09 `tab_esperado_uf_ano.csv` |
| Projeção 2050, Sul (pacientes por mês) | demográfico 34.493; tendência linear 55.922; cobertura 214.126, 23,4% do teto (plano 0016, SIA de 2026 republicado; plano 0010: 55.576 e 204.762, 22,4%; antes 190.524, 29,5%) | 04.10 `tab_projecao_2030_2040_2050.csv` |
| Validação fora da amostra 2023–2025, Sul (MAPE) | linear 7,1%; Gompertz 11,3%; logística 12,4% (12,7% com a prevalência plana); exponencial 13,4% | 04.10 `tab_validacao_fora_amostra.csv` |
| Pacientes em tratamento, taxa padronizada Sul | 24,0 (2016), 37,3 (2022), 50,9 (2025) por 100 mil | 04.11 (log da execução; `pacientes_explorer.json`) |
| Pacientes, macrorregiões 2022–2024 | taxa padronizada 15,3 (RS Sul) a 109,0 (PR Noroeste); O/E 0,37 a 2,59; variância entre estados 29,5% (registros: 2,4%) | 04.11 `tab_pacientes_macro_2022_2024.csv`, `tab_decomposicao_variancia_pacientes.csv` |
| Sem o teste de provocação (2022–2024) | taxa padronizada RS −12,4%, Sul −5,1%; variância entre estados 2,4% → 6,9%; pacientes não mudam | 04.08 `tab_sensibilidade_sem_teste_provocacao.csv` |
| Vizinhança das macrorregiões | 40 pares (10 entre estados), 2 a 8 vizinhas por área | 04.12 `tab_vizinhanca_pares.csv` |
| Fluxograma (2010-01 a 2026-08) | 1.312.619.478 registros nos arquivos → 2.828.796 com CID → + 2.474.590 por procedimento = 5.303.386 → 5.292.698 no Sul → 4.868.024 em 2010–2025; APAC-mês 2.123.954 → 1.738.744 em 2016–2025 (plano 0016; antes 1.308.434.922, 2.828.135, 2.469.002, 5.297.137, 5.286.451 e 2.120.708) | 04.14 `tab_fluxo_selecao.csv` |
| Contagens alternativas de pacientes (2022–2024) | variância entre estados 29,5% (atual), 36,0% (limite inferior RS), 29,1% (sem consulta) | 04.15 `tab_efeito_numeros_dissertacao.csv` |
| Tratamento por APAC na própria macrorregião (2022–2024) | 95% a 100% em PR e RS; SC não mensurável (06.04 centralizada); internações fora da macro em 2025: SC 55%, RS 19%, PR 4% | 04.16 |
| BYM2, principal | σ 0,535 (0,384–0,761); WAIC 2.454,4 × 2.658,3 sem área; Knorr-Held IV 1.920,8; fração do estado 0,462 (KH IV) / 0,481 (aditivo); 4 elevadas, 9 reduzidas | 04.17 `saida/` |
| Hipótese secundária (04.18) | I = 0,652 (0,560–0,759); H/M H40.1 0,895 (0,807–0,993), H40.2 0,584 (0,522–0,652); sensibilidades: I de 0,52 a 0,74 | 04.18 `tab_resultados.csv` |
| Oftalmologistas (04.19), 2022–2024 | ETI 5,3–19,6; distintos 7,3–18,6; vínculos 16,2–99,7 por 100 mil; Spearman × taxa de pacientes: ETI 0,25 (p 0,30), vínculos 0,48 (p 0,04); TabNet dez/2024 PR 849, SC 648, RS 807 = reproduzido | 04.19 |
| Distribuição entre as 19 macrorregiões, 2022–2024 (04.20) | mediana (IQR): pacientes 34,4 (25,9), registros 1.033,2 (910,8), % esperados 2,55 (1,93); máx./mín. 7,10, 4,59, 6,97; Shapiro–Wilk original p 0,0025, 0,011, 0,0025; log p 0,35, 0,08, 0,33; χ² de Pearson ÷ gl (Poisson, 162 gl): 446,5 pacientes-mês, 2.272,0 registros, 37,2 média mensal arredondada | 04.20 `tab_descritiva_entre_macros.csv`, `tab_distribuicao.csv`, `tab_superdispersao.csv` |
| Registros ambulatoriais lidos na varredura do PA (2010–2026) | 1.277.185.843 na janela até 2026-08; 30,5% com CID (plano 0016; antes 1.273.001.287 e 30,6%) | 04.02 `sia_cobertura_cid.parquet` |
| APAC de tratamento de glaucoma sem / com CID no PA | 2.272.950 / 1.543.226 | 04.02 `tab2_cid_apac_glaucoma_uf_ano.csv` |
| Exemplo de município | Passo Fundo (431410): 23.259 registros, 694 por 100 mil hab.-ano | API `territorio?nivel=municipio` |

Observações descritivas por ano (nada testado): H400 = 2,8% dos registros em 2010, 69–72% em 2012–2014, 13,6–23,6% de 2017 em diante; dispensação de medicamento (SIGTAP 06.04) = 0 até 2013, 25,3% em 2015, 62,8–72,7% de 2019 em diante.

## 6. Limitações conhecidas e pendências

**Do dado (afetam qualquer interpretação):**
- **Lacuna de identificação (04.02) — tratada pelo plano 0007 (2026-12-03):** o CID de glaucoma falta nas APAC de tratamento (PR 0%, RS ~50%, SC ~99%). A definição de caso ampliada (CID **ou** procedimento específico, E01.7/E03.1) recupera 2.469.002 registros (2.474.590 até 2026-08 desde o plano 0016). **Limitações:** (1) a revisão clínica da lista de 28 procedimentos ficou **fora do escopo do mestrado** (decisão do pesquisador, plano 0011): a lista é a definição do trabalho, e o que ela pode incluir indevidamente entra como limitação, com a sensibilidade sem o teste de provocação (62,6% de outro CID; 04.08). O código ainda marca a definição como "provisória" porque a coluna `decisao` da lista está vazia (E02.3), o que inclui todos os 28; (2) o CID não é recuperável pelos laudos (E02.4), então o subtipo segue desconhecido em ~45% do SIA.
- **Modo de faturar diferente entre estados:** o mesmo tratamento é um procedimento 03.03 por paciente-mês no PR e uma linha de dispensação 06.04 por frasco em SC (RS: os dois). Contagens e taxas de registros entre estados não comparam pessoas; usar pacientes em tratamento por mês (04.09).
- Registro ≠ pessoa ≠ caso novo. Sem identificador de paciente na base Parquet; o número da APAC por competência aproxima paciente-mês (04.09) e o cartão SUS dos laudos AM dá pacientes distintos só em SC e parte do RS (E02.4).
- Mudanças de faturamento criam degraus que não são epidemiológicos: entrada da dispensação 06.04 (2014–2015), oscilação do uso do H400, início ou fim de serviços por macrorregião (aba Qualidade).
- SIH tem CID quase sempre inespecífico (H409); o subtipo só informa no SIA.
- UF da competência ≠ UF de residência; mapas e taxas usam residência.
- Valores em R$ nominais; SIA e SIH não comparáveis em valor.
- População: 2023 interpolado; 2026 ausente; 2022 é contagem bruta do censo.
- Prevalência de referência: perfil por faixa etária do Projeto Glaucoma (Sakata et al., 2007, Tabela 3; plano 0010), conferido por código no PDF do bruto (plano 0011). É um único estudo de base populacional (Piraquara-PR), aplicado a todo o Sul, sem sexo nem região. A frequência do PCDT não foi conferida (só a medida secundária de atendimentos). Afetam 04.09 e 04.10.
- **Projeção (04.10):** a logística não tem suporte empírico: o AIC e a validação fora da amostra (2023–2025) preferem a reta no Sul. O cenário de cobertura é limite superior de plausibilidade, não previsão.
- **Conferência com laudos AM (04.11):** em SC-4215 2017 e SC-4218 2015/2017, a média mensal de APAC passa os pacientes distintos dos laudos (falha reportada; causa investigada no plano 0009: APAC sem laudo AM).
- **SIH 2026 desatualizado na camada filtrada (plano 0009, tarefa 4):**
  - o FTP republicou 8 arquivos RD de 2026 (PR 06–08, RS 05–08, SC 08) em 2026-11-10;
  - o extrator leu as versões anteriores em 2026-11-08; o bruto tem as novas;
  - diferença de 48.300 registros lidos, com 525 de glaucoma extraídos dessas competências;
  - só 2026, fora das janelas. **Resolvido no plano 0010:** as 8 competências foram reextraídas (`--revalidar-ftp`) e o fluxograma (04.14) foi feito. O SIH de 2026-09, que entrou junto, fica na base e fora das análises (janela analítica até 2026-08, plano 0011).
- **Tabela município → macrorregião sem manifesto (plano 0009, tarefa 6): resolvido no plano 0014.** O zip `06-base_territorial_jun26.zip` (revisão mais recente no FTP em 2026-12-05) está no bruto com manifesto (`python -m src.bruto.base_territorial --conferir`) e é idêntico, município a município, à cópia em uso `comum/data/regioes_saude_sul.csv` (1.191 municípios; o CSV regenerado a partir do zip é igual byte a byte). Data de acesso no quadro de fontes: 2026-12-05.
- **Validação da 04.11 pelos laudos AM:** é fraca em SC em 2015–2018, porque muitas APAC não têm laudo AM com o mesmo número: mediana de 51% em 2015 e 27% em 2017.
- **BYM2 (04.17, plano 0010):** primeiro ajuste feito com regras fixadas antes (R 4.5.3, INLA 25.10.19). Contagem = média mensal arredondada (decisão do plano 0010; pacientes-mês é sensibilidade). Os resultados estão escritos na dissertação v9 **pela regra fixada** (H1 pelo Knorr-Held IV, fração do estado 0,46), com a fragilidade declarada (no aditivo, 0,48 e P = 0,705). **Pendente, com o estatístico:** validação do modelo de referência do texto, permanência do efeito fixo de estado (não melhora o WAIC), SC-4218 2017. **Reprodutibilidade entre rodadas (planos 0012, 0019, 0020 e 0021; decisão do pesquisador: nenhuma análise nova, saídas commitadas com 1.000 amostras):** o ajuste muda pouco entre rodadas em parte dos modelos: no aditivo, os hiperparâmetros variam até 0,3% (mediana) e o WAIC, na 3ª casa decimal; no modelo por região de saúde (69 áreas), até 5,7%; no modelo com interação do tipo IV (Knorr-Held IV), ajuste e amostras são idênticos. Com a semente fixa, essa mudança do ajuste se propaga às quantidades calculadas das 1.000 amostras da posterior, que variam na 2ª ou na 3ª casa; a variação não vem de um novo sorteio. P(fração do estado < 0,5) do aditivo foi de 0,705 numa rodada e de 0,691 em outra. A variação é da ordem do erro de Monte Carlo dessa amostragem (erro-padrão de cerca de 0,015, √(p(1−p)/1000)), e as decisões e a classificação dos dois modelos principais foram as mesmas em todas as rodadas; o SC · Vale do Itajaí (P(RR > 1) = 0,941 no aditivo, a 1,2 erro-padrão de 0,95) é a exceção perto do limiar, em que a classe poderia mudar. A outra classe de saída que varia é a posição dos rótulos do Gráfico 19 (`04.07/fig13b`, `adjustText`). Fonte dos números: plano 0020, HEAD × clone publicado `14b6e70` (`planos/0020/002_hiperparametros.txt`; resumo em `planos/0020/000_resumo.md`). Os hiperparâmetros e efeitos fixos vêm do ajuste (`summary.hyperpar`, `summary.fixed`). Maior diferença relativa da mediana: 0,29% no aditivo principal (precisão do termo temporal; Phi 0,11%) e 5,74% (Phi) no modelo de 69 regiões; nos modelos auxiliares, 4,07% (sem efeito de área) e 2,86% (sem efeito de estado); na s4a, 1,11%. WAIC: aditivo −0,006, Knorr-Held II +0,027, Knorr-Held III +0,136. Knorr-Held I, Knorr-Held IV e as outras 5 sensibilidades: 0,00% e WAIC igual; as quantidades amostradas do Knorr-Held IV também são iguais (`decomposicao_melhor_interacao.csv`). A comparação descreve a magnitude; a causa da mudança do ajuste segue como pergunta 16 ao estatístico.
- **Consultas diagnósticas isoladas (APAC só com 03.01):** ficam na contagem principal (decisão do pesquisador, plano 0011); a exclusão é só sensibilidade (04.15; 11% das APAC-mês do PR em 2024).
- **Matriz de elegibilidade (Tabela 6 da v8.2): removida** (decisão do pesquisador, plano 0011). Nunca foi implementada. A v9 traz no lugar uma tabela de medidas de qualidade e das decisões de desenho que delas decorreram. Nenhum limiar de subtipo foi aplicado, porque nenhum modelo por subtipo foi ajustado.
- **Previstas e não executadas (pendentes de decisão do pesquisador):** regressão segmentada; teste formal da hipótese secundária (e o sexo como modificador); classificação dos destinos pelo REGIC; densidade de oftalmologistas pelo CNES; publicação do repositório com DOI.
  - **Plano 0012 (2026-12-04):** hipótese secundária testada (04.18) e oferta no CNES feita (04.19). **Regressão segmentada retirada por decisão do pesquisador:** Os degraus da série de registros são mudanças de faturamento já documentadas (04.03), e a regressão estimaria eventos administrativos, não tendência da doença; a tendência dos pacientes já está no componente temporal do modelo espacial (04.17) e na projeção (04.10). **REGIC retirado por decisão do pesquisador:** o tratamento por APAC é de 95% a 100% local (04.16), e só as internações, poucas, se deslocam. Fica pendente só o DOI do repositório.

**Técnicas:**
- ~~População via dataset do doutorado~~ — resolvido em 2026-11-29: E03.1 lê `raw/ibge_populacao/` direto; resultado idêntico ao anterior (17.859 pares, diferença 0). O mestrado não depende mais de nenhum arquivo do doutorado.
- Análise 04.01 anterior à correção do extrator; não regenerada.
- E02.2 incompleta.

**Decisões em aberto (do usuário):** os cinco itens previstos e não executados (acima); validação do BYM2 com o estatístico; unidade da projeção (pacientes em tratamento adotada pelo pesquisador em 2026-12-03, confirmação do orientador pendente); contagem na verossimilhança do BYM2 e SC-4218 2017 (com o estatístico); redação da pergunta; população de 2026; correção da população de 2022; tratamento de quebras de registro, dispensação 06.04 e H400; extração nacional; período anterior a 2010. Lista viva em [`00_planejamento/README.md`](00_planejamento/README.md).

## 7. O que não é do mestrado (doutorado)

Ozônio (OMI, OMPS, TOMS, MERRA-2, C3S, TEMIS), UV (OMUVBd, TEMIS, POWER), radiação e clima (NASA POWER, INMET, ERA5), séries por fonte, dataset central glaucoma + exposição (`master_dataset_*`), validação física, seis análises de exposição e as abas de exposição do Explorer estão em [`../doutorado/`](../doutorado/README.md). Continuam executáveis pelos mesmos apelidos `python -m src.<modulo>`. Bruto compartilhado: `bruto/datasus` e `bruto/ibge` são do mestrado; os demais diretórios de `bruto/` são do doutorado.

## 8. Histórico de checkpoints

| Data | Checkpoint | Commit |
|---|---|---|
| 2026-11-08 | Correção do extrator SUS (zeros falsos, parquets truncados); 1.200 competências com prova | `768f153` |
| 2026-11-28 | Séries por fonte (doutorado), cubo de glaucoma e aba de registros; exportação CSV (com vazamento de temporários corrigido) | `d190dc7` |
| 2026-11-29 | Escopo do mestrado passa a ser só glaucoma; reorganização em `Metodologia/` por etapas, exposição em `doutorado/` (plano 0006, fase 1) | `478ad2a`, `1240622` |
| 2026-11-29 | Explorer só de glaucoma, geolocalizado, com aba Análises (plano 0006, fases 3 e 4) | `a97f003`, `4b2c5a6` |
| 2026-11-29 | Criação deste documento; registrada a dependência da população em relação ao dataset do doutorado | `0d57a58` |
| 2026-11-29 | Cubo passa a ler a população direto do IBGE (`raw/ibge_populacao/`); mestrado sem dependência do doutorado; Parquets regenerados, idênticos | `45bf4be` |
| 2026-11-29 | Plano geral e checklist reescritos para o escopo de glaucoma; antigos movidos para o doutorado; agentes revisores atualizados (plano 0006, fase 5) | `a07d39d` |
| 2026-12-01 | Análises 04.02–04.07 (blocos 0–5), população por idade e sexo, padrão gráfico do orientador; **lacuna de identificação: APAC de glaucoma sem CID no PA (PR 0%, RS ~50%, SC ~99%)** | `30f7d36`, `837d923` |
| 2026-12-03 | Plano 0007: definição de caso ampliada (CID ou procedimento; E01.7, E02.3, `origem_caso` no cubo, conferência entre extratores), 2023 interpolado, projeções IBGE 2024 no bruto, laudos AM (CID não recuperável), 04.03–04.07 refeitas (antigas em `_definicao_cid/`), 04.08–04.10, Explorer com filtro de definição e abas novas | 2f18cd9, a66c3a1, 171592a, a6013fc |
| 2026-12-03 | Plano 0008: desfecho principal = pacientes em tratamento no mês; 04.11 (pacientes por macrorregião, conferências, uma falha reportada) e 04.12 (insumos do BYM2, sem ajuste); validação fora da amostra da 04.10; fig9 com referências conferidas no PubMed; sensibilidade sem o teste de provocação (04.08); tabela IBGE 2024 60+ (04.04); volumes mensais (04.03); regra única de APAC (04.09/04.10 refeitas); laudos AM por macrorregião; Explorer com seletor de desfecho | `f8b6d1c`, `ac933ad`, `8105535`, `5bc83d6` |
| 2026-12-03 | Plano 0009: mapa de referência (04.13) e elementos cartográficos em todos os mapas (`comum/cartografia.py`); tabela consolidada por macrorregião (04.06); Tabela 5 por instrumento (04.02); dicionário de dados e quadro de fontes (catálogo; 1 fonte sem manifesto); fórmulas implementadas e rastreabilidade; **idade do SIH corrigida pelo `COD_IDADE` (E02.5 → E03.1; 39 registros mudam de faixa)**; investigação da falha de SC (04.11); cenário de tendência linear (04.10; inválido no RS); fluxograma (04.14) parado na 1ª conferência (SIH 2026); Explorer conferido no navegador | `2f0fe16`, `e77cfdb`, `7db743d`, `04b25a7`; rastreabilidade com commit preenchido: (próximo commit) |
| 2026-12-04 | Plano 0010: commit do 0009 e rastreabilidade com commit; arredondamentos corrigidos (04.10, 04.11); notas das figuras sem referências internas e filtro de CID na 04.02; validação dos pacientes (04.15); deslocamento (04.16); SIH 2026 reextraído, cubo refeito e fluxograma (04.14); prevalência por faixa etária (Sakata 2007, conferência pendente; 04.09 e 04.10 refeitas); **regras do BYM2 fixadas antes** e primeiro ajuste (04.17) | `116f6a0` (tarefa 1), `f47dbf7` (regras do BYM2, antes do ajuste), `f3aaafd` (tarefas 2 e 5), `2b9c7c8` (3 e 4), `8117d0c` (7), `bfee0e0` (8), `711135f` (documentação); rastreabilidade com commit: commit seguinte |
| 2026-12-04 | **Dissertação v9 (plano 0011):** janela analítica até 2026-08 em todas as saídas (`FIM_JANELA_ANALITICA`; cubo municipal com `na_janela`; 04.08 confere com a 04.14); 04.15 com a prevalência por faixa etária (`pct_mudanca` igual); tabela consolidada da 04.06 com a 04.09 atual; números antigos corrigidos nos READMEs da 04.09/04.10 e na documentação; rastreabilidade na numeração da v9 e 742 números da v9 conferidos (nenhum diferente); Tabela 3 de Sakata conferida por código no PDF do bruto; decisões registradas (revisão clínica fora do escopo, matriz de elegibilidade removida, consultas isoladas na contagem principal, BYM2 pela regra) | `484c6bb`, `c2e9650`, `4b7ec4b`, `07a41f4`, `9b058a0`, `317a10c` |
| 2026-12-05 | **Plano 0012:** teste da hipótese secundária (04.18; regras antes do ajuste: H0 rejeitada na direção de H1, I = 0,652, sem predomínio masculino no H40.1); oftalmologistas e habilitações no CNES (04.19; TabNet reproduzido exatamente; ETI 5,3–19,6 por 100 mil; Spearman com pacientes 0,25); regressão segmentada e REGIC retirados; orquestrador `src.rodar_tudo` e `extract_sus --so-shards`; rodada final reproduz 04.02–04.19, exceto o BYM2 (INLA não determinístico, decisões iguais); parecer do `estatistico-aplicado` (16 perguntas) | `f703fb8`, `10848e3`, `aed0175`, `f9e47b5`, `42ebf93`, `1bd8ccf`, `69d2e9d`, `eacad61` |
| 2026-12-05 | **Plano 0013 (post hoc do BYM2):** especificação antes do ajuste; variância entre e dentro absoluta (dentro caiu, razão 0,52); fronteira e priores escalados sem efeito; frações em KH II, sem estado, sem implantação (0,45–0,47) e 2018–2025 (0,40); ΔWAIC IV−II −8,4 (EP 20); MRR 1,7; patamar nulo 0,08; ponderada 0,39; diagnóstico e classificação sob KH IV (9 robustas); conferência externa RS 2016 e PR · Norte 2023 (= TabNet); documentação corrigida | `bbd98e6`, `05c8626`, `70ac3cd`, `4540cd5`, `005f781`, `8a43ca8`, `e1d13ae`, `df1941c`, `3f0c637` |
| 2026-12-05 | **Plano 0014:** quadro de fontes com CNES (PF, HB) e TabNet (CNES, SIA); base territorial do DATASUS no bruto com manifesto (`src.bruto.base_territorial`), conferida idêntica à cópia em uso nos 1.191 municípios; gerador do quadro sai com código 0; falha conhecida C1 retirada do `rodar_tudo` | `a67863c`, `2afd5b1` |
| 2026-12-05 | **Plano 0015:** notas das figuras da 04.09 e da 04.10 sem "provisória" (prevalência de Sakata et al., 2007, conferida no plano 0011); 5 PNGs regenerados, CSVs idênticos byte a byte; versões anteriores em `_antes_plano0015/` | `376a38d` |
| 2026-12-06 | **Plano 0016 (figuras, versão final e reprodução):** rastreabilidade pela v11.3 com legenda e SHA-256; `conferir_figuras_dissertacao.py` falha na v11.2 (os 11 gráficos esperados) e passa na v11.3 (33/33); mapa do pipeline (53 passos), fecho estático sem o doutorado (só a 04.01 o importa e ficou de fora); cópia em `versao_final_metodologia/` (317 arquivos, 23,7 MB, origem `07d5fa6`); SIA PA 2025-10 a 2026-08 republicado pelo DATASUS, rebaixado em `bruto/datasus/_republicados/2026-12-06/` e reextraído (nada de 2010–2025 mudou; cubo 5.361.237; 04.10 Sul 2050 214.126; 9 figuras da v11.3 a trocar); análises filtram a janela ao ler o arquivo de procedimentos e a varredura; reprodução pela cópia: 173/173 saídas determinísticas idênticas, INLA e `adjustText` só com variação entre rodadas e decisões iguais, dados originais intactos | `5c85a7d`, `a0336c0`, `0b0a4ce`, `cab686e`, `62ce24c`, `9c376ae`, `4438b64`, `73636c2`, `d72c029`, `c140fe5`, `4493325`, `07d5fa6`, `6113881`, `94d5ad3`, `9ba4b62` |
| 2026-12-06 | **Plano 0018 (janela nos leitores, conferência da v11.4):** a lista de procedimentos (Quadro 3) lê só a janela (BPA consolidado 2.208 = etapa D da 04.14; teste de provocação com outro CID em 62,6%; nada de 2010–2025 muda); varredura dos leitores: janela também em `conflitos_apac` (04.11), `apac_glaucoma_laudos` (B4, AM 2026-09), 04.15 3a e 04.08 (só linhas de 2026 mudam); v11.4: figuras 33/33; `comum/conferencia_dissertacao.py` (tabelas pela rastreabilidade) com 1.389 itens: Quadro 3 a atualizar e 8 divergências (44,6%, 2.278.462, PR até 17, RS 1,14, SC 18.478, ρ 0,14, redação do Quadro 4) | `43c7749`, `4d56127`, `8ea8896` e o commit desta linha |
| 2026-12-08 | **Plano 0019 (publicação, v11.5 e reprodução pela versão publicada):** repositório público <https://github.com/berlotto/glaucoma-in-southern-brazil>, commit `14b6e70` do pesquisador (árvore `9785ba6`, origem `2ce7452`, 2026-12-06); plano 0017 substituído. v11.5: figuras 33/33 e números 1.389/1.389, depois de o Quadro 4 ser alinhado no dicionário. Conferidor de números na cópia: passo 54, sem `python-docx`, varreduras ok; mudanças em relação a `14b6e70` em `planos/0019/003_copia.md`. Reprodução pelo clone publicado: 171/171 arquivos determinísticos iguais e decisões do INLA iguais, mas 2.371 células do INLA diferem já na 3ª casa (P do aditivo 0,705 × 0,691); o critério do prompt não foi atendido, e a decisão fica com o pesquisador (`planos/0019/000_resumo.md`). | ver git log do plano 0019 |
| 2026-12-08 | **Plano 0020 (documentação da reprodução, sem reexecução):** decisão do pesquisador: a variação da 04.17 entre rodadas é descrita como da ordem do erro de Monte Carlo de 1.000 amostras, com decisões idênticas; nenhuma análise nova. Conferência nas saídas commitadas (`planos/0020/001_limiar.py`): só o SC · Vale do Itajaí está a menos de 3 erros-padrão do limiar no aditivo (0,941, 1,2 ep), nenhuma área no Knorr-Held IV, nenhuma das 9 estáveis perto do limiar, nenhuma área pode passar a estável. Achado: os hiperparâmetros não variam "na 5ª casa", e sim até 0,3% no aditivo e 5,7% no modelo de 69 regiões (`0020/002`). README da cópia: seção 5 com a reprodução da versão publicada, seção 6 com a redação nova; correção registrada em `0010/008_desvios.md`. v11.7 conferida (`planos/0020/000_resumo.md`). | ver git log do plano 0020 |
| 2026-12-08 | **Plano 0021 (só redação, sem reexecução):** a frase do plano 0020 sobre o ajuste entre rodadas não valia para todos os modelos. Redação nova, igual à da v11.8 (seção 6.9): o ajuste muda pouco em parte dos modelos (aditivo: hiperparâmetros até 0,3%, WAIC na 3ª casa; 69 regiões: até 5,7%; Knorr-Held IV: ajuste e amostras idênticos), e com a semente fixa essa mudança se propaga às quantidades amostradas, na ordem do erro de Monte Carlo; decisões iguais. Números de `planos/0020/002_hiperparametros.txt`. Corrigido no README da cópia (fonte), aqui, no README da 04.17 e no `CLAUDE.md`; acréscimo datado em `0010/008_desvios.md` e `0012/005`. v11.8 conferida (`planos/0021/000_resumo.md`). | ver git log do plano 0021 |
| 2026-12-13 | **Plano 0022 (área, descritiva e distribuição):** 04.13 com área geodésica (GRS80) e densidade: PR e SC a menos de 0,1% da área oficial; 19 macrorregiões e total (563.624 km², 53,1 hab./km²) iguais à Tabela 4 da v11.10; RS 13.112,4 km² abaixo (lagoas, sem conferência numérica). Nova 04.20 (especificação antes de rodar): assimetria à direita na escala original, compatível com normal no log; superdispersão 446,5 / 2.272,0 / 37,2. 04.20 é o passo 55 do mapa; fecho 67 arquivos. v11.10: figuras 33/33, números 1.429 itens sem divergência. Cópia remontada, quatro varreduras ok, sem commit nela | `dcdb6b8`, `3bc61ca`, `e2a463b` |
| 2026-12-13 | **Plano 0023 (rastreabilidade e conferências da v11.10 com a seção descritiva):** a v11.10 foi substituída no mesmo caminho (SHA-256 `4df1dc2e…`) com a seção 7.11 descritiva: Tabelas 11 e 12 e Gráfico 15 da 04.20, tabelas antigas a partir da 11 + 2, gráficos a partir do 15 + 1. Rastreabilidade com 63 elementos numerados; conferidor com as Tabelas 11 e 12 pelo cabeçalho e 37 itens do texto novo da 7.11 (Serra e Sul do RS em 2016 e 2025 pela 04.11). Figuras 34/34; números 1.742 itens, nenhum diferente, 1 sem saída ("oito macrorregiões", lido no Gráfico 15). Mapa e README da cópia renumerados; a opção `--docx` da 04.20 procura a Tabela 11 pelo número e não serve para o .docx novo (script não alterado). Cópia remontada, quatro varreduras ok | `a6e8dc6` |
| 2026-12-13 | **Plano 0024 (04.20 pela rastreabilidade):** a opção `--docx` da 04.20 acha a tabela consolidada pelo CSV de rastreabilidade, como o conferidor geral, e não pelo número fixo 11; testada na v11.10 de SHA `2aa6b114…` (Tabela 13, 57/57; só o rótulo dessa linha de `tab_conferencias.csv` mudou, nenhum resultado). A frase do "oito" da 7.11 foi trocada pelo pesquisador, e o conferidor deixou de listá-la. Figuras 34/34; números 1.741 itens, nenhum diferente, nenhum sem saída. Cópia remontada, quatro varreduras ok | `87441f5` |
| 2026-12-13 | **Plano 0025 (conferências antes do enxugamento, só leitura):** seis afirmações da v11.10/v11.11 contra código, saídas e histórico. V1 ordem cobertura (`837d923`) → reformulação (`a6013fc`, `5bc83d6`) → regras (`f47dbf7`) → ajuste (`bfee0e0`) confere. V2: 2.496 das 4.102 internações SIH de 2022–2024 (60,8%) são cirurgias da Tabela 14 e entram também nas taxas cirúrgicas, que somam SIA e SIH. V3 confere (EPAM da reta 12,3–23,6%). V4: os dois valores estão nas Tabelas 15 e 2. V5: SC 82,4–99,9%, RS 16,8–56,9%, PR 0–0,2%; "0% a 99%" não confere. V6: WEINREB; KHAW sem citação; BRASIL 2008 sem letras na lista; JAYARAM e três et al. fora da ABNT. De passagem: "nula nos três estados em 2012–2014" falha no RS 2014 (5,4%); Vales não ficam em 100% depois de 2022. Nenhuma saída mudou | ver `planos/0025/000_resumo.md` |
| 2026-12-14 | **Plano 0026 (rastreabilidade e conferência da v11.11):** a dissertação de referência passa a ser a v11.11 (`Projeto/`, SHA-256 `c5ec82cf…`; anteriores em `Projeto/versoes_anteriores_dissertacao/`). Rastreabilidade: sai a Tabela 24 do cronograma, a do Apêndice B passa de 25 para 24, e entram 6 linhas "Texto (…)" (6.4/7.2/9 e 7.2 pela 04.02, 7.12 pela 04.05, 8.4 pela 04.17 post hoc, 9 pela 04.10): 75 linhas, 62 elementos numerados iguais aos do .docx. Conferidor nas seções da v11.11 (6.9 = antiga 7.1; 7.2–7.18 = antigas 7.3–7.19) e com itens novos de 6.4, 7.2, 7.12, 8.3, 8.4 e Conclusão; o item "cobertura de 3,8%" saiu da 7.13 e foi relocalizado na 8.3. 04.05 ganha o item 9b (`tab9b_sobreposicao_internacao_cirurgia.csv`, valores do script descartável do plano 0025); comentário "2 anos somados" → 3. Nenhuma saída existente mudou. v11.11: figuras 34/34; números 1.767 itens, nenhum diferente, nenhum sem saída; mutação de 13 números → 13 detectados | `7268f45` |

## 9. Como atualizar este documento

Num checkpoint importante (feito pelo usuário e pela IA juntos):
1. Atualizar o bloco da etapa afetada em §4 (entrada, processamento, saída, conferência, estado) e, se mudou, o fluxo em §3.
2. Atualizar §5 se algum número de referência mudou, explicando no CHANGELOG por que mudou.
3. Mover para §6 o que virou limitação ou pendência, e tirar o que foi resolvido.
4. Acrescentar uma linha em §8 com data e commit, e mudar a "Última atualização" no topo.
5. Manter o texto técnico e verificável: todo número aqui deve poder ser reproduzido por um comando ou rota citados.
