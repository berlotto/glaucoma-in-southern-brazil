"""Análise 04.06 — desigualdade territorial (Bloco 4), por macrorregião de saúde de residência.

 10. Mapa coroplético da taxa padronizada por idade (padrão Sul 2010): 2010–2012 × 2022–2024, mesma escala.
     2023 entra com população interpolada (plano 0007). Definição de caso ampliada (CID ou procedimento); as saídas
     só por CID estão em `_definicao_cid/`. Taxa do período = soma dos registros ÷ soma
     dos habitantes-ano (média anual).
 11. Boxplot das taxas padronizadas das macrorregiões, agrupado por estado, nos dois períodos; decomposição da
     variância (log das taxas) entre estados × dentro dos estados.
 12. Razão observado/esperado (padronização indireta; referência = Sul no mesmo período, 8 faixas etárias),
     2022–2024, escala divergente em log centrada em 1; painéis com todos os registros e sem o suspeito (H40.0).
     IC 95% de Byar na tabela.

Malhas: municipais do IBGE (processed/malhas_ibge), dissolvidas por macrorregião (comum/taxas_glaucoma.malha_macros).
Uso: python -m src.analises.desigualdade_territorial
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, LogNorm, Normalize

from src.common import cartografia as C
from src.common import taxas_glaucoma as T
from src.common.estilo_graficos import AZUL, CMAP_PCT, COR_UF, VERMELHO, aplicar_estilo, decimal_br, milhar_br, salvar

AQUI = Path(__file__).resolve().parent
P1, P2 = [2010, 2011, 2012], [2022, 2023, 2024]  # 2023 com população interpolada desde 2026-12-03 (plano 0007)
ROT_P = {"P1": "2010–2012", "P2": "2022–2024"}
CMAP_OE = LinearSegmentedColormap.from_list("oe", [AZUL, "#8FA3E8", "#FFFFFF", "#E9A27E", VERMELHO])


def mapa(ax, macros, estados, valores, cmap, norm, titulo, fmt):
    g = macros.merge(valores.rename("v"), left_on="macrorregiao", right_index=True, how="left")
    g.plot(ax=ax, column="v", cmap=cmap, norm=norm, edgecolor="white", linewidth=0.6, missing_kwds={"color": "#E9E9E9"})
    estados.boundary.plot(ax=ax, color="#333333", linewidth=1.1)
    for _, r in g.iterrows():
        p = r.geometry.representative_point()
        ax.text(p.x, p.y, fmt(r.v), ha="center", va="center", fontsize=7, color="#111111",
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.75))
    ax.set_title(titulo, fontsize=11.5)
    ax.set_axis_off()
    ax.set_aspect(1 / np.cos(np.radians(-27)))


def main() -> int:
    aplicar_estilo()
    rot = T.rotulos_macro()
    reg = T.registros_residencia(("cid", "faixa_etaria", "ano", "registros"))
    pop = T.populacao()
    w = T.peso_padrao()
    macros, estados = T.malha_macros()

    # ---------------- item 10 e 11: taxas padronizadas por macro, dois períodos
    tx = {}
    for k, anos in (("P1", P1), ("P2", P2)):
        t = T.taxas(reg[reg.ano.isin(anos)], pop[pop.ano.isin(anos)], ["macrorregiao"], w).set_index("macrorregiao")
        t["uf"] = t.index.str[:2]
        t["nome"] = t.index.map(lambda m: rot.get(m, m))
        tx[k] = t
    tab = pd.concat({ROT_P[k]: v[["nome", "uf", "registros", "populacao", "taxa_bruta", "taxa_padronizada"]] for k, v in tx.items()}, axis=1)
    tab.round(2).to_csv(AQUI / "tab10_taxa_padronizada_macro.csv", sep=";", decimal=",")

    vmax = max(tx["P1"].taxa_padronizada.max(), tx["P2"].taxa_padronizada.max())
    norm = Normalize(0, vmax)
    fig, axs = C.painel_duplo()
    for ax, k in zip(axs, ("P1", "P2")):
        C.mapa_valores(ax, macros, estados, tx[k].taxa_padronizada, CMAP_PCT, norm, ROT_P[k], lambda v: milhar_br(v) if pd.notna(v) else "—")
    cb = C.barra_cor(fig, CMAP_PCT, norm,
                     "Registros por 100 mil hab.-ano, padronizada por idade. "
                     + C.texto_classes("continua", 0, vmax, milhar_br) + "; mesma escala nos dois períodos")
    cb.ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(milhar_br))
    fig.suptitle("Taxa padronizada por idade por macrorregião de saúde de residência", x=0.02, y=0.995, va="top", ha="left", fontweight="bold", fontsize=9.5)
    fig.text(0.02, 0.045, "Padronização direta, população-padrão Sul 2010 (8 faixas). Registro de atendimento no SUS, não prevalência.",
             fontsize=6.3, color="#555555")
    C.nota_figura(fig, x=0.02, y=0.0, fonte=6)
    salvar(fig, AQUI / "fig10_mapa_taxa_padronizada_macro.png", dpi=300)
    plt.close(fig)

    # boxplot por estado, dois períodos
    fig, ax = plt.subplots(figsize=(11, 5.6))
    pos, dados, cores = [], [], []
    rng = np.random.default_rng(42)
    for i, uf in enumerate(T.UFS):
        for j, (k, cor) in enumerate((("P1", "#E9A27E"), ("P2", VERMELHO))):
            v = tx[k][tx[k].uf == uf].taxa_padronizada.to_numpy()
            x = i * 3 + j
            pos.append(x); dados.append(v); cores.append(cor)
            ax.scatter(x + rng.uniform(-0.12, 0.12, len(v)), v, s=16, color="#222222", zorder=3, alpha=0.75)
    bp = ax.boxplot(dados, positions=pos, widths=0.6, patch_artist=True, showfliers=False, medianprops=dict(color="#111111", linewidth=1.6))
    for b, c in zip(bp["boxes"], cores):
        b.set_facecolor(c); b.set_alpha(0.55); b.set_edgecolor("#555555")
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(milhar_br))
    ax.set_xticks([0.5, 3.5, 6.5], T.UFS)
    ax.set_ylabel("Taxa padronizada por 100 mil hab.-ano (log)")
    ax.legend(handles=[matplotlib.patches.Patch(color="#E9A27E", alpha=0.55, label=ROT_P["P1"]), matplotlib.patches.Patch(color=VERMELHO, alpha=0.55, label=ROT_P["P2"])])
    ax.set_title("Taxas padronizadas das macrorregiões, por estado")
    fig.text(0.06, -0.02, "Cada ponto é uma macrorregião (PR 4, RS 7, SC 8). Escala log. Caixa = quartis; traço = mediana.", fontsize=8.5, color="#555555")
    salvar(fig, AQUI / "fig11_boxplot_macro_por_estado.png")
    plt.close(fig)

    decomp = []
    for k in ("P1", "P2"):
        y = np.log(tx[k].taxa_padronizada)
        g = tx[k].uf
        total = ((y - y.mean()) ** 2).sum()
        entre = sum(len(y[g == u]) * (y[g == u].mean() - y.mean()) ** 2 for u in T.UFS)
        decomp.append({"periodo": ROT_P[k], "pct_variancia_entre_estados": 100 * entre / total, "pct_dentro_dos_estados": 100 * (1 - entre / total),
                       **{f"amplitude_{u}_max_min": tx[k][g == u].taxa_padronizada.max() / tx[k][g == u].taxa_padronizada.min() for u in T.UFS},
                       **{f"mediana_{u}": tx[k][g == u].taxa_padronizada.median() for u in T.UFS}})
    decomp = pd.DataFrame(decomp)
    decomp.round(2).to_csv(AQUI / "tab11_decomposicao_variancia.csv", index=False, sep=";", decimal=",")

    # ---------------- item 12: O/E 2022–2024
    r2, p2 = reg[reg.ano.isin(P2)], pop[pop.ano.isin(P2)]
    oe = {"todos": T.observado_esperado(r2, p2, "macrorregiao").set_index("macrorregiao"),
          "sem_h400": T.observado_esperado(r2[r2.cid != "H400"], p2, "macrorregiao").set_index("macrorregiao")}
    lim = max(max(1 / v.oe.min(), v.oe.max()) for v in oe.values())
    normoe = LogNorm(1 / lim, lim)
    fig, axs = C.painel_duplo()
    for ax, (k, titulo) in zip(axs, (("todos", "Todos os registros"), ("sem_h400", "Sem o suspeito (H40.0)"))):
        C.mapa_valores(ax, macros, estados, oe[k].oe, CMAP_OE, normoe, titulo, lambda v: decimal_br(v, 2) if pd.notna(v) else "—")
    cb = C.barra_cor(fig, CMAP_OE, normoe,
                     "Observado / esperado (1 = igual ao Sul). " + C.texto_classes("continua_log", 1 / lim, lim, lambda v: decimal_br(v, 2)))
    ticks = [t for t in (0.05, 0.1, 0.25, 0.5, 1, 2, 4, 10, 20) if 1 / lim <= t <= lim]
    cb.set_ticks(ticks, labels=[decimal_br(t, 2 if t < 1 else 0) for t in ticks])
    cb.ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    fig.suptitle("Razão observado/esperado de registros por macrorregião de residência, 2022–2024", x=0.02, y=0.995, va="top", ha="left", fontweight="bold", fontsize=9.5)
    fig.text(0.02, 0.045, "Padronização indireta: esperado = população da macrorregião em cada faixa etária × taxa do Sul na faixa (2022–2024). "
             "Azul: abaixo do Sul; vermelho: acima.", fontsize=6.3, color="#555555")
    C.nota_figura(fig, x=0.02, y=0.0, fonte=6)
    salvar(fig, AQUI / "fig12_mapa_observado_esperado.png", dpi=300)
    plt.close(fig)
    tab12 = pd.concat({k: v for k, v in oe.items()}, axis=1)
    tab12.insert(0, "nome", tab12.index.map(lambda m: rot.get(m, m)))
    tab12.round(3).to_csv(AQUI / "tab12_observado_esperado_2022_2024.csv", sep=";", decimal=",")

    print("item 10 — taxa padronizada por macro:")
    print(pd.DataFrame({"nome": tx["P1"].nome, "P1": tx["P1"].taxa_padronizada.round(0), "P2": tx["P2"].taxa_padronizada.round(0)}).sort_values("P2").to_string())
    print("item 11:\n", decomp.round(2).T.to_string())
    print("item 12 — O/E (todos | sem H400):")
    print(pd.DataFrame({"nome": tab12.nome, "oe": oe["todos"].oe.round(2), "ic": oe["todos"].ic95_inf.round(2).astype(str) + "–" + oe["todos"].ic95_sup.round(2).astype(str),
                        "oe_sem_h400": oe["sem_h400"].oe.round(2)}).sort_values("oe").to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
