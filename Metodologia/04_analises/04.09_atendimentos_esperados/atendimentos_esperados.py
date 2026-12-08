"""Análise 04.09 — atendimentos esperados como denominador externo (plano 0007, tarefa 6).

Pergunta: quanto do atendimento que a epidemiologia faria esperar aparece registrado no SUS?

Denominador (esperado), por unidade de residência e ano:
    pessoas com glaucoma esperadas = Σ_faixas população da faixa × prevalência da faixa (`prevalencia_referencia.csv`)
    atendimentos esperados        = pessoas esperadas × f, com f = 2, 3 e 4 atendimentos por pessoa por ano
A prevalência vem do Projeto Glaucoma (Sakata et al., 2007, Piraquara-PR, Tabela 3), **por faixa etária desde o plano
0010**: glaucoma primário (aberto + fechado) da faixa × 56/52, para que o total do estudo dê 3,4% (os 4 secundários não
vêm por idade); zero abaixo de 40 anos; a faixa "70 ou mais" vale para 70-79 e 80+. Sensibilidade: só primário, sem o
fator (colunas `*_primario`). Transcrição conferida por código no PDF (`conferir_sakata.py`, plano 0011; coluna `verificado`).
Conferência (pode falhar): aplicada aos examinados do estudo, a prevalência devolve 56 casos (± 0,5). A frequência f é sensibilidade: o valor de
acompanhamento previsto no PCDT de glaucoma vigente precisa ser conferido no texto da portaria antes de virar
cenário central.

Numeradores (observado), definição de caso ampliada:
  (a) todos os registros (SIA + SIH);
  (b) "atendimentos": registros do SIA exceto a dispensação de colírios (06.04), que gera uma linha por frasco/
      medicamento. Pedido no plano 0007, mas NÃO comparável entre estados: SC fatura o tratamento como 06.04;
  (c) **pacientes em tratamento por mês** (medida principal): APAC distintas por competência, média do ano
      (`comum/pacientes_apac.py`), ÷ pessoas com glaucoma esperadas. Comparável entre os modos de faturar.

Validação (pacientes): pacientes distintos por ano com laudo de APAC de glaucoma (cartão SUS criptografado,
`processed/apac_glaucoma_pacientes_ano.parquet`, `python -m src.apac_glaucoma_laudos`), comparados às pessoas
esperadas. Só RS e SC: o PR não tem laudo de APAC de glaucoma no AM (tarefa 3).

Saídas: `tab_esperado_uf_ano.csv`, `tab_oe_externo_macro_2022_2024.csv`, `tab_pacientes_apac.csv`, figuras.
Uso: python -m src.analises.atendimentos_esperados
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.common import taxas_glaucoma as T
from src.common.pacientes_apac import apac_mes, pacientes_mes_medio
from src.common.config import DATA_PROCESSED_DIR
from src.common.estilo_graficos import AZUL, COR_UF, VERMELHO, aplicar_estilo, decimal_br, formatar_eixo_milhar, milhar_br, salvar

AQUI = Path(__file__).resolve().parent
PREV = AQUI / "prevalencia_referencia.csv"
PACIENTES = DATA_PROCESSED_DIR / "apac_glaucoma_pacientes_ano.parquet"
FREQS = (2, 3, 4)
APAC: pd.DataFrame | None = None
PERIODO = [2022, 2023, 2024]


def prevalencia(coluna: str = "prevalencia_pct") -> pd.Series:
    """Prevalência por faixa etária (fração). `prevalencia_pct` = principal (primário × 56/52, Sakata et al., 2007,
    Tabela 3); `prevalencia_primario_pct` = sensibilidade só com glaucoma primário (plano 0010, tarefa 7)."""
    p = pd.read_csv(PREV, sep=";", decimal=",", encoding="utf-8")
    if set(p.faixa_etaria) != set(T.FAIXAS):
        raise SystemExit(f"✗ {PREV.name}: faixas diferentes das do estudo")
    return p.set_index("faixa_etaria")[coluna] / 100


def conferir_prevalencia() -> list[str]:
    """Aplicada à estrutura etária dos examinados do Projeto Glaucoma, a prevalência principal devolve 56 casos (± 0,5) e a
    de primário devolve 52; os examinados somam 1.636. Usa só as 4 faixas do estudo (70-79 e 80+ repetem a de 70 ou mais)."""
    p = pd.read_csv(PREV, sep=";", decimal=",", encoding="utf-8")
    e = p.dropna(subset=["examinados"]).drop_duplicates("faixa_estudo")
    casos = float((e.examinados * e.prevalencia_pct / 100).sum())
    prim = float((e.examinados * e.prevalencia_primario_pct / 100).sum())
    erros = []
    if int(e.examinados.sum()) != 1636:
        erros.append(f"examinados {int(e.examinados.sum())} ≠ 1.636")
    if abs(casos - 56) > 0.5:
        erros.append(f"casos esperados nos examinados {casos:.2f} ≠ 56 ± 0,5")
    if abs(prim - 52) > 0.5 or int((e.casos_angulo_aberto + e.casos_angulo_fechado).sum()) != 52:
        erros.append(f"primário {prim:.2f} ≠ 52")
    print(f"conferência da prevalência: examinados {int(e.examinados.sum())}, casos {casos:.3f} (56), primário {prim:.3f} (52)")
    return erros


def esperado(por: list[str]) -> pd.DataFrame:
    pop = T.populacao()
    pop["casos_esperados"] = pop.populacao * pop.faixa_etaria.map(prevalencia())
    pop["casos_esperados_primario"] = pop.populacao * pop.faixa_etaria.map(prevalencia("prevalencia_primario_pct"))
    e = pop.groupby(por)[["populacao", "casos_esperados", "casos_esperados_primario"]].sum()
    e["pop_40mais"] = pop[pop.faixa_etaria.isin(T.FAIXAS[3:])].groupby(por).populacao.sum()
    for f in FREQS:
        e[f"atend_esperados_f{f}"] = e.casos_esperados * f
    return e


def observado(por: list[str]) -> pd.DataFrame:
    reg = T.registros_residencia(("fonte", "proc", "ano", "registros"), definicao="ampliada")
    tot = reg.groupby(por).registros.sum().rename("registros_todos")
    sia = reg[(reg.fonte == "SIA") & ~reg.proc.str.startswith("0604")]
    at = sia.groupby(por).registros.sum().rename("atendimentos_sia")
    return pd.concat([tot, at], axis=1).fillna(0)


def pacientes_mes(por: list[str]) -> pd.Series:
    """Pacientes em tratamento por mês (média do ano), por residência: `comum/pacientes_apac.py`."""
    return pacientes_mes_medio(por, APAC)


def main() -> int:
    global APAC
    aplicar_estilo()
    erros = conferir_prevalencia()
    if erros:
        print("✗", erros)
        return 1
    APAC = apac_mes()
    rot = T.rotulos_macro()

    # UF × ano (e Sul)
    e_uf = esperado(["uf", "ano"])
    o_uf = observado(["uf", "ano"])
    uf = e_uf.join(o_uf, how="left").fillna({"registros_todos": 0, "atendimentos_sia": 0})
    uf = uf.join(pacientes_mes(["uf", "ano"]), how="left").fillna({"pacientes_mes_medio": 0})
    sul = uf.groupby(level="ano").sum()
    sul.index = pd.MultiIndex.from_product([["Sul"], sul.index], names=["uf", "ano"])
    uf = pd.concat([uf, sul]).sort_index()
    for f in FREQS:
        uf[f"oe_f{f}"] = uf.atendimentos_sia / uf[f"atend_esperados_f{f}"]
    uf["pct_esperados_em_tratamento"] = 100 * uf.pacientes_mes_medio / uf.casos_esperados
    uf["pct_esperados_em_tratamento_primario"] = 100 * uf.pacientes_mes_medio / uf.casos_esperados_primario
    uf.round(4).to_csv(AQUI / "tab_esperado_uf_ano.csv", sep=";", decimal=",")

    # macrorregião, período 2022–2024
    e_m = esperado(["macrorregiao", "ano"])
    o_m = observado(["macrorregiao", "ano"])
    m = e_m.join(o_m, how="left").join(pacientes_mes(["macrorregiao", "ano"]), how="left").fillna(0).reset_index()
    m = m[m.ano.isin(PERIODO)].groupby("macrorregiao").sum(numeric_only=True).drop(columns="ano")
    for f in FREQS:
        m[f"oe_f{f}"] = m.atendimentos_sia / m[f"atend_esperados_f{f}"]
    m["pct_esperados_em_tratamento"] = 100 * m.pacientes_mes_medio / m.casos_esperados
    m["pct_esperados_em_tratamento_primario"] = 100 * m.pacientes_mes_medio / m.casos_esperados_primario
    m.insert(0, "nome", m.index.map(rot))
    m = m.sort_values("oe_f3")
    m.round(4).to_csv(AQUI / "tab_oe_externo_macro_2022_2024.csv", sep=";", decimal=",")

    # figura: O/E externo por macrorregião (f = 3, barra de 2 a 4)
    fig, ax = plt.subplots(figsize=(10.5, 0.36 * len(m) + 1.8))
    y = np.arange(len(m))
    cores = [COR_UF[str(k)[:2]] for k in m.index]
    ax.hlines(y, m.oe_f4, m.oe_f2, color="#BBBBBB", linewidth=3)
    ax.scatter(m.oe_f3, y, color=cores, s=36, zorder=3)
    ax.axvline(1, color="#444444", linewidth=1)
    ax.set_yticks(y, m.nome)
    ax.grid(axis="y", visible=False)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: decimal_br(v, 1)))
    ax.set_xlabel("Atendimentos registrados no SIA ÷ atendimentos esperados")
    ax.set_title("Atendimento registrado em relação ao esperado pela prevalência, 2022–2024")
    fig.text(0.01, -0.02, "Ponto: 3 atendimentos por pessoa com glaucoma por ano; barra: de 4 (esquerda) a 2 (direita). Esperado = população por faixa etária × "
             "prevalência por faixa etária do Projeto Glaucoma (Sakata et al., 2007; zero abaixo de 40 anos). Observado = registros do SIA na definição ampliada, sem a dispensação 06.04. Residência.",
             fontsize=8.3, color="#555555", wrap=True)
    salvar(fig, AQUI / "fig_oe_externo_macro.png")
    plt.close(fig)

    # figura: série por UF (f = 3) com faixa 2–4
    fig, ax = plt.subplots(figsize=(11, 4.6))
    for u in T.UFS + ["Sul"]:
        d = uf.loc[u]
        ax.plot(d.index, d.oe_f3, color=COR_UF.get(u, "#222222"), linewidth=2.4 if u == "Sul" else 1.8, linestyle="--" if u == "Sul" else "-", label=u)
        ax.fill_between(d.index, d.oe_f4, d.oe_f2, color=COR_UF.get(u, "#222222"), alpha=0.08, linewidth=0)
    ax.axhline(1, color="#444444", linewidth=1)
    ax.set_xticks(range(2010, 2026, 2))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: decimal_br(v, 1)))
    ax.set_ylabel("Registrado ÷ esperado")
    ax.legend(ncol=4)
    ax.set_title("Atendimento registrado no SIA em relação ao esperado, por estado (3 atendimentos/ano; faixa: 2 a 4)")
    salvar(fig, AQUI / "fig_oe_externo_uf_ano.png")
    plt.close(fig)

    # figura: % das pessoas com glaucoma esperadas que estão em tratamento por APAC num mês típico
    mp = m.sort_values("pct_esperados_em_tratamento")
    fig, ax = plt.subplots(figsize=(10.5, 0.36 * len(mp) + 1.8))
    y = np.arange(len(mp))
    ax.barh(y, mp.pct_esperados_em_tratamento, color=[COR_UF[str(k)[:2]] for k in mp.index], height=0.65)
    for yi, v in zip(y, mp.pct_esperados_em_tratamento):
        ax.text(v + 0.4, yi, decimal_br(v, 1) + "%", va="center", fontsize=8.5)
    ax.set_yticks(y, mp.nome)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("% das pessoas com glaucoma esperadas em tratamento por APAC num mês")
    ax.set_title("Pacientes em tratamento de glaucoma por APAC em relação ao esperado pela prevalência, 2022–2024")
    fig.text(0.01, -0.02, "Pacientes = APAC distintas por competência (média mensal), APAC com procedimento da definição ampliada (03.03, 03.01, 02.11 ou 06.04). "
             "Esperado = população por faixa etária × prevalência por faixa etária do Projeto Glaucoma (Sakata et al., 2007; zero abaixo de 40 anos). Residência.",
             fontsize=8.3, color="#555555", wrap=True)
    salvar(fig, AQUI / "fig_pacientes_tratamento_macro.png")
    plt.close(fig)

    # validação com pacientes distintos (APAC de glaucoma com laudo no AM)
    if PACIENTES.exists():
        p = pd.read_parquet(PACIENTES)
        p = p.merge(e_uf.casos_esperados.reset_index(), on=["uf", "ano"], how="left")
        p["pct_esperados_em_apac"] = 100 * p.pacientes_distintos / p.casos_esperados
        p["laudos_por_paciente"] = p.laudos / p.pacientes_distintos.replace(0, np.nan)
        p.round(3).to_csv(AQUI / "tab_pacientes_apac.csv", sep=";", decimal=",", index=False)
        print("pacientes distintos com APAC de glaucoma (laudo AM):\n", p.pivot(index="ano", columns="uf", values="pacientes_distintos").to_string())
        print("% das pessoas esperadas:\n", p.pivot(index="ano", columns="uf", values="pct_esperados_em_apac").round(1).to_string())
        print("laudos por paciente:\n", p.pivot(index="ano", columns="uf", values="laudos_por_paciente").round(2).to_string())
    else:
        print(f"(sem {PACIENTES.name}: rode python -m src.apac_glaucoma_laudos)")

    print("Sul, por ano:\n", uf.loc["Sul"][["casos_esperados", "atend_esperados_f3", "atendimentos_sia", "registros_todos", "oe_f2", "oe_f3", "oe_f4"]].round(3).to_string())
    print("macro 2022–2024:\n", m[["nome", "atendimentos_sia", "atend_esperados_f3", "oe_f2", "oe_f3", "oe_f4", "pacientes_mes_medio", "pct_esperados_em_tratamento"]].round(2).to_string())
    print("% esperados em tratamento (APAC), UF × ano:\n", uf.pct_esperados_em_tratamento.unstack(0).round(1).to_string())
    print(f"Sul 2024: {milhar_br(uf.loc[('Sul', 2024), 'casos_esperados'])} pessoas com glaucoma esperadas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
