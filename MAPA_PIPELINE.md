# Mapa do processo, da extração às análises

Caminhos relativos à raiz desta cópia, que tem a mesma estrutura do repositório de trabalho. Os comandos rodam na raiz, com o ambiente do `Pipfile.lock` (`pipenv run python -m src.<nome>`; prefixo `PYTHONIOENCODING=utf-8` no Windows). O "plano" é o do repositório de trabalho; os planos não estão nesta cópia, salvo os três citados no `README.md`.

**O que este mapa cobre:** tudo o que produz um número, uma tabela ou uma figura da dissertação v11.3, e nada além disso. Desde o plano 0022, também o passo 55 (04.20, estatística descritiva e distribuição por macrorregião), que desde o plano 0023 gera as Tabelas 11 e 12 e o Gráfico 15. A coluna "alimenta" usa a numeração da v11.11 (plano 0026): a da v11.10 com a seção descritiva (plano 0023: tabelas a partir da antiga 11 + 2, gráficos a partir do antigo 15 + 1), sem o cronograma (a tabela do Apêndice B passou de 25 para 24) e com as seções 7.x renumeradas (antigas 7.2–7.19 = 7.1–7.18).

**Tabela completa:** `MAPA_PIPELINE.csv`, com 55 linhas na ordem de execução. Colunas:
- ordem;
- etapa;
- script;
- linguagem;
- comando exato;
- entradas;
- saídas;
- o que alimenta na dissertação;
- plano.

**De onde vem cada coluna:**
- **alimenta:** sai do `04_analises/rastreabilidade_dissertacao.csv` (numeração da v11.3, tarefa 1). Linha sem elemento numerado é insumo de outra etapa ou de um número do texto.
- **plano:** é o do último commit que tocou o script e cita "Plano 00NN". Quando nenhuma mensagem de commit cita plano, vale o maior número de plano citado na docstring do próprio script, e isso vem marcado.

**Convenções de caminho:** as entradas e saídas usam as constantes de `comum/config.py`:
- `DATA_ROOT_DIR`;
- `SUS_DIR` = `DATA_ROOT_DIR/raw/sus`;
- `DATA_PROCESSED_DIR` = `DATA_ROOT_DIR/processed`;
- `IBGE_POPULACAO_DIR`;
- `COMUM_DATA_DIR`;
- `PLANOS_DIR`;
- `BRUTO_DIR` = `DATA_ROOT_DIR/bruto`, em `src.bruto.comum`.

## Diagrama

```mermaid
flowchart TD
  subgraph FONTES["Fontes externas"]
    FTP["FTP DATASUS<br/>SIH RD · SIA PA/AM · CNES PF/HB · SIGTAP · base territorial"]
    IBGE["IBGE<br/>SIDRA · malhas v3 (2022) · projeções 2024"]
    TAB["TabNet<br/>CNES · SIA"]
    LIT["Sakata et al. (2007), PDF"]
  end
  subgraph BRUTO["Extração: bruto imutável + manifest.jsonl"]
    BD["src.bruto.datasus"]
    BI["src.bruto.ibge"]
    BT["src.bruto.base_territorial"]
    BL["src.bruto.literatura"]
    TBN["--baixar-tabnet / --baixar"]
  end
  subgraph FILT["Extração filtrada"]
    ES["src.extract_sus<br/>raw/sus/_shards + manifest.json"]
    EP["src.extract_populacao_ibge"]
  end
  subgraph TRAT["Tratamento e auditoria"]
    AU["src.auditar_sus · src.bruto.auditoria<br/>rodar_tudo V1–V3"]
  end
  subgraph BASE["Base analítica (processed/)"]
    B1["extract_sus --so-shards<br/>CSV canônico"]
    A02a["cobertura_cid_sia<br/>(todos os PA)"]
    B2["extract_sia_procedimento"]
    B3["lista_procedimentos_glaucoma<br/>(Quadro 3)"]
    B4["apac_glaucoma_laudos"]
    B5["conferir_idade_sih"]
    B6["build_populacao_idade"]
    B7["build_glaucoma_cubo<br/>cubo + meta"]
    PAC["comum/pacientes_apac<br/>(pacientes em tratamento)"]
  end
  subgraph AN["Análises 04.xx → Tabelas, Gráficos, Figuras"]
    Q["04.02–04.08<br/>qualidade, série, taxas, validade,<br/>desigualdade, 2020, definições"]
    P["04.09–04.11<br/>esperado, projeção, pacientes"]
    M["04.12 → 04.17 BYM2 (R/INLA)<br/>+ post hoc"]
    O["04.13–04.16, 04.18, 04.19, 04.20"]
  end
  CAT["Catálogo: quadro_fontes (Quadro 1),<br/>dicionário (Quadro 4, Tabela 24)"]
  RAS["rastreabilidade + conferir_figuras_dissertacao<br/>+ conferencia_dissertacao (.docx só leitura)"]

  FTP --> BD & BT & ES
  IBGE --> BI & EP
  TAB --> TBN
  LIT --> BL
  BD --> AU
  ES --> AU
  ES --> B1
  BD --> A02a & B2 & B4 & B5
  A02a -->|referência| B2
  B2 --> B3 & B7 & PAC
  B1 --> B7
  B5 --> B7
  BI --> B6 & O
  EP --> B7
  B7 -.->|"meta (proc_nome): ciclo"| A02a
  B6 --> Q & P
  B7 --> Q & P & O
  PAC --> P
  B4 --> P
  P --> M
  TBN --> O & M
  BL --> P
  BD & BI & BT & TBN --> CAT
  M & Q & P & O --> RAS
```

