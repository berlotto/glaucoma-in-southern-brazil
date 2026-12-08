"""Análise 04.12 — insumos do modelo espacial BYM2 (plano 0008, tarefa 8). **Nenhum modelo é ajustado aqui.**

1. Vizinhança por contiguidade de primeira ordem (rainha: basta um ponto de fronteira em comum) entre as 19
   macrorregiões de saúde, **incluindo as fronteiras entre estados**, a partir das malhas municipais do IBGE
   dissolvidas (`comum/taxas_glaucoma.malha_macros`, as mesmas da 04.06).
   As malhas de PR, SC e RS vêm de arquivos separados e as divisas não coincidem ponto a ponto; por isso a
   vizinhança é calculada com uma tolerância (TOL graus, ~110 m por 0,001°) e comparada com a contiguidade sem
   tolerância. Pares que só aparecem com tolerância são listados. A fronteira comum (km, aproximada) vai na tabela.
   Conferências que podem falhar: matriz simétrica; toda macrorregião com ≥ 1 vizinho; grafo conexo (1 componente);
   e nenhum par a mais de 5 km de distância entre as geometrias originais (pegaria tolerância grande demais).
2. Tabela de entrada do modelo: macrorregião × ano (2016–2025), com
     - pacientes_mes (soma dos meses) e media_mensal (÷ meses do ano), da 04.11;
     - esperado por padronização indireta: taxas do Sul por faixa somadas em 2016–2025 × população da macrorregião
       no ano (o tempo fica no modelo, não no esperado); na escala da média mensal e na de pacientes-mês;
     - para a sensibilidade: registros (definição ampliada, residência) e o esperado dos registros (mesma regra);
     - uf e índice da área (1–19, na ordem da matriz).
3. Ambiente para o modelo (documentado no README, verificado em 2026-12-03, nada instalado).

Saídas: tab_vizinhanca_pares.csv, matriz_vizinhanca.csv, vizinhanca_inla.graph (formato de grafo do INLA),
tab_entrada_modelo.csv, tab_conferencias_vizinhanca.csv, fig_grafo_vizinhanca.png.
Uso: python -m src.analises.insumos_bym2
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd

from src.common import cartografia as C
from src.common import taxas_glaucoma as T
from src.common.estilo_graficos import COR_UF, aplicar_estilo, salvar

AQUI = Path(__file__).resolve().parent
TAB_0411 = AQUI.parent / "04.11_pacientes_macrorregiao" / "tab_pacientes_macro_ano.csv"
TOL = 0.001  # graus
DIST_MAX_KM = 5.0
JANELA = (2016, 2025)


def vizinhanca(macros):
    g = macros.sort_values("macrorregiao").reset_index(drop=True)
    gm = g.to_crs(5880)  # SIRGAS 2000 / Brazil Polyconic: metros
    n = len(g)
    A = np.zeros((n, n), int)
    pares = []
    for i in range(n):
        for j in range(i + 1, n):
            gi, gj = g.geometry[i], g.geometry[j]
            sem_tol = gi.touches(gj) or gi.intersects(gj)
            com_tol = gi.buffer(TOL).intersects(gj.buffer(TOL))
            if com_tol:
                dist_km = gm.geometry[i].distance(gm.geometry[j]) / 1000
                fronteira_km = gm.geometry[i].buffer(150).intersection(gm.geometry[j].buffer(150)).area / 300 / 1000
                A[i, j] = A[j, i] = 1
                pares.append({"area_i": i + 1, "macro_i": g.macrorregiao[i], "area_j": j + 1, "macro_j": g.macrorregiao[j],
                              "interestadual": g.uf[i] != g.uf[j], "contiguo_sem_tolerancia": bool(sem_tol),
                              "distancia_km": round(dist_km, 3), "fronteira_comum_km_aprox": round(fronteira_km, 1)})
    return g, A, pd.DataFrame(pares)


def conferir(A, pares) -> list[dict]:
    G = nx.from_numpy_array(A)
    viz = A.sum(axis=1)
    return [
        {"conferencia": "matriz simétrica", "passou": bool((A == A.T).all()), "detalhe": ""},
        {"conferencia": "diagonal zero", "passou": bool(np.diag(A).sum() == 0), "detalhe": ""},
        {"conferencia": "toda macrorregião com ≥ 1 vizinho", "passou": bool(viz.min() >= 1), "detalhe": f"vizinhos por área: mín {viz.min()}, máx {viz.max()}, média {viz.mean():.2f}"},
        {"conferencia": "grafo conexo", "passou": nx.is_connected(G), "detalhe": f"{nx.number_connected_components(G)} componente(s)"},
        {"conferencia": f"nenhum par a mais de {DIST_MAX_KM:.0f} km (tolerância não inventa vizinho)", "passou": bool((pares.distancia_km <= DIST_MAX_KM).all()),
         "detalhe": f"distância máxima {pares.distancia_km.max():.3f} km"},
        {"conferencia": "pares que só existem com tolerância", "passou": True,
         "detalhe": "; ".join(f"{r.macro_i}–{r.macro_j} ({r.distancia_km:.3f} km)" for _, r in pares[~pares.contiguo_sem_tolerancia].iterrows()) or "nenhum"},
    ]


def grafo_inla(A, caminho: Path):
    """Formato texto do INLA: nº de áreas; depois, por linha, 'área nº_vizinhos vizinhos...' (índices 1-based)."""
    linhas = [str(len(A))]
    for i in range(len(A)):
        v = np.flatnonzero(A[i]) + 1
        linhas.append(" ".join(map(str, [i + 1, len(v), *v])))
    caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def esperado_indireto(reg, pop):
    """Esperado por macro × ano: taxas do Sul por faixa somadas na janela × população da macro na faixa e no ano."""
    r = reg[reg.ano.between(*JANELA)]
    p = pop[pop.ano.between(*JANELA)]
    ref = r.groupby("faixa_etaria").registros.sum() / p.groupby("faixa_etaria").populacao.sum()
    return p.assign(e=p.populacao * p.faixa_etaria.map(ref)).groupby(["macrorregiao", "ano"]).e.sum()


def main() -> int:
    aplicar_estilo()
    rot = T.rotulos_macro()
    macros, estados = T.malha_macros()
    g, A, pares = vizinhanca(macros)
    conf = conferir(A, pares)
    pd.DataFrame(conf).to_csv(AQUI / "tab_conferencias_vizinhanca.csv", sep=";", index=False)
    for c in conf:
        print(("✓" if c["passou"] else "✗"), c["conferencia"], c["detalhe"])
    pares.insert(2, "nome_i", pares.macro_i.map(rot))
    pares["nome_j"] = pares.macro_j.map(rot)
    pares.to_csv(AQUI / "tab_vizinhanca_pares.csv", sep=";", decimal=",", index=False)
    pd.DataFrame(A, index=g.macrorregiao, columns=g.macrorregiao).to_csv(AQUI / "matriz_vizinhanca.csv", sep=";")
    grafo_inla(A, AQUI / "vizinhanca_inla.graph")

    # figura: grafo sobre o mapa (EPSG:5880, com escala, norte, SRC e fonte; plano 0009)
    gp, ep = C.projetar(g), C.projetar(estados)
    fig, ax = plt.subplots(figsize=(C.LARGURA_15CM, 7.0))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.95, bottom=0.12)
    gp.plot(ax=ax, color=[COR_UF[u] for u in gp.uf], alpha=0.18, edgecolor="white", linewidth=0.6)
    ep.boundary.plot(ax=ax, color="#333333", linewidth=1.0)
    pts = gp.geometry.representative_point()
    for _, r in pares.iterrows():
        a_, b_ = pts[r.area_i - 1], pts[r.area_j - 1]
        ax.plot([a_.x, b_.x], [a_.y, b_.y], color="#C03B04" if r.interestadual else "#222222", linewidth=1.5 if r.interestadual else 0.9,
                linestyle="-" if r.contiguo_sem_tolerancia else "--", zorder=3)
    for i, p in enumerate(pts):
        ax.text(p.x, p.y, str(i + 1), ha="center", va="center", fontsize=6.8, fontweight="bold", zorder=5,
                bbox=dict(boxstyle="circle,pad=0.18", fc="white", ec="#222222", lw=0.6))
    ax.set_axis_off()
    ax.set_aspect("equal")
    C.escala(ax, x=0.04, y=0.04, fracao=0.28, fonte=6.2)
    C.norte(ax, x=0.92, y=0.86)
    ax.set_title("Vizinhança entre as 19 macrorregiões (contiguidade de primeira ordem)", fontsize=9.5)
    n_tol = int((~pares.contiguo_sem_tolerancia).sum())
    txt_tol = (f"tracejada = só com tolerância de {str(TOL).replace('.', ',')}°" if n_tol else
               f"nenhum par precisou da tolerância de {str(TOL).replace('.', ',')}° (as divisas das malhas estaduais coincidem)")
    fig.text(0.02, 0.085, f"Linha = vizinhas. Vermelha = entre estados; preta = no mesmo estado; {txt_tol}.\n"
             f"{len(pares)} pares; {int(pares.interestadual.sum())} entre estados. Cores de fundo só identificam o estado (sem escala de valor).\n"
             f"Números = índice da área (nomes no mapa de referência das macrorregiões).",
             fontsize=6.3, color="#555555", va="top")
    fig.text(0.02, 0.025, f"{C.SRC}.\n{C.FONTE_MALHA}.", fontsize=6, color="#555555", va="top")
    salvar(fig, AQUI / "fig_grafo_vizinhanca.png", dpi=300)
    plt.close(fig)

    # tabela de entrada do modelo
    t11 = pd.read_csv(TAB_0411, sep=";", decimal=",")
    t11 = t11[t11.ano.between(*JANELA)].set_index(["macrorregiao", "ano"])
    pop = T.populacao()
    reg = T.registros_residencia(("faixa_etaria", "ano", "registros"), definicao="ampliada")
    e_reg = esperado_indireto(reg, pop)
    o_reg = reg[reg.ano.between(*JANELA)].groupby(["macrorregiao", "ano"]).registros.sum()
    idx = pd.MultiIndex.from_product([g.macrorregiao, range(JANELA[0], JANELA[1] + 1)], names=["macrorregiao", "ano"])
    ent = pd.DataFrame(index=idx)
    ent["area"] = ent.index.get_level_values("macrorregiao").map({m: i + 1 for i, m in enumerate(g.macrorregiao)})
    ent["uf"] = ent.index.get_level_values("macrorregiao").str[:2]
    ent["nome"] = ent.index.get_level_values("macrorregiao").map(lambda m: rot.get(m, m))
    ent["pacientes_mes"] = t11.pacientes_mes.reindex(idx)
    ent["meses"] = t11.meses.reindex(idx)
    ent["media_mensal"] = t11.media_mensal.reindex(idx)
    ent["esperado_media_mensal"] = t11.esperado_media_mensal.reindex(idx)
    ent["esperado_pacientes_mes"] = ent.esperado_media_mensal * ent.meses
    ent["populacao"] = t11.populacao.reindex(idx)
    ent["registros"] = o_reg.reindex(idx)
    ent["esperado_registros"] = e_reg.reindex(idx)
    ent = ent.reset_index()
    faltam = ent[["pacientes_mes", "esperado_media_mensal", "registros", "esperado_registros"]].isna().sum()
    print("células sem valor:", faltam.to_dict())
    # conferência interna: Σ observado = Σ esperado na janela (padronização interna), nas duas medidas
    for o, e in (("media_mensal", "esperado_media_mensal"), ("registros", "esperado_registros")):
        print(f"Σ {o} = {ent[o].sum():,.1f}; Σ {e} = {ent[e].sum():,.1f}; razão {ent[o].sum() / ent[e].sum():.6f}")
    ent.round(4).to_csv(AQUI / "tab_entrada_modelo.csv", sep=";", decimal=",", index=False)
    print(pares[["macro_i", "macro_j", "interestadual", "contiguo_sem_tolerancia", "distancia_km", "fronteira_comum_km_aprox"]].to_string(index=False))
    return 0 if all(c["passou"] for c in conf) and faltam.sum() == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
