"""Análise 04.07 — queda e recuperação de 2020 por macrorregião (Bloco 5).

 13. Índice anual de registros com base 100 em 2019, uma linha fina por macrorregião de residência e a mediana em
     destaque, SIA e SIH em painéis separados (04.03 mostrou que os dois sistemas reagiram de forma oposta a 2020).
     Hipótese informada pelo pesquisador: as macrorregiões que não voltaram ao patamar são as de taxa basal mais baixa.
     Teste descritivo: correlação de Spearman (n = 19) entre a taxa padronizada de 2019 (base) e o índice de 2022
     (recuperação); "não voltou" = índice de 2022 < 100. Com 19 unidades, o teste tem pouco poder; é exploratório.

Usa contagens (não taxas) para o índice; o ano de 2023 entra no índice (não precisa de população). A taxa basal de
2019 é padronizada por idade (padrão Sul 2010). Uso: python -m src.analises.choque_2020
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
import matplotlib.ticker

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from src.common import taxas_glaucoma as T
from src.common.estilo_graficos import AZUL, VERMELHO, aplicar_estilo, decimal_br, salvar

AQUI = Path(__file__).resolve().parent
ANOS = list(range(2017, 2026))


def main() -> int:
    aplicar_estilo()
    rot = T.rotulos_macro()
    reg = T.registros_residencia(("fonte", "faixa_etaria", "ano", "registros"), anos_com_populacao=False)
    pop = T.populacao()
    resumo = {}
    fig, axs = plt.subplots(1, 2, figsize=(14, 5.6), sharey=False)
    for ax, (fonte, cor) in zip(axs, (("SIA", VERMELHO), ("SIH", AZUL))):
        c = reg[(reg.fonte == fonte) & reg.ano.isin(ANOS)].groupby(["macrorregiao", "ano"]).registros.sum().unstack().reindex(columns=ANOS).fillna(0)
        base = c[2019]
        idx = c.div(base.replace(0, np.nan), axis=0) * 100
        for m, linha in idx.iterrows():
            ax.plot(ANOS, linha.values, color=cor, alpha=0.28, linewidth=0.9)
        med = idx.median()
        ax.plot(ANOS, med.values, color=cor, linewidth=3.0, marker="o", markersize=4.5, label="Mediana das macrorregiões")
        ax.axhline(100, color="#444444", linewidth=1.0)
        ax.axvspan(2019.5, 2020.5, color="#E8E8E8", alpha=0.6, lw=0)
        ax.set_yscale("log")
        ticks = [12.5, 25, 50, 100, 200, 400, 800]
        ax.set_yticks(ticks, [decimal_br(t, 1 if t < 25 else 0) for t in ticks])
        ax.minorticks_off()
        ax.set_xticks(ANOS[::2])
        ax.set_title(f"{fonte} (registros em 2019 por macrorregião: {int(base.min())}–{int(base.max()):,})".replace(",", "."), fontsize=11)
        ax.legend()
        # base: taxa padronizada 2019 (SIA+SIH separados)
        t19 = T.taxas(reg[(reg.fonte == fonte) & (reg.ano == 2019)], pop[pop.ano == 2019], ["macrorregiao"]).set_index("macrorregiao").taxa_padronizada
        d = pd.DataFrame({"nome": [rot.get(m, m) for m in idx.index], "registros_2019": base, "taxa_padronizada_2019": t19.reindex(idx.index),
                          **{f"indice_{a}": idx[a] for a in (2020, 2021, 2022, 2024, 2025)}})
        d["voltou_2022"] = d.indice_2022 >= 100
        rho, p = spearmanr(d.taxa_padronizada_2019, d.indice_2022, nan_policy="omit")
        d.round(1).to_csv(AQUI / f"tab13_indice_2019_{fonte.lower()}.csv", sep=";", decimal=",")
        resumo[fonte] = {"mediana_2020": float(med[2020]), "mediana_2021": float(med[2021]), "mediana_2022": float(med[2022]),
                         "abaixo_de_100_em_2020": int((idx[2020] < 100).sum()), "nao_voltaram_2022": d[~d.voltou_2022].nome.tolist(),
                         "spearman_base_x_indice2022": float(rho), "p": float(p)}
    axs[0].set_ylabel("Índice de registros (2019 = 100, escala log)")
    fig.suptitle("Queda e recuperação de 2020 por macrorregião de residência", x=0.05, ha="left", fontweight="bold", fontsize=13)
    fig.text(0.05, -0.02, "Linhas finas: as 19 macrorregiões; linha grossa: mediana. Faixa cinza: 2020. Contagens anuais de registros (2023 incluído). "
             "SIH tem poucas dezenas a centenas de registros por macrorregião e ano: variações grandes são esperadas.", fontsize=8.5, color="#555555")
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    salvar(fig, AQUI / "fig13_indice_2019_macro.png")
    plt.close(fig)

    # dispersão: base × recuperação
    fig, axs = plt.subplots(1, 2, figsize=(13, 5.0))
    for ax, (fonte, cor) in zip(axs, (("SIA", VERMELHO), ("SIH", AZUL))):
        d = pd.read_csv(AQUI / f"tab13_indice_2019_{fonte.lower()}.csv", sep=";", decimal=",", index_col=0)
        ax.scatter(d.taxa_padronizada_2019, d.indice_2022, color=cor, s=28, zorder=3)
        ax.axhline(100, color="#444444", linewidth=1.0)
        ax.set_xscale("log"); ax.set_yscale("log")
        for eixo in (ax.xaxis, ax.yaxis):  # rótulos em número comum, não em potência de 10
            eixo.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}".replace(",", ".") if v >= 1 else f"{v:.1f}".replace(".", ",")))
            eixo.set_major_locator(matplotlib.ticker.LogLocator(base=10, subs=(1, 2, 5)))
            eixo.set_minor_formatter(matplotlib.ticker.NullFormatter())
        # rótulos com posicionamento repelente (adjustText): no centro da nuvem eles se sobrepunham (plano 0007, tarefa 8)
        from adjustText import adjust_text
        textos = [ax.text(r.taxa_padronizada_2019, r.indice_2022, r.nome.replace(" · ", " ") if r.nome.endswith("· Sul") else r.nome.split("· ")[-1], fontsize=7, color="#444444")
                  for _, r in d.iterrows()]
        adjust_text(textos, ax=ax, expand=(1.3, 1.6), arrowprops=dict(arrowstyle="-", color="#999999", lw=0.6))
        ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}".replace(",", ".")))
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}".replace(",", ".")))
        ax.set_xlabel("Taxa padronizada em 2019 (por 100 mil, log)")
        ax.set_title(f"{fonte}: ρ de Spearman = {decimal_br(resumo[fonte]['spearman_base_x_indice2022'], 2)} (p = {decimal_br(resumo[fonte]['p'], 2)}, n = 19)", fontsize=11)
    axs[0].set_ylabel("Índice 2022 (2019 = 100, log)")
    fig.suptitle("Recuperação em 2022 × taxa basal de 2019, por macrorregião", x=0.05, ha="left", fontweight="bold", fontsize=13)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    salvar(fig, AQUI / "fig13b_base_x_recuperacao.png")
    plt.close(fig)
    for f, r in resumo.items():
        print(f, {k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
