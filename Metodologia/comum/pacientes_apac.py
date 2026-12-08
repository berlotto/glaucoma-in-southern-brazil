"""Pacientes em tratamento de glaucoma por APAC, por competência (plano 0007, tarefas 6 e 7).

Unidade: uma APAC distinta (`PA_AUTORIZ`) numa competência = um paciente em tratamento naquele mês. Só APAC
(instrumento P/S) com algum procedimento incluído na definição de caso (`procedimentos_glaucoma`), qualquer CID.

Por que esta unidade: o mesmo tratamento é faturado de dois jeitos. No PR, como procedimento 03.03 (tratamento
oftalmológico de glaucoma, colírio embutido); em SC, como dispensação de colírio 06.04 (uma linha por frasco), com
laudo no AM; o RS usa os dois. Contar registros mede o modo de faturar; contar APAC por mês mede pacientes. Em SC
e RS a contagem foi conferida contra os pacientes distintos dos laudos AM (`apac_glaucoma_laudos`).

Entrada: `raw/sus/sia_glaucoma_procedimento.parquet` (`python -m src.extract_sia_procedimento`).
"""
from __future__ import annotations

import pandas as pd

from src.common.config import DATA_RAW_DIR, na_janela_analitica

ARQUIVO = DATA_RAW_DIR / "sus" / "sia_glaucoma_procedimento.parquet"


def _faixa(idade: pd.Series) -> pd.Series:
    bins = [-1, 17, 29, 39, 49, 59, 69, 79, 200]
    rot = ["0-17 anos", "18-29 anos", "30-39 anos", "40-49 anos", "50-59 anos", "60-69 anos", "70-79 anos", "80+ anos"]
    return pd.cut(pd.to_numeric(idade, errors="coerce"), bins=bins, labels=rot).astype(str).replace("nan", "Não informado")


def apac_mes() -> pd.DataFrame:
    """Uma linha por (APAC, ano, mês), residência no Sul: autoriz, ano, mes, municipio, uf, macrorregiao, faixa_etaria."""
    from src.common import taxas_glaucoma as T
    from src.common.procedimentos_glaucoma import procedimentos_definicao

    incl, _ = procedimentos_definicao()
    d = pd.read_parquet(ARQUIVO, columns=["proc", "docorig", "autoriz", "codigo_municipio_6", "idade", "ano", "mes"])
    d = d[d.docorig.isin(["P", "S"]) & d.proc.isin(list(incl))]
    # Regra única para APAC com linhas divergentes na mesma competência (plano 0008, tarefa 4): fica a linha de menor
    # idade e, empatando, a de menor código de município. Em 2026-12-03: 0 APAC-mês com idade divergente e 162 (de
    # 2.121.926) com município divergente. Antes valia a primeira linha do arquivo (ordem de leitura).
    d = (d.sort_values(["autoriz", "ano", "mes", "idade", "codigo_municipio_6"], na_position="last")
         .drop_duplicates(["autoriz", "ano", "mes"]).rename(columns={"codigo_municipio_6": "municipio"}))
    d["municipio"] = d.municipio.astype(str)
    d["faixa_etaria"] = _faixa(d.idade)
    d = d.merge(T.territorio(), on="municipio", how="inner")
    d["ano"] = d.ano.astype(int)
    d["mes"] = d.mes.astype(int)
    d = d[na_janela_analitica(d.ano, d.mes)]  # janela analítica (plano 0011); desde o plano 0016 o arquivo traz o SIA de 2026-09
    return d[["autoriz", "ano", "mes", "municipio", "uf", "macrorregiao", "faixa_etaria"]]


def conflitos_apac() -> dict:
    """Quantas APAC-mês têm idade, faixa etária ou município divergente entre as linhas (resolvidas pela regra única)."""
    from src.common.procedimentos_glaucoma import procedimentos_definicao

    incl, _ = procedimentos_definicao()
    d = pd.read_parquet(ARQUIVO, columns=["proc", "docorig", "autoriz", "codigo_municipio_6", "idade", "ano", "mes"])
    d = d[d.docorig.isin(["P", "S"]) & d.proc.isin(list(incl))]
    d = d[na_janela_analitica(d.ano.astype(int), d.mes.astype(int))]  # janela analítica, como apac_mes (plano 0018)
    d["faixa"] = _faixa(d.idade)
    g = d.groupby(["autoriz", "ano", "mes"])
    return {"apac_mes": int(g.ngroups), "idade_divergente": int((g.idade.nunique() > 1).sum()),
            "faixa_divergente": int((g.faixa.nunique() > 1).sum()), "municipio_divergente": int((g.codigo_municipio_6.nunique() > 1).sum())}


def pacientes_mes_medio(por: list[str], d: pd.DataFrame | None = None) -> pd.Series:
    """Média mensal de pacientes no ano (soma dos pacientes-mês ÷ meses do ano com dado), agrupada por `por` (inclui 'ano')."""
    d = apac_mes() if d is None else d
    meses = d.groupby("ano").mes.nunique()
    pm = d.groupby(por).size()
    return (pm / meses.reindex(pm.index.get_level_values("ano")).to_numpy()).rename("pacientes_mes_medio")
