"""Análise 04.11 — pacientes em tratamento por macrorregião, ano e faixa etária (plano 0008, tarefa 4).

Desfecho principal da dissertação desde 2026-12-03 (decisão do pesquisador): **paciente em tratamento no mês** =
APAC distinta (`PA_AUTORIZ`) por competência, entre as que têm algum procedimento da definição ampliada, atribuída
ao município de residência (`comum/pacientes_apac.py`). Regra para APAC com linhas divergentes na mesma competência:
menor idade e, empatando, menor código de município (contagem dos casos resolvidos no relatório).

Base: pacientes-mês por município × faixa etária (8 faixas, idade do registro) × ano × mês, gravada em
`processed/glaucoma_pacientes_mun_faixa_mes.parquet` (insumo do Explorer e do modelo).

Medidas por macrorregião × ano:
  - pacientes-mês (soma dos meses) e média mensal (pacientes-mês ÷ meses do ano com dado);
  - taxa bruta e padronizada por idade por 100 mil (padronização direta, padrão Sul 2010): média mensal de pacientes
    por 100 mil habitantes ("quantos estão em tratamento num mês típico");
  - esperado por padronização indireta (taxas do Sul por faixa) e razão O/E com IC 95% de Byar. **O IC usa a média
    mensal como contagem** (≈ pessoas em tratamento), não os pacientes-mês: a mesma pessoa aparece até 12 vezes no ano,
    e tratar pacientes-mês como Poisson independente estreitaria o intervalo cerca de √12 vezes.
Janela analítica 2016–2025; 2014–2015 só descritivo (pedido do plano 0008). Há APAC de glaucoma desde 2012, mas
poucas fora do PR (RS 146 e SC 71 por mês em 2012): 2012–2013 ficam só na base mensal, fora das tabelas.

Decomposição descritiva da variância do log da taxa padronizada de pacientes, entre e dentro dos estados, 2022–2024
(referência cruzada com a 04.06, que é de registros; a 04.06 não é refeita).

Conferências que podem falhar:
  1. soma da base por UF × ano = pacientes da 04.09 (`tab_esperado_uf_ano.csv`, pacientes_mes_medio × meses);
  2. recontagem independente do arquivo bruto da extração (sem a regra única e sem o cruzamento com a tabela de
     municípios: UF pelo prefixo do código do município) — diferença máxima permitida = APAC-mês com município divergente;
  3. SC (onde há laudo AM): a média mensal por macrorregião não pode passar os pacientes distintos do ano nos laudos
     (`processed/apac_glaucoma_pacientes_macro_ano.parquet`, `python -m src.apac_glaucoma_laudos`).

Saídas: tab_pacientes_macro_ano.csv, tab_pacientes_macro_2022_2024.csv, tab_decomposicao_variancia_pacientes.csv,
tab_conferencias.csv, fig_mapa_pacientes_macro.png, fig_boxplot_pacientes_por_estado.png, pacientes_explorer.json.
Uso: python -m src.analises.pacientes_macrorregiao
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
from matplotlib.colors import LinearSegmentedColormap, LogNorm, Normalize

from src.common import cartografia as C
from src.common import taxas_glaucoma as T
from src.common.config import DATA_PROCESSED_DIR, na_janela_analitica
from src.common.estilo_graficos import AZUL, CMAP_PCT, VERMELHO, aplicar_estilo, decimal_br, milhar_br, salvar
from src.common.pacientes_apac import ARQUIVO, apac_mes, conflitos_apac
from src.common.procedimentos_glaucoma import procedimentos_definicao

AQUI = Path(__file__).resolve().parent
BASE = DATA_PROCESSED_DIR / "glaucoma_pacientes_mun_faixa_mes.parquet"
LAUDOS_MACRO = DATA_PROCESSED_DIR / "apac_glaucoma_pacientes_macro_ano.parquet"
TAB_0409 = AQUI.parent / "04.09_atendimentos_esperados" / "tab_esperado_uf_ano.csv"
JANELA = (2016, 2025)
DESCRITIVO = (2014, 2015)
P_ANT, P2 = [2016, 2017, 2018], [2022, 2023, 2024]
ROT = {"P_ANT": "2016–2018", "P2": "2022–2024"}
CMAP_OE = LinearSegmentedColormap.from_list("oe", [AZUL, "#8FA3E8", "#FFFFFF", "#E9A27E", VERMELHO])
UF_PREFIXO = {"41": "PR", "42": "SC", "43": "RS"}


def base_mensal() -> tuple[pd.DataFrame, pd.DataFrame]:
    a = apac_mes()
    b = a.groupby(["municipio", "uf", "macrorregiao", "faixa_etaria", "ano", "mes"]).size().rename("pacientes").reset_index()
    b.to_parquet(BASE, index=False)
    return a, b


def media_mensal(b: pd.DataFrame, por: list[str]) -> pd.DataFrame:
    """Pacientes-mês e média mensal (÷ meses do ano com dado), agrupados por `por` (inclui 'ano')."""
    meses = b.groupby("ano").mes.nunique()
    g = b.groupby(por).pacientes.sum().rename("pacientes_mes").reset_index()
    g["meses"] = g.ano.map(meses)
    g["registros"] = g.pacientes_mes / g.meses  # nome 'registros' para reusar T.taxas / T.observado_esperado
    return g


def conferencias(b: pd.DataFrame, confl: dict) -> list[dict]:
    out = []
    # 1. contra a 04.09
    t9 = pd.read_csv(TAB_0409, sep=";", decimal=",")
    meus = media_mensal(b, ["uf", "ano"]).set_index(["uf", "ano"]).registros
    ref = t9.set_index(["uf", "ano"]).pacientes_mes_medio
    comum = meus.index.intersection(ref[ref > 0].index)
    dif = (meus.reindex(comum) - ref.reindex(comum)).abs()
    out.append({"conferencia": "1. base × 04.09 (média mensal por UF e ano)", "celulas": len(comum), "diferenca_maxima": float(dif.max()),
                "tolerancia": 0.001, "passou": bool(dif.max() <= 0.001 and len(comum) > 0)})
    # 2. recontagem independente do arquivo da extração
    incl, _ = procedimentos_definicao()
    d = pd.read_parquet(ARQUIVO, columns=["proc", "docorig", "autoriz", "codigo_municipio_6", "ano", "mes"])
    d = d[d.docorig.isin(["P", "S"]) & d.proc.isin(list(incl))]
    d["uf"] = d.codigo_municipio_6.astype(str).str[:2].map(UF_PREFIXO)
    d = d.dropna(subset=["uf"])
    d["ano"] = d.ano.astype(int)
    d = d[na_janela_analitica(d.ano, d.mes.astype(int))]  # janela analítica, como a base (plano 0016: SIA 2026-09 entrou)
    rc = d.drop_duplicates(["autoriz", "ano", "mes", "uf"]).groupby(["uf", "ano"]).size()
    bc = b.groupby(["uf", "ano"]).pacientes.sum()
    idx = rc.index.union(bc.index)
    dif = (rc.reindex(idx, fill_value=0) - bc.reindex(idx, fill_value=0)).abs()
    out.append({"conferencia": "2. base × recontagem do arquivo bruto (pacientes-mês por UF e ano)", "celulas": len(idx),
                "diferenca_maxima": float(dif.max()), "diferenca_total": float(dif.sum()), "tolerancia": confl["municipio_divergente"],
                "passou": bool(dif.sum() <= confl["municipio_divergente"])})
    # 3. SC: média mensal por macrorregião ≤ pacientes distintos no ano (laudos AM)
    if LAUDOS_MACRO.exists():
        lm = pd.read_parquet(LAUDOS_MACRO)
        mm = media_mensal(b, ["macrorregiao", "ano"])
        x = mm[mm.macrorregiao.str.startswith("SC")].merge(lm, on=["macrorregiao", "ano"], how="inner")
        x = x[x.pacientes_distintos > 0]
        viol = x[x.registros > x.pacientes_distintos]
        out.append({"conferencia": "3. SC: média mensal por macrorregião ≤ pacientes distintos no ano (laudo AM)", "celulas": len(x),
                    "diferenca_maxima": float((x.registros / x.pacientes_distintos).max()) if len(x) else np.nan,
                    "tolerancia": 1.0, "passou": bool(len(x) > 0 and viol.empty),
                    "detalhe": "; ".join(f"{r.macrorregiao} {r.ano}: {r.registros:.0f} > {r.pacientes_distintos}" for _, r in viol.iterrows())[:500]})
    else:
        out.append({"conferencia": "3. SC × laudos AM", "passou": False, "detalhe": f"falta {LAUDOS_MACRO.name}: rodar python -m src.apac_glaucoma_laudos"})
    return out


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
    confl = conflitos_apac()
    a, b = base_mensal()
    sem_idade = int(b.loc[b.faixa_etaria == "Não informado", "pacientes"].sum())
    print(f"APAC-mês: {confl}; pacientes-mês sem idade: {sem_idade}")

    conf = conferencias(b, confl)
    conf.append({"conferencia": "regra única: APAC-mês com idade / faixa / município divergente",
                 "detalhe": f"idade {confl['idade_divergente']}, faixa {confl['faixa_divergente']}, município {confl['municipio_divergente']} de {confl['apac_mes']}",
                 "passou": True})
    conf.append({"conferencia": "pacientes-mês sem idade (fora das taxas por faixa, dentro dos totais)", "detalhe": str(sem_idade), "passou": True})
    pd.DataFrame(conf).to_csv(AQUI / "tab_conferencias.csv", sep=";", decimal=",", index=False)
    for c in conf:
        print(("✓" if c["passou"] else "✗"), c["conferencia"], {k: v for k, v in c.items() if k not in ("conferencia", "passou")})

    pop = T.populacao()
    w = T.peso_padrao()
    mm = media_mensal(b, ["uf", "macrorregiao", "faixa_etaria", "ano"])
    mm = mm[mm.ano <= JANELA[1]]  # 2026 sem população e incompleto
    reg = mm[mm.faixa_etaria != "Não informado"]

    # ---------------- tabela macro × ano
    tot = media_mensal(b, ["macrorregiao", "ano"]).set_index(["macrorregiao", "ano"])
    tx = T.taxas(reg, pop[pop.ano.isin(reg.ano.unique())], ["macrorregiao", "ano"], w).set_index(["macrorregiao", "ano"])
    # esperado (indireta) com as taxas do Sul por faixa somadas na janela analítica: base da tabela do modelo
    jan = reg[reg.ano.between(*JANELA)]
    popj = pop[pop.ano.between(*JANELA)]
    ref = jan.groupby("faixa_etaria").registros.sum() / popj.groupby("faixa_etaria").populacao.sum()
    esp = popj.assign(e=popj.populacao * popj.faixa_etaria.map(ref)).groupby(["macrorregiao", "ano"]).e.sum()
    t = pd.DataFrame({"pacientes_mes": tot.pacientes_mes, "meses": tot.meses, "media_mensal": tot.registros}).join(
        tx[["populacao", "taxa_bruta", "taxa_padronizada"]], how="left")
    t["esperado_media_mensal"] = esp.reindex(t.index)
    t["oe"] = t.media_mensal / t.esperado_media_mensal
    o, e = t.media_mensal, t.esperado_media_mensal
    t["oe_ic95_inf"] = o * (1 - 1 / (9 * o) - 1.96 / (3 * np.sqrt(o))) ** 3 / e
    t["oe_ic95_sup"] = (o + 1) * (1 - 1 / (9 * (o + 1)) + 1.96 / (3 * np.sqrt(o + 1))) ** 3 / e
    t = t.reset_index()
    t = t[t.ano.between(DESCRITIVO[0], JANELA[1])]
    t["uf"] = t.macrorregiao.str[:2]
    t["nome"] = t.macrorregiao.map(lambda m: rot.get(m, m))
    t["janela"] = np.where(t.ano >= JANELA[0], "analítica", "só descritivo")
    cols = ["macrorregiao", "nome", "uf", "ano", "janela", "pacientes_mes", "meses", "media_mensal", "populacao", "taxa_bruta", "taxa_padronizada",
            "esperado_media_mensal", "oe", "oe_ic95_inf", "oe_ic95_sup"]
    t[cols].round(4).to_csv(AQUI / "tab_pacientes_macro_ano.csv", sep=";", decimal=",", index=False)

    # ---------------- períodos 2016–2018 e 2022–2024
    per = {}
    for k, anos in (("P_ANT", P_ANT), ("P2", P2)):
        r_, p_ = reg[reg.ano.isin(anos)], pop[pop.ano.isin(anos)]
        x = T.taxas(r_, p_, ["macrorregiao"], w).set_index("macrorregiao")
        oe = T.observado_esperado(r_, p_, "macrorregiao").set_index("macrorregiao")
        x = x.join(oe[["esperado", "oe", "ic95_inf", "ic95_sup"]])
        x["uf"] = x.index.str[:2]
        x["nome"] = x.index.map(lambda m: rot.get(m, m))
        per[k] = x
    tab2 = per["P2"].rename(columns={"registros": "pacientes_media_mensal_soma_anos"})
    tab2.insert(0, "nome", tab2.pop("nome"))
    tab2.round(4).to_csv(AQUI / "tab_pacientes_macro_2022_2024.csv", sep=";", decimal=",")

    decomp = []
    for k in ("P_ANT", "P2"):
        y = np.log(per[k].taxa_padronizada)
        g = per[k].uf
        total = ((y - y.mean()) ** 2).sum()
        entre = sum(len(y[g == u]) * (y[g == u].mean() - y.mean()) ** 2 for u in T.UFS)
        decomp.append({"medida": "pacientes em tratamento (04.11)", "periodo": ROT[k], "pct_variancia_entre_estados": 100 * entre / total,
                       "pct_dentro_dos_estados": 100 * (1 - entre / total),
                       **{f"amplitude_{u}_max_min": per[k][g == u].taxa_padronizada.max() / per[k][g == u].taxa_padronizada.min() for u in T.UFS},
                       **{f"mediana_{u}": per[k][g == u].taxa_padronizada.median() for u in T.UFS},
                       "amplitude_sul_max_min": per[k].taxa_padronizada.max() / per[k].taxa_padronizada.min()})
    decomp = pd.DataFrame(decomp)
    decomp.round(3).to_csv(AQUI / "tab_decomposicao_variancia_pacientes.csv", sep=";", decimal=",", index=False)

    # ---------------- figuras
    macros, estados = T.malha_macros()
    fig, axs = C.painel_duplo(altura=5.6)
    vmax = per["P2"].taxa_padronizada.max()
    norm = Normalize(0, vmax)
    C.mapa_valores(axs[0], macros, estados, per["P2"].taxa_padronizada, CMAP_PCT, norm, "Taxa padronizada por idade", lambda v: milhar_br(v) if pd.notna(v) else "—")
    cb = C.barra_cor(fig, CMAP_PCT, norm, "Pacientes num mês por 100 mil hab. (padronizada)\n" + C.texto_classes("continua", 0, vmax, lambda v: decimal_br(v, 1)),
                     ret=(0.06, 0.165, 0.40, 0.016), fonte=6)
    lim = max(1 / per["P2"].oe.min(), per["P2"].oe.max())
    normoe = LogNorm(1 / lim, lim)
    C.mapa_valores(axs[1], macros, estados, per["P2"].oe, CMAP_OE, normoe, "Observado / esperado (1 = igual ao Sul)", lambda v: decimal_br(v, 2) if pd.notna(v) else "—")
    cb = C.barra_cor(fig, CMAP_OE, normoe, "Observado / esperado\n" + C.texto_classes("continua_log", 1 / lim, lim, lambda v: decimal_br(v, 2)),
                     ret=(0.54, 0.165, 0.40, 0.016), fonte=6)
    ticks = [v for v in (0.25, 0.5, 1, 2, 4) if 1 / lim <= v <= lim]
    cb.set_ticks(ticks, labels=[decimal_br(v, 2 if v < 1 else 0) for v in ticks])
    cb.ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    fig.suptitle("Pacientes em tratamento de glaucoma por APAC, por macrorregião de residência, 2022–2024", x=0.02, y=0.995, va="top", ha="left", fontweight="bold", fontsize=9)
    fig.text(0.02, 0.035, "Paciente = APAC distinta por competência com procedimento da definição ampliada; média mensal do período. Padronização direta\n(padrão Sul 2010, 8 faixas) "
             "e indireta (taxas do Sul por faixa no período). Tratamento faturado por APAC; consulta em BPA-I e tratamento fora da APAC não entram.",
             fontsize=6, color="#555555")
    C.nota_figura(fig, x=0.02, y=0.0, fonte=5.8)
    salvar(fig, AQUI / "fig_mapa_pacientes_macro.png", dpi=300)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(11, 5.6))
    pos, dados, cores = [], [], []
    rng = np.random.default_rng(42)
    for i, uf in enumerate(T.UFS):
        for j, (k, cor) in enumerate((("P_ANT", "#E9A27E"), ("P2", VERMELHO))):
            v = per[k][per[k].uf == uf].taxa_padronizada.to_numpy()
            x = i * 3 + j
            pos.append(x); dados.append(v); cores.append(cor)
            ax.scatter(x + rng.uniform(-0.12, 0.12, len(v)), v, s=16, color="#222222", zorder=3, alpha=0.75)
    bp = ax.boxplot(dados, positions=pos, widths=0.6, patch_artist=True, showfliers=False, medianprops=dict(color="#111111", linewidth=1.6))
    for bx, c in zip(bp["boxes"], cores):
        bx.set_facecolor(c); bx.set_alpha(0.55); bx.set_edgecolor("#555555")
    ax.set_yscale("log")
    ax.yaxis.set_major_locator(matplotlib.ticker.LogLocator(subs=(1, 2, 5)))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(milhar_br))
    ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.set_xticks([0.5, 3.5, 6.5], T.UFS)
    ax.set_ylabel("Pacientes num mês por 100 mil hab. (padronizada, log)")
    ax.legend(handles=[matplotlib.patches.Patch(color="#E9A27E", alpha=0.55, label=ROT["P_ANT"]), matplotlib.patches.Patch(color=VERMELHO, alpha=0.55, label=ROT["P2"])])
    ax.set_title("Pacientes em tratamento: taxas padronizadas das macrorregiões, por estado")
    fig.text(0.06, -0.02, "Cada ponto é uma macrorregião (PR 4, RS 7, SC 8). Escala log. Caixa = quartis; traço = mediana.", fontsize=8.5, color="#555555")
    salvar(fig, AQUI / "fig_boxplot_pacientes_por_estado.png")
    plt.close(fig)

    # ---------------- JSON do Explorer (seletor de medida): média mensal e taxas por macrorregião e ano, e por UF e ano
    uf_t = T.taxas(reg, pop[pop.ano.isin(reg.ano.unique())], ["uf", "ano"], w)
    js = {"unidade": "pacientes em tratamento por APAC num mês (média do ano), definição ampliada, residência",
          "nota": "APAC distinta por competência; consulta em BPA-I e tratamento fora da APAC não entram. Taxa por 100 mil habitantes; padronizada pelo Sul 2010.",
          "macro": {m: {str(int(r.ano)): {"media_mensal": round(float(r.media_mensal), 1), "taxa_bruta": None if pd.isna(r.taxa_bruta) else round(float(r.taxa_bruta), 2),
                                           "taxa_padronizada": None if pd.isna(r.taxa_padronizada) else round(float(r.taxa_padronizada), 2),
                                           "oe": None if pd.isna(r.oe) else round(float(r.oe), 3)} for _, r in g.iterrows()}
                    for m, g in t.groupby("macrorregiao")},
          "uf": {u: {str(int(r.ano)): {"media_mensal": round(float(r.registros), 1), "taxa_bruta": round(float(r.taxa_bruta), 2),
                                       "taxa_padronizada": round(float(r.taxa_padronizada), 2)} for _, r in g.iterrows()} for u, g in uf_t.groupby("uf")}}
    (AQUI / "pacientes_explorer.json").write_text(json.dumps(js, ensure_ascii=False), encoding="utf-8")

    print("2022–2024 por macrorregião:")
    print(per["P2"][["nome", "registros", "taxa_bruta", "taxa_padronizada", "oe", "ic95_inf", "ic95_sup"]].sort_values("taxa_padronizada").round(2).to_string())
    print("decomposição:\n", decomp.round(2).T.to_string())
    print("UF × ano (média mensal):\n", uf_t.pivot(index="ano", columns="uf", values="registros").round(0).to_string())
    print("Sul taxa padronizada por ano:\n", T.taxas(reg, pop[pop.ano.isin(reg.ano.unique())], ["ano"], w).set_index("ano").taxa_padronizada.round(1).to_string())
    return 0 if all(c["passou"] for c in conf) else 1


if __name__ == "__main__":
    sys.exit(main())
