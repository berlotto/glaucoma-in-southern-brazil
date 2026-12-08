"""Análise 04.02 — qualidade do registro (Bloco 0): os gates que precisam rodar antes de qualquer outra análise.

  1. Fração de códigos inespecíficos (H40 sem subtipo, H400, H408, H409) por macrorregião de residência × ano.
  2. Cobertura do campo CID no SIA, por macrorregião do estabelecimento × ano (lê `processed/sia_cobertura_cid.parquet`,
     gerado por `python -m src.analises.cobertura_cid_sia`, que varre todos os registros PA do bruto).
  3. Completude de sexo, idade e raça/cor nos registros de glaucoma, por sistema, macrorregião × ano.

Entrada: `processed/glaucoma_cubo.parquet` + `_meta.json` (etapa 03) e `processed/sia_cobertura_cid.parquet`.
Saída (nesta pasta): figuras `fig*.png` e tabelas `tab*.csv`. Somente leitura sobre as bases.

Uso: python -m src.analises.qualidade_registro
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.common.config import DATA_PROCESSED_DIR, na_janela_analitica
from src.common.estilo_graficos import AZUL, CINZA, CMAP_PCT, VERMELHO, aplicar_estilo, decimal_br, formatar_eixo_pct, salvar  # noqa: F401

AQUI = Path(__file__).resolve().parent
CUBO = DATA_PROCESSED_DIR / "glaucoma_cubo.parquet"
META = DATA_PROCESSED_DIR / "glaucoma_cubo_meta.json"
COB = DATA_PROCESSED_DIR / "sia_cobertura_cid.parquet"
INESPECIFICOS = {"H40", "H400", "H408", "H409"}
FORA = "fora do Sul / ignorado"


def rotulos_macro():
    return json.loads(META.read_text(encoding="utf-8"))["macro_rotulo"]


def heatmap_pct(tab: pd.DataFrame, titulo: str, arquivo: str, nota: str, n: pd.DataFrame | None = None, minimo_n: int = 0):
    """Macro (linhas) × ano (colunas), valores 0–100. Células com n < minimo_n ficam em branco hachurado."""
    fig, ax = plt.subplots(figsize=(13, 0.42 * len(tab) + 1.9))
    dados = tab.to_numpy(dtype=float)
    mascara = np.isnan(dados)
    if n is not None and minimo_n:
        mascara |= n.reindex_like(tab).fillna(0).to_numpy() < minimo_n
    im = ax.imshow(np.ma.masked_array(dados, mascara), cmap=CMAP_PCT, vmin=0, vmax=100, aspect="auto")
    ax.set_xticks(range(tab.shape[1]), [str(c) for c in tab.columns])
    ax.set_yticks(range(tab.shape[0]), tab.index)
    ax.grid(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_visible(False)
    ax.tick_params(length=0)
    for i in range(tab.shape[0]):
        for j in range(tab.shape[1]):
            v = dados[i, j]
            if mascara[i, j]:
                ax.text(j, i, "·", ha="center", va="center", color=CINZA, fontsize=8)
            else:
                ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=7.5, color="white" if v >= 55 else "#333333")
    cb = fig.colorbar(im, ax=ax, fraction=0.025, pad=0.01)
    cb.outline.set_visible(False)
    cb.ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(100, decimals=0))
    ax.set_title(titulo)
    fig.text(0.01, -0.01, nota, fontsize=8.5, color="#555555", ha="left", va="top", wrap=True)
    salvar(fig, AQUI / arquivo)
    plt.close(fig)


def item1(cubo, rot):
    c = cubo[cubo.macrorregiao != FORA].copy()
    c["inesp"] = c.cid.isin(INESPECIFICOS)
    c["inesp_sem_h400"] = c.cid.isin(INESPECIFICOS - {"H400"})
    g = c.groupby(["macrorregiao", "ano"])
    tot = g.registros.sum().unstack()
    pct = (c[c.inesp].groupby(["macrorregiao", "ano"]).registros.sum().unstack().reindex_like(tot).fillna(0) / tot * 100)
    pct2 = (c[c.inesp_sem_h400].groupby(["macrorregiao", "ano"]).registros.sum().unstack().reindex_like(tot).fillna(0) / tot * 100)
    for t in (pct, pct2, tot):
        t.index = [rot.get(k, k) for k in t.index]
    pct, pct2, tot = pct.sort_index(), pct2.sort_index(), tot.sort_index()
    heatmap_pct(pct, "Códigos inespecíficos (H40, H40.0, H40.8, H40.9) – % dos registros", "fig1_inespecificos_macro_ano.png",
                "SIH + SIA. Macrorregião de residência. Inespecíficos = H40 sem subtipo, H400 (suspeito), H408 (outros), H409 (não especificado). "
                "Células com menos de 30 registros marcadas com ·.", tot, 30)
    heatmap_pct(pct2, "Códigos inespecíficos sem o suspeito (H40, H40.8, H40.9) – % dos registros", "fig1b_inespecificos_sem_h400_macro_ano.png",
                "Igual à figura anterior, sem H400 (suspeito de glaucoma, que não é diagnóstico).", tot, 30)
    # por sistema e ano (Sul)
    s = cubo.groupby(["fonte", "ano"]).apply(lambda d: pd.Series({
        "registros": d.registros.sum(),
        "pct_inespecificos": 100 * d[d.cid.isin(INESPECIFICOS)].registros.sum() / d.registros.sum(),
        "pct_inespecificos_sem_h400": 100 * d[d.cid.isin(INESPECIFICOS - {"H400"})].registros.sum() / d.registros.sum(),
    }), include_groups=False).reset_index()
    s.to_csv(AQUI / "tab1_inespecificos_sistema_ano.csv", index=False, sep=";", decimal=",")
    pct.round(1).to_csv(AQUI / "tab1_inespecificos_macro_ano.csv", sep=";", decimal=",")
    validas = tot >= 30
    acima = (pct[validas] > 50).sum().sum()
    return {"celulas": int(validas.sum().sum()), "acima_50": int(acima),
            "sul_total": 100 * cubo[cubo.cid.isin(INESPECIFICOS)].registros.sum() / cubo.registros.sum(),
            "sul_sem_h400": 100 * cubo[cubo.cid.isin(INESPECIFICOS - {"H400"})].registros.sum() / cubo.registros.sum(),
            "macros_maioria_anos_acima": int(((pct[validas] > 50).sum(axis=1) > validas.sum(axis=1) / 2).sum())}


def item2(rot):
    if not COB.exists():
        return None
    d = pd.read_parquet(COB)
    d = d[na_janela_analitica(d.ano.astype(int), d.mes.astype(int))]  # janela analítica (plano 0011; a varredura lê também 2026-09)
    d = d[d.macro_estab != FORA]
    res = {}
    for nome, filtro, titulo, arq in (
        ("todos", None, "Cobertura do CID no SIA – todos os registros ambulatoriais (%)", "fig2_cobertura_cid_sia_todos.png"),
        ("oftalmo", d.grupo.isin(["oftalmologia", "glaucoma"]), "Cobertura do CID no SIA – procedimentos oftalmológicos (%)", "fig2b_cobertura_cid_sia_oftalmo.png"),
    ):
        x = d if filtro is None else d[filtro]
        tot = x.groupby(["macro_estab", "ano"]).registros.sum().unstack()
        com = x[x.cid_preenchido].groupby(["macro_estab", "ano"]).registros.sum().unstack().reindex_like(tot).fillna(0)
        pct = com / tot * 100
        pct.index = [rot.get(k, k) for k in pct.index]
        tot.index = pct.index
        pct = pct.sort_index()
        heatmap_pct(pct, titulo, arq,
                    "Macrorregião do ESTABELECIMENTO (o BPA consolidado não tem residência). CID preenchido = PA_CIDPRI não vazio e não só zeros. "
                    + ("Oftalmológicos = 02.11.06 (diagnóstico), 04.05 (cirurgia), 03.03.05 (tratamento) e os específicos de glaucoma. " if nome == "oftalmo" else "")
                    + "Células com menos de 30 registros marcadas com ·.", tot, 30)
        pct.round(1).to_csv(AQUI / f"tab2_cobertura_cid_{nome}_macro_ano.csv", sep=";", decimal=",")
        res[nome] = {"min": float(np.nanmin(pct.where(tot.reindex(pct.index) >= 30).to_numpy())),
                     "max": float(np.nanmax(pct.where(tot.reindex(pct.index) >= 30).to_numpy())),
                     "sul": 100 * x[x.cid_preenchido].registros.sum() / x.registros.sum()}
    # instrumento: participação e cobertura
    inst = d.groupby("docorig").apply(lambda g: pd.Series({"registros": g.registros.sum(), "pct_cid": 100 * g[g.cid_preenchido].registros.sum() / g.registros.sum()}), include_groups=False)
    inst["pct_registros"] = 100 * inst.registros / inst.registros.sum()
    inst.to_csv(AQUI / "tab2_cobertura_por_instrumento.csv", sep=";", decimal=",")
    # participação do BPA consolidado por macro × ano (explica a variação da cobertura)
    tot = d.groupby(["macro_estab", "ano"]).registros.sum().unstack()
    c = d[d.docorig == "C"].groupby(["macro_estab", "ano"]).registros.sum().unstack().reindex_like(tot).fillna(0) / tot * 100
    c.index = [rot.get(k, k) for k in c.index]
    tot.index = c.index
    heatmap_pct(c.sort_index(), "Participação do BPA consolidado (sem CID por desenho) – % dos registros do SIA", "fig2c_bpa_consolidado_macro_ano.png",
                "Macrorregião do estabelecimento. O BPA consolidado (PA_DOCORIG = C) não registra CID nem dados do paciente.", tot, 30)
    # APAC de tratamento de glaucoma (P/S): o CID que o extrator usa para identificar o registro está preenchido?
    ap = d[(d.grupo == "glaucoma") & d.docorig.isin(["P", "S"])]
    t_uf = ap.groupby(["ano", "uf"]).registros.sum().unstack()
    c_uf = ap[ap.cid_preenchido].groupby(["ano", "uf"]).registros.sum().unstack().reindex_like(t_uf).fillna(0)
    p_uf = 100 * c_uf / t_uf
    p_uf.round(1).to_csv(AQUI / "tab2_cid_apac_glaucoma_uf_ano.csv", sep=";", decimal=",")
    fig, ax = plt.subplots(figsize=(11, 4.8))
    for uf, cor in (("RS", VERMELHO), ("SC", AZUL), ("PR", "#2F7D4A")):
        ax.plot(p_uf.index, p_uf[uf], color=cor, linewidth=2.4, marker="o", markersize=4, label=uf)
    ax.set_ylim(-2, 102)
    formatar_eixo_pct(ax)
    ax.set_ylabel("APAC com CID preenchido")
    ax.set_title("CID preenchido nas APAC de tratamento de glaucoma (arquivo PA), por estado")
    ax.legend()
    fig.text(0.06, -0.03, "Procedimentos específicos de glaucoma (tratamento e colírios 06.04) em APAC principal ou secundária. Sem CID no PA, o registro só entra "
             "pela definição ampliada (procedimento específico). Estado = estado do estabelecimento.", fontsize=8.5, color="#555555", wrap=True)
    salvar(fig, AQUI / "fig2d_cid_apac_glaucoma_uf.png")
    plt.close(fig)
    t_m = ap.groupby(["macro_estab", "ano"]).registros.sum().unstack()
    c_m = ap[ap.cid_preenchido].groupby(["macro_estab", "ano"]).registros.sum().unstack().reindex_like(t_m).fillna(0)
    pm = 100 * c_m / t_m
    pm.index = [rot.get(k, k) for k in pm.index]
    t_m.index = pm.index
    heatmap_pct(pm.sort_index(), "CID preenchido nas APAC de tratamento de glaucoma, por macrorregião (%)", "fig2e_cid_apac_glaucoma_macro_ano.png",
                "Macrorregião do estabelecimento. APAC principal ou secundária de procedimentos específicos de glaucoma. Células com menos de 30 registros marcadas com ·.", t_m, 30)
    pm.round(1).to_csv(AQUI / "tab2_cid_apac_glaucoma_macro_ano.csv", sep=";", decimal=",")
    res["apac_glaucoma_sem_cid"] = int((t_uf - c_uf).sum().sum())
    res["apac_glaucoma_com_cid"] = int(c_uf.sum().sum())
    # glaucoma específico: CID preenchido e CID de glaucoma
    gl = d[d.grupo == "glaucoma"]
    res["glaucoma_especifico"] = {"pct_cid": 100 * gl[gl.cid_preenchido].registros.sum() / gl.registros.sum(),
                                  "pct_cid_glaucoma": 100 * gl[gl.cid_glaucoma].registros.sum() / gl.registros.sum(),
                                  "registros": int(gl.registros.sum())}
    res["instrumento"] = inst.round(1).to_dict(orient="index")
    res["total_registros"] = int(d.registros.sum())
    return res


def item3(cubo, rot):
    c = cubo[cubo.macrorregiao != FORA].copy()
    c["sexo_ok"] = ~c.sexo.isin(["Código I", "Ignorado"])
    c["idade_ok"] = c.faixa_etaria != "Não informado"
    c["raca_ok"] = c.raca_cor != "Sem informação"
    resumo = []
    for fonte in ("SIA", "SIH"):
        x = c[c.fonte == fonte]
        tot = x.groupby(["macrorregiao", "ano"]).registros.sum().unstack()
        for var in ("sexo_ok", "idade_ok", "raca_ok"):
            pct = x[x[var]].groupby(["macrorregiao", "ano"]).registros.sum().unstack().reindex_like(tot).fillna(0) / tot * 100
            resumo.append({"sistema": fonte, "variavel": var.replace("_ok", ""), "pct_sul": 100 * x[x[var]].registros.sum() / x.registros.sum(),
                           "min_macro_ano": float(np.nanmin(pct.where(tot >= 30).to_numpy())) if (tot >= 30).any().any() else np.nan})
            if var == "raca_ok":
                p = pct.copy(); p.index = [rot.get(k, k) for k in p.index]
                t = tot.copy(); t.index = p.index
                heatmap_pct(p.sort_index(), f"Raça/cor informada nos registros de glaucoma do {fonte} (%)", f"fig3_raca_informada_{fonte.lower()}.png",
                            f"{fonte}. Macrorregião de residência. Informada = diferente de 'sem informação'. Células com menos de 30 registros marcadas com ·.", t, 30)
                p.round(1).to_csv(AQUI / f"tab3_raca_informada_{fonte.lower()}_macro_ano.csv", sep=";", decimal=",")
    r = pd.DataFrame(resumo)
    r.to_csv(AQUI / "tab3_completude_resumo.csv", index=False, sep=";", decimal=",")
    # raça/cor ao longo do tempo (Sul), por sistema
    fig, ax = plt.subplots(figsize=(10, 4.6))
    for fonte, cor in (("SIA", VERMELHO), ("SIH", AZUL)):
        x = c[c.fonte == fonte]
        a = x.groupby("ano").registros.sum()
        b = x[x.raca_ok].groupby("ano").registros.sum().reindex(a.index).fillna(0)
        ax.plot(a.index, 100 * b / a, color=cor, linewidth=2.2, marker="o", markersize=3.5, label=fonte)
    ax.set_ylim(0, 102)
    formatar_eixo_pct(ax)
    ax.set_ylabel("Raça/cor informada")
    ax.set_title("Raça/cor informada nos registros de glaucoma, por sistema (Sul)")
    ax.legend()
    salvar(fig, AQUI / "fig3b_raca_informada_sistema_ano.png")
    plt.close(fig)
    return r


def main() -> int:
    aplicar_estilo()
    # Só registros identificados pelo CID (origem_caso cid/ambos): os indicadores medem a qualidade do campo CID. Desde o
    # plano 0007 o cubo também tem registros só por procedimento (sem CID de glaucoma); sem este filtro eles entravam no
    # denominador (achado do plano 0010, tarefa 2).
    cubo = pd.read_parquet(CUBO, filters=[("origem_caso", "in", ["cid", "ambos"])])
    cubo = cubo[na_janela_analitica(cubo.ano.astype(int), cubo.mes.astype(int))]  # janela analítica (plano 0011)
    for col in ("macrorregiao", "cid", "fonte", "sexo", "faixa_etaria", "raca_cor"):
        cubo[col] = cubo[col].astype(str)
    cubo["ano"] = cubo.ano.astype(int)
    rot = rotulos_macro()
    r1 = item1(cubo, rot)
    print("item 1:", {k: (round(v, 1) if isinstance(v, float) else v) for k, v in r1.items()})
    r2 = item2(rot)
    print("item 2:", r2 if r2 else "sia_cobertura_cid.parquet ausente: rode python -m src.analises.cobertura_cid_sia")
    r3 = item3(cubo, rot)
    print("item 3:\n", r3.round(2).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
