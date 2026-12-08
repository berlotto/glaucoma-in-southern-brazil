# 01 — Extração

Obter os dados das fontes oficiais **sem alterar o conteúdo**, guardar a prova de origem e só então filtrar o que interessa ao estudo.

## Duas camadas

| Camada | Onde fica (em `DATA_ROOT_DIR`) | O que tem | Código |
|---|---|---|---|
| **Bruto** (imutável) | `bruto/datasus/`, `bruto/ibge/` | O arquivo da fonte, byte a byte, como foi publicado, com `manifest.jsonl` (URL, data, tamanho, SHA-256, registros no cabeçalho DBF). Depois de conferido, fica só leitura | `bruto/` (`python -m src.bruto.datasus`, `src.bruto.ibge`, `src.bruto.auditoria`) |
| **Filtrado** (incremental) | `raw/sus/`, `raw/ibge_populacao/` | Só glaucoma, só RS/SC/PR, em colunas harmonizadas; manifesto por competência para não refazer o que já fechou | `extract_sus.py`, `extract_populacao_ibge.py` |

Por que duas camadas: em 2026-11-07 descobriu-se que o extrator tinha gravado 644 competências com casos como "0 registros" (plano 0003). Só foi possível provar e corrigir porque havia o arquivo original para recontar. O bruto é a referência; o filtrado é conferido contra ele.

## Fontes

### DataSUS (SIH e SIA)

- **Origem:** `ftp.datasus.gov.br/dissemin/publicos/{SIHSUS,SIASUS,CNES}` e `ftp2.datasus.gov.br/pub/sistemas/tup/downloads` (SIGTAP). Arquivos `.dbc` (DBF comprimido), um por tipo × UF × competência (ex.: `RDRS1801.dbc`, `PARS2509a.dbc`).
- **SIH, grupo RD** (internações): CID em `DIAG_PRINC` e `DIAG_SECUN`.
- **SIA, grupo PA** (produção ambulatorial): CID em `PA_CIDPRI` e `PA_CIDSEC`.
- **Definição de registro de glaucoma:** prefixos CID-10 `H40` (primário, inclui `H400` suspeito), `H42` (secundário a outra doença) e `Q150` (congênito). **O DataSUS grava o CID sem ponto**; `H40.1` não casa com nada. Se o CID principal e o secundário casarem com prefixos diferentes, vale o do principal (`cid_grupo`).
- **Detecção por procedimento (plano 0007, 2026-12-03):** `extract_sia_procedimento.py` guarda todo registro do PA com um dos 28 procedimentos de glaucoma (`../comum/procedimentos_glaucoma.py`), qualquer instrumento e qualquer CID → `raw/sus/sia_glaucoma_procedimento.parquet` (4.123.168 registros; 2.471.205 sem CID de glaucoma. Desde o plano 0016, com o SIA republicado e o de 2026-09: 4.178.519 registros, 4.128.761 até 2026-08; 2.503.452 sem CID, 2.476.798 até 2026-08). Conferência por arquivo contra o manifesto do bruto e contra a varredura da 04.02. A lista é provisória até a revisão clínica (`00_planejamento/planos/0007/`). A definição ampliada é montada no cubo (etapa 03).
- **Período no filtrado:** 2010-01 a 2026-08. O bruto tem mais (SIH desde 1992; SIA útil desde 2008, sem CID antes de 2000 e sem município de residência antes de 2008).
- **Ferramentas:** `pysus` 2.6.5 (catálogo e download assíncrono) com **plano B direto no FTP** quando o catálogo do `pysus` não lista um arquivo que existe; `pyreaddbc` para descomprimir; `pandas`/`pyarrow` para os shards.
- **Salvaguardas (plano 0003):** consulta vazia é erro (`ArquivoDataSUSAusente`), nunca zero; competência só é dada como pronta com prova de leitura (`shard_comprovado`: partes do FTP e linhas brutas > 0); contagem conferida contra o nº de registros no cabeçalho DBF do FTP; competências partidas (`a`/`b`) lidas por inteiro.
- **Saídas:** `raw/sus/sih_sia_glaucoma_detalhado.csv` (um registro por linha), `..._agregado.csv` (contagem por UF/município/ano/mês), `_shards/*.parquet`, `manifest.json`. Colunas: `03_base_analitica/catalogo_dados/001_glaucoma_sus.md`.
- **Reprocessamento:** só as 2 últimas competências se atualizam sozinhas; mudança de filtro exige `--force`.

