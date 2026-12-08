"""Análise 04.04 (complemento) — projeção da população do IBGE, revisão 2024: total, 60 anos ou mais e pico (plano 0008, tarefa 6).

Para a revisão de literatura da dissertação (seção 5.9, Tabela 3, que usava a revisão 2018). Fonte: IBGE, Projeções da
População, revisão 2024, tabela 2 (população por sexo e grupo quinquenal, 2000–2070), espelhada no bruto
(`bruto/ibge/projecao_2024/projecoes_2024_tab2_grupo_quinquenal.xlsx`).

Saída `tab_projecao_ibge_2024_60mais.csv`: Brasil, Região Sul, RS, SC e PR em 2024, 2030, 2040, 2050 e 2060 —
população total, de 60 anos ou mais e a proporção de 60+; e o ano do pico da população total (2000–2070).

Conferências que podem falhar (a planilha traz o Brasil e as Grandes Regiões, então a soma é contra o valor publicado,
não contra si mesma), em todos os anos e grupos:
  1. RS + SC + PR = Região Sul (ambos os sexos);
  2. Norte + Nordeste + Sudeste + Sul + Centro-Oeste = Brasil;
  3. Homens + Mulheres = Ambos, em cada local.
Uso: python -m src.analises.projecao_ibge_60mais
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from src.common.config import DATA_ROOT_DIR

AQUI = Path(__file__).resolve().parent
PROJ = DATA_ROOT_DIR / "bruto" / "ibge" / "projecao_2024" / "projecoes_2024_tab2_grupo_quinquenal.xlsx"
LOCAIS = {"BR": "Brasil", "SU": "Região Sul", "RS": "RS", "SC": "SC", "PR": "PR"}
ANOS = [2024, 2030, 2040, 2050, 2060]
G60 = ["60-64", "65-69", "70-74", "75-79", "80-84", "85-89", "90+"]


def ler() -> pd.DataFrame:
    x = pd.read_excel(PROJ, header=None)
    cab = x.iloc[5].tolist()
    if str(cab[0]).strip() != "GRUPO ETÁRIO" or str(cab[3]).strip() != "SIGLA":
        raise SystemExit("✗ cabeçalho da planilha do IBGE mudou")
    d = x.iloc[6:].copy()
    d.columns = ["grupo", "sexo", "cod", "sigla", "local"] + [int(c) for c in cab[5:]]
    d["grupo"] = d.grupo.astype(str).str.strip()
    longa = d.melt(id_vars=["grupo", "sexo", "sigla"], value_vars=[c for c in d.columns if isinstance(c, int)], var_name="ano", value_name="pop")
    longa["pop"] = pd.to_numeric(longa["pop"], errors="raise")
    longa["ano"] = longa.ano.astype(int)
    return longa


def conferir(d: pd.DataFrame) -> list[str]:
    erros = []
    p = d.set_index(["sexo", "grupo", "ano", "sigla"])["pop"].unstack("sigla")
    amb = p.loc["Ambos"]
    dif = (amb[["RS", "SC", "PR"]].sum(axis=1) - amb["SU"]).abs()
    if dif.max() > 0:
        erros.append(f"RS+SC+PR ≠ Sul em {int((dif > 0).sum())} células (máx. {dif.max():.0f})")
    dif = (amb[["NO", "ND", "SD", "SU", "CO"]].sum(axis=1) - amb["BR"]).abs()
    if dif.max() > 0:
        erros.append(f"regiões ≠ Brasil em {int((dif > 0).sum())} células (máx. {dif.max():.0f})")
    dif = (p.loc["Homens"] + p.loc["Mulheres"] - amb).abs().max().max()
    if dif > 0:
        erros.append(f"homens + mulheres ≠ ambos (máx. {dif:.0f})")
    return erros


def main() -> int:
    d = ler()
    erros = conferir(d)
    print("conferências:", "todas passaram (RS+SC+PR = Sul; regiões = Brasil; H+M = ambos)" if not erros else erros)
    if erros:
        raise SystemExit("✗ " + "; ".join(erros))
    a = d[(d.sexo == "Ambos") & d.sigla.isin(LOCAIS)]
    tot = a.groupby(["sigla", "ano"])["pop"].sum().unstack("sigla")
    s60 = a[a.grupo.isin(G60)].groupby(["sigla", "ano"])["pop"].sum().unstack("sigla")
    linhas = []
    for sig, nome in LOCAIS.items():
        pico = int(tot[sig].idxmax())
        for ano in ANOS:
            linhas.append({"local": nome, "ano": ano, "populacao_total": int(tot.loc[ano, sig]), "populacao_60_mais": int(s60.loc[ano, sig]),
                           "proporcao_60_mais_pct": round(100 * s60.loc[ano, sig] / tot.loc[ano, sig], 2),
                           "ano_pico_populacao_total": pico, "populacao_no_pico": int(tot.loc[pico, sig])})
    t = pd.DataFrame(linhas)
    t.to_csv(AQUI / "tab_projecao_ibge_2024_60mais.csv", sep=";", decimal=",", index=False)
    print(t.to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
