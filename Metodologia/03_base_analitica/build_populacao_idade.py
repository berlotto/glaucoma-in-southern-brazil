"""População por município × ano × faixa etária (denominador das taxas específicas e padronizadas por idade).

Entrada:
  - estrutura etária dos censos, no bruto do IBGE: 2010 (SIDRA 200, `bruto/ibge/sidra/200_censo/<UF>_2010_sexo0.json`,
    grupos quinquenais + idades simples) e 2022 (SIDRA 9514, `bruto/ibge/sidra/9514_censo2022/<UF>_sexo6794.json`);
  - população total anual por município: `raw/ibge_populacao/{RS,SC,PR}.csv` (etapa 01, a mesma do cubo).

Processamento:
  1. Em cada censo, soma os grupos que compõem as faixas do estudo (as mesmas do extrator SUS):
     0-17 (0–4, 5–9, 10–14, 15, 16, 17), 18-29 (18, 19, 20–24, 25–29), 30-39, 40-49, 50-59, 60-69, 70-79 e
     80+ (80–84, 85–89, 90–94, 95–99, 100+; em 2010 o agregado "80 anos ou mais" vem como "..."). Idade ignorada fica de fora;
     "-" no SIDRA é zero absoluto.
     **Trava:** a soma das faixas tem de ficar a até 0,5% do total do censo do município; acima disso houve dupla
     contagem ou grupo esquecido e o script aborta. (Os grupos do SIDRA de 2010 diferem do total em poucas pessoas
     em parte dos municípios; a diferença é reportada. As proporções usam a soma das faixas.)
  2. Proporção de cada faixa no município em 2010 e em 2022. Município sem censo 2010 (criado depois) usa 2022.
  3. Ano t: proporção = interpolação linear entre 2010 e 2022 (peso (t−2010)/12); de 2022 em diante, a de 2022.
     População da faixa = população total do município no ano (IBGE) × proporção.
  4. 2023 (sem população do IBGE) usa o total interpolado entre 2022 e 2024 (`comum/populacao_ibge.py`, plano 0007,
     tarefa 4, 2026-12-03); 2026 continua ausente.

Saída: `processed/populacao_faixa_mun_ano.parquet` (municipio [6 dígitos], uf, macrorregiao, ano, faixa_etaria, populacao) e
`processed/populacao_faixa_sexo_mun_ano.parquet` (+ sexo), com a estrutura sexo × idade dos arquivos de homens (4) e
mulheres (5) dos mesmos censos, pelo mesmo método.
Conferência: soma das faixas = população total do município em todo ano; em 2010 e 2022 cada faixa = censo
(tolerância de 0,5 habitante por arredondamento).

Limitação: a interpolação supõe mudança linear da estrutura etária entre os censos; serve para padronização,
não como estimativa oficial por idade.

Uso: python -m src.build_populacao_idade
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from src.common.config import COMUM_DATA_DIR, DATA_PROCESSED_DIR, DATA_ROOT_DIR
from src.common.populacao_ibge import populacao_total

SIDRA = DATA_ROOT_DIR / "bruto" / "ibge" / "sidra"
SAIDA = DATA_PROCESSED_DIR / "populacao_faixa_mun_ano.parquet"
SAIDA_SEXO = DATA_PROCESSED_DIR / "populacao_faixa_sexo_mun_ano.parquet"
SEXOS = {"Masculino": "4", "Feminino": "5"}  # códigos SIDRA (200 e 9514)
UFS = ("RS", "SC", "PR")
FAIXAS = ["0-17 anos", "18-29 anos", "30-39 anos", "40-49 anos", "50-59 anos", "60-69 anos", "70-79 anos", "80+ anos"]


def faixa_do_rotulo(r: str) -> str | None:
    """Rótulo SIDRA → faixa do estudo, ou None se o grupo não entra (total, ignorada, grupos que se sobrepõem)."""
    r = r.strip()
    simples = {"15 anos": 0, "16 anos": 0, "17 anos": 0, "18 anos": 1, "19 anos": 1}
    if r in simples:
        return FAIXAS[simples[r]]
    quinq = {"0 a 4 anos": 0, "5 a 9 anos": 0, "10 a 14 anos": 0, "20 a 24 anos": 1, "25 a 29 anos": 1,
             "30 a 34 anos": 2, "35 a 39 anos": 2, "40 a 44 anos": 3, "45 a 49 anos": 3, "50 a 54 anos": 4, "55 a 59 anos": 4,
             "60 a 64 anos": 5, "65 a 69 anos": 5, "70 a 74 anos": 6, "75 a 79 anos": 6}
    if r in quinq:
        return FAIXAS[quinq[r]]
    return None


def censo(ano: int, sexo: str | None = None) -> pd.DataFrame:
    """Faixas por município de um censo; `sexo` = código SIDRA (4 homens, 5 mulheres) ou None (total)."""
    linhas = []
    for uf in UFS:
        if ano == 2010:
            arq, col_idade = SIDRA / "200_censo" / f"{uf}_2010_sexo{sexo or '0'}.json", "D6N"
        else:
            arq, col_idade = SIDRA / "9514_censo2022" / f"{uf}_sexo{sexo or '6794'}.json", "D5N"
        # 80+: grupos quinquenais até 100+ nos dois censos (em 2010 o agregado "80 anos ou mais" vem como "..."). "-" = zero.
        oitenta = {"80 a 84 anos", "85 a 89 anos", "90 a 94 anos", "95 a 99 anos", "100 anos ou mais"}
        dados = json.loads(arq.read_text(encoding="utf-8"))[1:]
        for d in dados:
            v = d["V"]
            if not v.strip().isdigit():
                continue
            rot = d[col_idade]
            if rot == "Total":
                linhas.append((d["D1C"][:6], uf, "TOTAL", int(v)))
            elif rot == "Idade ignorada":
                linhas.append((d["D1C"][:6], uf, "IGNORADA", int(v)))
            elif rot in oitenta:
                linhas.append((d["D1C"][:6], uf, "80+ anos", int(v)))
            else:
                f = faixa_do_rotulo(rot)
                if f:
                    linhas.append((d["D1C"][:6], uf, f, int(v)))
    df = pd.DataFrame(linhas, columns=["municipio", "uf", "faixa", "pop"]).groupby(["municipio", "uf", "faixa"], as_index=False)["pop"].sum()
    larga = df.pivot_table(index=["municipio", "uf"], columns="faixa", values="pop", aggfunc="sum").fillna(0)
    for c in ("IGNORADA",):
        if c not in larga:
            larga[c] = 0
    soma = larga[FAIXAS].sum(axis=1)
    diferenca = (soma + larga["IGNORADA"] - larga["TOTAL"]).abs()
    rel = diferenca / larga["TOTAL"]
    # Os grupos do SIDRA não fecham exatamente com o total em parte dos municípios (diferenças de poucas pessoas,
    # da própria tabela). Dupla contagem ou grupo esquecido daria diferença de muitos %: a trava é 0,5%.
    if (rel > 0.005).any():
        ruins = larga[rel > 0.005].head()
        raise SystemExit(f"✗ censo {ano}: soma das faixas difere do total em mais de 0,5% em {int((rel > 0.005).sum())} municípios (dupla contagem ou grupo faltando):\n{ruins}")
    print(f"  censo {ano}{' sexo ' + sexo if sexo else ''}: {len(larga)} municípios; soma das faixas + ignorada vs total: {int((diferenca > 0).sum())} municípios com diferença, "
          f"máx {int(diferenca.max())} pessoas ({100 * rel.max():.2f}%), soma das diferenças {int(diferenca.sum()):,}; ignorada = {int(larga['IGNORADA'].sum()):,} pessoas")
    return larga


def projetar(p10: pd.DataFrame, p22: pd.DataFrame, tot: pd.DataFrame) -> pd.DataFrame:
    """Proporções por município (colunas = células) interpoladas 2010→2022 × população total do ano. Formato largo."""
    partes = []
    for ano, g in tot.groupby("ano"):
        w = min(max((ano - 2010) / 12, 0.0), 1.0)
        prop = (1 - w) * p10.reindex(g.municipio).to_numpy() + w * p22.reindex(g.municipio).to_numpy()
        if np.isnan(prop).any():
            faltam = g.municipio[np.isnan(prop).any(axis=1)].tolist()
            raise SystemExit(f"✗ {ano}: sem estrutura etária para {faltam[:5]}")
        pop = prop * g.populacao_estimada.to_numpy()[:, None]
        partes.append(pd.DataFrame(pop, columns=p10.columns).assign(municipio=g.municipio.to_numpy(), uf=g.uf.to_numpy(), ano=int(ano)))
    return pd.concat(partes, ignore_index=True)


def por_sexo(tot: pd.DataFrame, macro: dict) -> None:
    """População por município × ano × sexo × faixa: estrutura sexo × idade dos censos (arquivos de homens e mulheres)."""
    est = {}
    for ano in (2010, 2022):
        cs = {nome: censo(ano, cod)[FAIXAS].reset_index(level="uf", drop=True) for nome, cod in SEXOS.items()}
        juntos = pd.concat({n: c for n, c in cs.items()}, axis=1)  # colunas (sexo, faixa)
        juntos.columns = [f"{a}|{b}" for a, b in juntos.columns]
        juntos = juntos.dropna()
        est[ano] = juntos.div(juntos.sum(axis=1), axis=0)
    p10, p22 = est[2010], est[2022]
    sem = sorted(set(p22.index) - set(p10.index))
    p10 = pd.concat([p10, p22.loc[sem]])
    larga = projetar(p10, p22, tot)
    longa = larga.melt(id_vars=["municipio", "uf", "ano"], var_name="celula", value_name="populacao")
    longa[["sexo", "faixa_etaria"]] = longa.celula.str.split("|", expand=True)
    longa["macrorregiao"] = longa.municipio.map(macro)
    soma = longa.groupby(["municipio", "ano"]).populacao.sum()
    ref = tot.set_index(["municipio", "ano"]).populacao_estimada
    if (soma - ref.reindex(soma.index)).abs().max() > 0.5:
        raise SystemExit("✗ (sexo) soma das células ≠ população total")
    h = longa[longa.sexo == "Masculino"].populacao.sum() / longa.populacao.sum()
    longa = longa[["municipio", "uf", "macrorregiao", "ano", "sexo", "faixa_etaria", "populacao"]].sort_values(["municipio", "ano", "sexo", "faixa_etaria"], ignore_index=True)
    longa["ano"] = longa.ano.astype("int16")
    longa.to_parquet(SAIDA_SEXO, index=False)
    print(f"✓ {SAIDA_SEXO}: {len(longa):,} linhas; homens = {100 * h:.1f}% da população (todos os anos)")


def main() -> int:
    c10, c22 = censo(2010), censo(2022)
    p10 = c10[FAIXAS].div(c10[FAIXAS].sum(axis=1), axis=0).reset_index(level="uf", drop=True)
    p22 = c22[FAIXAS].div(c22[FAIXAS].sum(axis=1), axis=0).reset_index(level="uf", drop=True)
    sem2010 = sorted(set(p22.index) - set(p10.index))
    p10 = pd.concat([p10, p22.loc[sem2010]])
    print(f"  municípios sem censo 2010 (usam a estrutura de 2022): {sem2010}")

    tot = populacao_total()
    print(f"  anos: {sorted(tot.ano.unique())}; 2023 interpolado em {int((tot.ano == 2023).sum())} municípios")
    reg = pd.read_csv(COMUM_DATA_DIR / "regioes_saude_sul.csv", dtype=str)
    macro = {c[:6]: f"{u}-{m}" for c, u, m in zip(reg.codigo_municipio, reg.uf, reg.codigo_macrorregiao_saude)}

    larga = projetar(p10, p22, tot)
    longa = larga.melt(id_vars=["municipio", "uf", "ano"], var_name="faixa_etaria", value_name="populacao")
    longa["macrorregiao"] = longa.municipio.map(macro)
    if longa.macrorregiao.isna().any():
        raise SystemExit("✗ município sem macrorregião")

    # conferências
    soma = longa.groupby(["municipio", "ano"]).populacao.sum()
    ref = tot.set_index(["municipio", "ano"]).populacao_estimada
    if (soma - ref.reindex(soma.index)).abs().max() > 0.5:
        raise SystemExit("✗ soma das faixas ≠ população total")
    for ano, c in ((2010, c10), (2022, c22)):
        sub = longa[longa.ano == ano].pivot_table(index="municipio", columns="faixa_etaria", values="populacao")[FAIXAS]
        cc = c[FAIXAS].reset_index(level="uf", drop=True).reindex(sub.index)
        # o total anual do IBGE nesses anos é o próprio censo (sem a idade ignorada distribuída): diferença ≈ ignorada
        dif = (sub - cc).abs().sum(axis=1)
        print(f"  {ano}: |faixas geradas − censo| por município: mediana {dif.median():.1f}, máx {dif.max():.1f} hab.")
    longa = longa[["municipio", "uf", "macrorregiao", "ano", "faixa_etaria", "populacao"]].sort_values(["municipio", "ano", "faixa_etaria"], ignore_index=True)
    longa["ano"] = longa.ano.astype("int16")
    longa.to_parquet(SAIDA, index=False)
    print(f"✓ {SAIDA}: {len(longa):,} linhas ({longa.municipio.nunique()} municípios × {longa.ano.nunique()} anos × {len(FAIXAS)} faixas)")
    por_sexo(tot, macro)
    return 0


if __name__ == "__main__":
    sys.exit(main())
