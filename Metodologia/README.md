# Metodologia — glaucoma no SUS, Região Sul

Ponto único do projeto do mestrado. Cada etapa do método tem uma pasta numerada, na ordem em que acontece, com um `README.md` que diz **o que foi feito, como, com quais ferramentas, em qual ambiente e por quê**. Código, documentação e resultados de uma etapa ficam na pasta dela.

**Regra:** tudo novo entra aqui, na etapa a que pertence, e o `README.md` da etapa é atualizado. Não criar arquivos soltos fora desta árvore. Cada passo também vai para o [`CHANGELOG.md`](CHANGELOG.md).

> Escopo desde 2026-11-29 ([plano 0006](00_planejamento/planos/0006_foco_glaucoma_doutorado.md)): o mestrado trata **só de glaucoma** (DataSUS, características dos registros, macrorregiões, municípios, população do IBGE, com localização). Ozônio, UV, temperatura e clima foram para [`../doutorado/`](../doutorado/README.md), que continua executável.

## Etapas

| Etapa | O que é | Principais itens |
|---|---|---|
| [`00_planejamento/`](00_planejamento/README.md) | Pergunta, plano de pesquisa, decisões, planos de trabalho, dúvidas | `PLANO_GERAL.md`, `planos/`, `tasks.md` |
| [`01_extracao/`](01_extracao/README.md) | Obter os dados das fontes oficiais, sem alterar | `extract_sus.py`, `extract_populacao_ibge.py`, `bruto/` |
| [`02_tratamento/`](02_tratamento/README.md) | Auditar, filtrar, harmonizar, exportar | `auditar_sus.py`, `sus_glaucoma_csv.py` |
| [`03_base_analitica/`](03_base_analitica/README.md) | Bases prontas para análise (Parquet) e o catálogo de dados | `build_glaucoma_cubo.py`, `catalogo_dados/` |
| [`04_analises/`](04_analises/README.md) | Uma subpasta numerada por análise, com script, relatório e README | `04.01_janela_dados/` |
| [`05_explorer/`](05_explorer/README.md) | Painel React: ponto único de consulta dos dados e das análises | app Vite |
| [`comum/`](comum/README.md) | Código e tabelas usados por várias etapas | `config.py`, `municipios.py`, `regioes_saude.py`, `data/` |

**Leia primeiro:** [`detalhamento.md`](detalhamento.md), a descrição técnica de cada etapa (entrada, processamento, saída, conferência, estado), atualizada a cada checkpoint.

Também aqui: [`HOW_TO_RUN.md`](HOW_TO_RUN.md) (todo comando, flag e padrão), [`CHANGELOG.md`](CHANGELOG.md) (histórico de tudo o que foi feito), `serve_docs.py` (serve esta pasta como site local) e `mapa_migracao.json` (de onde veio cada arquivo na reorganização de 2026-11-29).

## Fluxo

```
fontes oficiais ──01──► bruto/ (H:, imutável) ──01──► raw/sus, raw/ibge_populacao (filtrado: só glaucoma, só Sul)
                                                    │
                                          02 auditoria, harmonização, exportação CSV
                                                    │
                                          03 bases Parquet (cubo de glaucoma, população por município)
                                                    │
                                   04 análises ◄────┴────► 05 Explorer (mapas, filtros, análises)
```

## Ambiente e ferramentas

| Item | Versão / valor |
|---|---|
| Sistema | Windows 11; comandos em Git Bash ou PowerShell |
| Python | 3.11.9, um único ambiente Pipenv na raiz do repositório (`Pipfile`) |
| Bibliotecas principais | `pysus` 2.6.5 e `pyreaddbc` (DataSUS), `pandas`, `numpy`, `pyarrow` ≥ 25 (Parquet), `geopandas` (malhas), `requests`, `python-dotenv`, `statsmodels`, `scipy`, `plotly`/`matplotlib` |
| Node | 22 (Explorer: React 18, Vite 5, d3 7, hyparquet, topojson-client) |
| Configuração | `.env` na raiz: `DATA_ROOT_DIR` (onde ficam os dados), `MAX_CPU_THREADS`, `MIN_FREE_MEMORY_GB`. Glaucoma e IBGE não precisam de credencial |
| Execução | sempre da raiz, como módulo: `PYTHONIOENCODING=utf-8 pipenv run python -m src.<modulo>` |

### Por que `python -m src.<modulo>` se o código está aqui?

