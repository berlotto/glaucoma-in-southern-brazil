# 04.04 — Taxas bruta, padronizada e específica por idade

**Data:** 2026-12-01; **refeita em 2026-12-03 na definição de caso ampliada e com 2023 interpolado** (plano 0007); tabela da projeção do IBGE (60+) acrescentada no mesmo dia (plano 0008, tarefa 6). **Scripts:** `taxas_idade.py`, `projecao_ibge_60mais.py`. **Entrada:** `processed/glaucoma_cubo_mun.parquet` e `processed/populacao_faixa_mun_ano.parquet` (`python -m src.build_populacao_idade`, etapa 03). **Saída:** figuras e tabelas nesta pasta.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.build_populacao_idade
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.taxas_idade
```

> **Definição de caso:** CID de glaucoma **ou** procedimento SIGTAP específico de glaucoma em BPA individualizado/APAC (lista provisória de 28 procedimentos, revisão clínica pendente). Isso corrige a lacuna da 04.02 (CID ausente nas APAC do PR e de parte do RS). As saídas anteriores, só por CID e sem 2023, estão em [`_definicao_cid/`](_definicao_cid/README.md); a comparação entre as definições está só na [04.08](../04.08_definicao_caso/README.md).
>
> **O que a definição ampliada não corrige:** o mesmo tratamento é faturado de jeitos diferentes por estado (PR: procedimento 03.03 com o colírio embutido, um registro por mês; SC: dispensação de colírio 06.04, uma linha por frasco; RS: os dois). Taxas de **registros** entre estados continuam comparando, em parte, o modo de faturar. Para comparar pacientes, ver a medida de pacientes em tratamento da [04.09](../04.09_atendimentos_esperados/README.md).


> **Plano 0009, tarefa 9 (2026-12-03).** A faixa etária do SIH foi corrigida pela unidade de `COD_IDADE`: em 607 registros a idade estava em dias, meses ou acima de 100 anos, e 39 mudaram de faixa. As tabelas foram regeneradas:
> - maior variação de 0,14% nas taxas específicas de 0–17 e 18–29 anos (PR e SC);
> - até 0,003% nas padronizadas;
> - nenhum número deste README mudou.

## Pergunta

Quanto da diferença na taxa de registros entre estados e ao longo do tempo é efeito do envelhecimento da população? E a taxa sobe com a idade como o glaucoma deveria, o que serve de teste da extração?

## Método

- **Unidade:** estado de **residência** (RS, SC, PR) × ano, 2010–2025 (2023 com população interpolada, média de 2022 e 2024; plano 0007, tarefa 4). Registros com residência fora do Sul ou ignorada (10.688 até 2026-08, desde o plano 0016; eram 10.686) ficam fora. Usados: 4.868.024 registros.
- **População por faixa etária:** estrutura etária dos censos de 2010 e 2022 por município, interpolada linearmente nos anos intermediários e aplicada à população total anual do IBGE (detalhe e conferências em `03_base_analitica/build_populacao_idade.py`).
- **Item 6:** taxa bruta = registros ÷ habitantes × 100 mil. Taxa padronizada = padronização direta pelas 8 faixas do estudo (0–17, 18–29, 30–39, 40–49, 50–59, 60–69, 70–79, 80+), **população-padrão = Sul no censo de 2010** (`tab6_populacao_padrao.csv`: 60+ = 12,1%). Sensibilidade: padronizada sem H40.0 (suspeito), pontilhada. Os registros identificados só pelo procedimento não têm CID e ficam na sensibilidade (não são H40.0).
- **Item 7:** taxa específica por faixa (registros da faixa ÷ habitantes da faixa × 100 mil), uma linha por estado: (a) todos os anos somados; (b) só 2022, ano de censo, sem interpolação.

## Resultados

![Taxa bruta e padronizada](fig6_taxa_bruta_padronizada_uf.png)

| UF | Ano | Taxa bruta | Taxa padronizada | % da população com 60+ |
|---|---|---|---|---|
| RS | 2010 | 70,5 | 64,4 | 13,7 |
| RS | 2016 | 422,5 | 353,6 | 16,9 |
| RS | 2022 | 1.500,3 | 1.063,6 | 20,2 |
| RS | 2025 | 2.233,5 | 1.530,3 | 20,1 |
| SC | 2010 | 7,7 | 8,3 | 10,5 |
| SC | 2016 | 851,8 | 803,9 | 13,1 |
| SC | 2022 | 1.501,6 | 1.243,7 | 15,6 |
| SC | 2025 | 2.027,7 | 1.660,7 | 15,5 |
| PR | 2010 | 385,8 | 407,8 | 11,2 |
| PR | 2016 | 1.211,3 | 1.092,9 | 13,9 |
| PR | 2022 | 1.131,5 | 891,2 | 16,5 |
| PR | 2025 | 1.679,3 | 1.311,8 | 16,5 |

- **Com a definição ampliada, o PR deixa de ser o estado "quase sem glaucoma".** Na definição só por CID a padronizada do PR em 2022 era 89; agora é 891, no mesmo nível de RS (1.064) e SC (1.244). Em 2025 os três ficam entre 1.312 (PR) e 1.661 (SC).
- **O envelhecimento aparece:** em 2025 a bruta fica 46% acima da padronizada no RS (2.234 × 1.530), 28% no PR e 22% em SC. O RS, o mais envelhecido (20% com 60+), tem a maior distância.
- **Mas o envelhecimento não explica a maior parte da variação no tempo.** De 2016 a 2025, com a idade controlada, a padronizada multiplica-se por 4,3 no RS, 2,1 em SC e 1,2 no PR. Antes de 2016 o crescimento é ainda maior (SC: 8 → 804), dominado pela entrada da dispensação 06.04 e por mudança de registro (04.03), não por mudança de doença.
- **O suspeito (H40.0) pesa pouco agora no PR:** a padronizada sem H40.0 em 2022 é 829 (contra 891 com ele). Na definição só por CID, 63–93% dos registros do PR eram H40.0, porque quase só os registros de consulta diagnóstica tinham CID (`tab6_taxas_uf_ano_sem_h400.csv`).
- O degrau de 2022 vem da população (contagem do censo, ~3,9% abaixo da estimativa); 2023 deixou de ser lacuna (interpolado).

![Taxa específica por faixa etária](fig7_taxa_especifica_faixa_uf.png)

Taxa específica, todos os anos somados (registros por 100 mil hab.-ano; `tab7_taxa_especifica_periodo.csv`):

| Faixa | PR | RS | SC |
|---|---|---|---|
| 0–17 | 72 | 148 | 69 |
| 40–49 | 570 | 604 | 492 |
| 50–59 | 1.762 | 1.539 | 1.581 |
| 60–69 | 4.051 | 3.059 | 3.975 |
| 70–79 | 6.663 | 4.399 | 6.434 |
| 80+ | 6.098 | 3.470 | 6.409 |

- **Teste de sanidade da extração: passou.** Nos três estados a taxa sobe fortemente depois dos 40 e principalmente depois dos 60 (PR: 570 → 6.663 de 40–49 para 70–79), como esperado para glaucoma. Em 2022 o padrão é o mesmo (SC 70–79: 8.608; 80+: 8.798).
- A taxa de 80+ fica abaixo da de 70–79 no RS e no PR e igual em SC. Não foi investigado se é efeito de acesso, de sobrevivência ou de registro.

## Projeção da população do IBGE, revisão 2024: 60 anos ou mais (plano 0008, tarefa 6)

Para a revisão de literatura da dissertação (seção 5.9, Tabela 3, que usava a revisão 2018). `python -m src.analises.projecao_ibge_60mais`. Fonte: IBGE, Projeções da População, revisão 2024, tabela 2 (sexo × grupo quinquenal, 2000–2070), espelhada no bruto (`bruto/ibge/projecao_2024/`). Saída: `tab_projecao_ibge_2024_60mais.csv`.

**Conferências, todas passaram.** A planilha traz o Brasil e as Grandes Regiões, então as somas são comparadas com o valor publicado, em todos os anos e grupos:
- RS + SC + PR = Região Sul;
- as cinco regiões = Brasil;
- homens + mulheres = ambos os sexos.

| Local | 2024 | 2030 | 2040 | 2050 | 2060 | Pico da população total |
|---|---|---|---|---|---|---|
| Brasil — total (milhões) | 212,6 | 217,0 | 220,4 | 218,4 | 211,1 | 2041 (220,4) |
| Brasil — 60+ (%) | 16,1 | 19,0 | 24,3 | 30,0 | 34,6 | |
| Região Sul — total | 31,1 | 32,2 | 33,1 | 33,1 | 32,4 | 2046 (33,2) |
| Região Sul — 60+ (%) | 18,1 | 21,0 | 25,4 | 30,1 | 34,3 | |
| RS — total | 11,2 | 11,2 | 10,9 | 10,5 | 9,8 | 2026 (11,23) |
| RS — 60+ (%) | 20,6 | 23,7 | 28,0 | 32,7 | 36,7 | |
| SC — total | 8,1 | 8,8 | 9,7 | 10,3 | 10,5 | 2063 (10,53) |
| SC — 60+ (%) | 16,1 | 18,6 | 22,7 | 27,8 | 32,3 | |
| PR — total | 11,8 | 12,2 | 12,4 | 12,4 | 12,1 | 2044 (12,47) |
| PR — 60+ (%) | 17,0 | 20,3 | 25,2 | 29,8 | 34,0 | |

A população de 60 anos ou mais do Sul passa de 5,6 milhões (2024) para 10,0 milhões (2050). O RS tem a população mais velha e é o único dos três que já está no pico (2026); SC cresce até 2063.

## Limitações

- Registro de atendimento, não incidência: as taxas medem volume de cuidado registrado por habitante, e o volume depende de como cada estado fatura o tratamento (um registro por mês no PR, um por frasco em SC).
- A estrutura etária entre os censos é interpolada linearmente; não é estimativa oficial por idade. 2023 é interpolado entre 2022 e 2024.
- Faixas largas (0–17, 80+) escondem variação interna. A faixa etária é a do registro.
- População-padrão regional (Sul 2010): os valores padronizados servem para comparar dentro deste estudo, não com taxas de outros trabalhos que usem outra padrão.
- Lista de procedimentos sem revisão clínica, que ficou fora do escopo do mestrado (decisão do pesquisador, plano 0011): a definição com os 28 procedimentos é a do trabalho, e o que ela pode incluir indevidamente é limitação (sensibilidade sem o teste de provocação na 04.08).
