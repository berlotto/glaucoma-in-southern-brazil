# Glaucoma no Sul do Brasil: código e resultados da dissertação

Este repositório reproduz os resultados da dissertação:

> BERLOTTO JUNIOR, Sérgio Hilton. **Glaucoma no Sul do Brasil: modelagem espaço-temporal dos registros do SUS por macrorregião de saúde e projeção da demanda até 2050.** Dissertação (Mestrado em Saúde e Meio Ambiente) — Programa de Pós-Graduação em Saúde e Meio Ambiente, Universidade da Região de Joinville (UNIVILLE), Joinville, 2026. Orientador: Prof. Dr. Gilmar Sidnei Erzinger.

O que está aqui:
- todo o código que produz um número, uma tabela ou uma figura da dissertação, e só ele;
- os resultados (CSV e PNG), para conferir sem reexecutar;
- os manifestos que provam a procedência dos dados.

Os dados não estão aqui. São públicos e se baixam com os próprios scripts (seção 3).

O desfecho do estudo são **registros de atendimento do SUS e pacientes em tratamento**, não incidência nem prevalência de glaucoma.

## 1. Conteúdo

| Pasta ou arquivo | O que tem |
|---|---|
| `Metodologia/01_extracao/` | Extração: espelho imutável do DATASUS e do IBGE (`bruto/`) e camada filtrada de glaucoma |
| `Metodologia/02_tratamento/` | Auditoria, laudos APAC, correção da idade do SIH, lista de procedimentos |
| `Metodologia/03_base_analitica/` | População por faixa, cubo de glaucoma, catálogo de dados (`catalogo_dados/`: quadro de fontes, dicionário), orquestrador `rodar_tudo.py` |
| `Metodologia/04_analises/04.02_*` a `04.20_*` | Uma pasta por análise: script, README, tabelas (`tab_*.csv`) e figuras (`fig_*.png`) |
| `Metodologia/04_analises/rastreabilidade_dissertacao.csv` | Cada Tabela, Gráfico, Figura e Quadro da dissertação → script → comando → arquivo → SHA-256 |
| `Metodologia/04_analises/conferir_figuras_dissertacao.py` | Confere, pelo SHA-256, se cada imagem do .docx é o PNG atual sob o número certo |
| `Metodologia/comum/conferencia_dissertacao.py` | Confere os números do .docx (todas as tabelas e quadros com saída de código; texto de 6.4, 6.9, 7.2, 7.3, 7.10 (parágrafos da seção descritiva), 7.12 a 7.18, 8.3, 8.4, Conclusão, Resumo e Abstract) contra as saídas, item a item |
| `Metodologia/comum/` | Módulos comuns e tabelas de referência (`data/`: municípios e município → macrorregião de saúde do DATASUS) |
| `Metodologia/00_planejamento/planos/` | Regras de decisão pré-registradas e desvios do modelo espacial (`0010/008_*`), especificação do post hoc (`0013/000_especificacao.md`) e arquivos lidos ou gravados por passos do pipeline (`0003/`, `0007/`, `0009/`) |
| `Metodologia/detalhamento.md` | Referência técnica do método: cada etapa, números de referência, limitações |
| `procedencia/` | Manifestos do bruto (`bruto/<fonte>/manifest.jsonl`: URL, data, tamanho, SHA-256, registros) e da camada filtrada (`raw/sus/manifest.json`) |
| `src/` | Só um pacote de apelidos: `python -m src.<nome>` encontra o código nas pastas numeradas |
| `MAPA_PIPELINE.md`, `MAPA_PIPELINE.csv` | Os 55 passos, na ordem, com comando, entradas, saídas e o que alimentam na dissertação |
| `DIFERENCAS.md` | O que difere do repositório de trabalho de onde esta cópia foi tirada |
| `ambiente_R/` | Versões do R e do INLA e instalação |

## 2. Instalação

**Sistema:** Windows 11 64 bits (é onde tudo foi rodado). O código usa `pathlib`, mas o R/INLA e alguns caminhos padrão foram testados só no Windows.

