"""População total anual por município (IBGE), com 2023 interpolado (plano 0007, tarefa 4).

Fonte: `raw/ibge_populacao/{RS,SC,PR}.csv` (etapa 01: estimativas SIDRA 6579 e censos de 2010 e 2022).
O IBGE não publicou população municipal para 2023 (nem estimativa nem censo). Desde 2026-12-03 o ano é
preenchido por **interpolação linear entre 2022 (censo) e 2024 (estimativa)**: (P2022 + P2024) / 2, o mesmo
princípio já usado para a estrutura etária entre os censos (2011–2021). A coluna `origem` marca
"IBGE" ou "interpolado 2022–2024". Município sem um dos dois anos fica sem 2023 (nunca se inventa).
2026 continua ausente (o IBGE ainda não publicou).

Ressalva: 2022 é a contagem bruta do censo (~3,9% abaixo das projeções anteriores; decisão em aberto no
README da Metodologia). A interpolação herda isso pela metade.
"""
from __future__ import annotations

import pandas as pd

from src.common.config import IBGE_POPULACAO_DIR

UFS = ("RS", "SC", "PR")
ORIGEM_IBGE = "IBGE"
ORIGEM_2023 = "interpolado 2022–2024"


def populacao_total(interpolar_2023: bool = True) -> pd.DataFrame:
    """municipio (6 dígitos), codigo_municipio (7), uf, ano, populacao_estimada, origem."""
    faltam = [u for u in UFS if not (IBGE_POPULACAO_DIR / f"{u}.csv").exists()]
    if faltam:
        raise SystemExit(f"✗ população do IBGE ausente para {faltam}. Rode python -m src.extract_populacao_ibge.")
    t = pd.concat([pd.read_csv(IBGE_POPULACAO_DIR / f"{u}.csv", dtype={"codigo_municipio": str}) for u in UFS], ignore_index=True)
    if t.duplicated(["codigo_municipio", "ano"]).any():
        raise SystemExit("✗ população do IBGE com município-ano duplicado.")
    t = t[t.populacao_estimada.notna()].copy()
    t["municipio"] = t.codigo_municipio.str[:6]
    t["origem"] = ORIGEM_IBGE
    if interpolar_2023 and not (t.ano == 2023).any():
        larga = t.pivot_table(index=["codigo_municipio", "municipio", "uf"], columns="ano", values="populacao_estimada")
        ok = larga[[2022, 2024]].dropna()
        p23 = ((ok[2022] + ok[2024]) / 2).rename("populacao_estimada").reset_index()
        p23["ano"] = 2023
        p23["origem"] = ORIGEM_2023
        t = pd.concat([t, p23], ignore_index=True)
    return t[["municipio", "codigo_municipio", "uf", "ano", "populacao_estimada", "origem"]].sort_values(["municipio", "ano"], ignore_index=True)
