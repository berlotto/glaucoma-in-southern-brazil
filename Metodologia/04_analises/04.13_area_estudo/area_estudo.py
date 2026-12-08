"""Análise 04.13 — área de estudo: mapa de referência das 19 macrorregiões de saúde (plano 0009, tarefa 1).

1. Mapa: as 19 macrorregiões de RS, SC e PR, cada uma com cor e número; limites estaduais em traço forte e
   municipais em traço fino e claro; mapa de localização com o Brasil e o Sul destacado; escala gráfica medida em
   SIRGAS 2000 / Brazil Polyconic (EPSG:5880), norte, sistema de referência e fonte da malha (`comum/cartografia.py`).
   - Geometrias dissolvidas: as mesmas da 04.06/04.12 (`taxas_glaucoma.malha_macros`), sem recálculo próprio.
   - Número do rótulo = índice `area` da 04.12 (o do grafo INLA), lido de `04.12/tab_entrada_modelo.csv`.
   - Cores: vizinhas (pela matriz da 04.12, não recalculada) nunca têm a mesma cor; tons por estado.
2. Quadro `tab_macrorregioes_referencia.csv`: rótulo, UF, macrorregião, código, nº de municípios, nº de regiões de
   saúde, população no Censo 2022 e % com 60 anos ou mais em 2022.
3. Conferências (cada uma pode falhar contra referência independente; se falhar, o script sai com código 1):
   a. nº de municípios por UF na tabela município → macrorregião = nº de feições da malha municipal do IBGE da UF
      (`bruto/ibge/malhas/municipios_<UF>.geojson`), e os conjuntos de códigos coincidem;
   b. população do Censo 2022 por UF (soma das macrorregiões) = total publicado pelo IBGE e = soma do bruto
      SIDRA 9514 (total, todas as idades) da UF;
   c. nenhum município sem macrorregião nem em duas.

Uso: python -m src.analises.area_estudo
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import geopandas as gpd
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd

from src.bruto.comum import BRUTO_DIR
from src.common import cartografia as C
from src.common import taxas_glaucoma as T
from src.common.config import COMUM_DATA_DIR
from src.common.estilo_graficos import aplicar_estilo, decimal_br, milhar_br, salvar

AQUI = Path(__file__).resolve().parent
D0412 = AQUI.parent / "04.12_insumos_bym2"
COD_UF = {"PR": "41", "SC": "42", "RS": "43"}
# Censo 2022, população residente (IBGE, Panorama do Censo 2022 / SIDRA 9514): referência independente da base
CENSO_2022_PUBLICADO = {"PR": 11_444_380, "SC": 7_610_361, "RS": 10_882_965}
TONS = {  # 4 tons por estado (vermelho = RS, azul = SC, verde = PR, como COR_UF)
    "RS": ["#EBA584", "#B8542A", "#F8DDD0", "#D97A50"],
    "SC": ["#9DB1EC", "#3F5FC9", "#DCE3FA", "#6F8ADB"],
    "PR": ["#A3CBAE", "#3F8556", "#DDEDE1", "#6FA77F"],
}
FAIXAS_60 = ["60-69 anos", "70-79 anos", "80+ anos"]


def conferencias(terr, malha_mun, pop22) -> list[dict]:
    out = []
    # a. municípios por UF contra a malha do IBGE
    for uf, c in COD_UF.items():
        tab = set(terr[terr.uf == uf].municipio)
        mal = set(malha_mun[malha_mun.codarea.str[:2] == c].municipio)
        out.append({"conferencia": f"a. municípios {uf}: tabela DATASUS = malha IBGE 2022", "passou": tab == mal and len(tab) == len(mal),
                    "referencia": len(mal), "obtido": len(tab),
                    "detalhe": f"só na tabela: {sorted(tab - mal)[:5]}; só na malha: {sorted(mal - tab)[:5]}"})
    # b. população Censo 2022 por UF
    for uf, c in COD_UF.items():
        obtido = float(pop22[pop22.uf == uf].populacao.sum())
        sidra = json.loads((BRUTO_DIR / "ibge" / "sidra" / "9514_censo2022" / f"{uf}_sexo6794.json").read_text(encoding="utf-8"))
        bruto = sum(float(x["V"]) for x in sidra[1:] if x["D5N"] == "Total")
        pub = CENSO_2022_PUBLICADO[uf]
        out.append({"conferencia": f"b. população {uf} Censo 2022 = total publicado pelo IBGE", "passou": abs(obtido - pub) < 0.5,
                    "referencia": pub, "obtido": round(obtido, 1), "detalhe": ""})
        out.append({"conferencia": f"b. população {uf} Censo 2022 = bruto SIDRA 9514 (total)", "passou": abs(obtido - bruto) < 0.5,
                    "referencia": bruto, "obtido": round(obtido, 1), "detalhe": ""})
    # c. um município, uma macrorregião
    dup = terr.municipio.duplicated(keep=False)
    sem = terr.macrorregiao.isna() | terr.macrorregiao.str.endswith("-")
    out.append({"conferencia": "c. nenhum município em duas macrorregiões", "passou": not dup.any(), "referencia": 0,
                "obtido": int(dup.sum()), "detalhe": ", ".join(terr[dup].municipio.unique()[:5])})
    out.append({"conferencia": "c. nenhum município sem macrorregião", "passou": not sem.any(), "referencia": 0, "obtido": int(sem.sum()), "detalhe": ""})
    mal_sem = set(malha_mun.municipio) - set(terr.municipio)
    out.append({"conferencia": "c. todo município da malha tem macrorregião", "passou": not mal_sem, "referencia": 0, "obtido": len(mal_sem),
                "detalhe": ", ".join(sorted(mal_sem)[:5])})
    return out


def cores(g, A):
    """Cor por área: tom do estado; vizinhas no mesmo estado com tons diferentes (coloração gulosa no grafo da 04.12)."""
    G = nx.from_numpy_array(A)
    cor = {}
    for uf in ("RS", "SC", "PR"):
        idx = [i for i in range(len(g)) if g.uf.iloc[i] == uf]
        sub = G.subgraph(idx)
        col = nx.greedy_color(sub, strategy="largest_first")
        if max(col.values()) >= len(TONS[uf]):
            raise SystemExit(f"✗ coloração de {uf} precisou de {max(col.values()) + 1} tons")
        for i, k in col.items():
            cor[i] = TONS[uf][k]
    return [cor[i] for i in range(len(g))]


def main() -> int:
    aplicar_estilo()
    rot = T.rotulos_macro()
    terr = T.territorio()
    regioes = pd.read_csv(COMUM_DATA_DIR / "regioes_saude_sul.csv", dtype=str)
    regioes["macrorregiao"] = regioes.uf + "-" + regioes.codigo_macrorregiao_saude
    malha_mun = pd.concat([gpd.read_file(BRUTO_DIR / "ibge" / "malhas" / f"municipios_{u}.geojson") for u in COD_UF], ignore_index=True)
    malha_mun["codarea"] = malha_mun.codarea.astype(str)
    malha_mun["municipio"] = malha_mun.codarea.str[:6]
    pop = T.populacao()
    pop22 = pop[pop.ano == 2022]

    conf = conferencias(terr, malha_mun, pop22)
    pd.DataFrame(conf).to_csv(AQUI / "tab_conferencias.csv", sep=";", index=False)
    for c in conf:
        print(("✓" if c["passou"] else "✗"), c["conferencia"], "| ref", c["referencia"], "| obtido", c["obtido"], c["detalhe"] if not c["passou"] else "")
    if not all(c["passou"] for c in conf):
        print("✗ conferência falhou: parar e reportar (plano 0009).")
        return 1

    # quadro de apoio
    ent = pd.read_csv(D0412 / "tab_entrada_modelo.csv", sep=";", decimal=",")
    area = ent.drop_duplicates("macrorregiao").set_index("macrorregiao").area.astype(int)
    p = pop22.groupby("macrorregiao").populacao.sum()
    p60 = pop22[pop22.faixa_etaria.isin(FAIXAS_60)].groupby("macrorregiao").populacao.sum()
    q = pd.DataFrame({
        "rotulo": area,
        "uf": area.index.str[:2],
        "macrorregiao": area.index.map(lambda m: rot.get(m, m).split(" · ")[-1].replace(" E ", " e ").replace(" Do ", " do ")),
        "codigo": area.index,
        "municipios": terr.groupby("macrorregiao").municipio.nunique().reindex(area.index),
        "regioes_saude": regioes.groupby("macrorregiao").regiao_saude.nunique().reindex(area.index),
        "populacao_censo_2022": p.reindex(area.index).round(0).astype(int),
        "pct_60_mais_2022": (100 * p60 / p).reindex(area.index).round(1),
    }).sort_values("rotulo")
    q.to_csv(AQUI / "tab_macrorregioes_referencia.csv", sep=";", decimal=",", index=False)
    tot = q.groupby("uf")[["municipios", "regioes_saude", "populacao_censo_2022"]].sum()
    print(q.to_string(index=False))
    print(tot)

    # mapa
    macros, estados = T.malha_macros()
    A = pd.read_csv(D0412 / "matriz_vizinhanca.csv", sep=";", index_col=0)
    macros = macros.set_index("macrorregiao").loc[A.index].reset_index()  # mesma ordem da matriz (= area 1..19)
    if list(macros.macrorregiao.map(area)) != list(range(1, 20)):
        raise SystemExit("✗ ordem da matriz da 04.12 não bate com o índice area")
    macros["cor"] = cores(macros, A.to_numpy())
    mp, ep = C.projetar(macros), C.projetar(estados)
    mun = C.projetar(gpd.GeoDataFrame(malha_mun, geometry="geometry", crs="EPSG:4674"))

    fig = plt.figure(figsize=(6.3, 7.6))
    ax = fig.add_axes([0.0, 0.17, 0.74, 0.80])
    mp.plot(ax=ax, color=mp.cor, edgecolor="none")
    mun.boundary.plot(ax=ax, color="white", linewidth=0.15, alpha=0.9)
    mp.boundary.plot(ax=ax, color="#555555", linewidth=0.5)
    ep.boundary.plot(ax=ax, color="#111111", linewidth=1.3)
    for _, r in mp.iterrows():
        pt = r.geometry.representative_point()
        ax.text(pt.x, pt.y, str(area[r.macrorregiao]), ha="center", va="center", fontsize=7.5, fontweight="bold", color="#111111",
                bbox=dict(boxstyle="circle,pad=0.18", fc="white", ec="#333333", lw=0.5), zorder=6)
    for uf, (dx, dy) in {"PR": (0.0, 0.0), "SC": (0.0, 0.0), "RS": (0.0, 0.0)}.items():
        pt = ep[ep.uf == uf].geometry.iloc[0]
        b = pt.bounds
        ax.text(b[2] + 15_000 if uf != "RS" else b[2] - 60_000, (b[1] + b[3]) / 2 + (0 if uf != "RS" else -160_000), uf,
                fontsize=10, fontweight="bold", color="#333333", ha="left")
    ax.set_axis_off()
    ax.set_aspect("equal")
    x0, x1 = ax.get_xlim()
    ax.set_xlim(x0, x1 + (x1 - x0) * 0.06)
    km = C.escala(ax, x=0.05, y=0.04, fracao=0.28, fonte=7)
    C.norte(ax, x=0.92, y=0.86)

    # localização
    br = C.projetar(gpd.read_file(BRUTO_DIR / "ibge" / "malhas" / "ufs_brasil.geojson").set_crs("EPSG:4674", allow_override=True))
    br["sul"] = br.codarea.astype(str).isin(COD_UF.values())
    axl = fig.add_axes([0.70, 0.70, 0.29, 0.27])
    br.plot(ax=axl, color=np.where(br.sul, "#444444", "#E4E4E4"), edgecolor="white", linewidth=0.3)
    br.dissolve().boundary.plot(ax=axl, color="#888888", linewidth=0.4)
    axl.set_axis_off()
    axl.set_aspect("equal")
    axl.set_title("Localização", fontsize=7.5, fontweight="normal", loc="center", pad=2)

    # lista de rótulos
    axt = fig.add_axes([0.72, 0.16, 0.28, 0.52])
    axt.set_axis_off()
    yy = 1.0
    for uf in ("PR", "SC", "RS"):
        axt.text(0, yy, {"PR": "Paraná", "SC": "Santa Catarina", "RS": "Rio Grande do Sul"}[uf], fontsize=7.5, fontweight="bold", va="top")
        yy -= 0.05
        for _, r in q[q.uf == uf].iterrows():
            c = mp.loc[mp.macrorregiao == r.codigo, "cor"].iloc[0]
            axt.add_patch(plt.Rectangle((0, yy - 0.028), 0.07, 0.03, color=c, transform=axt.transAxes, clip_on=False))
            axt.text(0.10, yy, f"{r.rotulo}  {r.macrorregiao}", fontsize=6.6, va="top")
            yy -= 0.040
        yy -= 0.02
    fig.text(0.02, 0.985, "Macrorregiões de saúde do Paraná, de Santa Catarina e do Rio Grande do Sul", fontsize=10, fontweight="bold", va="top")
    fig.text(0.02, 0.125,
             f"Traço forte: limite estadual; traço cinza: macrorregião; traço branco fino: município. Cores só identificam as macrorregiões "
             f"(sem escala de valor);\nvizinhas não repetem cor. Números = índice da área no modelo espacial. Escala gráfica de {km:g} km.",
             fontsize=6.6, color="#555555", va="top", wrap=True)
    fig.text(0.02, 0.075, f"{C.SRC}.\n{C.FONTE_MALHA}.\nMunicípio → macrorregião: tabela de regiões de saúde do DATASUS.",
             fontsize=6.6, color="#555555", va="top")
    salvar(fig, AQUI / "fig_mapa_referencia_macrorregioes.png", dpi=300)
    plt.close(fig)
    print("escala gráfica:", km, "km")
    print("Total municípios:", int(q.municipios.sum()), "| regiões de saúde:", int(q.regioes_saude.sum()),
          "| população 2022:", milhar_br(q.populacao_censo_2022.sum()), "| 60+ Sul:", decimal_br(100 * p60.sum() / p.sum(), 1), "%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