**Python 3.11** com [pipenv](https://pipenv.pypa.io/). O ambiente vem do `Pipfile.lock`, com as versões exatas:

```bash
pipenv sync
```

O lock inclui também pacotes do projeto de doutorado (xarray, earthaccess, cdsapi etc.) que estes scripts não usam. Ele foi mantido inteiro para o ambiente ser o mesmo da rodada testada.

**R 4.5.3 com INLA 25.10.19:** ver `ambiente_R/README.md`. Só a análise 04.17 usa o R.

**`pdftotext`** (poppler): só para `conferir_sakata`, que confere a tabela de prevalência contra o PDF do artigo.

**Variáveis de ambiente:** copie `.env.example` para `.env` e preencha. Só `DATA_ROOT_DIR` é obrigatória: é a pasta onde ficam os dados baixados, as bases intermediárias e os temporários. Deixe-a fora do disco do sistema.

## 3. Dados

Todas as fontes são públicas. O endereço exato e a data de acesso de cada uma estão em `Metodologia/03_base_analitica/catalogo_dados/quadro_fontes.csv` (Quadro 1 da dissertação).

| Fonte | Endereço | Comando |
|---|---|---|
| SIH/SUS (RD), SIA/SUS (PA, AM), CNES (PF, HB), SIGTAP | `ftp://ftp.datasus.gov.br/dissemin/publicos/` (SIHSUS/200801_, SIASUS/200801_, CNES/200508_) e `ftp://ftp2.datasus.gov.br/pub/sistemas/tup/downloads/` | `python -m src.bruto.datasus` |
| Base territorial do DATASUS (município → região → macrorregião de saúde) | `ftp://ftp.datasus.gov.br/territorio/tabelas/` | `python -m src.bruto.base_territorial --conferir` |
| IBGE: estimativas, Censos 2010 e 2022, malhas v3 (2022), projeções (revisão 2024) | `https://apisidra.ibge.gov.br/`, `https://servicodados.ibge.gov.br/api/v3/malhas/`, FTP de projeções | `python -m src.bruto.ibge` |
| TabNet CNES e SIA (conferências externas) | `http://tabnet.datasus.gov.br/` | `python -m src.analises.oferta_cnes --baixar-tabnet`; `python -m src.analises.conferencia_externa_posthoc --baixar` |
| Sakata et al. (2007), tabela 3 | PDF do artigo (Invest. Ophthalmol. Vis. Sci.) | `python -m src.bruto.literatura --arquivo <pdf> --id sakata_2007_iovs ...` |

**Como conferir o que foi baixado:** cada arquivo é guardado byte a byte, como publicado, em `DATA_ROOT_DIR/bruto/<fonte>/`, só leitura, e ganha uma linha no `manifest.jsonl` com SHA-256 e número de registros. Para saber se o seu download é o mesmo usado na dissertação, compare o SHA-256 com os manifestos de `procedencia/`. O DATASUS republica arquivos de vez em quando; um arquivo republicado tem outro SHA-256 e entra no manifesto com versão maior, guardado em `_republicados/<data>/` sem apagar o original. Os scripts leem sempre a versão vigente (campo `arquivo` do manifesto). A dissertação usa o SIA de 2025-10 a 2026-08 republicado em 2026-11 e baixado em 2026-12-06 (versão 2 no manifesto de `procedencia/`).

**Volume:**
- espelho completo do DATASUS para RS, SC e PR: ~112 GB nas versões vigentes, ~123 GB com as versões republicadas guardadas;
- o que a dissertação usa: ~48 GB (PA 2010–2026: 41,3 GB; AM: 3,6 GB; RD: 2,7 GB; CNES PF/HB de dezembro, 2016–2025: 0,4 GB; SIGTAP: 0,4 GB);
- IBGE: 0,5 GB.

`python -m src.bruto.datasus --sistema SIH SIA CNES SIGTAP` baixa tudo o que falta desses sistemas.

**Limite de portabilidade:** o `manifest.json` da camada filtrada (`procedencia/raw/sus/manifest.json`) grava o caminho absoluto de cada shard na máquina onde a extração foi feita, e a validação V2 do `rodar_tudo` confere que esse arquivo existe. Numa extração nova, o manifesto novo terá os caminhos da sua máquina. O de `procedencia/` serve para conferir competências, registros lidos e registros no FTP, não para ser reutilizado.

## 4. Ordem de execução

A ordem completa, com comandos, entradas e saídas, está em `MAPA_PIPELINE.md`. Os comandos rodam na raiz desta pasta: `pipenv run python -m src.<nome>`; no Windows, com `PYTHONIOENCODING=utf-8`.

1. **Extração:**
   - `src.bruto.datasus`, `src.bruto.ibge`, `src.bruto.base_territorial --conferir` e `src.bruto.literatura`;
   - depois a camada filtrada: `src.extract_sus --start-ano 2010 --end-ano 2026` e `src.extract_populacao_ibge`.
2. **Preparação de dois insumos** (não há script para isso; ver as notas a seguir):
   1. copie `bruto/ibge/malhas/municipios_PR.geojson`, `municipios_SC.geojson` e `municipios_RS.geojson` para `DATA_ROOT_DIR/processed/malhas_ibge/41_municipio.geojson`, `42_municipio.geojson` e `43_municipio.geojson`;
   2. na primeira construção, providencie `DATA_ROOT_DIR/processed/glaucoma_cubo_meta.json` (ver a nota sobre o ciclo).
3. **Validação e auditoria:** `src.rodar_tudo --de V1 --ate V2 [--sha256]` e `src.auditar_sus --amostra 0`.
4. **Base e análises:**
   ```bash
   python -m src.rodar_tudo --de B1 --ate B1
   python -m src.rodar_tudo --de A02a --ate A02a
   python -m src.rodar_tudo --de B2 --ate B7
   python -m src.rodar_tudo --de A02b --ate C2
   python -m src.analises.modelo_espacial_posthoc
   python -m src.analises.conferencia_externa_posthoc
   ```
5. **Conferência de uma versão da dissertação (.docx só leitura):**
   ```bash
   python Metodologia/04_analises/conferir_figuras_dissertacao.py <dissertacao.docx>   # figuras, pelo SHA-256
   python -m src.common.conferencia_dissertacao <dissertacao.docx> --saida <csv>     # números, item a item
   ```
   As duas saem com código 1 se algo divergir. Ambas acham cada elemento pelo `rastreabilidade_dissertacao.csv`. A de números grava, para cada item, o valor no .docx, o valor na saída, o arquivo e a situação; ela precisa do `DATA_ROOT_DIR` construído, porque a Tabela 9 e alguns totais do texto são recalculados do arquivo de procedimentos (`raw/sus/sia_glaucoma_procedimento.parquet`) e da varredura do CID no PA (`processed/sia_cobertura_cid.parquet`). Uma das saídas que ela lê não é regerada pelo pipeline: `04.04_taxas_idade/_definicao_cid/tab6_taxas_uf_ano.csv`, a taxa do Paraná em 2022 só por diagnóstico, guardada de uma versão anterior da definição de caso.

Cada script tem conferências contra referências independentes e sai com código 1 se uma falhar. O `rodar_tudo` para na primeira falha. A única falha conhecida e aceita é a da 04.11, conferência 3: laudo AM de Santa Catarina, por APAC sem laudo. Ela está documentada no README da análise e só é tolerada com a assinatura exata.

### Duas dependências que o `rodar_tudo` não resolve sozinho

- **O ciclo B2 ↔ A02a ↔ cubo.**
  - O extrator por procedimento (B2) exige a varredura do CID no SIA (A02a) como referência.
  - A A02a lê do metadado do cubo (`glaucoma_cubo_meta.json`, campo `proc_nome`) os nomes SIGTAP dos procedimentos.
  - O cubo (B7) exige a saída do B2.

  No repositório de trabalho, isso nunca apareceu porque `processed/` já existia. Numa construção do zero, o `glaucoma_cubo_meta.json` precisa existir antes da A02a. Na reprodução descrita na seção 5, ele foi copiado da base existente e conferido no fim: o regenerado tem os mesmos `proc_nome`. Sem essa base, a saída é rodar o cubo uma vez sem a definição por procedimento, o que o código atual não permite: é uma limitação registrada.
- **O cache de malhas.** `processed/malhas_ibge/` era gravado pelo painel interativo do repositório de trabalho, que não está nesta cópia. O conteúdo é idêntico, byte a byte, às malhas do bruto (passo 2 acima).

## 5. Tempo, disco e reprodução

A versão publicada (commit `14b6e70`) foi reproduzida de 2026-12-07 23:36 a 2026-12-08 04:52 a partir de um clone deste repositório, num computador com Windows 11, com ambiente próprio (`pipenv sync` do `Pipfile.lock`, Python 3.11.9) e R 4.5.3 com INLA 25.10.19.

**Ponto de partida:** o bruto já baixado, lido sem alteração; a camada filtrada do SUS (`raw/sus/_shards/` e `manifest.json`); a população do IBGE (`raw/ibge_populacao/`); as malhas e o `glaucoma_cubo_meta.json` da seção 4. O download não foi refeito nem cronometrado; o volume está na seção 3.

| Passo | Código de saída | Duração |
|---|---|---|
| V1–V2 (`--sha256`): 1.860 arquivos dos manifestos conferidos | 0 | 8 min |
| `auditar_sus --amostra 0` | 1 (ver abaixo) | 2 min |
| B1 | 0 | 1 min |
| A02a (varredura do CID no SIA, 613 partes) | 0 | 135 min |
| B2–B7 | 0 | 140 min |
| A02b–C2 | 0 | 22 min |
| `modelo_espacial_posthoc` e `conferencia_externa_posthoc` | 0 | 4 min |

- **Tempo total:** 5 h 16 min, quase todo na A02a e no B2, que leem os arquivos PA do SIA.
- **Disco:** 529 MB gravados no `DATA_ROOT_DIR` da rodada, além do bruto; 1,0 GB do ambiente Python.
- **`auditar_sus`:** o código 1 vem só de duas falhas de plausibilidade conhecidas no SIA de Santa Catarina, 2013-06 (26 casos) e 2014-02 (65 casos), que também aparecem no repositório de trabalho.

**Resultado, comparado ao repositório de trabalho:**
- **171 arquivos de resultado determinísticos idênticos,** valor a valor: CSV célula a célula, PNG pelo SHA-256 e textos.
- **Duas classes de saída variam entre execuções, como descrito na seção 6:**
  - os 34 arquivos do modelo espacial (04.17): as decisões e a classificação são iguais (0 de 2.421 células de decisão diferentes), mas 2.371 de 10.718 células numéricas diferem já na 3ª casa decimal, e algumas na 2ª;
  - a posição dos rótulos do Gráfico 19 (`04.07/fig13b`; Gráfico 18 até a v11.10 sem a seção descritiva).
- **Conferência das figuras da dissertação contra os PNG da rodada:** 31 de 33 iguais pelo SHA-256. As duas diferentes são as das classes acima: o Gráfico 18 e a Figura 7 (mapa da 04.17).
- **Dados originais intactos:** os 77.467 arquivos de `bruto/`, `raw/` e `processed/` do `DATA_ROOT_DIR` de trabalho tinham o mesmo tamanho e a mesma data de modificação antes e depois da rodada. Nenhum foi alterado, apagado ou criado.

## 6. O que é determinístico

- **Extração e base:** determinísticas. Os mesmos arquivos do bruto dão os mesmos CSV e Parquet.
- **Análises 04.02 a 04.16, 04.18 a 04.20 e catálogo:** determinísticas. Reamostragens (bootstrap em blocos da 04.10, permutações) usam semente fixa.
- **Modelo espacial (04.17, R/INLA):** **não** é determinístico entre rodadas.
  - O ajuste muda pouco entre rodadas em parte dos modelos. No modelo aditivo, os hiperparâmetros variam até 0,3% e o WAIC difere na 3ª casa decimal; no modelo por região de saúde, até 5,7%; no modelo com interação do tipo IV, ajuste e amostras são idênticos (medido no repositório de trabalho, plano 0020).
  - Com a semente fixa, essa mudança do ajuste se propaga às quantidades calculadas das 1.000 amostras da distribuição posterior, que variam na 2ª ou na 3ª casa. A variação é da ordem do erro de Monte Carlo dessa amostragem. Por exemplo, a probabilidade de a fração do estado ser menor que 0,5 no modelo aditivo foi de 0,705 numa rodada e de 0,691 em outra; o erro de Monte Carlo de uma probabilidade perto de 0,7, com 1.000 amostras, é de cerca de 0,015.
  - As decisões das hipóteses (H0 rejeitada; H1 pela regra pré-registrada no modelo de referência) e a classificação das macrorregiões nos dois modelos principais foram as mesmas em todas as rodadas.
  - A exceção possível é o SC · Vale do Itajaí: no modelo aditivo, a probabilidade de risco relativo maior que 1 é de 0,941, a 1,2 erro de Monte Carlo do limiar de 0,95, e a classe dele pode mudar entre rodadas.
  - Nas sensibilidades, há outras áreas perto do limiar. Numa rodada de teste, a SC · Foz do Rio Itajaí passou a elevada na sensibilidade s4b (0,951 contra 0,946 nesta cópia). Nenhuma delas pode entrar ou sair da lista das 9 macrorregiões com a mesma classe nos dois modelos e em todas as sensibilidades, e nenhuma dessas 9 está perto do limiar.
- **Posição dos rótulos do Gráfico 19 (`04.07/fig13b`; 18 até a v11.10 sem a seção descritiva):** varia entre rodadas; os rótulos são posicionados pelo `adjustText`. As tabelas da 04.07, de onde vêm os valores do gráfico, são idênticas.
  - Os CSV e as figuras da 04.17 nesta cópia são os da rodada citada na dissertação.

## 7. Origem

- **Repositório de trabalho:** esta cópia foi tirada do `masters-thesis` (privado), commit `7de1019cf9b5f2960fada37e7fb7a9035e7078c6` (2026-12-08, plano 0021: redação da variação do modelo espacial entre rodadas; plano 0020: resultado da reprodução da versão publicada; plano 0019: conferidor de números da dissertação incluído e descrição de `area` no dicionário alinhada ao Quadro 4). A versão publicada em `14b6e70` foi tirada do commit `2ce7452516e15827f879c6dc98187b612ed2a4cb` (plano 0018).
- **Hashes de commit nos documentos:** são desse repositório, onde está o histórico completo (planos, registro de mudanças, versões anteriores das figuras).
- **Diferenças em relação à origem:** `DIFERENCAS.md`.
- **Licença:** ainda não definida. O repositório, o DOI e a licença estão no `CITATION.cff`, marcados como "a preencher pelo pesquisador".