## Ordem e dependências que o `rodar_tudo` não mostra

1. **Há um ciclo, e ele só se resolve com um insumo prévio:**
   - `extract_sia_procedimento` (B2) exige `processed/sia_cobertura_cid.parquet` da `cobertura_cid_sia` (A02a) como referência independente, e sai com erro se ele faltar;
   - a A02a lê `processed/glaucoma_cubo_meta.json` (os nomes SIGTAP dos procedimentos, `proc_nome`) do cubo (B7);
   - o cubo exige a saída do B2.

   **Consequências:**
   - com `processed/` vazio, nenhuma ordem roda;
   - o `rodar_tudo` põe o B2 antes do A02a e só funciona porque `processed/` já existe;
   - no mapa, o A02a vem antes do B2, que é a ordem que funciona havendo o `glaucoma_cubo_meta.json`.

   **Na reprodução (tarefa 4):** o `glaucoma_cubo_meta.json` atual entra como semente, e no fim se confere que o regenerado traz os mesmos `proc_nome`. O `proc_nome` só depende dos nomes SIGTAP do bruto.
2. **`processed/malhas_ibge/{41,42,43}_municipio.geojson` não tem produtor no código do mestrado.**
   - É o cache gravado pelo servidor do Explorer (`05_explorer/server/glaucomaPlugin.js`).
   - É lido por `comum/taxas_glaucoma.py` e pelas 04.06, 04.12, 04.16, 04.17 e 04.19.
   - Os três arquivos são idênticos byte a byte (SHA-256) a `bruto/ibge/malhas/municipios_{PR,SC,RS}.geojson`.

   Na cópia, isso vira um passo de preparação documentado (copiar os três arquivos do bruto com o nome do cache), sem mudar código.
3. **Fora do `rodar_tudo`, mas no mapa:**
   - `modelo_espacial_posthoc` (com `bym2_posthoc.R`), que gera o Gráfico 25 e as linhas post hoc das Tabelas 21 e 22;
   - `conferencia_externa_posthoc`;
   - as consultas ao TabNet (`--baixar-tabnet`, `--baixar`);
   - `auditar_sus`;
   - `bruto.auditoria`;
   - a rastreabilidade e as conferências das figuras e dos números.
   - a 04.20 (passo 55, plano 0022), que só lê saídas de outros passos.