Detalhes históricos: [`GLAUCOMA_SUS.md`](GLAUCOMA_SUS.md). Princípio dos manifestos incrementais: [`PIPELINE.md`](PIPELINE.md). Leitura de cada base bruta e armadilhas: `03_base_analitica/catalogo_dados/009_bases_brutas.md`.

### IBGE

- **População:** SIDRA, tabelas 6579 (estimativas anuais), 200 (censos 1970–2010 por sexo × idade) e 9514 (censo 2022 por sexo × idade). Valores `-`, `..`, `...` e `X` não são números. Sem população municipal publicada para 2023 e 2026; 2023 é interpolado (média de 2022 e 2024) em `../comum/populacao_ibge.py` e usado por todas as bases.
- **Projeções da População, revisão 2024:** não estão no SIDRA (a 7358 é a revisão 2018); a planilha por UF × sexo × grupo quinquenal (2000–2070) vem do FTP do IBGE para `bruto/ibge/projecao_2024/` (`python -m src.bruto.ibge --apenas projecao_2024`). Usada pela projeção 04.10.
- **Malhas municipais:** API v3 de malhas, GeoJSON, `codarea` = código IBGE. Usadas nos mapas do Explorer.
- **Saídas:** `raw/ibge_populacao/{uf}.csv`; malhas em `raw/ibge_malhas/` e `processed/malhas_ibge/`. Colunas: `catalogo_dados/006_populacao_ibge.md`.

### Tabelas de referência (vendorizadas)

Município (código IBGE, nome, lat/lon) e município → região e macrorregião de saúde (do FTP do DataSUS) ficam em `../comum/data/`, atualizadas só sob demanda. Ver [`../comum/README.md`](../comum/README.md).

## Processo

1. Atualizar o bruto: `python -m src.bruto.datasus` e `python -m src.bruto.ibge` (baixa só o que falta ou foi republicado; confere SHA-256 e registros do DBF).
2. Auditar o bruto: `python -m src.bruto.auditoria` (inventário em `bruto/_auditoria/<data>/`).
3. Extrair o glaucoma: `python -m src.extract_sus` (opções `--uf`, `--fonte SIH|SIA`, `--start-date`, `--end-date`, `--force`).
4. Extrair a população: `python -m src.extract_populacao_ibge`.
4b. Extrair por procedimento: `python -m src.extract_sia_procedimento --workers 2` (~1h50; precisa da varredura da 04.02).
5. Conferir: `python -m src.auditar_sus` (etapa 02).

Todos os comandos, flags e padrões: [`../HOW_TO_RUN.md`](../HOW_TO_RUN.md) §4.1, §4.5 e §13.

## Arquivos desta pasta

| Arquivo | Função |
|---|---|
| `extract_sus.py` | Extrator incremental de glaucoma SIH/SIA. `--so-shards` (plano 0012): não acessa a rede, confere a prova de leitura dos shards da janela e só regera os CSVs canônicos (usado pelo `rodar_tudo`) |
| `extract_populacao_ibge.py` | População anual por município (SIDRA) |
| `extract_sia_procedimento.py` | Registros do SIA com procedimento de glaucoma, qualquer CID (plano 0007) |
| `bruto/comum.py`, `http.py` | Manifesto só-acréscimo, trava de execução, SHA-256, downloads com retentativa |
| `bruto/datasus.py`, `bruto/ibge.py` | Espelho imutável do FTP DataSUS e do IBGE |
| `bruto/base_territorial.py` | Base territorial do DataSUS (município → região e macrorregião de saúde) no bruto, com manifesto e conferência contra `comum/data/regioes_saude_sul.csv` (plano 0014) |
| `bruto/auditoria.py` | Inventário de todas as bases brutas (mestrado e doutorado) |
| `GLAUCOMA_SUS.md`, `PIPELINE.md` | Documentação da definição de caso e dos manifestos |
