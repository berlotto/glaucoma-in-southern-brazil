"""Primeiro ajuste do modelo espacial BYM2 (plano 0010, tarefa 8).

As regras de decisão foram fixadas e commitadas antes do primeiro ajuste em
`00_planejamento/planos/0010/008_regras_decisao.md` (commit f47dbf7). Este script não as altera; ele:
  1. prepara os conjuntos de dados (principal, sensibilidades, escala de região de saúde) em `entrada/`;
  2. confere os insumos contra referências independentes (pode falhar; código 1);
  3. chama `bym2.R` (R 4.5.3 + R-INLA), que ajusta os modelos e grava as tabelas em `saida/`;
  4. faz os mapas (RR e probabilidade de excedência) com `comum/cartografia.py`.

Conjuntos (uma linha por área × ano, 2016–2025; colunas area, ano, uf, y, E):
  principal                 y = round(média mensal de pacientes), E = esperado da média mensal (04.12)
  s1_pacientes_mes          y = soma de pacientes-mês, E = esperado de pacientes-mês (04.12)
  s2a_registros_com_h400    y = registros (definição ampliada), E = esperado (04.12)
  s2b_registros_sem_h400    y = registros sem o CID H40.0, E recalculado pela mesma padronização indireta
  s4a_limite_inferior_rs    y = round(média mensal) da contagem 3c da 04.15, E recalculado
  s4b_sem_consulta          y = round(média mensal) da contagem 3d da 04.15, E recalculado
  (s3 = Poisson no conjunto principal; feito no R)
  regiao_saude              y = round(média mensal de pacientes) por região de saúde (69), E recalculado

Conferências dos insumos:
  - o conjunto principal é a tabela da 04.12 (190 linhas, sem célula vazia);
  - recalcular a média mensal e o esperado da contagem atual com as funções desta análise reproduz a 04.12 (igualdade exata a 4 casas,
    a precisão com que a 04.12 grava; corrigido no plano 0013);
  - recalcular registros e esperado com H40.0 reproduz a 04.12;
  - na região de saúde: Σ y e Σ E por UF × ano = os da macrorregião (antes do arredondamento); vizinhança simétrica,
    toda região com vizinho e grafo conexo (as conferências da 04.12).

Uso: python -m src.analises.modelo_espacial [--so-preparar]
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.common import taxas_glaucoma as T
from src.common.config import COMUM_DATA_DIR, DATA_ROOT_DIR, METODOLOGIA_DIR

AQUI = Path(__file__).resolve().parent
ENT, SAI = AQUI / "entrada", AQUI / "saida"
A = METODOLOGIA_DIR / "04_analises"
T12 = A / "04.12_insumos_bym2"
JANELA = (2016, 2025)
RSCRIPT = Path(os.environ.get("RSCRIPT", r"C:\Program Files\R\R-4.5.3\bin\Rscript.exe"))


# ------------------------------------------------------------------ utilitários
def media_mensal(b: pd.DataFrame, por: list[str]) -> pd.DataFrame:
    """Como a 04.11: pacientes-mês ÷ meses do ano com dado."""
    meses = b.groupby("ano").mes.nunique()
    g = b.groupby(por).pacientes.sum().rename("pacientes_mes").reset_index()
    g["media_mensal"] = g.pacientes_mes / g.ano.map(meses)
    return g


def esperado(obs: pd.DataFrame, pop: pd.DataFrame, area: str, col: str) -> pd.Series:
    """Padronização indireta como a 04.12: taxas do Sul por faixa somadas em 2016–2025 × população da área na faixa e no ano."""
    o = obs[obs.ano.between(*JANELA) & (obs.faixa_etaria != "Não informado")]
    p = pop[pop.ano.between(*JANELA)]
    ref = o.groupby("faixa_etaria")[col].sum() / p.groupby("faixa_etaria").populacao.sum()
    return p.assign(e=p.populacao * p.faixa_etaria.map(ref)).groupby([area, "ano"]).e.sum()


def base_variantes() -> dict[str, pd.DataFrame]:
    """Pacientes por município × faixa × ano × mês nas variantes atual, 3c e 3d (mesmo código da 04.15)."""
    from src.analises.validacao_pacientes import base, flags_apac_mes
    from src.common.pacientes_apac import apac_mes
    a = apac_mes().merge(flags_apac_mes(), on=["autoriz", "ano", "mes"], how="left", validate="one_to_one")
    a["grupo"] = np.where(a.t0604, "B", "A")
    c = a.groupby(["municipio", "ano", "mes", "grupo"]).size().unstack("grupo", fill_value=0)
    fator = (np.maximum(c.A, c.B) / (c.A + c.B)).rename("fator")
    fa = fator.reindex(pd.MultiIndex.from_frame(a[["municipio", "ano", "mes"]])).to_numpy()
    return {"atual": base(a.assign(peso=1.0)),
            "3c": base(a.assign(peso=np.where(a.uf.eq("RS"), fa, 1.0))),
            "3d": base(a.assign(peso=np.where(a.so_consulta, 0.0, 1.0)))}


def regioes() -> pd.DataFrame:
    r = pd.read_csv(COMUM_DATA_DIR / "regioes_saude_sul.csv", dtype=str)
    return pd.DataFrame({"municipio": r.codigo_municipio.str[:6], "regiao": r.uf + " · " + r.regiao_saude})


def vizinhanca_regioes(reg: pd.DataFrame):
    import geopandas as gpd
    import networkx as nx
    mun = pd.concat([gpd.read_file(T.MALHAS / f"{u}_municipio.geojson") for u in ("41", "42", "43")], ignore_index=True)
    mun["municipio"] = mun.codarea.astype(str).str[:6]
    mun = gpd.GeoDataFrame(mun.merge(reg, on="municipio", how="inner"), geometry="geometry", crs=mun.crs)
    g = mun.dissolve(by="regiao", as_index=False)[["regiao", "geometry"]].sort_values("regiao").reset_index(drop=True)
    n = len(g)
    Am = np.zeros((n, n), int)
    sidx = g.sindex
    for i in range(n):
        for j in sidx.query(g.geometry[i], predicate="intersects"):
            if j > i and (g.geometry[i].touches(g.geometry[j]) or g.geometry[i].intersects(g.geometry[j])):
                Am[i, j] = Am[j, i] = 1
    G = nx.from_numpy_array(Am)
    conf = [{"conferencia": "região de saúde: matriz simétrica e diagonal zero", "passou": bool((Am == Am.T).all() and np.diag(Am).sum() == 0), "detalhe": f"{n} regiões"},
            {"conferencia": "região de saúde: toda região com ≥ 1 vizinho", "passou": bool(Am.sum(1).min() >= 1),
             "detalhe": f"vizinhos: mín {Am.sum(1).min()}, máx {Am.sum(1).max()}, média {Am.sum(1).mean():.2f}"},
            {"conferencia": "região de saúde: grafo conexo", "passou": nx.is_connected(G), "detalhe": f"{nx.number_connected_components(G)} componente(s); {int(Am.sum() / 2)} pares"}]
    return g, Am, conf


def grafo_inla(Am, caminho: Path):
    linhas = [str(len(Am))]
    for i in range(len(Am)):
        v = np.flatnonzero(Am[i]) + 1
        linhas.append(" ".join(map(str, [i + 1, len(v), *v])))
    caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def gravar(nome: str, d: pd.DataFrame):
    d = d[["area", "nome", "uf", "ano", "y", "E"]].sort_values(["ano", "area"])
    assert d.notna().all().all() and (d.E > 0).all(), nome
    d.to_csv(ENT / f"{nome}.csv", index=False)


# ------------------------------------------------------------------ preparação
def preparar() -> list[dict]:
    ENT.mkdir(exist_ok=True)
    conf = []
    t12 = pd.read_csv(T12 / "tab_entrada_modelo.csv", sep=";", decimal=",")
    areas = t12[["macrorregiao", "area"]].drop_duplicates().set_index("macrorregiao").area
    conf.append({"conferencia": "principal = tabela da 04.12 (190 linhas, sem vazio)", "passou": bool(len(t12) == 190 and t12.notna().all().all()), "detalhe": f"{len(t12)} linhas"})
    base_ = t12.assign(nome=t12.nome)
    gravar("principal", base_.assign(y=np.round(t12.media_mensal).astype(int), E=t12.esperado_media_mensal))
    gravar("s1_pacientes_mes", base_.assign(y=t12.pacientes_mes.astype(int), E=t12.esperado_pacientes_mes))
    gravar("s2a_registros_com_h400", base_.assign(y=t12.registros.astype(int), E=t12.esperado_registros))
    shutil.copy(T12 / "vizinhanca_inla.graph", ENT / "macro.graph")
    shutil.copy(T12 / "matriz_vizinhanca.csv", ENT / "macro_matriz.csv")

    pop = T.populacao()
    chave = ["macrorregiao", "ano"]
    # registros sem H40.0
    reg = T.registros_residencia(("cid", "faixa_etaria", "ano", "registros"), definicao="ampliada")
    for nome, r in (("com", reg), ("sem", reg[reg.cid != "H400"])):
        o = r.groupby(["macrorregiao", "faixa_etaria", "ano"]).registros.sum().reset_index()
        y = o.groupby(chave).registros.sum()
        E = esperado(o, pop, "macrorregiao", "registros")
        d = pd.DataFrame({"y": y, "E": E}).reset_index()
        d = d[d.ano.between(*JANELA)].merge(t12[["macrorregiao", "ano", "area", "nome", "uf", "registros", "esperado_registros"]], on=chave)
        if nome == "com":
            # a 04.12 grava com 4 casas: a comparação é exata depois de arredondar o recálculo a 4 casas
            n_dif = int(((d.y.round(4) != d.registros) | (d.E.round(4) != d.esperado_registros)).sum())
            conf.append({"conferencia": "registros e esperado com H40.0 recalculados = 04.12 (igual a 4 casas)", "passou": bool(n_dif == 0 and len(d) == 190), "detalhe": f"{n_dif} células diferentes de {len(d)}"})
        else:
            gravar("s2b_registros_sem_h400", d.assign(y=d.y.astype(int)))

    # contagens alternativas da 04.15
    bv = base_variantes()
    macro_atual = None
    for k, nome in (("atual", None), ("3c", "s4a_limite_inferior_rs"), ("3d", "s4b_sem_consulta")):
        o = media_mensal(bv[k], ["macrorregiao", "faixa_etaria", "ano"]).rename(columns={"media_mensal": "mm"})
        y = o.groupby(chave).mm.sum()
        E = esperado(o, pop, "macrorregiao", "mm")
        d = pd.DataFrame({"mm": y, "E": E}).reset_index()
        d = d[d.ano.between(*JANELA)].merge(t12[["macrorregiao", "ano", "area", "nome", "uf", "media_mensal", "esperado_media_mensal"]], on=chave)
        if k == "atual":
            n_dif = int(((d.mm.round(4) != d.media_mensal) | (d.E.round(4) != d.esperado_media_mensal)).sum())
            conf.append({"conferencia": "média mensal e esperado da contagem atual recalculados = 04.12 (igual a 4 casas)", "passou": bool(n_dif == 0 and len(d) == 190), "detalhe": f"{n_dif} células diferentes de {len(d)}"})
            macro_atual = d.assign(uf=d.macrorregiao.str[:2]).groupby(["uf", "ano"])[["mm", "E"]].sum()
        else:
            gravar(nome, d.assign(y=np.round(d.mm).astype(int)))

    # região de saúde
    rg = regioes()
    g, Am, cv = vizinhanca_regioes(rg)
    conf += cv
    idx = pd.Series(np.arange(1, len(g) + 1), index=g.regiao)
    grafo_inla(Am, ENT / "regiao.graph")
    pd.DataFrame(Am, index=g.regiao, columns=g.regiao).to_csv(ENT / "regiao_matriz.csv")
    b = bv["atual"].merge(rg, on="municipio", how="left")
    assert b.regiao.notna().all()
    o = media_mensal(b, ["regiao", "uf", "faixa_etaria", "ano"]).rename(columns={"media_mensal": "mm"})
    popr = pop.merge(rg, on="municipio", how="left")
    y = o.groupby(["regiao", "ano"]).mm.sum()
    E = esperado(o, popr, "regiao", "mm")
    d = pd.DataFrame({"mm": y, "E": E}).reset_index()
    d = d[d.ano.between(*JANELA)]
    d["uf"] = d.regiao.str[:2]
    tot_r = d.groupby(["uf", "ano"])[["mm", "E"]].sum()
    dif = max((tot_r.mm - macro_atual.mm).abs().max(), (tot_r.E - macro_atual.E).abs().max())
    conf.append({"conferencia": "região de saúde: Σ média mensal e Σ esperado por UF × ano = macrorregiões (recálculo conferido com a 04.12)", "passou": bool(dif < 1e-6 and len(d) == 690),
                 "detalhe": f"{len(d)} linhas; dif. máx. {dif:.2e}"})
    d["area"] = d.regiao.map(idx)
    gravar("regiao_saude", d.assign(nome=d.regiao, y=np.round(d.mm).astype(int)))
    return conf


# ------------------------------------------------------------------ figuras
def mapas():
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap, LogNorm, Normalize
    from src.common import cartografia as C
    from src.common.estilo_graficos import AZUL, VERMELHO, aplicar_estilo, decimal_br, salvar
    aplicar_estilo()
    rr = pd.read_csv(SAI / "rr_area.csv")
    rr = rr[rr.modelo == "principal"].copy()
    t12 = pd.read_csv(T12 / "tab_entrada_modelo.csv", sep=";", decimal=",")
    m = t12[["macrorregiao", "area"]].drop_duplicates()
    rr = rr.merge(m, on="area").set_index("macrorregiao")
    macros, estados = T.malha_macros()
    cmap = LinearSegmentedColormap.from_list("rr", [AZUL, "#8FA3E8", "#FFFFFF", "#E9A27E", VERMELHO])
    lim = float(np.exp(np.abs(np.log(rr.rr_mediana)).max()))
    fig, axs = C.painel_duplo(altura=5.6)
    nrr = LogNorm(1 / lim, lim)
    C.mapa_valores(axs[0], macros, estados, rr.rr_mediana, cmap, nrr, "Risco relativo (mediana posterior)", lambda v: decimal_br(v, 2))
    cexc = LinearSegmentedColormap.from_list("exc", [AZUL, "#FFFFFF", VERMELHO])
    C.mapa_valores(axs[1], macros, estados, rr.p_rr_maior_1, cexc, Normalize(0, 1), "Probabilidade posterior de RR > 1", lambda v: decimal_br(v, 2))
    fig.suptitle("Modelo BYM2: pacientes em tratamento de glaucoma por macrorregião, 2016–2025", fontsize=10, fontweight="bold", x=0.02, ha="left", y=0.995)
    cb = C.barra_cor(fig, cmap, nrr, "Risco relativo\n" + C.texto_classes("continua_log", 1 / lim, lim, lambda v: decimal_br(v, 2)), ret=(0.06, 0.20, 0.40, 0.018), fonte=6)
    from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator
    cb.ax.xaxis.set_major_locator(FixedLocator([t for t in (0.25, 0.5, 1, 2, 4) if 1 / lim <= t <= lim]))
    cb.ax.xaxis.set_minor_locator(NullLocator())
    cb.ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: decimal_br(v, 2).rstrip("0").rstrip(",")))
    cb2 = C.barra_cor(fig, cexc, Normalize(0, 1), "P(RR > 1)\n" + C.texto_classes("continua", 0, 1, lambda v: decimal_br(v, 2)), ret=(0.55, 0.20, 0.40, 0.018), fonte=6)
    cb2.ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: decimal_br(v, 1)))
    fig.text(0.02, 0.035, "Binomial negativa; contagem = média mensal de pacientes (APAC distinta por competência) arredondada; esperado por padronização indireta "
             "(taxas do Sul por faixa, 2016–2025).\nEfeito fixo de estado + BYM2 + RW2 no ano. RR = média 2016–2025 dos efeitos, relativo ao Sul. Classificação: "
             "P(RR > 1) > 0,95 elevado; < 0,05 reduzido.", fontsize=5.8, color="#555555")
    C.nota_figura(fig, x=0.02, y=0.0, fonte=5.8)
    salvar(fig, AQUI / "fig_mapa_rr_excedencia.png", dpi=300)
    plt.close(fig)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--so-preparar", action="store_true")
    ap.add_argument("--so-figuras", action="store_true", help="refaz só os mapas a partir de saida/ (sem reajustar)")
    arg = ap.parse_args(argv)
    conf = preparar()
    pd.DataFrame(conf).to_csv(AQUI / "tab_conferencias_insumos.csv", sep=";", index=False)
    for c in conf:
        print(("✓" if c["passou"] else "✗"), c["conferencia"], "|", c.get("detalhe", ""))
    if not all(c["passou"] for c in conf):
        return 1
    if arg.so_preparar:
        return 0
    if arg.so_figuras:
        mapas()
        return 0
    SAI.mkdir(exist_ok=True)
    env = dict(os.environ)
    env["PATH"] = str(RSCRIPT.parent) + os.pathsep + env.get("PATH", "")
    tmp = DATA_ROOT_DIR / "tmp" / "r_tmp"  # mesma pasta do pós hoc; antes um padrão absoluto no código (plano 0016)
    tmp.mkdir(parents=True, exist_ok=True)
    env["TMPDIR"] = env["TMP"] = env["TEMP"] = str(tmp)
    r = subprocess.run([str(RSCRIPT), str(AQUI / "bym2.R"), str(ENT), str(SAI)], env=env)
    if r.returncode != 0:
        print("✗ bym2.R terminou com erro")
        return 1
    mapas()
    return 0


if __name__ == "__main__":
    sys.exit(main())
