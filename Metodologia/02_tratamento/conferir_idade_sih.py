"""Conferência da unidade da idade no SIH (plano 0009, tarefa 9).

No SIH/RD a idade vem em dois campos: `IDADE` (número) e `COD_IDADE` (unidade: 0 = ignorada, 2 = dias, 3 = meses,
4 = anos, 5 = anos acima de 100). O extrator por CID (`extract_sus`) guarda só `IDADE` e presume anos.

Este script lê os arquivos RD do **bruto** (RS, SC, PR, 2010-01 a 2026-08; versão mais recente de cada arquivo),
seleciona os registros com CID de glaucoma (H40, H42, Q150 no diagnóstico principal ou secundário, a mesma regra
do extrator) e conta `COD_IDADE` entre eles. Conta também o campo no arquivo todo, para mostrar que a conferência
enxerga unidades diferentes de anos quando elas existem (ela pode falhar).

Conferências que podem falhar:
  1. nº de registros do cabeçalho DBF = `registros_dbf` do manifesto do bruto, em cada arquivo;
  2. registros de glaucoma por competência = linhas SIH do manifesto do extrator (`raw/sus/manifest.json`), exceto
     as competências em que o extrator leu outra versão do arquivo (listadas à parte: plano 0009, tarefa 4);
  3. `COD_IDADE` presente em todos os arquivos.
Saídas: `planos/0009/009_idade_sih.csv` (competência × unidade, glaucoma e total) e `009_idade_sih_efeito_faixa.csv`
(no repositório, só contagens); `processed/sih_idade_unidade_correcao.parquet` (fora do repositório: chave de cada
registro de glaucoma com unidade ≠ anos e a faixa etária correta; aplicada pelo cubo, E03.1).
Temporários em DATA_ROOT_DIR. Uso: python -m src.conferir_idade_sih [--workers 3]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from src.common.config import DATA_PROCESSED_DIR, DATA_ROOT_DIR, PLANOS_DIR, SUS_DIR

TMP = DATA_ROOT_DIR / "_tmp_idade_sih"
SAIDA = PLANOS_DIR / "0009" / "009_idade_sih.csv"
CORRECAO = DATA_PROCESSED_DIR / "sih_idade_unidade_correcao.parquet"  # lida por build_glaucoma_cubo
PREFIXOS = (b"H40", b"H42", b"Q150")


def processar(args) -> dict:
    caminho, uf, ano, mes, esperado = args
    import pyreaddbc
    from src.sus_glaucoma_csv import cabecalho_dbf

    TMP.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="idade_", dir=TMP))
    try:
        dbf = tmp / "x.dbf"
        pyreaddbc.dbc2dbf(str(caminho), str(dbf))
        campos, n, hl, rl = cabecalho_dbf(dbf)
        dt = np.dtype([("_d", "S1")] + [(f"f{i}", f"S{l}") for i, (_, l) in enumerate(campos)])
        idx = {c: f"f{i}" for i, (c, _) in enumerate(campos)}
        out = {"uf": uf, "ano": ano, "mes": mes, "registros_dbf": n, "esperado_manifesto": esperado,
               "tem_cod_idade": "COD_IDADE" in idx}
        if "COD_IDADE" not in idx:
            return out
        mm = np.memmap(dbf, dtype=dt, mode="r", offset=hl, shape=(n,))
        chave = ["MUNIC_RES", "DT_INTER", "DT_SAIDA", "PROC_REA"]
        b = np.array(mm[[idx["DIAG_PRINC"], idx["DIAG_SECUN"], idx["COD_IDADE"], idx["IDADE"]] + [idx[c] for c in chave] + ["_d"]])
        mm = None
        vivo = b["_d"] != b"*"
        pri, sec = np.char.strip(b[idx["DIAG_PRINC"]]), np.char.strip(b[idx["DIAG_SECUN"]])
        gl = np.zeros(n, bool)
        for p in PREFIXOS:
            gl |= np.char.startswith(pri, p) | np.char.startswith(sec, p)
        gl &= vivo
        cod = np.char.decode(np.char.strip(b[idx["COD_IDADE"]]), "latin-1")
        idade = pd.to_numeric(pd.Series(np.char.decode(np.char.strip(b[idx["IDADE"]]), "latin-1")), errors="coerce")
        out["glaucoma"] = int(gl.sum())
        out["cod_total"] = pd.Series(cod[vivo]).value_counts().to_dict()
        out["cod_glaucoma"] = pd.Series(cod[gl]).value_counts().to_dict()
        sel = gl & (cod != "4")
        out["idade_glaucoma_cod_nao4"] = list(zip(cod[sel].tolist(), idade[sel].tolist()))
        dec = lambda c: np.char.decode(np.char.strip(b[idx[c]][sel]), "latin-1").tolist()  # noqa: E731
        out["correcoes"] = [dict(zip(["municipio", "dt_inter", "dt_saida", "proc_rea", "cid_principal", "idade_bruta", "cod_idade"], v),
                                 uf=uf, ano=ano, mes=mes)
                            for v in zip([x[:6] for x in dec("MUNIC_RES")], dec("DT_INTER"), dec("DT_SAIDA"), dec("PROC_REA"),
                                         dec("DIAG_PRINC"), dec("IDADE"), cod[sel].tolist())]
        return out
    except Exception as e:  # noqa: BLE001
        return {"uf": uf, "ano": ano, "mes": mes, "erro": f"{type(e).__name__}: {e}"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args(argv)
    from src.sus_glaucoma_csv import listar
    itens = [(p, u, an, m, esp) for (s, t, u, an, m, l, p, esp) in listar(["RD"], list(range(2010, 2027)))
             if u in ("RS", "SC", "PR") and (an < 2026 or m <= 8)]
    print(f"{len(itens)} arquivos RD")
    res = []
    with ProcessPoolExecutor(a.workers) as ex:
        for f in as_completed([ex.submit(processar, i) for i in itens]):
            res.append(f.result())
    erros = [r for r in res if "erro" in r]
    if erros:
        print("✗ erros de leitura:", erros[:5])
        return 1
    man = json.loads((SUS_DIR / "manifest.json").read_text(encoding="utf-8"))
    linhas, falhas, versao_outra = [], [], []
    for r in sorted(res, key=lambda x: (x["uf"], x["ano"], x["mes"])):
        k = f"SIH:{r['uf']}:{r['ano']}:{r['mes']:02d}"
        if r["registros_dbf"] != r["esperado_manifesto"]:
            falhas.append(f"{k}: DBF {r['registros_dbf']} ≠ manifesto {r['esperado_manifesto']}")
        if not r["tem_cod_idade"]:
            falhas.append(f"{k}: sem COD_IDADE")
            continue
        m = man.get(k, {})
        if m.get("registros_ftp") != r["registros_dbf"]:
            versao_outra.append(k)
        elif m.get("linhas") != r["glaucoma"]:
            falhas.append(f"{k}: glaucoma {r['glaucoma']} ≠ extrator {m.get('linhas')}")
        for cod in sorted(set(r["cod_total"]) | set(r["cod_glaucoma"])):
            linhas.append({"uf": r["uf"], "ano": r["ano"], "mes": r["mes"], "cod_idade": cod,
                           "registros_glaucoma": r["cod_glaucoma"].get(cod, 0), "registros_total": r["cod_total"].get(cod, 0)})
    t = pd.DataFrame(linhas)
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    t.to_csv(SAIDA, sep=";", index=False)
    print("COD_IDADE, glaucoma:", t.groupby("cod_idade").registros_glaucoma.sum().to_dict())
    print("COD_IDADE, todos os registros RD:", t.groupby("cod_idade").registros_total.sum().to_dict())
    print("glaucoma total lido:", sum(r.get("glaucoma", 0) for r in res))
    nao4 = [x for r in res for x in r.get("idade_glaucoma_cod_nao4", [])]
    nz = pd.DataFrame(nao4, columns=["cod_idade", "idade"])
    print(f"glaucoma com unidade ≠ anos: {len(nz)}")
    print(nz.groupby("cod_idade").idade.describe().to_string())
    # efeito na faixa etária: o extrator lê IDADE como anos; faixa 0-17 se IDADE < 18
    nz["faixa_extrator"] = np.where(nz.idade < 18, "0-17 anos", "18+ (errado)")
    nz["faixa_correta"] = np.where(nz.cod_idade.isin(["2", "3"]), "0-17 anos", np.where(nz.cod_idade == "5", "80+ anos", "?"))
    print(nz.groupby(["cod_idade", "faixa_extrator", "faixa_correta"]).size().to_string())
    nz.groupby(["cod_idade", "faixa_extrator", "faixa_correta"]).size().rename("registros").reset_index().to_csv(
        SAIDA.with_name("009_idade_sih_efeito_faixa.csv"), sep=";", index=False)
    # tabela de correção para o cubo (E03.1): faixa etária certa de cada registro de glaucoma com unidade ≠ anos
    cor = pd.DataFrame([c for r in res for c in r.get("correcoes", [])])
    cor["idade_anos"] = np.where(cor.cod_idade.isin(["2", "3"]), 0, np.where(cor.cod_idade == "5", 100 + pd.to_numeric(cor.idade_bruta), np.nan))
    cor["faixa_correta"] = np.where(cor.idade_anos < 18, "0-17 anos", np.where(cor.idade_anos >= 80, "80+ anos", None))
    if cor.faixa_correta.isna().any():
        falhas.append(f"{int(cor.faixa_correta.isna().sum())} registros sem faixa corrigida")
    cor.to_parquet(CORRECAO, index=False)
    print(f"tabela de correção: {len(cor)} registros → {CORRECAO}")
    print(f"competências em que o extrator leu outra versão do arquivo (conferência 2 não se aplica): {versao_outra}")
    for f in falhas:
        print("✗", f)
    print("✓ conferências passaram" if not falhas else f"✗ {len(falhas)} falha(s)")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
