# 04.05 — Testes de validade

**Data:** 2026-12-01; **refeita em 2026-12-03 na definição de caso ampliada, período 2022–2024 com 2023 interpolado** (plano 0007); fig9 refeita com as referências conferidas no PubMed (plano 0008, tarefa 2). **Script:** `validade.py`. **Entrada:** `processed/glaucoma_cubo_mun.parquet`; `processed/populacao_faixa_mun_ano.parquet` e `populacao_faixa_sexo_mun_ano.parquet` (`python -m src.build_populacao_idade`). **Saída:** figuras e tabelas nesta pasta.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.validade
```

> **Definição de caso:** CID de glaucoma **ou** procedimento específico de glaucoma em BPA individualizado/APAC (lista provisória, revisão clínica pendente). Saídas anteriores (só por CID, 2022 + 2024) em [`_definicao_cid/`](_definicao_cid/README.md); comparação entre definições só na [04.08](../04.08_definicao_caso/README.md). **Os dois testes desta análise quase não mudam com a definição:** o item 8 usa só registros com CID (o grupo de CID é o que se testa), e as cirurgias e o laser do item 9 não estão entre os 28 procedimentos da definição, então continuam entrando só quando registrados com CID de glaucoma (piso).

## Perguntas

- **Item 8:** os códigos carregam sinal clínico? Se sim, a razão homem/mulher deveria diferir entre H40.1 (ângulo aberto, esperado acima de 1, ~1,3–1,4) e H40.2 (ângulo fechado, esperado abaixo de 1). Curvas coladas = os códigos não distinguem os tipos.
- **Item 9:** qual o tamanho da lacuna de procedimentos em relação a referências internacionais?

## Método

- **Item 8:** razão entre as taxas padronizadas por idade de homens e de mulheres (padrão Sul 2010), por grupo de CID e ano, residência no Sul, 2010–2025 (2023 interpolado). Registros sem CID de glaucoma (identificados pelo procedimento) não têm grupo e ficam fora deste teste. População por sexo e faixa: estrutura sexo × idade dos censos 2010 e 2022 (arquivos de homens e de mulheres), interpolada. Registros com sexo "I" (170, só em 2026) ficam fora. A razão bruta de contagens vai na tabela.
- **Item 9:** taxas por 100 mil hab.-ano no Sul, 2022–2024 somados, residência. Trabeculectomia (04.05.05.032-1); cirurgias incisionais (trabeculectomia, implante de prótese antiglaucomatosa, cirurgia de glaucoma congênito, iridectomia cirúrgica, ciclodiálise, ciclocriocoagulação); + laser (iridotomia, trabeculoplastia); internações = todos os registros do SIH com CID de glaucoma. SIA conta a quantidade do procedimento; SIH conta a internação.
- **Valores internacionais** (plano 0008, tarefa 2): copiados da tabela da revisão de literatura (`taxas_glaucoma_literatura.csv`, fora do repositório) para [`referencias_internacionais.csv`](referencias_internacionais.csv), com fonte, DOI e PMID, e **conferidos no PubMed** em 2026-12-03 (os quatro valores batem com o resumo do artigo):
  - Portugal, trabeculectomia ~7 por 100 mil, 2000–2015 (Barbosa-Breda et al., J Glaucoma 2018; PMID 29952819);
  - Japão, 2020: 47,6 cirurgias sem laser e 95,6 no total com laser por 100 mil (Tanito, J Pers Med 2023; PMID 37511660);
  - Austrália, 56,4 cirurgias por 100 mil em 2024, com MIGS (Rana et al., Ophthalmic Epidemiol 2026; PMID 42950163);
  - Espanha, 0,2 internações por 10 mil = 2,0 por 100 mil, média anual de 2011–2020 (Darbà e Marsà, J Med Econ 2022; PMID 35616280). Conferido pela conta: 11.408 internações em 10 anos ÷ ~47 milhões ≈ 2,4 por 100 mil por ano.
  - O NDB 2022 do Japão (64,7 por 100 mil; Shiga et al., PLOS ONE 2026) é outro ano e outra definição; não contradiz o 95,6 de 2020 e fica só no rodapé da figura.
- **Pares equivalentes na fig9:** incisionais do Sul × Japão sem laser e Austrália; incisionais + laser × Japão total; trabeculectomia × Portugal; internação × Espanha. A versão anterior da figura está em `_antes_plano0008/`.

## Resultados

![Razão homem/mulher](fig8_razao_homem_mulher.png)

Razão homem/mulher das taxas padronizadas, 2016–2025 (período de codificação estável, ver 04.03; `tab8_razao_homem_mulher.csv`):

| Grupo | Razão padronizada | Razão bruta (contagens) |
|---|---|---|
| H40.1 ângulo aberto | 0,95 | 0,79 |
| H40.2 ângulo fechado | 0,58 | 0,48 |
| Secundários e congênito | 1,19 | 1,03 |
| Inespecíficos (H40, H40.8, H40.9) | 0,78 | 0,67 |
| Suspeito (H40.0) | 0,68 | 0,59 |

- **O teste passa em parte.** As curvas de H40.1 e H40.2 **não estão coladas**: de 2014 em diante, H40.2 fica entre 0,48 e 0,63, sempre abaixo de H40.1 e sempre abaixo de 1, na direção esperada para o ângulo fechado. O código H40.2 carrega sinal.
- **H40.1 não fica acima de 1,3.** A razão é 0,95 no período e sobe devagar de 0,61 (2014) para 1,00–1,03 (2023–2025). Sem verificar a referência de 1,3–1,4, há explicações que este dado não separa: mulheres usam mais o serviço de saúde, o registro é de atendimento e não de doença, e cada registro pesa mais quem é atendido com mais frequência.
- **Ressalva nova:** o teste usa só registros com CID, que são seletivos por estado (o PR quase não preenche o CID no tratamento, 04.02). A razão do Sul é dominada por SC e RS.
- Antes de 2014 as curvas oscilam e se cruzam: coerente com a mudança de codificação de 2011–2015 (04.03).
- Secundários e congênito ficam acima de 1 (1,19). O grupo é pequeno e mistura causas, então não serve como teste.

![Benchmarks](fig9_benchmarks_internacionais.png)

Taxas do Sul, por 100 mil hab.-ano, 2022–2024 (`tab9_taxas_procedimento.csv`):

| | Trabeculectomias | Cirurgias incisionais | Incisionais + laser | Internações (SIH) |
|---|---|---|---|---|
| RS | 5,5 | 7,3 | 11,4 | 1,1 |
| SC | 5,5 | 6,7 | 12,1 | 5,9 |
| PR | 7,1 | 7,7 | 16,7 | 6,7 |
| **Sul** | **6,1** | **7,3** | **13,6** | **4,5** |

Contagens em 2022–2024: trabeculectomia 5.596; iridotomia a laser 5.770; iridectomia 656; implante de prótese 300; glaucoma congênito 75; ciclocrio 33; ciclodiálise 14; trabeculoplastia a laser 0.

**Internação e cirurgia não são medidas independentes** (item 9b, plano 0026; o cálculo veio do script descartável `planos/0025/002_*`, com os mesmos valores). As três taxas cirúrgicas somam SIA (`qtd_proc`) e SIH (internações), e boa parte das internações de glaucoma é a própria cirurgia. Por isso, a mesma internação cirúrgica entra na taxa cirúrgica e na de internação (`tab9b_sobreposicao_internacao_cirurgia.csv`, 2022–2024, residência):

| | Internações SIH | Com cirurgia ou laser da tabela | % | SIH nas trabeculectomias | SIH nas incisionais | SIH nas incisionais + laser |
|---|---|---|---|---|---|---|
| RS | 381 | 322 | 84,5% | 261 de 1.829 (14,3%) | 13,3% | 8,5% |
| SC | 1.380 | 968 | 70,1% | 713 de 1.303 (54,7%) | 61,2% | 34,1% |
| PR | 2.341 | 1.206 | 51,5% | 1.101 de 2.464 (44,7%) | 45,1% | 20,8% |
| **Sul** | **4.102** | **2.496** | **60,8%** | **2.075 de 5.596 (37,1%)** | **37,4%** | **20,1%** |

Nenhuma taxa da tabela anterior muda: o item 9b só decompõe os mesmos numeradores.

- **Trabeculectomia:** 6,1 por 100 mil no Sul, 0,87 vez o valor de Portugal (~7).
- **Cirurgias incisionais:** 7,3 por 100 mil no Sul. O Japão sem laser (47,6) é 6,5 vezes isso e a Austrália (56,4) 7,7 vezes. Os dois incluem cirurgia minimamente invasiva (MIGS), que não está entre os procedimentos do Sul contados aqui.
- **Incisionais + laser:** 13,6 por 100 mil no Sul; o Japão total (95,6) é 7,0 vezes.
- **Internações:** 4,5 por 100 mil, 2,2 vezes a Espanha (2,0); o RS (1,1) fica bem abaixo de SC e PR.
- **A trabeculoplastia a laser não aparece nenhuma vez** com CID de glaucoma em 2022–2024. Pode ser ausência real no SUS do Sul ou registro sem CID de glaucoma; não foi investigado.
- Figura: plano 0007 (tarefa 8) pôs um bloco por medida com cada barra ao lado do rótulo; plano 0008 (tarefa 2) refez em pares equivalentes, com as fontes no rodapé.

## Limitações

- **A taxa do Sul é um piso:** o extrator só guarda procedimentos registrados com CID de glaucoma. Cirurgias de glaucoma faturadas com outro CID (ou sem CID, no BPA consolidado) não entram.
- Só SUS; a saúde suplementar não aparece. Os valores internacionais em geral cobrem o sistema inteiro do país.
- Valores internacionais conferidos no resumo dos artigos, não no texto completo. Mesmo em pares equivalentes, ano, sistema (o Sul é só SUS e só o que tem CID de glaucoma), inclusão de MIGS e população de referência diferem: a comparação é de ordem de grandeza.
- A razão homem/mulher mede registro de atendimento, não prevalência.