4. **Insumos versionados no repositório que nenhum passo do mapa produz:**
   - `comum/data/municipios_sul.csv` e `comum/data/regioes_saude_sul.csv` (tabelas vendorizadas; a segunda tem procedência no bruto desde o plano 0014);
   - `04.05_validade/referencias_internacionais.csv` (literatura);
   - `04.09_atendimentos_esperados/prevalencia_referencia.csv` (Sakata et al., 2007, conferida por `conferir_sakata`);
   - `planos/0007/lista_procedimentos_glaucoma.csv` (a coluna `decisao` é a definição de caso; `lista_procedimentos_glaucoma` a preserva e reescreve o resto);
   - `planos/0003/manifesto_antes.csv` (inventário de antes da correção, lido pelo `auditar_sus`).

   Escritas fora de `04_analises/` e do catálogo:
   - `auditar_sus` grava em `planos/0003/`;
   - `conferir_idade_sih` grava em `planos/0009/`;
   - `base_territorial` grava em `planos/0014/` (só se houver diferença).
5. **Nenhuma tabela de `comum/geojsons/` é lida pelos scripts do mapa.**

## Fecho de dependências

### Estático

Calculado no repositório de trabalho (`fecho_dependencias.py`, que não faz parte desta cópia).

**Código:** 67 arquivos.
- 63 são do mestrado:
  - os 55 passos do mapa, que somam 50 scripts distintos;
  - `sus_glaucoma_csv.py`, usado como biblioteca (`listar`, `cabecalho_dbf`);
  - `bruto/comum.py`;
  - 11 módulos de `comum/`: `config`, `estilo_graficos`, `manifest`, `municipios`, `pacientes_apac`, `populacao_ibge`, `procedimentos_glaucoma`, `regioes_saude`, `resource_guard`, `taxas_glaucoma`, `cartografia`.
- 4 são do pacote apelido: `src/__init__.py`, `src/common/__init__.py`, `src/bruto/__init__.py` e `src/analises/__init__.py`.
- **Nenhum arquivo do fecho vem de `doutorado/`, de `05_explorer/` ou de `legacy/`**, e todos os imports `src.*` resolvem. A conferência sai com código 0.

**Dados lidos pelo nome:** 138 arquivos candidatos.
- Quase todos são saídas de outros passos.
- Os insumos versionados são os da lista do item 4 acima.

**Pacotes de terceiros (Python):** adjustText, python-dotenv, geopandas, matplotlib, networkx, numpy, openpyxl, pandas, psutil, pyarrow, pyproj, pyreaddbc, pysus, requests, scipy, shapely (desde o plano 0022, na área da 04.13), statsmodels.

**R:** INLA; a 04.20 chama o `shapiro.test` do R base (pacote `stats`) só para conferir o Shapiro–Wilk (plano 0022). O `sn` não é chamado pelos scripts, mas foi instalado com o INLA e consta do `sessionInfo()`.

**Programa externo:** `pdftotext` (poppler), só no `conferir_sakata`.

### Execução

O rastreio de imports da rodada real foi feito na reprodução a partir desta cópia; o resultado está no `README.md`, seção "Reprodução".

### Separação

| O que | Situação |
|---|---|
| `04_analises/04.01_janela_dados/` (`janela_dados.py`, `janela_dados_html.py`) | **Importa do doutorado** (`src.analises.relatorio_ozonio_estados` e `relatorio_ozonio_sintese`, estilos de HTML). Não alimenta nenhum elemento da v11.3: **fica fora do mapa e da cópia.** É o único script do mestrado com essa dependência. |
| `comum/conferencia_v9.py` | Conferência dos números da v9 (plano 0011). Não produz resultado: fica fora. |
| `comum/conferencia_dissertacao.py` | Conferência dos números de uma versão da dissertação (plano 0018; passo 54 desde o plano 0019). Não produz resultado, mas entra na cópia para que o leitor confira os números como confere as figuras. Lê o .docx só com a biblioteca padrão. Lê uma saída arquivada que o pipeline não regera: `04.04_taxas_idade/_definicao_cid/tab6_taxas_uf_ano.csv` (taxa do PR em 2022 só por diagnóstico, citada no texto; plano 0007). |
| `02_tratamento/sus_glaucoma_csv.py` | Entra só como biblioteca. A exportação completa em CSV não alimenta a dissertação. |
| `03_base_analitica/glaucoma_mensal_sexo.py` | Exportação para uso externo: fora. |
| `01_extracao/bruto/http.py` | INMET e TEMIS (fontes do doutorado): fora. Nenhum script do fecho o importa. |
| `comum/config.py` | Define `DOUTORADO_DIR`, `DOUTORADO_COMUM_DATA_DIR`, `NASA_*`, `EARTHDATA_*`. Nenhum script do mapa os usa. Copiado sem mudança (só constantes e leitura de variáveis de ambiente, sem valores). |
| `05_explorer/` | Fora, mas produziu o cache `processed/malhas_ibge/` lido pelas análises (item 2 acima). |
| `legacy/` | Fora. Nada no fecho o importa. |

