"""Análise 04.05 — testes de validade (Bloco 3).

  8. Razão homem/mulher por grupo de CID e por ano: razão entre as taxas padronizadas por idade de homens e de
     mulheres (padrão Sul 2010), com a razão bruta de contagens como referência. Linha horizontal em 1,0.
     Expectativa informada pelo pesquisador: H40.1 acima de 1 (≈1,3–1,4), H40.2 abaixo de 1. Curvas coladas =
     os códigos não carregam sinal clínico.
  9. Taxa de procedimento do Sul (média de 2022–2024) ao lado de valores internacionais em pares equivalentes:
     incisionais × Japão sem laser e Austrália; incisionais + laser × Japão total; trabeculectomia × Portugal;
     internações × Espanha. Referências em `referencias_internacionais.csv` (copiadas da tabela da revisão de
     literatura e conferidas no PubMed em 2026-12-03, plano 0008, tarefa 2). Saída anterior em `_antes_plano0008/`.
  9b. Sobreposição entre internação e cirurgia (plano 0026): internações SIH com cirurgia/laser da Tabela 14 como
      procedimento realizado e parte do SIH em cada taxa cirúrgica (`tab9b_sobreposicao_internacao_cirurgia.csv`).

Procedimentos (SIGTAP) cirúrgicos e a laser: não estão entre os 28 da definição por procedimento (plano 0007),
então só entram quando registrados com CID de glaucoma: por isso a taxa do Sul continua um piso. Definição de caso
ampliada desde 2026-12-03 (o SIH continua só por CID); anos 2022–2024 (2023 com população
interpolada). As saídas da definição só por CID estão em `_definicao_cid/`. SIA conta `qtd_proc`; SIH conta internações (`registros`).
Entrada: cubo municipal, população por faixa e por sexo × faixa. Uso: python -m src.analises.validade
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
from src.common.estilo_graficos import AZUL, CINZA, CORES, OCRE, VERMELHO, aplicar_estilo, decimal_br, salvar

AQUI = Path(__file__).resolve().parent
TRABEC = {"0405050321"}
INCISIONAIS = TRABEC | {"0405050135", "0405050356", "0405050178", "0405050054", "0405050046"}
LASER = {"0405050194", "0405050127"}
NOMES_PROC = {"0405050321": "trabeculectomia", "0405050135": "implante de prótese antiglaucomatosa", "0405050356": "cirurgia de glaucoma congênito",
              "0405050178": "iridectomia cirúrgica", "0405050054": "ciclodiálise", "0405050046": "ciclocriocoagulação/diatermia",
              "0405050194": "iridotomia a laser", "0405050127": "trabeculoplastia a laser"}
# Referências internacionais (plano 0008, tarefa 2): uma linha por valor, com fonte, DOI e PMID; `par_fig9` diz com
# qual medida do Sul cada uma é comparada; `uso = nota_rodape` fica fora das barras (Japão NDB 2022, outro ano e
# outra definição que o 95,6 de 2020).
REFS = pd.read_csv(AQUI / "referencias_internacionais.csv", sep=";", decimal=",", dtype={"pmid": str})
ANOS = [2022, 2023, 2024]


def item8():
    reg = T.registros_residencia(("sexo", "cid", "faixa_etaria", "ano", "registros"))
    reg = reg[reg.sexo.isin(["Masculino", "Feminino"])]
    pop = T.populacao(sexo=True)
    w = T.peso_padrao()
    linhas = []
    for grupo, cids in T.GRUPOS_CID.items():
        r = reg[reg.cid.isin(cids)]
        t = T.taxas(r, pop, ["ano", "sexo"], w)
        for ano, g in t.groupby("ano"):
            g = g.set_index("sexo")
            if {"Masculino", "Feminino"} <= set(g.index):
                linhas.append({"grupo": grupo, "ano": ano,
                               "razao_padronizada": g.loc["Masculino", "taxa_padronizada"] / g.loc["Feminino", "taxa_padronizada"],
                               "razao_bruta_contagens": g.loc["Masculino", "registros"] / g.loc["Feminino", "registros"],
                               "registros_h": g.loc["Masculino", "registros"], "registros_m": g.loc["Feminino", "registros"]})
        # período estável de codificação (2016–2025, ver 04.03)
        tp = T.taxas(r[r.ano >= 2016], pop[pop.ano >= 2016], ["sexo"], w).set_index("sexo")
        linhas.append({"grupo": grupo, "ano": "2016–2025", "razao_padronizada": tp.loc["Masculino", "taxa_padronizada"] / tp.loc["Feminino", "taxa_padronizada"],
                       "razao_bruta_contagens": tp.loc["Masculino", "registros"] / tp.loc["Feminino", "registros"],
                       "registros_h": tp.loc["Masculino", "registros"], "registros_m": tp.loc["Feminino", "registros"]})
    d = pd.DataFrame(linhas)
    d.round(3).to_csv(AQUI / "tab8_razao_homem_mulher.csv", index=False, sep=";", decimal=",")
    anual = d[d.ano != "2016–2025"].copy()
    anual["ano"] = anual.ano.astype(int)
    fig, ax = plt.subplots(figsize=(12, 5.6))
    ax.axhline(1.0, color="#444444", linewidth=1.1, label="_nolegend_")
    ax.text(anual.ano.min() - 0.1, 1.0, "1,0", va="bottom", ha="right", fontsize=8.5, color="#444444")
    for (grupo, g), cor in zip(anual.groupby("grupo", sort=False), [VERMELHO, AZUL, CORES[2], OCRE, CINZA]):
        g = g.sort_values("ano")
        largura = 2.4 if grupo.startswith(("H40.1", "H40.2")) else 1.3
        ax.plot(g.ano, g.razao_padronizada, color=cor, linewidth=largura, marker="o", markersize=3.5, label=f"{grupo}")
    ax.set_yscale("log")
    ax.set_yticks([0.5, 0.7, 1.0, 1.4, 2.0], ["0,5", "0,7", "1,0", "1,4", "2,0"])
    ax.minorticks_off()
    ax.set_ylabel("Razão homem/mulher (taxas padronizadas por idade)")
    ax.set_xticks(range(2010, 2026, 3))
    ax.set_title("Razão homem/mulher por grupo de CID e ano")
    ax.legend(ncol=2)
    fig.text(0.06, -0.02, "Razão entre as taxas padronizadas por idade (padrão Sul 2010) de homens e de mulheres; residência no Sul; escala log. "
             "2023 com população interpolada. Só registros com CID (a razão é por código). Grupos com poucos registros oscilam muito.", fontsize=8.5, color="#555555")
    salvar(fig, AQUI / "fig8_razao_homem_mulher.png")
    plt.close(fig)
    return d


def soma_proc(c, codigos):
    sia = c[(c.fonte == "SIA") & c.proc.isin(codigos)].groupby("uf").qtd_proc.sum()
    sih = c[(c.fonte == "SIH") & c.proc.isin(codigos)].groupby("uf").registros.sum()
    return sia.add(sih, fill_value=0)


def sobreposicao_sih(c) -> pd.DataFrame:
    """Item 9b (plano 0026; cálculo do plano 0025, V2): a internação e as taxas cirúrgicas da Tabela 14 não são medidas
    independentes. Por território: internações do SIH (= numerador da coluna Internações), quantas têm como procedimento
    realizado uma das cirurgias ou procedimentos a laser da tabela, e a parte do SIH em cada taxa cirúrgica (SIA `qtd_proc`
    + SIH internações, como em `soma_proc`). Mesmos dados, anos e códigos do item 9; nenhuma taxa muda."""
    sia, sih = c[c.fonte == "SIA"], c[c.fonte == "SIH"]
    linhas = []
    for terr in T.UFS + ["Sul"]:
        a = sia if terr == "Sul" else sia[sia.uf == terr]
        h = sih if terr == "Sul" else sih[sih.uf == terr]
        lin = {"territorio": terr, "internacoes_sih": int(h.registros.sum()),
               "internacoes_com_cirurgia_ou_laser": int(h[h.proc.isin(INCISIONAIS | LASER)].registros.sum())}
        lin["pct_internacoes_com_cirurgia_ou_laser"] = 100 * lin["internacoes_com_cirurgia_ou_laser"] / lin["internacoes_sih"]
        for nome, cod in (("trabec", TRABEC), ("cirurgias", INCISIONAIS), ("cirurgias_laser", INCISIONAIS | LASER)):
            n_sia, n_sih = int(a[a.proc.isin(cod)].qtd_proc.sum()), int(h[h.proc.isin(cod)].registros.sum())
            lin.update({f"{nome}_sia": n_sia, f"{nome}_sih": n_sih, f"pct_{nome}_sih": 100 * n_sih / (n_sia + n_sih)})
        linhas.append(lin)
    d = pd.DataFrame(linhas)
    d.round(2).to_csv(AQUI / "tab9b_sobreposicao_internacao_cirurgia.csv", sep=";", decimal=",", index=False)
    return d


def item9():
    c = T.registros_residencia(("fonte", "proc", "ano", "registros", "qtd_proc"))
    c = c[c.ano.isin(ANOS)]
    pop = T.populacao()
    pop = pop[pop.ano.isin(ANOS)].groupby("uf").populacao.sum()
    medidas = {
        "trabec": soma_proc(c, TRABEC),
        "cirurgias": soma_proc(c, INCISIONAIS),
        "cirurgias_laser": soma_proc(c, INCISIONAIS | LASER),
        "internacoes": c[c.fonte == "SIH"].groupby("uf").registros.sum(),
    }
    tab = pd.DataFrame({k: v.reindex(T.UFS).fillna(0) for k, v in medidas.items()})
    tab.loc["Sul"] = tab.sum()
    popx = pop.reindex(T.UFS)
    popx.loc["Sul"] = popx.sum()
    taxas = tab.div(popx, axis=0) * 1e5  # por 100 mil hab.-ano (3 anos, 2022–2024, somados no numerador e no denominador)
    taxas.round(2).to_csv(AQUI / "tab9_taxas_procedimento.csv", sep=";", decimal=",")
    por_proc = {NOMES_PROC[p]: soma_proc(c, {p}).sum() for p in NOMES_PROC}
    pd.Series(por_proc).to_csv(AQUI / "tab9_procedimentos_contagem_2022_2024.csv", sep=";", decimal=",", header=["quantidade"])
    sobreposicao_sih(c)

    rot = {"trabec": "trabeculectomias", "cirurgias": "cirurgias incisionais", "cirurgias_laser": "incisionais + laser",
           "internacoes": "internações por glaucoma (SIH)"}
    barras = REFS[REFS.uso == "barra"]
    filtrados = []
    # Um bloco por par equivalente: as referências da mesma medida, o Sul e os estados da mesma medida.
    blocos = [("cirurgias", "incisionais"), ("cirurgias_laser", "incisionais + laser"), ("trabec", "trabeculectomias"), ("internacoes", "internações")]
    for medida, curto in blocos:
        for _, r in barras[barras.par_fig9 == medida].iterrows():
            filtrados.append((f"{r.pais} {r.ano} – {r.medida}", r.valor_por_100mil, CINZA))
        filtrados.append((f"Sul 2022–2024 – {rot[medida]}", taxas.loc["Sul", medida], VERMELHO))
        for uf in T.UFS:
            filtrados.append((f"   {uf} – {curto}", taxas.loc[uf, medida], "#F0B8A0"))
        filtrados.append(None)  # espaço entre os pares
    filtrados = filtrados[:-1]
    fig, ax = plt.subplots(figsize=(11, 0.36 * len(filtrados) + 2.6))
    y = np.arange(len(filtrados))[::-1]
    for yi, item in zip(y, filtrados):
        if item is None:
            continue
        _, v, cor = item
        ax.barh(yi, v, color=cor, height=0.68)
        ax.text(v, yi, f"  {decimal_br(v, 1)}", va="center", fontsize=8.5, color="#333333")
    ax.set_yticks([yi for yi, it in zip(y, filtrados) if it is not None], [it[0] for it in filtrados if it is not None])
    ax.set_xlabel("Por 100 mil habitantes por ano")
    ax.grid(axis="y", visible=False)
    ax.set_title("Procedimentos de glaucoma: Sul do Brasil e referências internacionais, em pares equivalentes")
    fontes = "; ".join(f"{r.pais}: {r.fonte}, PMID {r.pmid}" for _, r in barras.drop_duplicates("pmid").iterrows())
    rodape = ("Vermelho: Sul, média de 2022–2024, residência; cirurgias e laser só quando registrados com CID de glaucoma (piso). Rosa: por estado. "
              "Cinza: literatura (Japão e Austrália incluem cirurgia minimamente invasiva). Fontes — " + fontes + ".")
    for _, r in REFS[REFS.uso == "nota_rodape"].iterrows():
        rodape += (f" Nota: {r.pais}, {r.medida}, {r.ano}: {decimal_br(r.valor_por_100mil, 1)} por 100 mil ({r.fonte}); "
                   "outro ano e outra definição, fora das barras.")
    fig.text(0.01, 0.0, rodape, fontsize=7.8, color="#555555", wrap=True, va="top")
    salvar(fig, AQUI / "fig9_benchmarks_internacionais.png")
    plt.close(fig)
    return taxas, por_proc


def main() -> int:
    aplicar_estilo()
    d8 = item8()
    print("item 8 — razão H/M padronizada, 2016–2025:")
    print(d8[d8.ano == "2016–2025"][["grupo", "razao_padronizada", "razao_bruta_contagens", "registros_h", "registros_m"]].round(2).to_string(index=False))
    a = d8[d8.ano != "2016–2025"]
    print(a.pivot(index="ano", columns="grupo", values="razao_padronizada").round(2).to_string())
    t9, pp = item9()
    print("item 9 — taxas por 100 mil (2022+2024):\n", t9.round(2).to_string())
    print("contagens 2022+2024:", {k: int(v) for k, v in pp.items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
