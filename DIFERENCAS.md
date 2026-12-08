# Diferenças entre esta cópia e o repositório de trabalho

Cópia tirada do repositório de trabalho `masters-thesis` (ver `README.md`, seção "Origem"). Todo arquivo copiado foi comparado byte a byte com o original (310 arquivos). **Não idênticos: 6.** Fora `src/__init__.py`, são todos documentação (Markdown); nenhum arquivo de código, resultado, tabela vendorizada ou manifesto foi alterado.

## Arquivos novos (não existem no repositório de trabalho)

| Arquivo | O que é |
|---|---|
| `README.md` | Descrição, instalação, dados, ordem de execução, tempos, determinismo, origem |
| `MAPA_PIPELINE.md`, `MAPA_PIPELINE.csv` | Mapa do processo (plano 0016, tarefa 2), com caminhos relativos a esta cópia |
| `DIFERENCAS.md` | Este arquivo |
| `CITATION.cff` | Citação; repositório, DOI e licença a preencher pelo pesquisador |
| `.env.example` | Variáveis de ambiente, sem valores |
| `.gitignore` | `.env`, caches do Python e `/data/` |
| `ambiente_R/README.md`, `ambiente_R/sessionInfo.txt` | Especificação do ambiente R |
| `procedencia/` | Manifestos do bruto e da camada filtrada, copiados de `DATA_ROOT_DIR` sem alteração |

## Arquivos copiados e alterados

### `src/__init__.py`

**Código — a única mudança de código esperada.** O pacote apelido `src` deixa de apontar para `doutorado/Metodologia/`: `BASES` fica só com `Metodologia/`. A docstring acompanha. Nenhum import quebrou (varredura 4: 48 de 48 scripts do mapa importam dentro da cópia).

```diff
--- masters-thesis/src/__init__.py
+++ cópia/src/__init__.py
@@ -7,6 +7,8 @@
     src.<modulo>          → Metodologia/{01_extracao,02_tratamento,03_base_analitica}/
-                            doutorado/Metodologia/{01_extracao,02_tratamento,03_base_analitica,05_visualizacao}/
-    src.common.<modulo>   → Metodologia/comum/  e  doutorado/Metodologia/comum/
-    src.bruto.<modulo>    → .../01_extracao/bruto/  (mestrado e doutorado)
-    src.analises.<modulo> → cada subpasta de .../04_analises/  (mestrado e doutorado)
+    src.common.<modulo>   → Metodologia/comum/
+    src.bruto.<modulo>    → Metodologia/01_extracao/bruto/
+    src.analises.<modulo> → cada subpasta de Metodologia/04_analises/
+
+Nesta cópia (versão final da metodologia) só existem as pastas do mestrado; no repositório de trabalho o apelido
+também aponta para `doutorado/Metodologia/`.
 
@@ -19,3 +21,3 @@
 RAIZ = Path(__file__).resolve().parent.parent
-BASES = (RAIZ / "Metodologia", RAIZ / "doutorado" / "Metodologia")
+BASES = (RAIZ / "Metodologia",)  # versão final da metodologia: só o mestrado (plano 0016)
 ETAPAS = ("01_extracao", "02_tratamento", "03_base_analitica", "05_visualizacao")
```

### `Metodologia/04_analises/04.17_modelo_espacial/README.md`

**Documentação.** Uma nota de uma linha logo abaixo do título, dizendo que os hashes de commit citados são do repositório de trabalho `masters-thesis`, onde está o histórico; e, quando havia, o caminho absoluto do disco de dados trocado por `<DATA_ROOT_DIR>`. Nenhum número mudou.

```diff
--- masters-thesis/Metodologia/04_analises/04.17_modelo_espacial/README.md
+++ cópia/Metodologia/04_analises/04.17_modelo_espacial/README.md
@@ -1,2 +1,4 @@
 # 04.17 — Modelo espacial BYM2: primeiro ajuste
+
+> **Nota da cópia (versão final da metodologia):** os hashes de commit citados neste texto são do repositório de trabalho `masters-thesis`, onde está o histórico; esta cópia foi tirada dele (ver `README.md` na raiz).
 
@@ -17,3 +19,3 @@
 
-O Rscript é chamado por `C:\Program Files\R\R-4.5.3\bin\Rscript.exe`, que pode ser trocado pela variável `RSCRIPT`. A pasta `bin` do R é posta no PATH só do subprocesso; os temporários do R vão para `H:\masters-thesis-data\tmp\r_tmp`.
+O Rscript é chamado por `C:\Program Files\R\R-4.5.3\bin\Rscript.exe`, que pode ser trocado pela variável `RSCRIPT`. A pasta `bin` do R é posta no PATH só do subprocesso; os temporários do R vão para `<DATA_ROOT_DIR>\tmp\r_tmp`.
 
```

