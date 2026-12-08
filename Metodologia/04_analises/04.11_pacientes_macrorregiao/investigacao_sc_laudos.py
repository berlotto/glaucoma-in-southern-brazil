"""Investigação da conferência 3 da 04.11 que falhou em SC (plano 0009, tarefa 10).

A conferência 3 exige: média mensal de pacientes por APAC numa macrorregião ≤ pacientes distintos (cartão SUS) com
laudo AM no ano, na mesma macrorregião de residência. Falhou em SC-4215 2017, SC-4218 2015 e SC-4218 2017.

Hipóteses, testadas nesta ordem, APAC por APAC (número da APAC = `PA_AUTORIZ` no PA = `AP_AUTORIZ` no AM):
  H1. laudo em outro ano: a APAC usada no ano Y só tem laudo AM nas competências de até 3 meses antes de janeiro
      de Y (outubro a dezembro de Y−1);
  H2. município diferente: a APAC tem laudo AM no ano Y, mas o município de residência do laudo (`AP_MUNPCN`) cai
      em outra macrorregião;
  H3. APAC sem laudo AM de glaucoma (nem no ano, nem nos 3 meses anteriores); separada em "há registro AM com esse
      número, mas com outro procedimento principal" e "nenhum registro AM com esse número".
Cada APAC da célula fica na primeira categoria em que se encaixa: "laudo no ano, mesma macrorregião" (coerente),
H1, H2, H3; o que não cabe em nenhuma é "sem explicação" (laudo só em competências mais antigas que 3 meses antes).

Depois, a conferência é refeita em **todas** as células de SC com a janela "ano + 3 meses anteriores" (pacientes
distintos com laudo de outubro de Y−1 a dezembro de Y), para ver se a hipótese 1 explica a falha.

Lê os arquivos AM de SC do bruto (2013-10 a 2025-12). O cartão SUS (criptografado) nunca sai do script: só
contagens são gravadas. Saída: `tab_conferencia_sc_investigacao.csv` (por célula e categoria) e
`tab_conferencia_sc_janela.csv` (todas as células de SC, ano × ano + 3 meses).
Uso: python -m src.analises.investigacao_sc_laudos [--workers 3]
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pandas as pd

from src.common import taxas_glaucoma as T
from src.common.config import DATA_PROCESSED_DIR, DATA_ROOT_DIR
from src.common.pacientes_apac import apac_mes
from src.common.procedimentos_glaucoma import PROCEDIMENTOS

AQUI = Path(__file__).resolve().parent
TMP = DATA_ROOT_DIR / "_tmp_apac_laudos"
LAUDOS_MACRO = DATA_PROCESSED_DIR / "apac_glaucoma_pacientes_macro_ano.parquet"
CELULAS = [("SC-4215", 2017), ("SC-4218", 2015), ("SC-4218", 2017)]


def ler_am(args):
    caminho, ano, mes, esperado = args
    import pyreaddbc
    from src.extract_sus import _ler_dbf_colunas
    TMP.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="sc_", dir=TMP))
    try:
        dbf = tmp / "x.dbf"
        pyreaddbc.dbc2dbf(str(caminho), str(dbf))
        df, n = _ler_dbf_colunas(dbf, ["AP_PRIPAL", "AP_AUTORIZ", "AP_CNSPCN", "AP_MUNPCN"])
        if esperado is not None and n != esperado:
            return {"erro": f"{Path(caminho).name}: {n} registros, manifesto {esperado}"}
        outros = df[~df.AP_PRIPAL.isin(PROCEDIMENTOS)].AP_AUTORIZ.unique()
        g = df[df.AP_PRIPAL.isin(PROCEDIMENTOS)][["AP_AUTORIZ", "AP_CNSPCN", "AP_MUNPCN"]].copy()
        g.columns = ["autoriz", "cns", "municipio"]
        g["municipio"] = g.municipio.astype(str).str[:6]
        return {"df": g.assign(ano=ano, mes=mes), "outros": outros}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args(argv)
    from src.sus_glaucoma_csv import listar
    itens = [(p, an, m, esp) for (_s, _t, uf, an, m, _l, p, esp) in listar(["AM"], list(range(2013, 2026)))
             if uf == "SC" and (an, m) >= (2013, 10)]
    print(f"{len(itens)} arquivos AM de SC", flush=True)
    partes, erros, outros = [], [], set()
    with ProcessPoolExecutor(a.workers) as ex:
        for f in as_completed([ex.submit(ler_am, i) for i in itens]):
            r = f.result()
            if "erro" in r:
                erros.append(r["erro"])
            else:
                partes.append(r["df"])
                outros.update(r["outros"])
    if erros:
        print("✗", erros[:5])
        return 1
    am_todos = pd.concat(partes, ignore_index=True)  # para casar APAC por número (com ou sem cartão SUS)
    am = am_todos[am_todos.cns.notna() & (am_todos.cns != "")].copy()  # como na conferência original: sem cartão SUS não conta paciente
    ter = T.territorio().set_index("municipio").macrorregiao
    for x in (am, am_todos):
        x["macrorregiao"] = x.municipio.map(ter)
        x["t"] = x.ano * 12 + x.mes - 1  # índice de competência

    # referência: a tabela da conferência original tem de sair igual desta leitura (prova de que lemos o mesmo)
    orig = pd.read_parquet(LAUDOS_MACRO)
    orig = orig[orig.macrorregiao.str.startswith("SC")].set_index(["macrorregiao", "ano"]).pacientes_distintos
    orig = orig[orig.index.get_level_values("ano").isin(range(2014, 2026))]  # 2013 só de outubro em diante; 2026 incompleto, fora
    rel = am[am.ano >= 2014].dropna(subset=["macrorregiao"]).drop_duplicates(["ano", "cns", "macrorregiao"]).groupby(["macrorregiao", "ano"]).size()
    comum = orig.index.intersection(rel.index)
    if not (orig.reindex(comum) == rel.reindex(comum)).all() or len(comum) < len(orig):
        d = pd.concat([orig.rename("original"), rel.rename("releitura")], axis=1)
        print(d[d.original != d.releitura].head(20))
        print("✗ a releitura dos laudos AM não reproduz a tabela da conferência original")
        return 1
    print(f"✓ releitura reproduz os pacientes distintos da conferência original em {len(comum)} células de SC")

    ap_ = apac_mes()
    sc = ap_[ap_.uf == "SC"]
    media = sc.groupby(["macrorregiao", "ano"]).size() / sc.groupby("ano").mes.nunique().reindex(
        sc.groupby(["macrorregiao", "ano"]).size().index.get_level_values("ano")).to_numpy()

    # 1. classificação APAC por APAC nas três células
    linhas = []
    for macro, y in CELULAS:
        apacs = set(sc[(sc.macrorregiao == macro) & (sc.ano == y)].autoriz)
        lau = am_todos[am_todos.autoriz.isin(apacs)]
        no_ano = lau[lau.ano == y]
        janela_antes = lau[(lau.t >= y * 12 - 3) & (lau.t < y * 12)]
        coer = set(no_ano[no_ano.macrorregiao == macro].autoriz)
        h1 = set(janela_antes.autoriz) - coer
        h2 = set(no_ano[no_ano.macrorregiao != macro].autoriz) - coer - h1
        resto = apacs - coer - h1 - h2
        h3 = resto - set(lau.autoriz)
        h3_outro = h3 & outros
        h3 = h3 - h3_outro
        sem = resto - h3 - h3_outro
        cont = {"laudo no ano, mesma macrorregião": len(coer), "H1 laudo nos 3 meses anteriores": len(h1),
                "H2 laudo no ano, outra macrorregião": len(h2), "H3 sem laudo AM de glaucoma: laudo com outro procedimento principal": len(h3_outro),
                "H3 sem laudo AM (nenhum registro com esse número)": len(h3),
                "sem explicação (laudo só em competências mais antigas)": len(sem)}
        if sum(cont.values()) != len(apacs):
            print("✗ classificação não fecha")
            return 1
        for k, v in cont.items():
            linhas.append({"macrorregiao": macro, "ano": y, "apac_distintas_no_ano": len(apacs), "categoria": k, "apac": v,
                           "media_mensal_pacientes": round(float(media.loc[(macro, y)]), 2),
                           "pacientes_distintos_laudo_ano": int(orig.get((macro, y), 0))})
    inv = pd.DataFrame(linhas)
    inv.to_csv(AQUI / "tab_conferencia_sc_investigacao.csv", sep=";", decimal=",", index=False)
    print(inv.to_string(index=False))

    # 2. conferência refeita em todas as células de SC com a janela ano + 3 meses anteriores
    out = []
    for (macro, y), m in media.items():
        if not str(macro).startswith("SC") or (macro, y) not in orig.index or orig[(macro, y)] == 0:
            continue
        j = am[(am.macrorregiao == macro) & (am.t >= y * 12 - 3) & (am.t <= y * 12 + 11)].cns.nunique()
        ap_c = set(sc[(sc.macrorregiao == macro) & (sc.ano == y)].autoriz)
        com = set(am_todos[am_todos.autoriz.isin(ap_c) & (am_todos.t >= y * 12 - 3) & (am_todos.t <= y * 12 + 11)].autoriz)
        out.append({"macrorregiao": macro, "ano": y, "media_mensal_pacientes": round(float(m), 2),
                    "apac_distintas": len(ap_c), "pct_apac_sem_laudo_am_glaucoma": round(100 * (1 - len(com) / len(ap_c)), 1) if ap_c else None,
                    "pacientes_laudo_ano": int(orig[(macro, y)]), "passa_ano": bool(m <= orig[(macro, y)]),
                    "pacientes_laudo_ano_mais_3m": int(j), "passa_janela": bool(m <= j)})
    jan = pd.DataFrame(out)
    jan.to_csv(AQUI / "tab_conferencia_sc_janela.csv", sep=";", decimal=",", index=False)
    print(f"células: {len(jan)}; falham com o ano: {int((~jan.passa_ano).sum())}; falham com ano + 3 meses: {int((~jan.passa_janela).sum())}")
    print(jan[~jan.passa_ano | ~jan.passa_janela].to_string(index=False))
    print("% de APAC sem laudo AM de glaucoma (ano + 3 meses), por ano, mediana entre as macrorregiões de SC:")
    print(jan.groupby("ano").pct_apac_sem_laudo_am_glaucoma.median().to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
