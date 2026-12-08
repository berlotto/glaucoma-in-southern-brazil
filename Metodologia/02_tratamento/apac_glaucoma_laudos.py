"""APAC de glaucoma nos arquivos de laudo AM do SIA (plano 0007, tarefas 3 e 6).

Lê todos os arquivos AM (APAC de medicamentos, onde ficam os laudos da APAC de tratamento de glaucoma) de RS, SC e
PR no bruto e, para os laudos cujo procedimento principal (`AP_PRIPAL`) é um dos 28 procedimentos de glaucoma,
conta por UF × ano × mês:
  - laudos e laudos com CID de glaucoma (`AP_CIDPRI`);
  - **pacientes distintos** por ano (`AP_CNSPCN`, cartão SUS criptografado), para validar o denominador de
    atendimentos esperados (tarefa 6). O identificador nunca sai deste script: só contagens são gravadas.

Tarefa 3 (recuperar o CID ausente no PA pelo laudo): a conferência por mês (amostra de 6 competências em
`00_planejamento/planos/0007/003_*.md`) mostrou que as APAC sem CID no PA também não têm laudo no AM. Esta
varredura completa mostra em que UF e anos existe laudo AM de glaucoma.

Saída: `processed/apac_glaucoma_laudos_mes.parquet` (uf, ano, mes, laudos, laudos_cid_glaucoma),
`processed/apac_glaucoma_pacientes_ano.parquet` (uf, ano, pacientes_distintos, laudos) e, desde o plano 0008
(tarefa 4), `processed/apac_glaucoma_pacientes_macro_ano.parquet` (macrorregiao de RESIDÊNCIA pelo `AP_MUNPCN`, ano,
pacientes_distintos): conferência da 04.11 (a média mensal de pacientes por APAC numa macrorregião não pode passar
os pacientes distintos do ano). Um paciente com laudos em duas macrorregiões no ano conta nas duas (a conferência
fica mais frouxa, nunca mais apertada).
Uso: python -m src.apac_glaucoma_laudos [--workers 1]
"""
from __future__ import annotations

import argparse
import gc
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from src.common.config import DATA_PROCESSED_DIR, DATA_ROOT_DIR, na_janela_analitica
from src.common.procedimentos_glaucoma import PREFIXOS_CID, PROCEDIMENTOS

TMP = DATA_ROOT_DIR / "_tmp_apac_laudos"
SAIDA_MES = DATA_PROCESSED_DIR / "apac_glaucoma_laudos_mes.parquet"
SAIDA_ANO = DATA_PROCESSED_DIR / "apac_glaucoma_pacientes_ano.parquet"
SAIDA_MACRO = DATA_PROCESSED_DIR / "apac_glaucoma_pacientes_macro_ano.parquet"


def processar(args):
    caminho, uf, ano, mes, esperado = args
    from src.extract_sus import _ler_dbf_colunas
    import pyreaddbc
    TMP.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="am_", dir=TMP))
    try:
        dbf = tmp / "x.dbf"
        pyreaddbc.dbc2dbf(str(caminho), str(dbf))
        df, n = _ler_dbf_colunas(dbf, ["AP_PRIPAL", "AP_CIDPRI", "AP_CNSPCN", "AP_MUNPCN"])
        if esperado is not None and n != esperado:
            return {"erro": f"{Path(caminho).name}: {n} registros, manifesto {esperado}"}
        g = df[df.AP_PRIPAL.isin(PROCEDIMENTOS)]
        return {"uf": uf, "ano": ano, "mes": mes, "laudos": len(g),
                "laudos_cid_glaucoma": int(g.AP_CIDPRI.str.startswith(PREFIXOS_CID).sum()),
                "cns": set(g.AP_CNSPCN.dropna()) - {""},
                "cns_mun": {(c, str(m)[:6]) for c, m in zip(g.AP_CNSPCN, g.AP_MUNPCN) if c and isinstance(c, str)}}
    except Exception as e:  # noqa: BLE001
        return {"erro": f"{Path(caminho).name}: {type(e).__name__}: {e}"}
    finally:
        df = g = None
        gc.collect()
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--workers", type=int, default=1)
    a = ap.parse_args(argv)
    from src.sus_glaucoma_csv import listar
    # só a janela analítica (plano 0018): o bruto tem o AM de 2026-09
    itens = [i for i in listar(["AM"], list(range(2010, 2027))) if i[2] in ("RS", "SC", "PR") and na_janela_analitica(i[3], i[4])]
    print(f"{len(itens)} arquivos AM", flush=True)
    linhas, cns, cns_mun, erros = [], {}, {}, []
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        fut = [ex.submit(processar, (p, uf, ano, mes, esp)) for (_s, _t, uf, ano, mes, _l, p, esp) in itens]
        for k, f in enumerate(as_completed(fut), 1):
            r = f.result()
            if "erro" in r:
                erros.append(r["erro"])
                continue
            cns.setdefault((r["uf"], r["ano"]), set()).update(r.pop("cns"))
            cns_mun.setdefault(r["ano"], set()).update(r.pop("cns_mun"))
            linhas.append(r)
            if k % 50 == 0:
                print(f"  {k}/{len(fut)}", flush=True)
    if erros:
        print("✗", *erros[:10], sep="\n  ")
        return 1
    mes = pd.DataFrame(linhas).groupby(["uf", "ano", "mes"], as_index=False)[["laudos", "laudos_cid_glaucoma"]].sum()
    mes.to_parquet(SAIDA_MES, index=False)
    ano = mes.groupby(["uf", "ano"], as_index=False)[["laudos", "laudos_cid_glaucoma"]].sum()
    ano["pacientes_distintos"] = [len(cns.get((u, y), ())) for u, y in zip(ano.uf, ano.ano)]
    ano.to_parquet(SAIDA_ANO, index=False)
    print(ano.pivot(index="ano", columns="uf", values="pacientes_distintos").to_string())
    from src.common.taxas_glaucoma import territorio
    ter = territorio().set_index("municipio").macrorregiao
    pm = pd.DataFrame([(y, c, m) for y, pares in cns_mun.items() for c, m in pares], columns=["ano", "cns", "municipio"])
    pm["macrorregiao"] = pm.municipio.map(ter)
    sem = int(pm.macrorregiao.isna().sum())
    macro = pm.dropna(subset=["macrorregiao"]).drop_duplicates(["ano", "cns", "macrorregiao"]).groupby(["macrorregiao", "ano"]).size()
    macro = macro.rename("pacientes_distintos").reset_index()
    macro.to_parquet(SAIDA_MACRO, index=False)
    print(f"pares paciente × município com residência fora do Sul ou ignorada: {sem}")
    print(f"✓ {SAIDA_MES}, {SAIDA_ANO}, {SAIDA_MACRO}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