### `Metodologia/04_analises/04.18_teste_sexo_codigo/README.md`

**Documentação.** Uma nota de uma linha logo abaixo do título, dizendo que os hashes de commit citados são do repositório de trabalho `masters-thesis`, onde está o histórico; e, quando havia, o caminho absoluto do disco de dados trocado por `<DATA_ROOT_DIR>`. Nenhum número mudou.

```diff
--- masters-thesis/Metodologia/04_analises/04.18_teste_sexo_codigo/README.md
+++ cópia/Metodologia/04_analises/04.18_teste_sexo_codigo/README.md
@@ -1,2 +1,4 @@
 # 04.18 — Teste formal da hipótese secundária: razão homem/mulher por código (H40.1 × H40.2)
+
+> **Nota da cópia (versão final da metodologia):** os hashes de commit citados neste texto são do repositório de trabalho `masters-thesis`, onde está o histórico; esta cópia foi tirada dele (ver `README.md` na raiz).
 
```

### `Metodologia/detalhamento.md`

**Documentação.** Uma nota de uma linha logo abaixo do título, dizendo que os hashes de commit citados são do repositório de trabalho `masters-thesis`, onde está o histórico; e, quando havia, o caminho absoluto do disco de dados trocado por `<DATA_ROOT_DIR>`. Nenhum número mudou.

```diff
--- masters-thesis/Metodologia/detalhamento.md
+++ cópia/Metodologia/detalhamento.md
@@ -1,2 +1,4 @@
 # Detalhamento técnico da metodologia
+
+> **Nota da cópia (versão final da metodologia):** os hashes de commit citados neste texto são do repositório de trabalho `masters-thesis`, onde está o histórico; esta cópia foi tirada dele (ver `README.md` na raiz).
 
@@ -30,3 +32,3 @@
 | Node | 22; Explorer em React 18 + Vite 5, `d3` 7, `hyparquet`, `marked` 12.0.2 |
-| Configuração | `.env` na raiz: `DATA_ROOT_DIR` (hoje `H:\masters-thesis-data`), `MAX_CPU_THREADS`, `MIN_FREE_MEMORY_GB`. `Metodologia/05_explorer/.env`: `EXPLORER_DATA_DIR` = `<DATA_ROOT_DIR>\processed` |
+| Configuração | `.env` na raiz: `DATA_ROOT_DIR` (hoje `<DATA_ROOT_DIR>`), `MAX_CPU_THREADS`, `MIN_FREE_MEMORY_GB`. `Metodologia/05_explorer/.env`: `EXPLORER_DATA_DIR` = `<DATA_ROOT_DIR>\processed` |
 | Execução | Sempre da raiz: `PYTHONIOENCODING=utf-8 pipenv run python -m src.<modulo>`. Referência completa de comandos e flags: [`HOW_TO_RUN.md`](HOW_TO_RUN.md) |
```

### `Metodologia/README.md`

**Documentação.** Uma nota de uma linha logo abaixo do título, dizendo que os hashes de commit citados são do repositório de trabalho `masters-thesis`, onde está o histórico; e, quando havia, o caminho absoluto do disco de dados trocado por `<DATA_ROOT_DIR>`. Nenhum número mudou.

```diff
--- masters-thesis/Metodologia/README.md
+++ cópia/Metodologia/README.md
@@ -60,3 +60,3 @@
 
-Os dados **não ficam no repositório** e não foram movidos na reorganização. A raiz é `DATA_ROOT_DIR` do `.env`, hoje `H:\masters-thesis-data`.
+Os dados **não ficam no repositório** e não foram movidos na reorganização. A raiz é `DATA_ROOT_DIR` do `.env`, hoje `<DATA_ROOT_DIR>`.
 
```

### `Metodologia/03_base_analitica/README.md`

**Documentação.** Uma nota de uma linha logo abaixo do título, dizendo que os hashes de commit citados são do repositório de trabalho `masters-thesis`, onde está o histórico; e, quando havia, o caminho absoluto do disco de dados trocado por `<DATA_ROOT_DIR>`. Nenhum número mudou.

```diff
--- masters-thesis/Metodologia/03_base_analitica/README.md
+++ cópia/Metodologia/03_base_analitica/README.md
@@ -69,3 +69,3 @@
 
-Reconstrução de 2026-12-04 (log `_logs/cubo_0011.log`): o cubo com mês é idêntico ao anterior, e o municipal, somado sobre `na_janela`, também (as quatro métricas, diferença 0). Cópias anteriores em `H:\masters-thesis-data\_antes_0011\`.
+Reconstrução de 2026-12-04 (log `_logs/cubo_0011.log`): o cubo com mês é idêntico ao anterior, e o municipal, somado sobre `na_janela`, também (as quatro métricas, diferença 0). Cópias anteriores em `<DATA_ROOT_DIR>\_antes_0011\`.
 
```

