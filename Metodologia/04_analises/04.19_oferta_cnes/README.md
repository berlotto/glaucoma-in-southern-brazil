# 04.19 — Oftalmologistas e serviços habilitados em glaucoma no CNES

**Data:** 2026-12-04 (plano 0012, tarefa 2).
**Script:** `oferta_cnes.py`.
**Uso:** **descritivo, só para a discussão** (seção 6.10 da dissertação). Nada daqui entra em modelo.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.oferta_cnes                  # usa o cache de processed/
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.oferta_cnes --reler          # relê os 60 DBC do bruto (~2 min)
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.oferta_cnes --baixar-tabnet  # consulta o TabNet e guarda no bruto (feito uma vez)
```

## Dados

**CNES do bruto imutável** (`bruto/datasus/CNES/200508_/Dados/PF` e `HB`), RS, SC e PR, dezembro de 2016 a dezembro de 2025, uma competência por ano: 30 arquivos PF e 30 HB, todos já baixados. Nada foi extraído de novo.

**Prova de leitura** (`tab_leitura_bruto.csv`):
- SHA-256 de cada arquivo = manifesto;
- registros lidos = `registros_dbf` do manifesto, em 60 de 60 arquivos;
- nenhum arquivo vazio.

**Cache** (fora do repositório): `processed/cnes_oftalmologistas_vinculos.parquet` e `cnes_habilitacoes_oftalmologia.parquet`. O identificador do profissional fica só como hash do CPF criptografado. **Nenhuma saída tem nome, CPF ou CNS; só contagens.**

**Códigos** (tabelas auxiliares do próprio CNES, `Auxiliar/TAB_CNES.zip`):

| Uso | Código | Descrição na tabela do CNES |
|---|---|---|
| Profissional | CBO 225265 | Médico oftalmologista (CBO 2002) |
| Profissional | CBO 223144 | Médico oftalmologista (CBO 1994); **não aparece em nenhum vínculo de 2016 a 2025** |
| Habilitação, glaucoma | 0506 | Tratamento do glaucoma com medicamentos no âmbito da Política Nacional de Atenção Oftalmológica |
| Habilitação, glaucoma | 0508 | Tratamento do glaucoma com medicamentos do componente especializado (CEAF); **nenhum estabelecimento no Sul** |
| Habilitação, oftalmologia | 0501, 0502 | Centro de referência em oftalmologia, níveis I e II; **nenhum no Sul** |
| Habilitação, oftalmologia | 0503 | Unidade de atenção especializada em oftalmologia |
| Habilitação, oftalmologia | 0504 | Centro de referência em oftalmologia |

**Portarias:** a referência normativa citada no plano (Portarias SAS 288/2008 e GM 957/2008, Política Nacional de Atenção Oftalmológica) **não foi conferida aqui** contra o texto das portarias. Os códigos vêm da tabela do CNES. O campo `PORTARIA` dos próprios registros de habilitação está em `tab_habilitacoes_portarias.csv`; no 0506, os mais frequentes são "PT GM 419" e memorandos da CGCSS/DRAC.

## Medidas

**Oftalmologistas, pelo município do estabelecimento**, por macrorregião e ano (`tab_oftalmologistas_macro_ano.csv`):
- vínculos (linhas do PF);
- profissionais distintos;
- vínculos com atendimento SUS;
- equivalente de tempo integral (ETI = soma das horas semanais ÷ 40).

Cada medida em número, por 100 mil habitantes e por 100 mil habitantes de 40 anos ou mais. **O profissional em mais de uma macrorregião conta em cada uma** (`tab_oftalmologistas_sul_ano.csv`): em 2024, 486 dos 2.855 oftalmologistas distintos do Sul (17,0%), contra 10,6% em 2016; 116 estão em mais de um estado.

**Serviços habilitados** (`tab_habilitacoes_macro_ano.csv`, `tab_habilitacoes_estabelecimentos.csv`):
- 0506: de 48 a 53 estabelecimentos por ano no Sul, 59 distintos no período (PR 26, RS 23, SC 10);
- atenção em oftalmologia (0503/0504): de 3 a 11 por ano.

**A primeira competência de habilitação (`CMPT_INI`) mais antiga é abr/2013**, embora a política seja de 2008. O campo parece refletir recadastramento, e **não serve para datar a entrada do serviço** na série de pacientes.

## Conferências (`tab_conferencias.csv`), todas passaram

1. **Prova de leitura do bruto:** 60 de 60 arquivos.
2. **Território:** todo vínculo e toda habilitação caem numa macrorregião do Sul.
3. **Ordem de grandeza contra o TabNet** ("CNES – Profissionais – Indivíduos – segundo CBO 2002", Médico oftalmologista, por UF):
   - respostas guardadas em `bruto/tabnet/` com manifesto;
   - critério fixado antes de comparar: razão dentro de [1/3, 3];
   - resultado: 1,24 a 1,40.
4. **Reprodução exata do TabNet:** o TabNet "Indivíduos" conta cada pessoa uma vez, **numa ocupação só** (a linha marcada `CPFUNICO = 1`). Com esse mesmo critério, a contagem daqui é **igual** à do TabNet em todas as UF e anos:

   | UF | Dez/2022: aqui × TabNet | Dez/2024: aqui × TabNet | Distintos com algum vínculo de oftalmologista (2024) |
   |---|---|---|---|
   | PR | 756 × 756 | 849 × 849 | 1.153 |
   | SC | 565 × 565 | 648 × 648 | 805 |
   | RS | 752 × 752 | 807 × 807 | 1.014 |

**Por que a contagem daqui é maior:** em dez/2024, 20% a 27% dos oftalmologistas de cada estado (PR 27%, SC 20%, RS 22%) têm vínculo também com outro CBO no mesmo estado, e o TabNet os conta naquela outra ocupação. Para medir a oferta de oftalmologia, a contagem daqui (qualquer vínculo como oftalmologista) é a adequada.

**O identificador não muda nada:** em dez/2024, CNS, CPF, nome e registro no conselho dão o mesmo número de distintos.

## Comparação 2022–2024, sem modelo (`tab_comparacao_2022_2024.csv`, `tab_spearman_2022_2024.csv`)

**Densidade de oftalmologistas por 100 mil habitantes** (soma dos três anos ÷ soma da população):

| Medida | Menor | Maior |
|---|---|---|
| ETI | 5,3 (RS · Centro-Oeste) | 19,6 (SC · Grande Florianópolis) |
| Profissionais distintos | 7,3 (RS · Sul) | 18,6 (SC · Grande Florianópolis) |
| Vínculos | 16,2 (RS · Sul) | 99,7 (SC · Grande Florianópolis) |

Em Grande Florianópolis, cada oftalmologista tem em média mais de 5 vínculos. 42% dos vínculos do Sul são com atendimento SUS.

![Densidade de oftalmologistas](fig_mapa_oftalmologistas_eti.png)

**Spearman com as 19 macrorregiões:**

| Oferta | × taxa padronizada de pacientes (04.11) | × O/E de pacientes (04.11) | × % das pessoas esperadas em tratamento (04.09) |
|---|---|---|---|
| Vínculos por 100 mil | 0,48 (p = 0,04) | 0,48 (p = 0,04) | 0,50 (p = 0,03) |
| Profissionais distintos por 100 mil | 0,35 (p = 0,14) | 0,35 (p = 0,14) | 0,37 (p = 0,12) |
| ETI por 100 mil | 0,25 (p = 0,30) | 0,25 (p = 0,30) | 0,27 (p = 0,27) |
| Estabelecimentos habilitados em glaucoma (média anual) | 0,15 (p = 0,55) | 0,15 (p = 0,55) | 0,16 (p = 0,51) |

A taxa padronizada e o O/E têm a mesma ordem entre as macrorregiões, por isso o mesmo ρ.

![Dispersão](fig_dispersao_oftalmologistas_pacientes.png)

## Leitura (escrita depois de conferir os números)

**A associação entre oferta de oftalmologistas e pacientes em tratamento é fraca e instável:**
- é positiva nas três medidas;
- só a de **vínculos** passa de p = 0,05 (ρ ≈ 0,5);
- a de equivalente de tempo integral, que é a medida mais próxima de capacidade, é ρ = 0,25 e não se distingue de zero com 19 unidades.

**As macrorregiões que mais registram pacientes não são as de maior oferta:**
- PR · Noroeste e SC · Sul ficam no meio da distribuição de densidade (8,9 e 7,6 ETI por 100 mil);
- Grande Florianópolis, com a maior densidade (19,6), tem taxa de pacientes intermediária.

A diferença entre macrorregiões na taxa de pacientes (7 vezes) é bem maior que a diferença de densidade (3,7 vezes em ETI). Isso sugere que a organização do serviço e o modo de faturar pesam mais que o número de oftalmologistas. É hipótese, não conclusão.

## Limites (obrigatórios)

- **Vínculo não é profissional, e a densidade é limite superior.**
  - Um oftalmologista com vários vínculos conta em cada um, e o ETI soma horas declaradas no cadastro, não horas trabalhadas.
  - 17% dos profissionais têm vínculos em mais de uma macrorregião e contam em cada uma.
- **Associação ecológica, descritiva, sem leitura causal.** Com 19 unidades, o poder é baixo, e as 12 correlações não foram corrigidas para comparações múltiplas.
- **Parte da associação é circular** (seção 6.10 da dissertação): o serviço habilitado é o que emite a APAC, então mais serviço habilitado produz mais pacientes registrados sem que haja mais doença ou mais acesso.
- **A localização é a do estabelecimento**, e a taxa de pacientes é por residência. Grande Florianópolis concentra oferta de referência estadual, inclusive a dispensação centralizada de SC (04.16).
- **O CNES é declaratório:** o cadastro pode estar desatualizado, e as horas não são conferidas.
