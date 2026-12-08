# comum — código e tabelas usados por várias etapas

Apelido de import: `src.common.<modulo>` (procura aqui e em `doutorado/Metodologia/comum/`).

| Arquivo | Função |
|---|---|
| `config.py` | Lê o `.env` da raiz; define `DATA_ROOT_DIR`, `DATA_RAW_DIR`, `DATA_PROCESSED_DIR`, os diretórios de cada fonte, o período do estudo, as UFs do Sul e os caminhos da estrutura (`METODOLOGIA_DIR`, `DOUTORADO_DIR`, `COMUM_DATA_DIR`, `GEOJSONS_DIR`, `CHANGELOG_PATH`, `PLANOS_DIR`). Também redireciona o cache do `pysus` para `DATA_ROOT_DIR`. **Caminhos novos entram aqui**, não como `Path(__file__).parents[n]` espalhados |
| `municipios.py` | Carrega `data/municipios_sul.csv` (1.191 municípios: código IBGE, nome, UF, lat/lon) |
| `regioes_saude.py` | Município → região e macrorregião de saúde, de `data/regioes_saude_sul.csv` (fonte: FTP do DataSUS) |
| `manifest.py` | Leitura e gravação dos manifestos incrementais dos extratores |
| `resource_guard.py` | Baixa a prioridade do processo e espera RAM livre (`MIN_FREE_MEMORY_GB`) antes de baixar mais |
| `estilo_graficos.py` | Padrão gráfico do orientador para matplotlib (skill `dissertacao-univille-ppgsma`): `aplicar_estilo()`, cores `VERMELHO`/`AZUL` (+ extensão `CORES`, `COR_UF`), `CMAP_PCT` (branco → vermelho, para mapas de calor de %), `formatar_eixo_milhar`, `formatar_eixo_pct`, `media_movel` (sem artefato de borda), `serie_com_tendencia` (bruto fino + média móvel + tendência tracejada), `salvar`. O Explorer usa as mesmas cores (`05_explorer/src/lib/palette.js`) |
| `taxas_glaucoma.py` | Funções das análises de taxa: `registros_residencia` (cubo municipal só com residência no Sul, com UF e macrorregião; `definicao="ampliada"|"cid"|"procedimento"`, plano 0007), `populacao` (por faixa ou sexo × faixa), `peso_padrao` (Sul 2010), `taxas` (bruta e padronizada direta, SOMA/SOMA), `observado_esperado` (padronização indireta, IC 95% de Byar), `malha_macros` (malhas IBGE dissolvidas em 19 macrorregiões e 3 estados), `GRUPOS_CID` |
| `procedimentos_glaucoma.py` | Plano 0007: os 28 procedimentos SIGTAP da definição de caso ampliada (`PROCEDIMENTOS`), instrumentos que entram (BPA-I e APAC), leitura da decisão da revisão clínica (`decisoes`, `procedimentos_definicao`: incluídos e se a definição é provisória) |
| `populacao_ibge.py` | `populacao_total()`: população por município × ano do SIDRA com 2023 interpolado (média de 2022 e 2024, coluna `origem`) |
| `cartografia.py` | Elementos cartográficos dos mapas da dissertação (plano 0009). Funções: `projetar` (SIRGAS 2000 / Brazil Polyconic, EPSG:5880), `escala` (gráfica, medida em metros), `norte`, `nota_figura`/`elementos` (SRC e fonte: IBGE, malha municipal 2022), `mapa_valores` e `painel_duplo` (coropléticos para 15 cm), `barra_cor`, `texto_classes` (como as classes foram definidas) |
| `rastreabilidade.py` | Matriz figura/tabela da dissertação → script → comando → saída → commit, mais as versões dos pacotes do `Pipfile.lock` → `04_analises/rastreabilidade_dissertacao.csv` (`python -m src.common.rastreabilidade`; plano 0009; numeração da v9 e saídas fora de `04_analises/` desde o plano 0011) |
| `conferencia_v9.py` | Lê a dissertação v9 (cópia do .docx, só leitura) e confere os números das Tabelas 5, 8, 10, 12–19, das seções 7.14–7.18 e do Resumo contra as saídas, com o arredondamento mostrado → `00_planejamento/planos/0011/004_conferencia_v9.csv` (`python -m src.common.conferencia_v9 [docx]`; plano 0011) |
| `pacientes_apac.py` | Pacientes em tratamento por mês (**desfecho principal desde o plano 0008**): APAC distintas por competência com procedimento da definição (`apac_mes`, `pacientes_mes_medio`); unidade comparável entre PR (03.03) e SC (06.04). Regra única para APAC com linhas divergentes na competência: menor idade, depois menor código de município (`conflitos_apac` conta os casos: 0 de idade, 162 de município em 2.121.926) |
| `data/` | Tabelas vendorizadas. São ignoradas pelo `.gitignore` (`*.csv`): adicionar com `git add -f` |
| `geojsons/` | Contornos de RS, SC, PR e do Sul (e Passo Fundo) |

Atualizar uma tabela vendorizada é uma decisão: registrar a fonte e a data no `CHANGELOG.md` e na ficha `03_base_analitica/catalogo_dados/005_dados_auxiliares.md`.
