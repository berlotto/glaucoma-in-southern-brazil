# 04.16 — Deslocamento até o tratamento

**Data:** 2026-12-04 (plano 0010, tarefa 4). **Script:** `deslocamento.py`.

Mede, e não supõe, quanto do cuidado acontece fora da macrorregião de residência.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.deslocamento [--workers 4] [--reler]   # código 1 se alguma conferência falhar
```

## Fontes e definições

- **Pacientes em tratamento (APAC):** as mesmas APAC-mês da 04.11, com a mesma regra única para linhas divergentes.
  - Residência: `PA_MUNPCN`.
  - Estabelecimento: `PA_UFMUN`, campo que já estava na extração por procedimento (coluna `mun_estab`).
  - Nenhuma APAC-mês tem estabelecimento divergente entre linhas.
- **Internações (SIH/RD):** residência `MUNIC_RES` e estabelecimento `MUNIC_MOV`.
  - **`MUNIC_MOV` não está no extrator por CID.** É lido aqui dos 360 arquivos RD do bruto (RS, SC, PR, 2016–2025), com a mesma seleção do extrator: H40, H42 e Q150 no diagnóstico principal ou secundário.
  - O resultado fica em cache em `processed/sih_glaucoma_residencia_estabelecimento.parquet`, só com códigos de município; `--reler` refaz a leitura.
- **Categorias:**
  - própria macrorregião;
  - outra macrorregião do mesmo estado;
  - outro estado do Sul;
  - estabelecimento ignorado (nenhum caso);
  - **dispensação centralizada** (abaixo).
- **Distância:** geodésica no elipsoide GRS80 (o do SIRGAS 2000) entre os **centroides das áreas municipais** da malha do IBGE de 2022.
  - É o centroide da área, não a sede municipal; num município grande, o centroide pode ficar longe da sede.
  - Mesmo município = 0 km.
  - Mediana e percentil 90 por macrorregião de residência, em 2022–2024, com cada APAC-mês ou internação valendo uma observação.
- **Limite de cobertura:** só foram extraídos arquivos de RS, SC e PR. Um residente do Sul tratado em SP, por exemplo, não aparece; "outro estado" quer dizer outro estado do Sul.
- **REGIC 2018 (opcional no plano): não feito.** Exigiria baixar a base da hierarquia urbana do IBGE para o bruto, com manifesto. Fica para quando o pesquisador decidir usar.

## Dispensação centralizada em SC (achado)

**O achado.** Todas as APAC de dispensação de colírio (06.04) de residentes de SC têm o mesmo município de estabelecimento, **Florianópolis**, em todos os anos de 2016 a 2025. Em 2024 foram 64.147 APAC-mês, de residentes de 264 municípios (`tab_dispensacao_centralizada.csv`). Isso indica lançamento num estabelecimento estadual centralizado, não o local onde o paciente recebe o colírio. Lido como deslocamento, seria um artefato: SC apareceria com 86% "fora da macrorregião".

**A regra.** Num UF × ano, se ≥ 99% das APAC 06.04 têm um único município de estabelecimento, elas são classificadas como "dispensação centralizada (local não identificável)". Ficam fora do denominador das porcentagens e das distâncias, e são reportadas à parte. A regra só se aplica a SC: no RS a 06.04 se divide entre 18 municípios, e o maior tem cerca de 40%.

**Consequência.** Em SC sobram poucas APAC com local identificável: em 2022–2024, de 20 a 1.238 por macrorregião. **O deslocamento para tratamento clínico em SC não é mensurável com este dado.**

## Conferências (`tab_conferencias.csv`), todas passaram

| Conferência | Referência independente | Resultado |
|---|---|---|
| 1. Total de APAC-mês = 04.11 | `apac_mes`, por UF × ano | ✓ 2.123.954 = 2.123.954 (plano 0016; antes 2.120.708: o SIA de 2026 foi republicado) |
| 2. Toda APAC-mês com destino ou contada como ignorada | — | ✓ 0 ignoradas; 556.821 em dispensação centralizada |
| 3. A matriz de 2022–2024 soma o total | total do período | ✓ APAC 610.686; SIH 4.102 |
| 4. `PA_UFMUN` e `MUNIC_MOV` são o município do estabelecimento | cadastro do CNES (arquivos ST de 2024-06, `CODUFMUN` pelo código do estabelecimento), arquivos PA e RD inteiros de RS, SC e PR | ✓ PA: 11.106.345 de 11.106.345 iguais; RD: 211.908 de 211.908 |
| 5. SIH lido do bruto | glaucoma por arquivo = linhas do manifesto do extrator; cabeçalho DBF = manifesto do bruto | ✓ 360 arquivos |

## Resultados

![Mapa](fig_mapa_propria_macro.png)

**Pacientes em tratamento (APAC), % tratado fora da macrorregião de residência** (`tab_apac_uf_ano.csv`):

| UF | 2016 | 2019 | 2022 | 2025 |
|---|---|---|---|---|
| PR | 2,3% | 2,6% | 1,2% | 0,8% |
| RS | 3,1% | 1,3% | 0,7% | 0,5% |

- **SC:** não mensurável (ver acima).
- **O tratamento clínico por APAC é quase todo na própria macrorregião:** 95% a 100% em todas as macrorregiões de PR e RS em 2022–2024. A menor é RS · Vales (95%), e a saída vai para a Metropolitana e o Centro-Oeste.
- Outro estado do Sul fica sempre abaixo de 0,04%.

**Internações (SIH), % fora da macrorregião** (`tab_sih_uf_ano.csv`). O deslocamento é muito maior que no tratamento:

| UF | 2016 | 2019 | 2022 | 2025 |
|---|---|---|---|---|
| PR | 11,6% | 13,7% | 8,2% | 4,4% |
| RS | 14,9% | 25,9% | 28,0% | 18,8% |
| SC | 51,4% | 62,6% | 63,8% | 55,0% |

- **SC:** em 2022–2024, 97% a 100% das internações de residentes fora da Grande Florianópolis vão para outra macrorregião (`tab_propria_macro_2022_2024.csv`).
- **PR:** o Noroeste interna 54% fora da macrorregião.
- **Volumes pequenos:** são poucas internações (4.102 no Sul em 2022–2024; de 12 a 198 por macrorregião do RS no período). No mapa, macrorregiões com menos de 30 por ano aparecem como "—".

![Matriz](fig_matriz_origem_destino.png)

**Distância** (`tab_distancia_macro_2022_2024.csv`, só local identificável):
- **Pacientes (APAC), Sul:** mediana 0 km e percentil 90 de 69 km; metade das APAC-mês é do mesmo município.
  - Maior mediana: RS · Centro-Oeste (70 km; p90 154 km).
  - No PR, a mediana vai de 0 km (Leste) a 29 km (Oeste).
- **Internações, Sul:** mediana 32 km e p90 205 km.
  - SC · Grande Oeste interna a 459 km (mediana) e SC · Meio Oeste a 256 km;
  - PR · Noroeste a 145 km (p90 433 km).

![Série](fig_serie_fora_macro.png)

## Leitura

- **A desigualdade entre macrorregiões na taxa de pacientes (04.11) não se explica por pacientes de uma macrorregião tratados em outra:** em PR e RS quase todo tratamento por APAC é registrado na própria macrorregião. A diferença está em quanto se trata, não em onde.
- **A geografia dos serviços aparece nas internações (cirurgia),** concentradas em poucos centros, sobretudo em SC.
- **Em SC, o local da dispensação é ilegível no SIA.** A ligação "onde mora × onde é tratado" para o colírio não pode ser feita com este dado.
- **É descrição, não causa.** A distância é entre centroides; não mede tempo de viagem nem barreira de acesso.
