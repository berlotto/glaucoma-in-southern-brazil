"""Análise 04.04 — taxas (Bloco 2).

  6. Taxa bruta e taxa padronizada por idade, por 100 mil habitantes-ano, por estado de RESIDÊNCIA e ano.
     Padronização direta; população-padrão = Sul (RS+SC+PR) no censo de 2010, nas 8 faixas do estudo.
     Com a população-padrão fixa no início do período, a distância entre as duas linhas cresce à medida que a
     população envelhece: é o efeito da estrutura etária sobre a taxa bruta.
  7. Taxa específica por faixa etária (registros ÷ habitantes da faixa × 100 mil), uma linha por estado:
     (a) todos os anos com população somados (2010–2025; 2023 com população interpolada); (b) só 2022 (ano de censo, sem interpolação).

Entrada: `processed/glaucoma_cubo_mun.parquet` (registros por município de residência, ano e faixa etária) e
`processed/populacao_faixa_mun_ano.parquet` (`python -m src.build_populacao_idade`). Registros com residência
fora do Sul ou ignorada ficam fora. 2026 (sem população) fica fora; 2023 entra com população interpolada (plano 0007).
Definição de caso: `DEFINICAO` (ampliada desde 2026-12-03; as saídas só por CID estão em `_definicao_cid/`).
Saída (nesta pasta): figuras e tabelas. Uso: python -m src.analises.taxas_idade
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.common.config import DATA_PROCESSED_DIR
from src.common.estilo_graficos import AZUL, COR_UF, VERMELHO, aplicar_estilo, formatar_eixo_milhar, salvar
from src.common.taxas_glaucoma import DEFINICOES

AQUI = Path(__file__).resolve().parent
CUBO_MUN = DATA_PROCESSED_DIR / "glaucoma_cubo_mun.parquet"
POP = DATA_PROCESSED_DIR / "populacao_faixa_mun_ano.parquet"
FAIXAS = ["0-17 anos", "18-29 anos", "30-39 anos", "40-49 anos", "50-59 anos", "60-69 anos", "70-79 anos", "80+ anos"]
UFS = ["RS", "SC", "PR"]
DEFINICAO = "ampliada"  # plano 0007


def carregar(sem_h400=False):
    c = pd.read_parquet(CUBO_MUN, columns=["municipio", "ano", "faixa_etaria", "tipo", "registros"],
                        filters=[("origem_caso", "in", list(DEFINICOES[DEFINICAO])), ("na_janela", "==", True)])  # janela analítica (plano 0011)
    c["municipio"] = c.municipio.astype(str)
    c["faixa_etaria"] = c.faixa_etaria.astype(str)
    c["ano"] = c.ano.astype(int)
    if sem_h400:
        c = c[~c.tipo.astype(str).str.startswith("Suspeito")]
    pop = pd.read_parquet(POP)
    pop["ano"] = pop.ano.astype(int)
    uf_mun = pop.drop_duplicates("municipio").set_index("municipio").uf
    c["uf"] = c.municipio.map(uf_mun)
    fora = c[c.uf.isna()].registros.sum()
    c = c[c.uf.notna() & c.ano.isin(pop.ano.unique())]
    reg = c.groupby(["uf", "ano", "faixa_etaria"]).registros.sum()
    p = pop.groupby(["uf", "ano", "faixa_etaria"]).populacao.sum()
    d = pd.concat([reg.rename("registros"), p.rename("populacao")], axis=1).fillna({"registros": 0}).reset_index()
    return d, pop, fora


def padrao(pop):
    p = pop[pop.ano == 2010].groupby("faixa_etaria").populacao.sum().reindex(FAIXAS)
    return p / p.sum()


def taxas_por_ano(d, w):
    linhas = []
    for (uf, ano), g in d.groupby(["uf", "ano"]):
        g = g.set_index("faixa_etaria").reindex(FAIXAS)
        bruta = g.registros.sum() / g.populacao.sum() * 1e5
        esp = g.registros / g.populacao * 1e5
        linhas.append({"uf": uf, "ano": ano, "registros": g.registros.sum(), "populacao": g.populacao.sum(),
                       "taxa_bruta": bruta, "taxa_padronizada": float((esp * w).sum()),
                       "pct_60mais": 100 * g.loc[["60-69 anos", "70-79 anos", "80+ anos"]].populacao.sum() / g.populacao.sum()})
    return pd.DataFrame(linhas)


def item6(t, t_sem):
    fig, axs = plt.subplots(1, 3, figsize=(15, 4.9), sharey=True)
    anos_todos = range(int(t.ano.min()), int(t.ano.max()) + 1)
    for ax, uf in zip(axs, UFS):
        x = t[t.uf == uf].set_index("ano").reindex(anos_todos)
        xs = t_sem[t_sem.uf == uf].set_index("ano").reindex(anos_todos)
        ax.plot(x.index, x.taxa_bruta, color=VERMELHO, linewidth=2.2, marker="o", markersize=3.5, label="Taxa bruta")
        ax.plot(x.index, x.taxa_padronizada, color=AZUL, linewidth=2.2, marker="o", markersize=3.5, label="Taxa padronizada por idade")
        ax.plot(xs.index, xs.taxa_padronizada, color=AZUL, linewidth=1.4, linestyle=":", label="Padronizada, sem H40.0 (suspeito)")
        ax.set_title(uf, fontsize=11.5)
        ax.set_xticks(range(2010, 2026, 3))
        formatar_eixo_milhar(ax)
    topo = 1.06 * float(np.nanmax(t[["taxa_bruta", "taxa_padronizada"]].to_numpy()))
    for ax in axs:
        ax.set_ylim(0, topo)
    axs[0].set_ylabel("Registros por 100 mil hab.-ano")
    axs[0].legend()
    fig.suptitle("Taxa bruta e taxa padronizada por idade, por estado de residência", x=0.05, ha="left", fontweight="bold", fontsize=13)
    fig.text(0.05, -0.02, "Padronização direta; população-padrão: Sul, censo 2010, 8 faixas etárias. 2023 com população interpolada. CID ou procedimento. "
             "População por faixa interpolada entre os censos 2010 e 2022. Registro de atendimento, não incidência.", fontsize=8.5, color="#555555")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    salvar(fig, AQUI / "fig6_taxa_bruta_padronizada_uf.png")
    plt.close(fig)


def item7(d):
    res = {}
    fig, axs = plt.subplots(1, 2, figsize=(14, 5.0), sharey=True)
    for ax, (titulo, filtro) in zip(axs, (("2010–2025, todos os anos somados", None), ("2022 (ano de censo)", 2022))):
        x = d if filtro is None else d[d.ano == filtro]
        g = x.groupby(["uf", "faixa_etaria"])[["registros", "populacao"]].sum()
        g["taxa"] = g.registros / g.populacao * 1e5
        for uf in UFS:
            s = g.loc[uf].reindex(FAIXAS).taxa
            ax.plot(range(len(FAIXAS)), s.values, color=COR_UF[uf], linewidth=2.2, marker="o", markersize=4.5, label=uf)
        ax.set_xticks(range(len(FAIXAS)), [f.replace(" anos", "") for f in FAIXAS])
        ax.set_title(titulo, fontsize=11.5)
        formatar_eixo_milhar(ax)
        res[titulo] = g.taxa.unstack(0).reindex(FAIXAS)
    axs[0].set_ylabel("Registros por 100 mil hab.-ano")
    axs[0].legend()
    fig.suptitle("Taxa específica por faixa etária, por estado de residência", x=0.05, ha="left", fontweight="bold", fontsize=13)
    fig.text(0.05, -0.02, "Registros de glaucoma (SIH + SIA) ÷ habitantes da faixa × 100 mil. Faixa etária do registro; população por faixa dos censos 2010 e 2022, interpolada nos anos intermediários.",
             fontsize=8.5, color="#555555")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    salvar(fig, AQUI / "fig7_taxa_especifica_faixa_uf.png")
    plt.close(fig)
    return res


def main() -> int:
    aplicar_estilo()
    d, pop, fora = carregar()
    d_sem, _, _ = carregar(sem_h400=True)
    w = padrao(pop)
    t = taxas_por_ano(d, w)
    t_sem = taxas_por_ano(d_sem, w)
    w.rename("peso_padrao_sul_2010").to_csv(AQUI / "tab6_populacao_padrao.csv", sep=";", decimal=",")
    t.round(2).to_csv(AQUI / "tab6_taxas_uf_ano.csv", index=False, sep=";", decimal=",")
    t_sem.round(2).to_csv(AQUI / "tab6_taxas_uf_ano_sem_h400.csv", index=False, sep=";", decimal=",")
    item6(t, t_sem)
    r7 = item7(d)
    for k, v in r7.items():
        v.round(1).to_csv(AQUI / f"tab7_taxa_especifica_{'2022' if '2022 (' in k else 'periodo'}.csv", sep=";", decimal=",")
    print(f"registros fora do Sul/ignorados excluídos: {fora:,.0f}; registros usados: {d.registros.sum():,.0f}")
    print("população-padrão (Sul 2010):", (100 * w).round(1).to_dict())
    print(t[t.ano.isin([2010, 2016, 2022, 2025])][["uf", "ano", "taxa_bruta", "taxa_padronizada", "pct_60mais"]].round(1).to_string(index=False))
    for k, v in r7.items():
        print(k); print(v.round(0).to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
