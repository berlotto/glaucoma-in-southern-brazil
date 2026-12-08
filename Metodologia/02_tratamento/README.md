# 02 — Tratamento

Conferir o que a extração produziu contra o bruto, harmonizar colunas e gerar exportações. Nada aqui altera o bruto.

## Auditoria do extrator SUS — `auditar_sus.py`

Criada no [plano 0003](../00_planejamento/planos/0003_correcao_extrator_sus.md), depois de descobrir competências com casos gravadas como zero. Compara o extrator com o bruto e com o inventário de antes da correção (`planos/0003/manifesto_antes.csv`) e grava `planos/0003/antes_depois.csv` e `auditoria.json`. Uma competência só passa se a contagem bater com a do arquivo original.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.auditar_sus
```

**Resultado da correção (2026-11-08):** 1.200/1.200 competências (600 SIH + 600 SIA, 2010-01 a 2026-08) com prova de leitura. O CSV detalhado passou a ter 2.828.128 registros.

## Exportação CSV de todo o glaucoma do bruto — `sus_glaucoma_csv.py`

Exportação **adicional**, para uso fora do projeto. A base de análise e o Explorer continuam em Parquet (etapa 03).

- Lê cada `.dbc` do bruto (SIH: RD, RJ, SP; SIA: PA, BI e 12 tipos de APAC/RAAS), descomprime num temporário em `DATA_ROOT_DIR/_tmp_sus_glaucoma_csv/`, lê o DBF de largura fixa com `numpy.memmap`, confere tamanho e nº de registros contra o cabeçalho e o manifesto, e filtra por CID em **todos** os campos de diagnóstico.
- Harmoniza colunas, nomeia procedimento (SIGTAP), município, sexo e raça/cor; guarda o resto não vazio em `outros_campos`.
- Privacidade: o CNS vira `paciente_hash` (permite contar pacientes distintos em BI e APAC sem guardar o CNS); data de nascimento e CPF não são gravados.
- Saída: `DATA_ROOT_DIR/sus_glaucoma_csv/{sih,sia}_glaucoma.csv`, montados a partir de `_partes/` (uma parte por arquivo; a execução pode ser retomada).
- **Situação (2026-11-29): incompleta.** A primeira execução completa parou em ~6.550/10.288 arquivos porque os temporários vazaram para o `%TEMP%` do C: e encheram o disco (88 GB). Corrigido; 3.053 partes válidas; o resto fica para quando for necessário. Os dois CSVs finais na pasta ainda são do teste de 2015.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.sus_glaucoma_csv   # retoma, pulando partes prontas
```

## Lista de procedimentos para revisão clínica — `lista_procedimentos_glaucoma.py`

Plano 0007, tarefa 1. Gera `00_planejamento/planos/0007/lista_procedimentos_glaucoma.csv` com os 28 procedimentos da definição ampliada: nome, grupo e subgrupo SIGTAP, instrumentos, CIDs compatíveis (de glaucoma e outros), registros por UF e instrumento, % com CID de glaucoma, com outro CID e sem CID (total e por UF), outros CIDs mais usados, e as colunas `decisao` (incluir/excluir/duvida) e `justificativa`, preservadas a cada execução. **Só a janela analítica** (até `FIM_JANELA_ANALITICA`, 2026-08; plano 0018): desde o plano 0016 o arquivo de procedimentos traz o SIA de 2026-09, que a lista contava por engano (BPA consolidado do teste de provocação 2.219 em vez de 2.208; outro CID 62,0% em vez de 62,6%). Conferida contra a etapa D da 04.14 (`planos/0018/001_conferir_lista.py`). O texto para o leitor clínico está ao lado (`lista_procedimentos_glaucoma.md`); a aba "Definição de caso" do Explorer grava a decisão no mesmo CSV.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.lista_procedimentos_glaucoma
```

## Laudos de APAC de glaucoma — `apac_glaucoma_laudos.py`

Plano 0007, tarefa 3. Varre os arquivos AM (laudos de APAC de medicamentos) de RS, SC e PR e conta laudos com procedimento principal de glaucoma e pacientes distintos por UF e ano (cartão SUS criptografado `AP_CNSPCN`; só contagens são gravadas) → `processed/apac_glaucoma_laudos_mes.parquet`, `apac_glaucoma_pacientes_ano.parquet` e, desde o plano 0008, `apac_glaucoma_pacientes_macro_ano.parquet` (pacientes distintos por macrorregião de residência, `AP_MUNPCN`, e ano; conferência da 04.11). Em 2026-12-03 rodou com `--workers 3` (590 arquivos; contagens por UF iguais às da rodada anterior). Resultado: o CID que falta no PA **não** está no laudo (as APAC sem CID também não têm laudo; o PR não tem laudo AM de glaucoma desde 2016). Detalhe: `00_planejamento/planos/0007/003_cid_nos_laudos_apac.md`.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.apac_glaucoma_laudos
```

## Unidade da idade no SIH — `conferir_idade_sih.py`

Plano 0009, tarefa 9. Lê os 600 arquivos RD do bruto (RS, SC e PR, 2010-01 a 2026-08), seleciona os registros com CID de glaucoma pela regra do extrator e conta `COD_IDADE` (0 ignorada, 2 dias, 3 meses, 4 anos, 5 acima de 100).

**Conferências, que passaram:**
- DBF = manifesto em todo arquivo;
- registros de glaucoma por competência = extrator. As 8 competências de 2026 em que o extrator leu outra versão do arquivo ficam listadas à parte (plano 0009, tarefa 4);
- `COD_IDADE` presente em todos os arquivos.

**Resultado:** 607 dos 17.278 registros de glaucoma não estão em anos (478 em meses, 128 em dias, 1 acima de 100). O extrator gravava `IDADE` como anos, e 39 caíam na faixa errada.

**Saídas:**
- no repositório, só contagens: `planos/0009/009_idade_sih.csv` e `009_idade_sih_efeito_faixa.csv`;
- `processed/sih_idade_unidade_correcao.parquet`: chave de cada registro e faixa correta, aplicada pelo cubo (etapa 03).

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.conferir_idade_sih --workers 3
```

## Regras de tratamento já fixadas

- **NaN não é zero.** "A fonte não cobriu este mês" é `NaN`; zero só quando a fonte cobriu e não houve registro.
- CID sem ponto; prioridade do CID principal sobre o secundário.
- Residência fora do Sul é excluída das bases por município (8.032 registros no CSV por CID; 10.686 na definição ampliada, 10.688 desde o plano 0016, até 2026-08).
- Definição de caso ampliada (plano 0007): CID de glaucoma ou procedimento da lista, em BPA individualizado ou APAC; BPA consolidado fora (sem residência nem paciente).
- Taxas de macrorregião são SOMA/SOMA (registros/população), nunca média de taxas municipais.

## Pendências

- Harmonização entre SIH e SIA além de RD + PA (BI, APAC) só existe na exportação CSV; a base Parquet usa RD + PA.
- Tratamento de H400 (suspeito) e das quebras de faturamento: decisões em aberto (00_planejamento).
- Revisão clínica da lista de procedimentos (plano 0007, tarefa 1).
