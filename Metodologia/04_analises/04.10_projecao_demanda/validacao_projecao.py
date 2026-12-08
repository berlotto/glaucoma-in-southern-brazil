"""Análise 04.10 — validação fora da amostra da projeção (plano 0008, tarefa 3).

Unidade principal da 04.10: pacientes em tratamento por APAC num mês (APAC distintas por competência), definição
ampliada, residência. Teto central (prevalência por faixa etária do Projeto Glaucoma). Para Sul, RS, SC e PR:

- ajusta linear, exponencial, logística e Gompertz (mesma especificação da 04.10: log, 11 efeitos de mês, AR(1)) com a
  série de 2014-01 a 2022-12;
- prevê 2023-01 a 2025-12 (36 meses retidos, nunca vistos no ajuste);
- mede o erro percentual absoluto médio mensal (MAPE), o erro do total de 2025 (média mensal prevista ÷ observada − 1)
  e se o observado cai no intervalo de 95% da reamostragem em blocos de 12 meses (200 réplicas com reajuste, mesma
  semente da 04.10): para a média de 2025 e para cada mês (fração dos 36 meses dentro do intervalo).

Os meses excluídos no ajuste seguem a regra da 04.10 (|resíduo padronizado| > 4 no primeiro ajuste logístico),
recalculada só com a janela de ajuste; a mesma máscara vale para os quatro modelos.

Saídas: tab_validacao_fora_amostra.csv, fig_validacao_fora_amostra.png.
Uso: python -m src.analises.validacao_projecao
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.analises.projecao_demanda import (N_BOOT, SEMENTE, TERRITORIOS, UNIDADES, ajustar, bootstrap, prevalencia, prever,
                                           projecao_ibge, serie_mensal)
from src.common.estilo_graficos import AZUL, CINZA, OCRE, VERDE, VERMELHO, aplicar_estilo, decimal_br, formatar_eixo_milhar, salvar
from src.common.pacientes_apac import apac_mes

AQUI = Path(__file__).resolve().parent
FIM_AJUSTE = (2022, 12)
TESTE = (2023, 2025)
MODELOS = ("linear", "exponencial", "logistica", "gompertz")
COR_M = {"linear": AZUL, "exponencial": VERDE, "logistica": VERMELHO, "gompertz": OCRE}
NOME_M = {"linear": "linear", "exponencial": "exponencial", "logistica": "logística", "gompertz": "Gompertz"}


def main() -> int:
    aplicar_estilo()
    U = UNIDADES["pacientes"]
    rng = np.random.default_rng(SEMENTE)
    prev = prevalencia()
    proj = projecao_ibge()
    proj["casos"] = proj.populacao * proj.faixa_etaria.map(prev)
    casos = proj.groupby(["uf", "ano"]).casos.sum().unstack("uf")
    casos["Sul"] = casos[["RS", "SC", "PR"]].sum(axis=1)
    serie = serie_mensal("pacientes", apac_mes())

    idx = serie.index
    treino = np.array([(a, m) <= FIM_AJUSTE for a, m in idx])
    teste = np.array([TESTE[0] <= a <= TESTE[1] for a, _ in idx])
    if teste.sum() != 36:
        raise SystemExit(f"✗ período retido com {teste.sum()} meses, esperado 36")
    t_all = np.array([a + (m - 0.5) / 12 for a, m in idx])
    mes_all = np.array([m for _, m in idx])
    ano_all = np.array([a for a, _ in idx])
    mult = U["tetos"][U["central"]] * U["por_mes"]

    linhas, prevs = [], {}
    for terr in TERRITORIOS:
        y = serie[terr].to_numpy(float)
        logK = np.log((casos[terr] * mult).reindex(ano_all).to_numpy())
        yt, tt, mt, kt = y[treino], t_all[treino], mes_all[treino], logK[treino]
        a0 = ajustar("logistica", yt, tt, mt, kt)
        z = a0["resid"] / a0["resid"].std()
        usar = np.abs(z) <= 4
        yo = y[teste]
        media25_obs = yo[ano_all[teste] == 2025].mean()
        for nome in MODELOS:
            aj = ajustar(nome, yt, tt, mt, kt, usar)
            p = prever(aj, t_all[teste], mes_all[teste], logK[teste])
            boot = bootstrap(nome, aj, yt, tt, mt, kt, usar, t_all[teste], mes_all[teste], logK[teste], rng)
            inf, sup = np.quantile(boot, [0.025, 0.975], axis=0)
            m25 = ano_all[teste] == 2025
            b25 = boot[:, m25].mean(axis=1)
            i25, s25 = np.quantile(b25, [0.025, 0.975])
            prevs[(terr, nome)] = (p, inf, sup)
            linhas.append({
                "territorio": terr, "modelo": nome, "ajuste": "2014-01 a 2022-12", "previsao": "2023-01 a 2025-12",
                "meses_ajuste": int(usar.sum()), "meses_excluidos_ajuste": int((~usar).sum()),
                "mape_36_meses_pct": float(np.mean(np.abs(p / yo - 1)) * 100),
                "erro_medio_pct": float(np.mean(p / yo - 1) * 100),
                "media_mensal_2025_observada": media25_obs, "media_mensal_2025_prevista": p[m25].mean(),
                "erro_2025_pct": float((p[m25].mean() / media25_obs - 1) * 100),
                "ic95_2025_inf": i25, "ic95_2025_sup": s25, "observado_2025_no_ic95": bool(i25 <= media25_obs <= s25),
                "meses_no_ic95_pct": float(np.mean((yo >= inf) & (yo <= sup)) * 100),
                "replicas_validas": len(boot), "convergiu": aj["ok"], "aic_ajuste": aj["aic"],
            })
    tab = pd.DataFrame(linhas)
    tab["posto_mape"] = tab.groupby("territorio").mape_36_meses_pct.rank().astype(int)
    tab.round(3).to_csv(AQUI / "tab_validacao_fora_amostra.csv", sep=";", decimal=",", index=False)

    # figura: observado e as quatro previsões no período retido (+ final do ajuste para contexto)
    fig, axs = plt.subplots(2, 2, figsize=(14, 8.6), sharex=True)
    ctx = np.array([(2020, 1) <= (a, m) for a, m in idx]) & (treino | teste)
    datas = pd.to_datetime([f"{a}-{m:02d}-15" for a, m in idx])
    for ax, terr in zip(axs.flat, TERRITORIOS):
        y = serie[terr].to_numpy(float)
        ax.plot(datas[ctx], y[ctx], color="#222222", linewidth=2.2, label="observado")
        ax.axvline(pd.Timestamp("2023-01-01"), color=CINZA, linewidth=1, linestyle="--")
        for nome in MODELOS:
            p, inf, sup = prevs[(terr, nome)]
            r = tab[(tab.territorio == terr) & (tab.modelo == nome)].iloc[0]
            ax.plot(datas[teste], p, color=COR_M[nome], linewidth=1.8, linestyle=":" if nome != "logistica" else "-",
                    label=f"{NOME_M[nome]} (MAPE {decimal_br(r.mape_36_meses_pct, 1)}%)")
            if nome == "logistica":
                ax.fill_between(datas[teste], inf, sup, color=COR_M[nome], alpha=0.10, linewidth=0)
        formatar_eixo_milhar(ax)
        ax.set_title(terr, loc="left", fontweight="bold", fontsize=11)
        ax.legend(loc="upper left", fontsize=8.5)
    axs[0, 0].set_ylabel("Pacientes em tratamento por mês")
    axs[1, 0].set_ylabel("Pacientes em tratamento por mês")
    fig.suptitle("Validação fora da amostra: ajuste até 2022-12, previsão de 2023 a 2025", x=0.05, ha="left", fontweight="bold", fontsize=13)
    fig.text(0.05, -0.01, "Pacientes = APAC distintas por competência, definição ampliada, residência. Modelos ajustados com 2014-01 a 2022-12 "
             "(log, 11 efeitos de mês, AR(1)); linha tracejada vertical = início do período retido. Logística e Gompertz com teto = pessoas com glaucoma esperadas "
             "(prevalência por faixa etária do Projeto Glaucoma; Sakata et al., 2007). Faixa = 95% da logística por reamostragem em blocos de 12 meses (200 réplicas).",
             fontsize=8.2, color="#555555", wrap=True)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    salvar(fig, AQUI / "fig_validacao_fora_amostra.png")
    plt.close(fig)

    cols = ["territorio", "modelo", "mape_36_meses_pct", "erro_medio_pct", "erro_2025_pct", "media_mensal_2025_observada",
            "media_mensal_2025_prevista", "ic95_2025_inf", "ic95_2025_sup", "observado_2025_no_ic95", "meses_no_ic95_pct", "posto_mape",
            "replicas_validas", "meses_excluidos_ajuste"]
    print(tab[cols].round(1).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
