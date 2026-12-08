# 04.13 — Área de estudo: mapa de referência das macrorregiões

**Data:** 2026-12-03 (plano 0009, tarefa 1). **Script:** `area_estudo.py`.

**Entradas:**
- malhas municipais do IBGE do bruto (`bruto/ibge/malhas/`), dissolvidas como na 04.06/04.12 (`taxas_glaucoma.malha_macros`);
- índice e vizinhança da 04.12 (`tab_entrada_modelo.csv`, `matriz_vizinhanca.csv`), sem recálculo;
- população por faixa (etapa 03);
- SIDRA 9514 do bruto, usado na conferência.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.area_estudo   # termina com código 1 se alguma conferência falhar
```

![Mapa de referência](fig_mapa_referencia_macrorregioes.png)

## Mapa

- **Macrorregiões:** as 19 de RS, SC e PR, cada uma com cor e número. O número é o índice `area` do grafo INLA da 04.12 e o rótulo da tabela consolidada (04.06).
- **Cores:** tons por estado (vermelho RS, azul SC, verde PR). Duas vizinhas pela matriz da 04.12 nunca têm o mesmo tom (coloração gulosa no grafo, por estado). As cores só identificam as macrorregiões; não há escala de valor.
- **Limites:** estadual em traço forte; macrorregional em cinza; municipal fino e branco.
- **Localização:** mapa pequeno com as UF do Brasil e o Sul destacado.
- **Elementos cartográficos** (`comum/cartografia.py`):
  - **escala gráfica medida em SIRGAS 2000 / Brazil Polyconic (EPSG:5880)**, em metros, não em graus;
  - norte: o da quadrícula da projeção; a convergência meridiana no Sul é de poucos graus;
  - "Sistema de referência: SIRGAS 2000";
  - fonte: IBGE, **malha municipal 2022** (API de malhas v3, qualidade intermediária).
- **Ano da malha:** o arquivo do bruto é idêntico byte a byte ao que a API devolve com `periodo=2022`. Com 2021 e 2020 os bytes diferem; de 2023 em diante, a API não tem malha. O GeoJSON declara EPSG:4326 e foi tratado como SIRGAS 2000 geográfico (EPSG:4674), diferença abaixo de 1 m.

## Quadro das macrorregiões (`tab_macrorregioes_referencia.csv`)

| Nº | UF | Macrorregião | Código | Municípios | Regiões de saúde | População (Censo 2022) | 60+ em 2022 (%) |
|---|---|---|---|---|---|---|---|
| 1 | PR | Macrorregional Norte | PR-4105 | 97 | 5 | 1.961.870 | 18,9 |
| 2 | PR | Macrorregional Noroeste | PR-4106 | 115 | 5 | 1.923.651 | 18,1 |
| 3 | PR | Macrorregional Leste | PR-4107 | 93 | 7 | 5.457.379 | 15,4 |
| 4 | PR | Macrorregiao Oeste | PR-4108 | 94 | 5 | 2.101.480 | 16,0 |
| 5 | RS | Vales | RS-4308 | 62 | 4 | 886.802 | 21,3 |
| 6 | RS | Sul | RS-4309 | 27 | 2 | 1.000.182 | 20,9 |
| 7 | RS | Serra | RS-4310 | 49 | 4 | 1.180.749 | 19,0 |
| 8 | RS | Norte | RS-4311 | 147 | 6 | 1.243.651 | 21,1 |
| 9 | RS | Missioneira | RS-4312 | 78 | 4 | 862.533 | 22,2 |
| 10 | RS | Metropolitana | RS-4313 | 90 | 7 | 4.708.536 | 19,2 |
| 11 | RS | Centro-Oeste | RS-4314 | 44 | 3 | 1.000.512 | 21,1 |
| 12 | SC | Sul | SC-4210 | 45 | 3 | 1.050.550 | 17,3 |
| 13 | SC | Planalto Norte e Nordeste | SC-4211 | 26 | 3 | 1.480.750 | 14,5 |
| 14 | SC | Grande Oeste | SC-4213 | 78 | 3 | 857.400 | 16,6 |
| 15 | SC | Grande Florianopolis | SC-4214 | 22 | 1 | 1.356.861 | 15,3 |
| 16 | SC | Foz do Rio Itajai | SC-4215 | 11 | 1 | 810.890 | 13,6 |
| 17 | SC | Vale do Itajai | SC-4216 | 42 | 2 | 1.122.776 | 15,2 |
| 18 | SC | Meio Oeste | SC-4217 | 53 | 3 | 635.924 | 16,7 |
| 19 | SC | Serra Catarinense | SC-4218 | 18 | 1 | 295.210 | 17,0 |

**Totais:** 1.191 municípios (PR 399, SC 295, RS 497) e 69 regiões de saúde (PR 22, RS 30, SC 17). A população no Censo 2022 é de 29.937.706, com 17,6% de 60 anos ou mais no Sul. Os nomes são os da tabela do DATASUS, sem acentos.

## Conferências (`tab_conferencias.csv`), todas passaram

| Conferência | Referência independente | Resultado |
|---|---|---|
| Municípios por UF na tabela município → macrorregião | nº de feições da malha municipal do IBGE da UF, com os mesmos códigos | ✓ 399 / 295 / 497 |
| População do Censo 2022 por UF (soma das macrorregiões) | total publicado pelo IBGE (PR 11.444.380, SC 7.610.361, RS 10.882.965) e soma do bruto SIDRA 9514 | ✓ igual nas duas |
| Um município, uma macrorregião | duplicados na tabela; municípios da malha sem macrorregião | ✓ 0 e 0 |
