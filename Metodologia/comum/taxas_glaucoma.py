"""Funções comuns das análises de taxa (04.04 em diante): registros por residência, população, padronização, malhas.

Regras (as mesmas do Explorer e do detalhamento.md):
  - unidade = município/macrorregião/estado de RESIDÊNCIA; residência fora do Sul ou ignorada fica fora;
  - anos sem população (2026) ficam fora do numerador e do denominador; 2023 tem população interpolada desde
    2026-12-03 (plano 0007, tarefa 4);
  - definição de caso (plano 0007): "ampliada" (padrão desde 2026-12-03) = CID de glaucoma OU procedimento
    específico da lista revisada em APAC/BPA individualizado; "cid" = só CID (a base até 2026-12-02);
    "procedimento" = só procedimento. Ver DEFINICOES.
  - taxas agregadas são SOMA(registros) ÷ SOMA(habitantes-ano), nunca média de taxas;
  - padronização direta com população-padrão = Sul no censo de 2010 (8 faixas do estudo);
  - padronização indireta (O/E): esperado = Σ população da unidade na faixa × taxa do Sul na faixa, no mesmo período.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from src.common.config import COMUM_DATA_DIR, DATA_PROCESSED_DIR

FAIXAS = ["0-17 anos", "18-29 anos", "30-39 anos", "40-49 anos", "50-59 anos", "60-69 anos", "70-79 anos", "80+ anos"]
UFS = ["RS", "SC", "PR"]
CUBO_MUN = DATA_PROCESSED_DIR / "glaucoma_cubo_mun.parquet"
POP = DATA_PROCESSED_DIR / "populacao_faixa_mun_ano.parquet"
POP_SEXO = DATA_PROCESSED_DIR / "populacao_faixa_sexo_mun_ano.parquet"
META = DATA_PROCESSED_DIR / "glaucoma_cubo_meta.json"
MALHAS = DATA_PROCESSED_DIR / "malhas_ibge"

GRUPOS_CID = {  # mesmos grupos da análise 04.03
    "H40.1 ângulo aberto": {"H401"},
    "H40.2 ângulo fechado": {"H402"},
    "Secundários e congênito": {"H403", "H404", "H405", "H406", "H42", "H420", "H428", "Q150"},
    "Inespecíficos (H40, H40.8, H40.9)": {"H40", "H408", "H409"},
    "Suspeito (H40.0)": {"H400"},
}


def territorio() -> pd.DataFrame:
    r = pd.read_csv(COMUM_DATA_DIR / "regioes_saude_sul.csv", dtype=str)
    return pd.DataFrame({"municipio": r.codigo_municipio.str[:6], "uf": r.uf, "macrorregiao": r.uf + "-" + r.codigo_macrorregiao_saude})


def rotulos_macro() -> dict:
    return json.loads(META.read_text(encoding="utf-8"))["macro_rotulo"]


DEFINICOES = {  # valor do filtro → valores de `origem_caso` no cubo
    "ampliada": ("cid", "ambos", "procedimento"),
    "cid": ("cid", "ambos"),
    "procedimento": ("procedimento", "ambos"),
}
ROTULO_DEFINICAO = {
    "ampliada": "CID ou procedimento (definição ampliada)",
    "cid": "só CID (definição até 2026-12-02)",
    "procedimento": "só procedimento",
}


def registros_residencia(colunas=("fonte", "ano", "faixa_etaria", "registros"), anos_com_populacao=True,
                         definicao: str = "ampliada") -> pd.DataFrame:
    """Cubo municipal só com residência no Sul, com uf e macrorregião de residência, na definição de caso pedida."""
    if definicao not in DEFINICOES:
        raise ValueError(f"definição de caso desconhecida: {definicao} (use {list(DEFINICOES)})")
    cols = sorted(set(colunas) | {"municipio", "ano", "registros", "origem_caso"})
    # só a janela analítica (até FIM_JANELA_ANALITICA, plano 0011): o cubo guarda competências posteriores, fora das análises
    c = pd.read_parquet(CUBO_MUN, columns=cols, filters=[("origem_caso", "in", list(DEFINICOES[definicao])), ("na_janela", "==", True)])
    for k in cols:
        if k not in ("ano", "registros", "qtd_proc", "valor_rs", "dias_perm"):
            c[k] = c[k].astype(str)
    c["ano"] = c.ano.astype(int)
    c = c.merge(territorio(), on="municipio", how="inner")
    if anos_com_populacao:
        anos = set(pd.read_parquet(POP, columns=["ano"]).ano.astype(int).unique())
        c = c[c.ano.isin(anos)]
    return c


def populacao(sexo=False) -> pd.DataFrame:
    p = pd.read_parquet(POP_SEXO if sexo else POP)
    p["ano"] = p.ano.astype(int)
    return p


def peso_padrao() -> pd.Series:
    p = populacao()
    w = p[p.ano == 2010].groupby("faixa_etaria").populacao.sum().reindex(FAIXAS)
    return w / w.sum()


def taxas(reg: pd.DataFrame, pop: pd.DataFrame, por: list[str], w: pd.Series | None = None) -> pd.DataFrame:
    """Taxa bruta e padronizada (direta) por 100 mil hab.-ano, somando os anos presentes em `reg`/`pop`."""
    w = peso_padrao() if w is None else w
    r = reg.groupby(por + ["faixa_etaria"]).registros.sum()
    p = pop.groupby(por + ["faixa_etaria"]).populacao.sum()
    d = pd.concat([r.rename("registros"), p.rename("populacao")], axis=1).fillna({"registros": 0})
    d = d[d.populacao > 0]
    d["esp"] = d.registros / d.populacao * 1e5
    d["w"] = d.index.get_level_values("faixa_etaria").map(w)
    g = d.groupby(level=por)
    out = pd.DataFrame({
        "registros": g.registros.sum(),
        "populacao": g.populacao.sum(),
        "taxa_bruta": g.registros.sum() / g.populacao.sum() * 1e5,
        "taxa_padronizada": g.apply(lambda x: float((x.esp * x.w).sum() / x.w.sum())),
    })
    return out.reset_index()


def observado_esperado(reg: pd.DataFrame, pop: pd.DataFrame, por: str) -> pd.DataFrame:
    """Razão O/E (padronização indireta) por unidade, com IC 95% de Byar (Poisson). Referência = Sul no mesmo período."""
    ref = reg.groupby("faixa_etaria").registros.sum() / pop.groupby("faixa_etaria").populacao.sum()
    e = pop.assign(esp=pop.populacao * pop.faixa_etaria.map(ref)).groupby(por).esp.sum()
    o = reg.groupby(por).registros.sum().reindex(e.index).fillna(0)
    oe = o / e
    lo = o * (1 - 1 / (9 * o) - 1.96 / (3 * np.sqrt(o))) ** 3 / e
    o1 = o + 1
    hi = o1 * (1 - 1 / (9 * o1) + 1.96 / (3 * np.sqrt(o1))) ** 3 / e
    return pd.DataFrame({"observado": o, "esperado": e, "oe": oe, "ic95_inf": lo, "ic95_sup": hi}).reset_index()


def malha_macros():
    """GeoDataFrames (macrorregiões dissolvidas a partir das malhas municipais do IBGE; estados)."""
    import geopandas as gpd

    mun = pd.concat([gpd.read_file(MALHAS / f"{u}_municipio.geojson") for u in ("41", "42", "43")], ignore_index=True)
    mun["municipio"] = mun.codarea.astype(str).str[:6]
    mun = gpd.GeoDataFrame(mun.merge(territorio(), on="municipio", how="inner"), geometry="geometry", crs=mun.crs)
    macros = mun.dissolve(by="macrorregiao", as_index=False)[["macrorregiao", "uf", "geometry"]]
    estados = mun.dissolve(by="uf", as_index=False)[["uf", "geometry"]]
    if len(macros) != 19:
        raise SystemExit(f"✗ esperadas 19 macrorregiões na malha, vieram {len(macros)}")
    return macros, estados
