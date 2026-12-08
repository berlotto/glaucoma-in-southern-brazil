"""Análise 04.08 — as duas definições de caso lado a lado (plano 0007, tarefa 2).

A comparação entre "só CID" (a base até 2026-12-02) e a definição ampliada (CID de glaucoma OU procedimento
específico de glaucoma em BPA individualizado/APAC) aparece **só aqui**: as análises 04.03–04.07 foram
regeneradas na definição ampliada e não repetem a comparação.

Saídas (nesta pasta):
  - `tab_comparacao_uf_ano.csv`, `tab_comparacao_macro_ano.csv`: registros por residência (UF/macrorregião × ano)
    sob as duas definições e a razão ampliada ÷ CID. É a tabela da dissertação.
  - `tab_recuperados_procedimento.csv`: o que a definição ampliada acrescenta, por procedimento e UF.
  - `tab_fora_da_definicao.csv`: o que ficou fora (BPA consolidado e demais), com contagem — a limitação declarada.
  - `tab_conferencias.csv` (plano 0011): Sul 2010–2026, 2026 e 2010–2025 iguais ao fluxograma da 04.14 (janela até
    2026-08; o SIH de 2026-09 fica no cubo, fora das análises).
  - `fig_razao_definicoes_uf.png` (razão por UF × ano) e `fig_razao_definicoes_macro.png` (grade macrorregião × ano).
  - `tab_sensibilidade_sem_teste_provocacao.csv` e `sensibilidade_explorer.json` (plano 0008, tarefa 5): o efeito de
    tirar da lista o teste de provocação (02.11.06.020-8, 62,6% com outro CID) nas medidas principais de 2022–2024.
    Só reporta; a definição não muda. Sem o procedimento na lista, saem os registros que entraram SÓ por ele
    (`origem_caso = procedimento`); os que têm CID de glaucoma continuam. Medidas: registros por UF; taxa
    padronizada por UF; amplitude e decomposição da variância da 04.06 (mesma conta); O/E de RS · Sul (04.06);
    pacientes em tratamento (04.09/04.11): o teste não aparece em APAC, então não muda (contado no arquivo da extração).

Entrada: `processed/glaucoma_cubo_mun.parquet` e `glaucoma_cubo_meta.json` (etapa 03).
Uso: python -m src.analises.comparacao_definicoes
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

from src.common import taxas_glaucoma as T
from src.common.estilo_graficos import COR_UF, aplicar_estilo, decimal_br, milhar_br, salvar

AQUI = Path(__file__).resolve().parent
TESTE = "0211060208"  # 02.11.06.020-8 teste de provocação de glaucoma
P2 = [2022, 2023, 2024]
MACRO_RS_SUL = "RS-4309"


def medidas_0406(reg: pd.DataFrame, pop: pd.DataFrame, w: pd.Series) -> dict:
    """Mesmas contas da 04.06 para 2022–2024: taxa padronizada por UF e por macrorregião, decomposição, amplitude, O/E."""
    r, p = reg[reg.ano.isin(P2)], pop[pop.ano.isin(P2)]
    out = {"registros": r.groupby("uf").registros.sum().to_dict()}
    out["registros"]["Sul"] = float(r.registros.sum())
    tu = T.taxas(r, p, ["uf"], w).set_index("uf").taxa_padronizada.to_dict()
    tu["Sul"] = float(T.taxas(r.assign(k=1), p.assign(k=1), ["k"], w).taxa_padronizada.iloc[0])
    out["taxa_padronizada"] = tu
    tm = T.taxas(r, p, ["macrorregiao"], w).set_index("macrorregiao").taxa_padronizada
    y, g = np.log(tm), tm.index.str[:2]
    entre = sum((g == u).sum() * (y[g == u].mean() - y.mean()) ** 2 for u in T.UFS)
    out["pct_variancia_entre_estados"] = float(100 * entre / ((y - y.mean()) ** 2).sum())
    out["amplitude_macro"] = {u: float(tm[g == u].max() / tm[g == u].min()) for u in T.UFS}
    out["amplitude_macro"]["Sul"] = float(tm.max() / tm.min())
    oe = T.observado_esperado(r, p, "macrorregiao").set_index("macrorregiao")
    out["oe_rs_sul"] = {k: float(oe.loc[MACRO_RS_SUL, c]) for k, c in (("oe", "oe"), ("inf", "ic95_inf"), ("sup", "ic95_sup"))}
    return out


def sensibilidade_teste() -> pd.DataFrame:
    from src.common.pacientes_apac import ARQUIVO
    from src.common.config import na_janela_analitica

    reg = T.registros_residencia(("origem_caso", "proc", "faixa_etaria", "ano", "registros"), definicao="ampliada")
    pop, w = T.populacao(), T.peso_padrao()
    sem = reg[~((reg.origem_caso == "procedimento") & (reg.proc == TESTE))]
    m_a, m_s = medidas_0406(reg, pop, w), medidas_0406(sem, pop, w)
    linhas = []

    def add(medida, terr, a, b_):
        linhas.append({"medida": medida, "territorio": terr, "ampliada": a, "sem_teste_provocacao": b_,
                       "diferenca_pct": 100 * (b_ / a - 1) if a else np.nan})

    for u in T.UFS + ["Sul"]:
        add("registros 2022–2024 (residência)", u, m_a["registros"][u], m_s["registros"][u])
    for u in T.UFS + ["Sul"]:
        add("taxa padronizada 2022–2024 (por 100 mil)", u, m_a["taxa_padronizada"][u], m_s["taxa_padronizada"][u])
    for u in T.UFS + ["Sul"]:
        add("amplitude da taxa padronizada entre macrorregiões (máx ÷ mín), 04.06", u, m_a["amplitude_macro"][u], m_s["amplitude_macro"][u])
    add("% da variância do log da taxa entre estados, 04.06", "Sul", m_a["pct_variancia_entre_estados"], m_s["pct_variancia_entre_estados"])
    for k in ("oe", "inf", "sup"):
        add(f"O/E RS · Sul 2022–2024 ({'razão' if k == 'oe' else 'IC 95% ' + k})", "RS · Sul", m_a["oe_rs_sul"][k], m_s["oe_rs_sul"][k])
    d = pd.read_parquet(ARQUIVO, columns=["proc", "docorig", "ano", "mes"])
    d = d[na_janela_analitica(d.ano.astype(int), d.mes.astype(int))]  # janela analítica (plano 0018)
    n_apac = int(((d.proc == TESTE) & d.docorig.isin(["P", "S"])).sum())
    add("linhas do teste de provocação em APAC (pacientes em tratamento, 04.09/04.11)", "Sul", n_apac, n_apac)
    return pd.DataFrame(linhas)


def main() -> int:
    aplicar_estilo()
    reg = T.registros_residencia(("fonte", "origem_caso", "proc", "ano", "registros"), anos_com_populacao=False, definicao="ampliada")
    rot = T.rotulos_macro()
    meta = json.loads(T.META.read_text(encoding="utf-8"))
    defin = meta["definicao_caso"]
    nomes = meta["proc_nome"]
    reg["cid_def"] = reg.origem_caso.isin(T.DEFINICOES["cid"])

    def comparar(por):
        a = reg.groupby(por).registros.sum().rename("ampliada")
        c = reg[reg.cid_def].groupby(por).registros.sum().rename("so_cid")
        s = reg[reg.fonte == "SIA"]
        sa = s.groupby(por).registros.sum().rename("sia_ampliada")
        sc = s[s.cid_def].groupby(por).registros.sum().rename("sia_so_cid")
        d = pd.concat([c, a, sc, sa], axis=1).fillna(0)
        d["acrescimo"] = d.ampliada - d.so_cid
        d["razao_ampliada_cid"] = d.ampliada / d.so_cid.replace(0, np.nan)
        return d

    uf = comparar(["uf", "ano"])
    uf_tot = comparar(["uf"])
    sul = comparar(["ano"]).assign(uf="Sul").reset_index().set_index(["uf", "ano"])
    tab_uf = pd.concat([uf, sul]).sort_index()
    tab_uf.round(3).to_csv(AQUI / "tab_comparacao_uf_ano.csv", sep=";", decimal=",")
    macro = comparar(["macrorregiao", "ano"]).reset_index()
    macro.insert(1, "nome", macro.macrorregiao.map(rot))
    macro.round(3).to_csv(AQUI / "tab_comparacao_macro_ano.csv", sep=";", decimal=",", index=False)

    rec = reg[reg.origem_caso == "procedimento"].groupby(["proc", "uf"]).registros.sum().unstack("uf").fillna(0)
    rec["total"] = rec.sum(axis=1)
    rec.insert(0, "nome", [nomes.get(p, "") for p in rec.index])
    rec.sort_values("total", ascending=False).to_csv(AQUI / "tab_recuperados_procedimento.csv", sep=";", decimal=",")
    fora = pd.Series({
        "BPA consolidado sem CID de glaucoma (sem residência nem paciente)": defin["fora_consolidado_sem_cid"],
        "outros instrumentos (RAAS etc.) sem CID de glaucoma": defin["fora_outros_instrumentos_sem_cid"],
        "procedimentos excluídos na revisão clínica, sem CID de glaucoma": defin["fora_procedimento_excluido_sem_cid"],
    }, name="registros")
    fora.to_csv(AQUI / "tab_fora_da_definicao.csv", sep=";", header=True)

    # figura 1: razão por UF e ano
    fig, ax = plt.subplots(figsize=(11, 4.8))
    for u in T.UFS + ["Sul"]:
        d = tab_uf.loc[u]
        d = d[d.index <= 2025]
        ax.plot(d.index, d.razao_ampliada_cid, color=COR_UF.get(u, "#222222"), linewidth=2.4 if u == "Sul" else 1.9,
                linestyle="--" if u == "Sul" else "-", marker="o", markersize=3.5, label=u)
    ax.axhline(1, color="#444444", linewidth=1)
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: decimal_br(v, 1)))
    ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.set_yticks([1, 1.5, 2, 3, 5, 10])
    ax.set_xticks(range(2010, 2026, 2))
    ax.set_ylabel("Registros ampliada ÷ só CID (log)")
    ax.legend(ncol=4)
    ax.set_title("Quanto a definição ampliada acrescenta, por estado de residência")
    fig.text(0.01, -0.03, "Ampliada = CID de glaucoma ou procedimento específico de glaucoma em BPA individualizado/APAC; só CID = registros com CID de glaucoma (H40, H42, Q15.0). "
             "SIA + SIH (o SIH não muda). 2026 omitido (ano incompleto).", fontsize=8.5, color="#555555")
    salvar(fig, AQUI / "fig_razao_definicoes_uf.png")
    plt.close(fig)

    # figura 2: grade macrorregião × ano
    g = macro[macro.ano <= 2025].pivot(index="nome", columns="ano", values="razao_ampliada_cid")
    g = g.loc[g.mean(axis=1).sort_values(ascending=False).index]
    fig, ax = plt.subplots(figsize=(12, 0.42 * len(g) + 1.6))
    norm = matplotlib.colors.LogNorm(vmin=1, vmax=max(10, float(np.nanmax(g.to_numpy()))))
    im = ax.imshow(g.to_numpy(), aspect="auto", cmap="Oranges", norm=norm)
    ax.set_yticks(range(len(g)), g.index)
    ax.set_xticks(range(len(g.columns)), g.columns, rotation=0)
    for i in range(g.shape[0]):
        for j in range(g.shape[1]):
            v = g.iat[i, j]
            if np.isfinite(v):
                ax.text(j, i, decimal_br(v, 1), ha="center", va="center", fontsize=7, color="white" if v > 3 else "#333333")
    ax.grid(False)
    fig.colorbar(im, ax=ax, fraction=0.025, pad=0.01, label="ampliada ÷ só CID")
    ax.set_title("Razão entre as definições de caso, por macrorregião de residência e ano")
    salvar(fig, AQUI / "fig_razao_definicoes_macro.png")
    plt.close(fig)

    sens = sensibilidade_teste()
    sens.round(4).to_csv(AQUI / "tab_sensibilidade_sem_teste_provocacao.csv", sep=";", decimal=",", index=False)
    so_teste = reg[(reg.origem_caso == "procedimento") & (reg.proc == TESTE)].groupby("uf").registros.sum()
    js = {"procedimento": TESTE, "registros_so_por_este_procedimento": {u: int(so_teste.get(u, 0)) for u in T.UFS},
          "medidas": sens.replace({np.nan: None}).to_dict(orient="records"),
          "nota": "Efeito de tirar o procedimento da lista (2022–2024, exceto a primeira linha, que é 2010–2026). A definição não foi mudada."}
    (AQUI / "sensibilidade_explorer.json").write_text(json.dumps(js, ensure_ascii=False), encoding="utf-8")
    print("sensibilidade sem o teste de provocação:\n", sens.round(3).to_string(index=False))
    print("registros só pelo teste, 2010–2026, por UF:", so_teste.to_dict())
    print("UF (todos os anos):\n", uf_tot.round(2).to_string())
    print("Sul por ano:\n", sul.round(2).to_string())
    print("fora da definição:\n", fora.to_string())
    print("recuperados por procedimento (top):\n", rec.sort_values("total", ascending=False).head(12).to_string())
    print("macro 2016–2025 média da razão:\n", g.loc[:, 2016:2025].mean(axis=1).round(2).to_string())
    print(f"total: só CID {milhar_br(reg[reg.cid_def].registros.sum())}, ampliada {milhar_br(reg.registros.sum())} (residência no Sul)")
    return conferir_janela(tab_uf)


def conferir_janela(tab_uf: pd.DataFrame) -> int:
    """Plano 0011, tarefa 1: a tabela da 04.08 fecha com o fluxograma da 04.14 na janela analítica (até 2026-08).

    Referência independente: a 04.14 lê o cubo com mês e corta a janela pelo próprio código; aqui a leitura é do cubo
    municipal pela marca `na_janela`. Se falhar, o script devolve 1 e a tabela não serve.
    """
    fluxo = pd.read_csv(AQUI.parent / "04.14_fluxo_selecao" / "tab_fluxo_selecao.csv", sep=";").set_index("etapa")
    sul = tab_uf.loc["Sul", "ampliada"]
    casos = [
        ("Sul, residência no Sul, 2010–2026, ampliada = etapa F da 04.14", float(sul.sum()), float(fluxo.at["F", "saida"])),
        ("Sul 2026, ampliada = etapa G da 04.14 (excluídos)", float(sul.loc[2026]), float(fluxo.at["G", "excluidos"])),
        ("Sul 2010–2025, ampliada = etapa G da 04.14 (saída)", float(sul.loc[2010:2025].sum()), float(fluxo.at["G", "saida"])),
    ]
    conf = pd.DataFrame([{"conferencia": n, "valor_0408": v, "referencia_0414": r, "passou": v == r} for n, v, r in casos])
    conf.to_csv(AQUI / "tab_conferencias.csv", sep=";", decimal=",", index=False)
    print("conferências contra a 04.14:", chr(10), conf.to_string(index=False))
    return 0 if conf.passou.all() else 1


if __name__ == "__main__":
    sys.exit(main())