O Python não importa pastas que começam com número (`01_extracao`). O pacote [`src/`](../src/__init__.py) na raiz é só uma camada de apelidos que aponta para estas pastas (e para as do doutorado). Por isso os comandos não mudaram com a reorganização. Regras: nenhum código em `src/`; nome de módulo único entre as etapas.

| Apelido | Pasta real |
|---|---|
| `src.<modulo>` | `01_extracao/`, `02_tratamento/`, `03_base_analitica/` (e as mesmas do doutorado, mais `05_visualizacao/`) |
| `src.common.<modulo>` | `comum/` (e `doutorado/Metodologia/comum/`) |
| `src.bruto.<modulo>` | `01_extracao/bruto/` (e a do doutorado) |
| `src.analises.<modulo>` | cada subpasta de `04_analises/` (e a do doutorado) |

## Onde estão os dados

Os dados **não ficam no repositório** e não foram movidos na reorganização. A raiz é `DATA_ROOT_DIR` do `.env`, hoje `<DATA_ROOT_DIR>`.

| Caminho (em `DATA_ROOT_DIR`) | Etapa | Conteúdo | Tamanho aprox. |
|---|---|---|---|
| `bruto/datasus/` | 01 | Espelho imutável do FTP do DataSUS (SIH, SIA, CNES, SIGTAP) para RS, SC e PR, com `manifest.jsonl` (URL, SHA-256, registros no DBF) | 104 GB |
| `bruto/ibge/` | 01 | Respostas do SIDRA (população) e malhas municipais, imutáveis | 0,5 GB |
| `bruto/tabnet/` | 01 | Respostas HTML do TabNet usadas como referência externa (CNES, oftalmologistas por UF), com `manifest.jsonl` (plano 0012) | < 1 MB |
| `bruto/literatura/` | 01 | PDFs de referência fornecidos pelo pesquisador, byte a byte, com `manifest.jsonl` (SHA-256, origem, referência); `src.bruto.literatura` (plano 0011) | < 1 MB |
| `bruto/_auditoria/` | 01 | Inventário de todas as bases brutas | — |
| `raw/sus/` | 01 | Glaucoma filtrado: `sih_sia_glaucoma_detalhado.csv`, `..._agregado.csv`, shards Parquet por competência e `manifest.json` | 0,4 GB |
| `raw/ibge_populacao/` | 01 | População anual por município, um CSV por UF | 1 MB |
| `raw/ibge_malhas/`, `processed/malhas_ibge/` | 01/05 | Malhas municipais (GeoJSON) usadas nos mapas | — |
| `sus_glaucoma_csv/` | 02 | Exportação CSV legível de todos os tipos do bruto (incompleta, ver 02) | — |
| `processed/glaucoma_cubo*.parquet`, `glaucoma_pop_mun.parquet` | 03 | Bases do Explorer | — |
| `processed/janela_dados_cache.json`, `relatorio_janela_dados.html` | 04 | Análise 04.01 | — |
| `_backup_sus_2026-11-07/` | 02 | Cópia do extrator SUS antes da correção dos zeros falsos (plano 0003) | — |
| `_pysus_cache*`, `_tmp_sus_glaucoma_csv/` | — | Cache e temporários; podem ser apagados | — |

O que é do doutorado (`bruto/{nasa,era5,cds,power,temis,woudc,inmet,sbuv}`, `raw/{nasa_*,inmet,indices_climaticos}`, `processed/{ozonio_*,serie_*,power_*,master_dataset_*}`) está listado em [`../doutorado/Metodologia/README.md`](../doutorado/Metodologia/README.md).

## Estado (2026-11-29)

- Extração e tratamento do glaucoma: feitos (SIH RD + SIA PA, 2010–2026-08, 2.828.128 registros após a correção dos zeros falsos do plano 0003; 2.828.353 desde o plano 0010, 2.828.135 até 2026-08; 2.860.004 desde o plano 0016, com o SIA republicado, 2.828.796 até 2026-08).
- Nova base analítica só de glaucoma (município × mês e macrorregião × mês): **adiada por decisão do usuário**. O dataset central antigo (`master_dataset_*`) é do doutorado e está desatualizado em relação ao SUS corrigido (2,18 M casos contra 2,82 M).
- Explorer: ainda tem as abas de exposição; vira só glaucoma na fase 3 do plano 0006.
- Pergunta de pesquisa: provisória (ver [`00_planejamento/README.md`](00_planejamento/README.md)).
