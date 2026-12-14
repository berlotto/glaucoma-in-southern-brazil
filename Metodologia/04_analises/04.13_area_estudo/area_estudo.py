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
4. Área e densidade (plano 0022, tarefa 1), acrescentadas ao quadro (`area_km2`, `densidade_hab_km2`):
   - área de cada município da malha municipal de 2022 (`bruto/ibge/malhas/municipios_<UF>.geojson`) sobre o
     elipsoide GRS80 (SIRGAS 2000), `pyproj.Geod(ellps="GRS80").polygon_area_perimeter`: anel externo menos buracos;
   - soma por macrorregião pela tabela territorial em uso; densidade = população do Censo 2022 ÷ área.
   Conferências (podem falhar; o script sai com código 1):
   d. soma por UF a menos de 0,1% da área oficial do IBGE (malha 2022) no PR e em SC. No RS a soma não inclui as
      lagoas dos Patos e Mirim, que não pertencem a nenhum município: a diferença é reportada (informativa), junto
      com a área do polígono da UF da mesma API de malhas;
   e. valores arredondados = Tabela 4 da v11.10 (área em km² inteiros, densidade com uma casa, por macrorregião e total).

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
from pyproj import Geod
from shapely.geometry import Polygon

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
# Área territorial oficial por UF, malha 2022 (IBGE, Anuário Estatístico; valores do prompt do plano 0022)
AREA_OFICIAL_KM2 = {"PR": 199_298.981, "SC": 95_730.690, "RS": 281_707.151}
TOL_AREA_UF = 0.001  # 0,1%
# Tabela 4 da dissertação v11.10, na ordem do rótulo 1..19, e total (conferência e)
V11_10_AREA = [34315, 43048, 80915, 41019, 24452, 49384, 18873, 37232, 34994, 33391, 70268, 9596, 14912, 15295, 7469,
               1511, 11999, 18848, 16101]
V11_10_AREA_TOTAL = 563624
V11_10_DENS = ["57.2", "44.7", "67.4", "51.2", "36.3", "20.3", "62.6", "33.4", "24.6", "141.0", "14.2", "109.5", "99.3",
               "56.1", "181.7", "536.8", "93.6", "33.7", "18.3"]
V11_10_DENS_TOTAL = "53.1"
GEOD = Geod(ellps="GRS80")


def _area_anel(anel) -> float:
    x, y = zip(*anel.coords)
    return abs(GEOD.polygon_area_perimeter(x, y)[0])


def area_km2(geom) -> float:
    """Área geodésica (GRS80) de um polígono ou multipolígono em graus: anel externo menos buracos, em km²."""
    partes = [geom] if isinstance(geom, Polygon) else list(geom.geoms)
    return sum(_area_anel(p.exterior) - sum(_area_anel(i) for i in p.interiors) for p in partes) / 1e6


def conferencias_area(q, area_mun_uf: dict, area_poligono_uf: dict) -> list[dict]:
    out = []
    for uf in ("PR", "SC"):
        dif = area_mun_uf[uf] / AREA_OFICIAL_KM2[uf] - 1
        out.append({"conferencia": f"d. área {uf}: soma dos municípios a menos de 0,1% da área oficial do IBGE (malha 2022)",
                    "passou": abs(dif) < TOL_AREA_UF, "referencia": AREA_OFICIAL_KM2[uf], "obtido": round(area_mun_uf[uf], 3),
                    "detalhe": f"diferença {100 * dif:+.4f}%", "tipo": "conferência"})
    dif = area_mun_uf["RS"] - AREA_OFICIAL_KM2["RS"]
    out.append({"conferencia": "d. área RS: soma dos municípios × área oficial (não inclui as lagoas dos Patos e Mirim)",
                "passou": None, "referencia": AREA_OFICIAL_KM2["RS"], "obtido": round(area_mun_uf["RS"], 3),
                "detalhe": f"diferença {dif:,.1f} km² ({100 * dif / AREA_OFICIAL_KM2['RS']:+.2f}%)", "tipo": "informativa"})
    for uf in ("PR", "SC", "RS"):
        d = area_poligono_uf[uf] / area_mun_uf[uf] - 1
        out.append({"conferencia": f"d. área {uf}: polígono da UF (malhas v3, ufs_brasil.geojson) × soma dos municípios",
                    "passou": None, "referencia": round(area_mun_uf[uf], 3), "obtido": round(area_poligono_uf[uf], 3),
                    "detalhe": f"diferença {100 * d:+.3f}%", "tipo": "informativa"})
    for i, r in enumerate(q.itertuples()):
        a, d = round(r.area_km2), f"{r.densidade_hab_km2:.1f}"
        out.append({"conferencia": f"e. {r.rotulo}. {r.codigo}: área e densidade = Tabela 4 da v11.10",
                    "passou": a == V11_10_AREA[i] and d == V11_10_DENS[i], "referencia": f"{V11_10_AREA[i]}; {V11_10_DENS[i]}",
                    "obtido": f"{a}; {d}", "detalhe": "", "tipo": "conferência"})
    at = q.area_km2.sum()
    dt = f"{q.populacao_censo_2022.sum() / at:.1f}"
    out.append({"conferencia": "e. total: área e densidade = Tabela 4 da v11.10", "passou": round(at) == V11_10_AREA_TOTAL and dt == V11_10_DENS_TOTAL,
                "referencia": f"{V11_10_AREA_TOTAL}; {V11_10_DENS_TOTAL}", "obtido": f"{round(at)}; {dt}", "detalhe": "", "tipo": "conferência"})
    return out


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
    for c in conf:
        c["tipo"] = "conferência"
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

    # área e densidade (plano 0022, tarefa 1)
    malha_mun["area_km2"] = malha_mun.geometry.map(area_km2)
    am = malha_mun.merge(terr[["municipio", "macrorregiao"]], on="municipio", how="left", validate="one_to_one")
    if am.macrorregiao.isna().any():
        raise SystemExit("✗ município da malha sem macrorregião no cálculo da área")
    q["area_km2"] = am.groupby("macrorregiao").area_km2.sum().reindex(q.codigo).to_numpy().round(3)
    q["densidade_hab_km2"] = (q.populacao_censo_2022 / q.area_km2).round(4)
    area_mun_uf = {uf: float(malha_mun.loc[malha_mun.codarea.str[:2] == c, "area_km2"].sum()) for uf, c in COD_UF.items()}
    ufs = gpd.read_file(BRUTO_DIR / "ibge" / "malhas" / "ufs_brasil.geojson")
    area_pol_uf = {uf: area_km2(ufs.loc[ufs.codarea.astype(str) == c].geometry.iloc[0]) for uf, c in COD_UF.items()}
    conf_area = conferencias_area(q, area_mun_uf, area_pol_uf)
    conf += conf_area
    pd.DataFrame(conf).to_csv(AQUI / "tab_conferencias.csv", sep=";", index=False)
    for c in conf_area:
        marca = "·" if c["tipo"] == "informativa" else ("✓" if c["passou"] else "✗")
        print(marca, c["conferencia"], "| ref", c["referencia"], "| obtido", c["obtido"], c["detalhe"])
    if not all(c["passou"] for c in conf_area if c["tipo"] == "conferência"):
        print("✗ conferência da área falhou: parar e reportar (plano 0022). O quadro não foi regravado.")
        return 1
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
