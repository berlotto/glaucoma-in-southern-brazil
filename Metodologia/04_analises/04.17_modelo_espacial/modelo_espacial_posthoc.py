"""ANÁLISES POST HOC do modelo espacial (plano 0013), pedidas pelo parecer estatístico (planos/0012/006).

Não mudam a leitura principal: H0, H1 e classificação continuam pelas regras de `planos/0010/008_regras_decisao.md`.
Especificação fixada antes do ajuste: `planos/0013/000_especificacao.md` (commit bbd98e6).

1. prepara `saida_posthoc/pop2022_area.csv` (população de 2022 por macrorregião, da 04.11) e o descritivo da tarefa 1
   (SQ_entre e SQ_dentro do log da taxa padronizada de pacientes da 04.11, por ano e triênio);
2. chama `bym2_posthoc.R` (reutiliza as funções do `bym2.R`; não toca `saida/`);
3. faz as figuras post hoc: trajetória anual de SQ_entre e SQ_dentro (tarefa 1) e histogramas do PIT (tarefa 5).

Uso: python -m src.analises.modelo_espacial_posthoc [--so-figuras]
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.common.config import DATA_ROOT_DIR
from src.common.estilo_graficos import AZUL, CINZA, VERMELHO, aplicar_estilo, decimal_br, salvar

AQUI = Path(__file__).resolve().parent
ENT = AQUI / "entrada"
SAI = AQUI / "saida_posthoc"
RSCRIPT = os.environ.get("RSCRIPT", r"C:\Program Files\R\R-4.5.3\bin\Rscript.exe")
JAN = {"2016–2018": [2016, 2017, 2018], "2019–2021": [2019, 2020, 2021], "2023–2025": [2023, 2024, 2025]}


def comp(l: pd.Series, g: pd.Series) -> tuple[float, float, float]:
    m = l.mean()
    me = l.groupby(g).transform("mean")
    return float(((me - m) ** 2).mean()), float(((l - me) ** 2).mean()), float(((l - m) ** 2).mean())


def preparar() -> None:
    SAI.mkdir(exist_ok=True)
    d = pd.read_csv(ENT / "principal.csv")
    areas = d.drop_duplicates("area")[["area", "nome", "uf"]]
    t = pd.read_csv(AQUI.parent / "04.11_pacientes_macrorregiao" / "tab_pacientes_macro_ano.csv", sep=";", decimal=",")
    p22 = t[t.ano == 2022].set_index("nome").populacao
    faltam = set(areas.nome) - set(p22.index)
    if faltam:
        raise SystemExit(f"✗ macrorregiões sem população de 2022 na 04.11: {faltam}")
    areas.assign(pop2022=areas.nome.map(p22)).to_csv(SAI / "pop2022_area.csv", index=False)
    lin = []
    t = t[t.ano.between(2016, 2025)].assign(logt=lambda x: np.log(x.taxa_padronizada))
    for ano, g in t.groupby("ano"):
        e, dn, vt = comp(g.logt.reset_index(drop=True), g.uf.reset_index(drop=True))
        lin.append({"periodo": str(ano), "sq_entre": e, "sq_dentro": dn, "vt": vt, "fracao": e / vt})
    for jn, anos in JAN.items():
        g = t[t.ano.isin(anos)].groupby(["macrorregiao", "uf"]).taxa_padronizada.mean().reset_index()
        e, dn, vt = comp(np.log(g.taxa_padronizada), g.uf)
        lin.append({"periodo": jn, "sq_entre": e, "sq_dentro": dn, "vt": vt, "fracao": e / vt})
    pd.DataFrame(lin).to_csv(SAI / "t1_descritivo_0411.csv", index=False)


def rodar_r() -> int:
    tmp = DATA_ROOT_DIR / "tmp" / "r_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TMPDIR=str(tmp), TMP=str(tmp), TEMP=str(tmp))
    env["PATH"] = str(Path(RSCRIPT).parent) + os.pathsep + env.get("PATH", "")
    cmd = [RSCRIPT, str(AQUI / "bym2_posthoc.R"), str(ENT), str(SAI), str(AQUI / "bym2.R"), str(SAI / "pop2022_area.csv"),
           str(AQUI / "saida" / "rr_area.csv")]
    return subprocess.run(cmd, env=env).returncode


def figuras() -> None:
    aplicar_estilo()
    a = pd.read_csv(SAI / "t1_variancia_ano.csv")
    ds = pd.read_csv(SAI / "t1_descritivo_0411.csv")
    ds = ds[ds.periodo.str.len() == 4].assign(ano=lambda x: x.periodo.astype(int))
    fig, ax = plt.subplots(figsize=(10, 5.2))
    for comp_, cor, rot in (("sq_entre", AZUL, "Entre estados"), ("sq_dentro", VERMELHO, "Dentro dos estados")):
        ax.fill_between(a.ano, a[f"{comp_}.q025"], a[f"{comp_}.q975"], color=cor, alpha=0.18, lw=0)
        ax.plot(a.ano, a[f"{comp_}.mediana"], color=cor, lw=2.4, marker="o", ms=4, label=f"{rot} (modelo, mediana e ICr 95%)")
        ax.plot(ds.ano, ds[comp_], color=cor, lw=1, ls="--", label=f"{rot} (descritivo, taxa padronizada)")
    ax.set_xticks(range(2016, 2026))
    ax.set_ylabel("Variância do log-risco entre as 19 macrorregiões")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: decimal_br(v, 2)))
    ax.set_title("POST HOC — componentes da variância entre macrorregiões, por ano, pacientes em tratamento, 2016 a 2025")
    ax.legend(loc="upper right", fontsize=8.5)
    fig.text(0.06, -0.03, "Análise post hoc. Modelo com interação espaço-tempo do tipo IV de Knorr-Held; variância populacional com pesos iguais, "
             "a mesma da fração da regra de decisão. Linhas tracejadas: decomposição descritiva do log da taxa padronizada.", fontsize=8, color="#555555")
    salvar(fig, AQUI / "fig_posthoc_variancia_entre_dentro.png")
    plt.close(fig)

    c = pd.read_csv(SAI / "t5_diagnostico_celulas.csv")
    fig, axs = plt.subplots(2, 2, figsize=(10, 6.4), sharey="row")
    for j, mod in enumerate(["aditivo", "Knorr-Held IV"]):
        x = c[c.modelo == mod]
        for i, (col, rot) in enumerate((("pit", "PIT"), ("pit_aleatorizado", "PIT aleatorizado"))):
            ax = axs[i, j]
            ax.hist(x[col], bins=np.linspace(0, 1, 11), color=CINZA, edgecolor="white")
            ax.axhline(len(x) / 10, color="#444444", lw=1)
            ax.set_title(f"{rot} — {'modelo aditivo' if mod == 'aditivo' else 'Knorr-Held IV'}", loc="left", fontsize=10)
            ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: decimal_br(v, 1)))
    fig.suptitle("POST HOC — histogramas do PIT (190 células), modelo aditivo e Knorr-Held IV", x=0.06, ha="left", fontweight="bold")
    fig.text(0.06, -0.02, "Análise post hoc. Linha horizontal: contagem esperada sob calibração (19 por classe). PIT aleatorizado para contagens: "
             "Czado, Gneiting e Held (2009).", fontsize=8, color="#555555")
    fig.tight_layout()
    salvar(fig, AQUI / "fig_posthoc_pit.png")
    plt.close(fig)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--so-figuras", action="store_true")
    a = ap.parse_args(argv)
    if not a.so_figuras:
        preparar()
        rc = rodar_r()
        if rc != 0:
            print(f"✗ bym2_posthoc.R saiu com código {rc}")
            return rc
    figuras()
    return 0


if __name__ == "__main__":
    sys.exit(main())
