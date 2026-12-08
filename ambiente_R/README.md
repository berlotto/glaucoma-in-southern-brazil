# Ambiente R do modelo espacial

O modelo espacial (análise 04.17: `bym2.R` e `bym2_posthoc.R`) roda no R, chamado pelo Python via `Rscript`.

| Componente | Versão |
|---|---|
| R | 4.5.3 (2026-03-11 ucrt), x86_64-w64-mingw32 |
| INLA | 25.10.19 (binário Windows do canal *stable*) |
| sn | 2.1.3 |
| Matrix | 1.7-4 |

A sessão completa, com as dependências carregadas, está em `sessionInfo.txt`. Não há `renv.lock`; as versões acima são a especificação.

## Instalação (Windows, PowerShell)

O canal *stable* do INLA só tem binário Windows na versão 25.10.19; a 26.08.07 é só código-fonte e exige Rtools. No Git Bash, o instalador do INLA pega o `cp` do Git e falha: use o PowerShell, com uma pasta temporária fora do disco do sistema.

```powershell
$env:TMPDIR='<DATA_ROOT_DIR>\tmp\r_tmp'; $env:TMP=$env:TMPDIR; $env:TEMP=$env:TMPDIR
& 'C:\Program Files\R\R-4.5.3\bin\Rscript.exe' -e 'options(repos=c(CRAN="https://cloud.r-project.org", INLA="https://inla.r-inla-download.org/R/stable")); install.packages(c("INLA","sn"), type="binary", dependencies=c("Depends","Imports","LinkingTo"))'
```

Se o R estiver em outro lugar, defina `RSCRIPT` no `.env`.

**Determinismo:** o INLA não é determinístico entre rodadas. A variação fica na terceira casa decimal (por exemplo, a probabilidade posterior do modelo aditivo foi de 0,691 a 0,705 em rodadas repetidas) e não muda a classificação das macrorregiões nem as decisões das hipóteses.
