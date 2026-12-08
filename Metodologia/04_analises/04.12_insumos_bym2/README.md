# 04.12 — Insumos do modelo espacial (BYM2), sem ajuste

**Data:** 2026-12-03 (plano 0008, tarefa 8). **Script:** `insumos_bym2.py`. **Entrada:** malhas municipais do IBGE (`processed/malhas_ibge`, dissolvidas como na 04.06), `04.11/tab_pacientes_macro_ano.csv`, cubo municipal, população por faixa. **Saída:** matriz e grafo de vizinhança, tabela de entrada do modelo, conferências e figura nesta pasta.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.pacientes_macrorregiao   # 04.11 antes
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.insumos_bym2
```

> **Nenhum modelo foi ajustado** (plano 0008: só preparar). O BYM2 espera a revisão clínica da lista de procedimentos e a prevalência por idade (tarefa 10 do plano 0007, especificada no plano 0008). *(Plano 0010: o primeiro ajuste é a 04.17, que não depende de nenhuma das duas; plano 0011: a revisão clínica saiu do escopo.)*

## Especificação que estes insumos assumem

- **Unidade:** 19 macrorregiões de saúde de residência; ano de 2016 a 2025.
- **Desfecho principal:** pacientes em tratamento por APAC (04.11).
- **Sensibilidade:** registros na definição ampliada.
- **Esperado:** padronização indireta pelas taxas do Sul por faixa etária somadas em 2016–2025. O tempo fica no modelo, não no esperado.
- **Vizinhança:** contiguidade de primeira ordem (rainha) entre as macrorregiões, **incluindo as fronteiras entre estados**.

## Vizinhança

![Grafo](fig_grafo_vizinhanca.png)

> Figura refeita no plano 0009 (tarefa 2). Agora está em SIRGAS 2000 / Brazil Polyconic, com escala, norte e fonte da malha. Os números no lugar dos nomes seguem o mapa de referência ([04.13](../04.13_area_estudo/README.md)). A versão anterior está em [`_sem_escala/`](_sem_escala/README.md). Depois da correção da idade do SIH (plano 0009), `esperado_registros` muda no máximo 0,0001%.

- **40 pares de vizinhas**, 10 deles entre estados. Cada macrorregião tem de 2 a 8 vizinhas, 4,2 em média (`tab_vizinhanca_pares.csv`, `matriz_vizinhanca.csv`).
- `vizinhanca_inla.graph` está no formato de grafo do INLA: nº de áreas e, por linha, `área nº_vizinhos vizinhos…`, com índices 1–19 na ordem da coluna `area` da tabela de entrada.
- **Conferências** (`tab_conferencias_vizinhanca.csv`), todas passaram:
  - matriz simétrica e diagonal zero;
  - toda macrorregião com ao menos 1 vizinha (mínimo 2);
  - grafo conexo (1 componente).
- **Tolerância de 0,001°:** as malhas de PR, SC e RS vêm de arquivos separados, por isso a vizinhança foi calculada também com essa tolerância e comparada com a contiguidade exata. **Nenhum par precisou dela:** os 40 são contíguos sem tolerância, porque as divisas das malhas coincidem.
- **Fronteira mais curta:** RS · Serra – SC · Meio Oeste, com ~5 km de fronteira comum (aproximada pela área do cruzamento de faixas de 150 m). É vizinhança de verdade pela regra rainha, mas com pouca fronteira. Vale o pesquisador conferir na figura se quer mantê-la.

## Tabela de entrada (`tab_entrada_modelo.csv`)

Uma linha por macrorregião × ano (19 × 10 = 190), sem célula vazia:

| Coluna | O quê |
|---|---|
| `area`, `macrorregiao`, `nome`, `uf` | índice 1–19 (o do grafo), código, nome, estado |
| `pacientes_mes`, `meses`, `media_mensal` | pacientes em tratamento: soma dos meses e média mensal (04.11) |
| `esperado_media_mensal`, `esperado_pacientes_mes` | esperado por padronização indireta, nas duas escalas |
| `populacao` | habitantes no ano |
| `registros`, `esperado_registros` | registros (definição ampliada, residência) e o esperado deles, para a sensibilidade |

- **Soma conferida:** em 2016–2025, Σ observado = Σ esperado nas duas medidas (média mensal 144.895,3; registros 4.005.783). Isso vale **por construção** (padronização interna): confirma que as contas fecham, não é referência independente. As conferências independentes da contagem de pacientes estão na 04.11.
- **Para o estatístico decidir antes do ajuste:**
  - **Qual contagem entra na verossimilhança.** Pacientes-mês repetem a mesma pessoa até 12 vezes no ano e superdispersam uma Poisson. A média mensal é mais próxima de "pessoas", mas não é inteira.
  - **O peso de SC-4218 em 2017,** que falhou na conferência com os laudos (04.11).

## Ambiente (verificado em 2026-12-03; nada instalado)

| Ferramenta | Situação |
|---|---|
| R | **Instalado** (4.5.1 e 4.5.3, em `C:\Program Files\R`), **fora do PATH**: chamar `"C:\Program Files\R\R-4.5.3\bin\Rscript.exe"` |
| R-INLA | **Não instalado.** O repositório oficial (`https://inla.r-inla-download.org/R/stable`) responde e oferece a versão 26.08.07 para o R 4.5.3. Instalação: `install.packages("INLA", repos = c(getOption("repos"), INLA = "https://inla.r-inla-download.org/R/stable"), dep = TRUE)` |
| Pacotes R de apoio | `sf` e `Matrix` instalados; `spdep` e `fmesher` não (o INLA traz o `fmesher` como dependência) |
| Python | No PyPI há PyMC 5.28.5, que tem o prior ICAR e permite montar o BYM2 (Riebler et al., 2016) à mão; não está no Pipfile. `geopandas`, `shapely` e `networkx` já estão no ambiente |

Recomendação: R-INLA, que tem o BYM2 pronto (`f(area, model = "bym2", graph = ...)`) com a priori PC e é o padrão da literatura. A instalação fica para quando o modelo for liberado.