## Ambiente

- **Python:** 3.11.9 .
  - O `Pipfile` pede 3.11.
  - O `Pipfile.lock` tem SHA-256 `16827073ab580c9a…` e fixa 168 pacotes, incluindo os do doutorado (xarray, earthaccess, cdsapi, cartopy etc.).
  - Para a cópia, o lock vai inteiro. Recortá-lo mudaria a resolução de dependências e o ambiente deixaria de ser o testado.
- **R:** 4.5.3 (2026-03-11 ucrt), INLA 25.10.19 (binário do canal stable), sn 2.1.3, Matrix 1.7-4 (`ambiente_R/sessionInfo.txt`).
  - Não há `renv.lock`.
  - Instalação: `ambiente_R/README.md`, com `TMPDIR` em `DATA_ROOT_DIR` e PowerShell.
- **Sistema operacional:** Windows 11 Pro 10.0.26300 (64 bits).
- **Variáveis de ambiente (só os nomes):**

  | Variável | Uso |
  |---|---|
  | `DATA_ROOT_DIR` | Obrigatória |
  | `MAX_CPU_THREADS` | Opcional |
  | `MIN_FREE_MEMORY_GB` | Opcional (`resource_guard`) |
  | `RSCRIPT` | Opcional; caminho do `Rscript.exe`, cujo padrão é `C:\Program Files\R\R-4.5.3\bin\Rscript.exe` |
  | `PYSUS_CACHEPATH` | Opcional; padrão `DATA_ROOT_DIR/_pysus_cache` |
  | `EARTHDATA_USERNAME` e `EARTHDATA_PASSWORD` | Lidas pelo `config.py`, mas só o doutorado as usa: não entram no `.env.example` da cópia |

## Passos

