# 04.14 — Fluxograma de seleção dos registros e dos pacientes

**Data:** 2026-12-04; números atualizados em 2026-12-06 (plano 0016), depois da reextração do SIA republicado no FTP. A tarefa vem do plano 0009 (tarefa 4), onde parou na primeira conferência, e foi retomada no plano 0010 (tarefa 5) depois da reextração do SIH de 2026. **Script:** `fluxo_selecao.py`.

```
PYTHONIOENCODING=utf-8 pipenv run python -m src.analises.fluxo_selecao   # código 1 se alguma conferência falhar
```

![Fluxograma](fig_fluxo_selecao.png)

**Janela:** 2010-01 a 2026-08. A competência 2026-09 (SIH e SIA: 31.208 registros por CID e 26.643 só por procedimento) já está na base, mas fica fora do fluxograma.

**Plano 0016:** o SIA de 2025-10 a 2026-08 foi republicado no FTP e reextraído. Mudaram só as etapas com 2026; a base descritiva (G, 4.868.024) e a janela do modelo (P2, 1.738.744) ficaram iguais.

## Etapas (`tab_fluxo_selecao.csv`); em todas, entrada − excluídos = saída

| Etapa | Descrição | Entrada | Excluídos | Saída |
|---|---|---|---|---|
| A | Registros nos arquivos SIH/RD e SIA/PA de RS, SC e PR | 1.312.619.478 | — | 1.312.619.478 |
| B | Lidos pelo extrator (prova de leitura) | 1.312.619.478 | 0 | 1.312.619.478 |
| C | Com CID de glaucoma (H40, H42, Q15.0; principal ou secundário) | 1.312.619.478 | 1.309.790.682 | 2.828.796 |
| D | SIA sem CID de glaucoma com procedimento específico | 2.476.798 | 2.208 (BPA consolidado) | 2.474.590 |
| E | Base da definição ampliada (C + D) | 5.303.386 | — | 5.303.386 |
| F | Residência no Sul | 5.303.386 | 10.688 | 5.292.698 |
| G | Base descritiva, 2010–2025 | 5.292.698 | 424.674 (2026) | 4.868.024 |
| P1 | APAC distintas por competência, residência no Sul | 2.123.954 | — | 2.123.954 |
| P2 | Janela do modelo, 2016–2025 | 2.123.954 | 385.210 (2010–2015: 198.944; 2026: 186.266) | 1.738.744 |

**Partes da base:**
- **D por instrumento:** APAC principal 1.388.554, APAC secundária 889.908 e BPA individualizado 196.128.
- **SIH na base descritiva (G):** 15.735 internações.

## Conferências (`tab_conferencias.csv`), todas passaram

| Conferência | Referência independente | Resultado |
|---|---|---|
| A = B, competência a competência (1.200 competências × fonte × UF) | `registros_dbf` do manifesto do bruto, somadas as partes a, b, c… dos arquivos PA | ✓ 0 divergentes |
| C + competências depois de 2026-08 = linhas do CSV do extrator | meta do cubo | ✓ 2.828.796 + 31.208 = 2.860.004 |
| Registros do cubo depois de 2026-08 = os do extrator + os só por procedimento | manifesto do extrator e arquivo de procedimentos | ✓ 57.851 = 31.208 + 26.643 |
| D = registros "procedimento" do cubo; arquivo inteiro = meta | cubo e meta | ✓ 2.474.590; 2.501.233 |
| E = C + D = total do cubo | cubo | ✓ 5.303.386 |
| Entrada − excluídos = saída | — | ✓ todas as etapas |

**Por que A = B só passou agora.** Até o plano 0009, 8 arquivos do SIH de 2026 tinham sido republicados no FTP depois da extração, e o extrator tinha lido as versões antigas (35.385.335 contra 35.433.635 registros). Com a reextração do plano 0010, as duas contagens são iguais.
