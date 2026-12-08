"""Análise 04.03 — a série crua, antes de qualquer taxa (Bloco 1).

  4. Contagem mensal de registros, SIH e SIA em painéis separados (nunca somados), com média móvel de 12 meses,
     detecção automática de degraus e picos de um mês, e marcação de 2020.
  5. Composição por código ao longo do tempo (área empilhada, 100%): H40.1, H40.2, secundários e congênito,
     inespecíficos — para achar mudança de prática de codificação.

Detecção (item 4), sobre a série mensal de cada sistema:
  - referência do mês t = mediana dos 6 meses anteriores;
  - **degrau**: a mediana dos 6 meses a partir de t difere da referência por um fator ≥ 1,5 (para cima ou para baixo)
    e o mês t é o primeiro em que isso acontece (mudança que persiste);
  - **pico/vale de um mês**: o mês t difere da referência por fator ≥ 1,5, mas os 6 meses seguintes voltam (não persiste).
  O limiar 1,5 é escolha descritiva (não teste estatístico); a tabela lista tudo o que foi marcado.

Definição de caso (plano 0007, desde 2026-12-03): ampliada = CID de glaucoma ou procedimento específico em BPA-I/APAC
(`DEFINICAO`). Os registros sem CID de glaucoma entram na composição como categoria própria. As saídas sob a definição
só por CID estão em `_definicao_cid/`.

Tabela 4b (plano 0008, tarefa 7): média mensal de registros por ano, SIA e SIH, 2010–2025, na definição ampliada e
na só por CID (`tab4b_volume_mensal_ano.csv`). Média = soma do ano ÷ meses com dado no ano (12 em todos os anos da
tabela; a coluna `meses` mostra).

Entrada: `processed/glaucoma_cubo.parquet`. Saída (nesta pasta): figuras e tabelas.
Uso: python -m src.analises.serie_crua
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.common.config import DATA_PROCESSED_DIR, na_janela_analitica
from src.common.estilo_graficos import AZUL, CINZA, OCRE, VERDE, VERMELHO, aplicar_estilo, formatar_eixo_milhar, formatar_eixo_pct, media_movel, salvar
from src.common.taxas_glaucoma import DEFINICOES

AQUI = Path(__file__).resolve().parent
CUBO = DATA_PROCESSED_DIR / "glaucoma_cubo.parquet"
DEFINICAO = "ampliada"  # plano 0007
FATOR = 1.5
JANELA = 6
GRUPOS = [  # (rótulo, CIDs, cor)
    ("H40.1 ângulo aberto", {"H401"}, VERMELHO),
    ("H40.2 ângulo fechado", {"H402"}, AZUL),
    ("Secundários e congênito (H40.3–H40.6, H42, Q15.0)", {"H403", "H404", "H405", "H406", "H42", "H420", "H428", "Q150"}, VERDE),
    ("Inespecíficos sem suspeito (H40, H40.8, H40.9)", {"H40", "H408", "H409"}, OCRE),
    ("Suspeito (H40.0)", {"H400"}, CINZA),
    ("Sem CID de glaucoma (identificado pelo procedimento)", {"SEM"}, "#D9D9D9"),
]


def serie_mensal(cubo, fonte):
    x = cubo[cubo.fonte == fonte]
    s = x.groupby(["ano", "mes"]).registros.sum()
    idx = pd.MultiIndex.from_product([range(2010, int(x.ano.max()) + 1), range(1, 13)], names=["ano", "mes"])
    s = s.reindex(idx)
    ult = x[x.ano == x.ano.max()].mes.max()
    s = s[~((s.index.get_level_values(0) == x.ano.max()) & (s.index.get_level_values(1) > ult))]
    t = pd.PeriodIndex([pd.Period(year=int(a), month=int(m), freq="M") for a, m in s.index])
    return pd.Series(s.to_numpy(dtype=float), index=t)


def detectar(s: pd.Series, fonte: str) -> list[dict]:
    y = s.to_numpy()
    eventos = []
    ultimo_degrau = -99
    for t in range(JANELA, len(y)):
        ref = np.nanmedian(y[t - JANELA:t])
        if not np.isfinite(ref) or ref <= 0 or not np.isfinite(y[t]):
            continue
        r = y[t] / ref
        if max(r, 1 / max(r, 1e-9)) < FATOR:
            continue
        depois = y[t:t + JANELA]
        persist = np.nanmedian(depois) / ref if np.isfinite(depois).sum() >= 3 else np.nan
        degrau = np.isfinite(persist) and max(persist, 1 / max(persist, 1e-9)) >= FATOR
        if degrau and t - ultimo_degrau <= JANELA:
            continue  # mesmo degrau, já marcado
        if degrau:
            ultimo_degrau = t
        eventos.append({"sistema": fonte, "mes": str(s.index[t]), "tipo": "degrau" if degrau else ("pico" if r > 1 else "vale"),
                        "valor": int(y[t]), "referencia_6m": round(ref, 1), "razao": round(r, 2),
                        "razao_6m_seguintes": round(persist, 2) if np.isfinite(persist) else None})
    return eventos


def item4(cubo):
    fig, axs = plt.subplots(2, 1, figsize=(13, 8.6), sharex=True)
    eventos = []
    for ax, (fonte, cor) in zip(axs, (("SIA", VERMELHO), ("SIH", AZUL))):
        s = serie_mensal(cubo, fonte)
        x = s.index.year + (s.index.month - 0.5) / 12
        ax.axvspan(2020 + 2 / 12, 2021, color="#E8E8E8", alpha=0.6, lw=0, label="_nolegend_")
        ax.plot(x, s.values, color=cor, alpha=0.35, linewidth=0.8, marker="o", markersize=2.2, label="_nolegend_")
        ax.plot(x, media_movel(s.values, 12), color=cor, linewidth=2.2, label=f"{fonte} – média móvel 12m")
        ev = detectar(s, fonte)
        eventos += ev
        for e in ev:
            p = pd.Period(e["mes"], "M")
            xe = p.year + (p.month - 0.5) / 12
            if e["tipo"] == "degrau":
                ax.axvline(xe, color="#444444", linewidth=0.9, linestyle="--", alpha=0.7)
                ax.annotate(e["mes"], (xe, 0), xytext=(-3, 4), textcoords="offset points", fontsize=7.5, color="#444444", rotation=90, ha="right", va="bottom")
            else:
                ax.plot([xe], [e["valor"]], marker="v" if e["tipo"] == "vale" else "^", color="#222222", markersize=5, linestyle="none")
        formatar_eixo_milhar(ax)
        ax.set_ylabel(f"Registros {fonte}")
        ax.set_title(f"{fonte}", fontsize=11.5)
        ax.legend(loc="upper left", bbox_to_anchor=(0.30, 1.0))
        ax.set_ylim(bottom=0)
        ax.set_xticks(range(2010, 2027, 2))
    fig.suptitle("Registros de glaucoma por mês, SIA e SIH em painéis separados (2010–2026)", x=0.06, ha="left", fontweight="bold", fontsize=13)
    fig.text(0.06, 0.005, "Faixa cinza: mar–dez/2020. Tracejado vertical: degrau (mediana dos 6 meses seguintes ≥ 1,5× ou ≤ 1/1,5 da mediana dos 6 anteriores). "
             "▲▼: pico ou vale de um mês que não persiste. 2026 até agosto.", fontsize=8.5, color="#555555")
    fig.tight_layout(rect=(0, 0.02, 1, 0.97))
    salvar(fig, AQUI / "fig4_serie_mensal_sih_sia.png")
    plt.close(fig)
    ev = pd.DataFrame(eventos)
    ev.to_csv(AQUI / "tab4_degraus_picos.csv", index=False, sep=";", decimal=",")
    # 2020: queda em relação a 2019 (mar–dez)
    res = {}
    for fonte in ("SIA", "SIH"):
        s = serie_mensal(cubo, fonte)
        a = s[(s.index.year == 2019) & (s.index.month >= 3)].sum()
        b = s[(s.index.year == 2020) & (s.index.month >= 3)].sum()
        abr = s[(s.index.year == 2020) & (s.index.month.isin([4, 5]))].mean() / s[(s.index.year == 2019) & (s.index.month.isin([4, 5]))].mean()
        res[fonte] = {"mar_dez_2020_vs_2019": round(100 * (b / a - 1), 1), "abr_mai_2020_vs_2019": round(100 * (abr - 1), 1)}
    return ev, res


def item5(cubo):
    def comp(x, freq):
        chave = ["ano"] if freq == "A" else ["ano", "mes"]
        tot = x.groupby(chave).registros.sum()
        partes = {r: x[x.cid.isin(c)].groupby(chave).registros.sum().reindex(tot.index).fillna(0) / tot * 100 for r, c, _ in GRUPOS}
        return pd.DataFrame(partes)

    fig, axs = plt.subplots(2, 1, figsize=(13, 8.6), sharex=True)
    for ax, fonte in zip(axs, ("SIA", "SIH")):
        d = comp(cubo[cubo.fonte == fonte], "M")
        x = d.index.get_level_values(0) + (d.index.get_level_values(1) - 0.5) / 12
        ax.stackplot(x, *[d[r].to_numpy() for r, _, _ in GRUPOS], colors=[c for _, _, c in GRUPOS], alpha=0.88, labels=[r for r, _, _ in GRUPOS], linewidth=0)
        ax.set_ylim(0, 100)
        ax.set_xlim(x.min(), x.max())
        formatar_eixo_pct(ax)
        ax.set_title(fonte, fontsize=11.5)
        ax.grid(axis="x", visible=False)
        ax.set_xticks(range(2010, 2027, 2))
    h, l = axs[0].get_legend_handles_labels()
    fig.suptitle("Composição dos registros por código CID ao longo do tempo (% do mês)", x=0.06, ha="left", fontweight="bold", fontsize=13)
    fig.tight_layout(rect=(0, 0.08, 1, 0.97))
    fig.legend(h, l, loc="lower left", bbox_to_anchor=(0.05, 0.0), ncol=3, fontsize=8.5, frameon=False)
    salvar(fig, AQUI / "fig5_composicao_cid_mensal.png")
    plt.close(fig)
    anual = {f: comp(cubo[cubo.fonte == f], "A") for f in ("SIA", "SIH")}
    linhas = []
    for f, d in anual.items():
        d.round(1).to_csv(AQUI / f"tab5_composicao_cid_anual_{f.lower()}.csv", sep=";", decimal=",")
        dif = d.diff()
        for ano, row in dif.iterrows():
            for g, v in row.items():
                if np.isfinite(v) and abs(v) >= 10:
                    linhas.append({"sistema": f, "ano": int(ano), "grupo": g, "variacao_pp": round(v, 1), "de": round(d.loc[ano - 1, g], 1), "para": round(d.loc[ano, g], 1)})
    mud = pd.DataFrame(linhas)
    mud.to_csv(AQUI / "tab5_mudancas_bruscas_composicao.csv", index=False, sep=";", decimal=",")
    return mud, anual


def item4b() -> pd.DataFrame:
    """Média mensal de registros por ano, SIA e SIH, definição ampliada e só por CID (2010–2025)."""
    c = pd.read_parquet(CUBO, columns=["fonte", "ano", "mes", "registros", "origem_caso"])
    c["ano"] = c.ano.astype(int)
    c = c[c.ano.between(2010, 2025)]
    linhas = []
    for defin in ("ampliada", "cid"):
        x = c[c.origem_caso.astype(str).isin(DEFINICOES[defin])]
        for (fonte, ano), g in x.groupby([x.fonte.astype(str), "ano"]):
            meses = g.mes.nunique()
            linhas.append({"fonte": fonte, "definicao": defin, "ano": ano, "meses": meses, "registros_ano": int(g.registros.sum()),
                           "media_mensal": g.registros.sum() / meses})
    t = pd.DataFrame(linhas)
    w = t.pivot_table(index="ano", columns=["fonte", "definicao"], values="media_mensal")
    w.columns = [f"{f}_{d}" for f, d in w.columns]
    w["meses"] = t.groupby("ano").meses.min()
    w = w[["SIA_ampliada", "SIA_cid", "SIH_ampliada", "SIH_cid", "meses"]]
    w.round(0).to_csv(AQUI / "tab4b_volume_mensal_ano.csv", sep=";", decimal=",")
    return w


def main() -> int:
    aplicar_estilo()
    print("tabela 4b — média mensal de registros por ano:\n", item4b().round(0).to_string())
    cubo = pd.read_parquet(CUBO, columns=["fonte", "ano", "mes", "cid", "registros", "origem_caso"],
                           filters=[("origem_caso", "in", list(DEFINICOES[DEFINICAO]))])
    for c in ("fonte", "cid"):
        cubo[c] = cubo[c].astype(str)
    cubo["ano"] = cubo.ano.astype(int)
    cubo["mes"] = cubo.mes.astype(int)
    cubo = cubo[na_janela_analitica(cubo.ano, cubo.mes)]  # janela analítica (plano 0011): o SIH de 2026-09 fica fora
    ev, r2020 = item4(cubo)
    print("item 4 — eventos:\n", ev.to_string(index=False))
    print("2020:", r2020)
    mud, anual = item5(cubo)
    print("item 5 — mudanças ≥ 10 p.p. de um ano para o outro:\n", mud.to_string(index=False))
    print(anual["SIA"].round(1).to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