| # | Etapa | Script | Comando | Alimenta | Plano |
|---|---|---|---|---|---|
| 1 | extração | `Metodologia/01_extracao/bruto/datasus.py` | `python -m src.bruto.datasus --sistema SIH SIA CNES SIGTAP` | Quadro 1; base de todas as etapas seguintes | 0006 |
| 2 | extração | `Metodologia/01_extracao/bruto/datasus.py` | `python -m src.bruto.datasus --conferir` | Tabela 5 (etapa 1 conferida contra o cabeçalho) | 0006 |
| 3 | extração | `Metodologia/01_extracao/bruto/ibge.py` | `python -m src.bruto.ibge ; python -m src.bruto.ibge --apenas projecao_2024` | Tabelas 3 e 4; Figuras 1, 3 a 8 (malha); denominadores de todas as taxas | 0006 |
| 4 | extração | `Metodologia/01_extracao/bruto/base_territorial.py` | `python -m src.bruto.base_territorial --conferir` | Quadro 1; procedência de COMUM_DATA_DIR/regioes_saude_sul.csv (Tabela 4, Figura 1, todo resultado por macrorregião) | 0014 |
| 5 | extração | `Metodologia/01_extracao/bruto/literatura.py` | `python -m src.bruto.literatura --arquivo <pdf> --id sakata_2007_iovs --origem "<origem>" --referencia "<referência>" --sha256-prefixo b8a0e9d792a7595f` | Tabela 15 e cenários da projeção (prevalência por faixa etária) | 0011 |
| 6 | extração | `Metodologia/01_extracao/extract_sus.py` | `python -m src.extract_sus --start-ano 2010 --end-ano 2026 ; python -m src.extract_sus --fonte SIH --start-ano 2010 --end-ano 2026 --revalidar-ftp` | Tabela 5; cubo (todas as análises de registros) | 0012 |
| 7 | extração | `Metodologia/01_extracao/extract_populacao_ibge.py` | `python -m src.extract_populacao_ibge` | glaucoma_pop_mun do cubo (população por município) | 0006 |
| 8 | extração (conferência TabNet) | `Metodologia/04_analises/04.19_oferta_cnes/oferta_cnes.py` | `python -m src.analises.oferta_cnes --baixar-tabnet` | Quadro 1; referência independente da 04.19 (Figura 8, Tabela 23, Gráfico 26) | 0012 |
| 9 | extração (conferência TabNet) | `Metodologia/04_analises/04.17_modelo_espacial/conferencia_externa_posthoc.py` | `python -m src.analises.conferencia_externa_posthoc --baixar` | Quadro 1; conferência externa de RS 2016 e PR · Norte 2022–2023 (seção do modelo espacial) | 0013 |
| 10 | extração (auditoria) | `Metodologia/01_extracao/bruto/auditoria.py` | `python -m src.bruto.auditoria` | Quadro 1 (procedência) | 0006 |
| 11 | tratamento e auditoria | `Metodologia/02_tratamento/auditar_sus.py` | `python -m src.auditar_sus  (sem rede: --amostra 0)` | Tabela 5 (correção do plano 0003) | 0006 |
| 12 | tratamento e auditoria | `Metodologia/03_base_analitica/rodar_tudo.py` | `python -m src.rodar_tudo --de V1 --ate V3  (V3 só com --revalidar-ftp; --sha256 recalcula o bruto)` | Tabela 5 (validação do bruto e do filtrado) | 0014 |
| 13 | base analítica | `Metodologia/01_extracao/extract_sus.py` | `python -m src.extract_sus --so-shards --start-ano 2010 --end-ano 2026` | cubo | 0012 |
| 14 | análise (pré-requisito da base) | `Metodologia/04_analises/04.02_qualidade_registro/cobertura_cid_sia.py` | `python -m src.analises.cobertura_cid_sia` | Gráficos 3 e 4, Tabela 7; referência do extrator por procedimento | (anterior aos planos numerados) |
| 15 | base analítica | `Metodologia/01_extracao/extract_sia_procedimento.py` | `python -m src.extract_sia_procedimento --workers 2` | definição ampliada (cubo, pacientes APAC) | 0007 (pela docstring; commit sem número de plano) |
| 16 | base analítica | `Metodologia/02_tratamento/lista_procedimentos_glaucoma.py` | `python -m src.lista_procedimentos_glaucoma` | Quadro 3; definição de caso (lida por comum/procedimentos_glaucoma.py);  | 0007 (pela docstring; commit sem número de plano) |
| 17 | base analítica | `Metodologia/02_tratamento/apac_glaucoma_laudos.py` | `python -m src.apac_glaucoma_laudos --workers 3` | 04.09 e 04.11 (conferência com o laudo) | 0008 |
| 18 | base analítica | `Metodologia/02_tratamento/conferir_idade_sih.py` | `python -m src.conferir_idade_sih --workers 4` | cubo (idade do SIH corrigida) | 0009 |
| 19 | base analítica | `Metodologia/03_base_analitica/build_populacao_idade.py` | `python -m src.build_populacao_idade` | denominadores de todas as taxas (Gráficos 11–17, Figuras 3–5, Tabelas 11 a 13 e 15) | 0007 (pela docstring; commit sem número de plano) |
| 20 | base analítica | `Metodologia/03_base_analitica/build_glaucoma_cubo.py` | `python -m src.build_glaucoma_cubo` | todas as análises de registros | 0011 |
| 21 | análise | `Metodologia/04_analises/04.02_qualidade_registro/cobertura_por_instrumento.py` | `python -m src.analises.cobertura_por_instrumento` | Tabela 7 | 0009 |
| 22 | análise | `Metodologia/04_analises/04.02_qualidade_registro/qualidade_registro.py` | `python -m src.analises.qualidade_registro` | Gráfico 1; Gráfico 2; Gráfico 3; Gráfico 4; Gráfico 6; Gráfico 7; Gráfico 8 | 0011 |
| 23 | análise | `Metodologia/04_analises/04.03_serie_crua/serie_crua.py` | `python -m src.analises.serie_crua` | Gráfico 9; Gráfico 10 | 0011 |
| 24 | análise | `Metodologia/04_analises/04.04_taxas_idade/taxas_idade.py` | `python -m src.analises.taxas_idade` | Gráfico 11; Gráfico 12 | 0011 |
| 25 | análise | `Metodologia/04_analises/04.04_taxas_idade/projecao_ibge_60mais.py` | `python -m src.analises.projecao_ibge_60mais` | Tabela 3 | 0008 |
| 26 | análise | `Metodologia/04_analises/04.05_validade/validade.py` | `python -m src.analises.validade` | Gráfico 13; Tabela 14; Tabela 14 (referências); Texto (7.12): internações com cirurgia da Tabela 14 | 0008 |
| 27 | análise | `Metodologia/04_analises/04.06_desigualdade/desigualdade_territorial.py` | `python -m src.analises.desigualdade_territorial` | Figura 3; Gráfico 16; Figura 4 | 0009 |
| 28 | análise | `Metodologia/04_analises/04.07_choque_2020/choque_2020.py` | `python -m src.analises.choque_2020` | Gráfico 18; Gráfico 19 | 0007 (pela docstring; commit sem número de plano) |
| 29 | análise | `Metodologia/04_analises/04.09_atendimentos_esperados/conferir_sakata.py` | `python -m src.analises.conferir_sakata` | (insumo de outra etapa; texto) | 0011 |
| 30 | análise | `Metodologia/04_analises/04.09_atendimentos_esperados/atendimentos_esperados.py` | `python -m src.analises.atendimentos_esperados` | Tabela 9; Tabela 13 (coluna % esp.); Tabela 15; Gráfico 20 | 0015 |
| 31 | análise | `Metodologia/04_analises/04.10_projecao_demanda/projecao_demanda.py` | `python -m src.analises.projecao_demanda` | Tabela 16; Gráfico 21; Gráfico 23 | 0015 |
| 32 | análise | `Metodologia/04_analises/04.10_projecao_demanda/validacao_projecao.py` | `python -m src.analises.validacao_projecao` | Tabela 17; Gráfico 22 | 0015 |
| 33 | análise | `Metodologia/04_analises/04.11_pacientes_macrorregiao/pacientes_macrorregiao.py` | `python -m src.analises.pacientes_macrorregiao` | Figura 5; Gráfico 17 | 0009 |
| 34 | análise | `Metodologia/04_analises/04.11_pacientes_macrorregiao/investigacao_sc_laudos.py` | `python -m src.analises.investigacao_sc_laudos` | (insumo de outra etapa; texto) | 0009 |
| 35 | análise | `Metodologia/04_analises/04.12_insumos_bym2/insumos_bym2.py` | `python -m src.analises.insumos_bym2` | (insumo de outra etapa; texto) | 0010 |
| 36 | análise | `Metodologia/04_analises/04.13_area_estudo/area_estudo.py` | `python -m src.analises.area_estudo` | Figura 1; Tabela 4 | 0010 |
| 37 | análise | `Metodologia/04_analises/04.06_desigualdade/tabela_macrorregioes_consolidada.py` | `python -m src.analises.tabela_macrorregioes_consolidada` | Tabela 13 | 0011 |
| 38 | análise | `Metodologia/04_analises/04.14_fluxo_selecao/fluxo_selecao.py` | `python -m src.analises.fluxo_selecao` | Tabela 5; Figura 2 | 0010 |
| 39 | análise | `Metodologia/04_analises/04.08_definicao_caso/comparacao_definicoes.py` | `python -m src.analises.comparacao_definicoes` | Tabela 8; Gráfico 5 | 0011 |
| 40 | análise | `Metodologia/04_analises/04.15_validacao_pacientes/validacao_pacientes.py` | `python -m src.analises.validacao_pacientes --workers 4` | Tabela 18 | 0010 |
| 41 | análise | `Metodologia/04_analises/04.16_deslocamento/deslocamento.py` | `python -m src.analises.deslocamento --reler` | Figura 6; Tabela 19; Gráfico 24 | 0010 |
| 42 | análise | `Metodologia/04_analises/04.17_modelo_espacial/modelo_espacial.py` | `python -m src.analises.modelo_espacial` | Figura 7 | 0013 |
| 43 | análise | `Metodologia/04_analises/04.17_modelo_espacial/bym2.R` | `Rscript bym2.R (chamado por src.analises.modelo_espacial; não rodar à mão)` | Tabela 20; Tabela 21; Tabela 21 (tipo IV); Tabela 22 | 0010 |
| 44 | análise | `Metodologia/04_analises/04.17_modelo_espacial/modelo_espacial_posthoc.py` | `python -m src.analises.modelo_espacial_posthoc` | Gráfico 25 | 0013 |
| 45 | análise | `Metodologia/04_analises/04.17_modelo_espacial/bym2_posthoc.R` | `Rscript bym2_posthoc.R (chamado por src.analises.modelo_espacial_posthoc; reutiliza funções do bym2.R)` | Tabela 21 (linhas post hoc); Tabela 22 (tipo IV e estabilidade) | 0013 |
| 46 | análise | `Metodologia/04_analises/04.17_modelo_espacial/conferencia_externa_posthoc.py` | `python -m src.analises.conferencia_externa_posthoc` | (insumo de outra etapa; texto) | 0013 |
| 47 | análise | `Metodologia/04_analises/04.18_teste_sexo_codigo/teste_sexo_codigo.py` | `python -m src.analises.teste_sexo_codigo` | Tabela 10; Gráfico 14 | 0012 |
| 48 | análise | `Metodologia/04_analises/04.19_oferta_cnes/oferta_cnes.py` | `python -m src.analises.oferta_cnes --reler` | Figura 8; Tabela 23; Gráfico 26; Texto (oferta CNES): correlações de Spearman | 0012 |
| 49 | base analítica (catálogo) | `Metodologia/03_base_analitica/quadro_fontes.py` | `python -m src.quadro_fontes` | Quadro 1 | 0014 |
| 50 | base analítica (catálogo) | `Metodologia/03_base_analitica/dicionario_base_analitica.py` | `python -m src.dicionario_base_analitica` | Quadro 4; Tabela 24 | 0009 |
| 51 | orquestração | `Metodologia/03_base_analitica/rodar_tudo.py` | `python -m src.rodar_tudo  (B1 a C2; não roda a 04.17 post hoc, a conferência TabNet nem a rastreabilidade)` | todas | 0014 |
| 52 | rastreabilidade | `Metodologia/comum/rastreabilidade.py` | `python -m src.common.rastreabilidade <dissertacao.docx>` | todas (mapa número → arquivo) | 0016 |
| 53 | rastreabilidade | `Metodologia/04_analises/conferir_figuras_dissertacao.py` | `python Metodologia/04_analises/conferir_figuras_dissertacao.py <dissertacao.docx> [--pngs <pasta>]` | todas as 34 imagens | 0016 |
| 54 | rastreabilidade | `Metodologia/comum/conferencia_dissertacao.py` | `python -m src.common.conferencia_dissertacao <dissertacao.docx> [--saida <csv>]` | todas as tabelas e quadros com saída de código; texto de 6.4, 6.9, 7.2, 7.3, 7.10 (parágrafos da seção descritiva), 7.12 a 7.18, 8.3, 8.4, Conclusão, Resumo e Abstract | 0018 |
| 55 | análise | `Metodologia/04_analises/04.20_descritiva_distribuicao/descritiva_distribuicao.py` | `python -m src.analises.descritiva_distribuicao [--docx <dissertacao.docx>]` | Tabelas 11 e 12; Gráfico 15; texto da 7.10 (superdispersão) | 0022 |
