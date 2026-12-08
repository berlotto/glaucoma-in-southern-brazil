"""Registros do SIA com procedimento específico de glaucoma, com ou sem CID (plano 0007, tarefa 2).

Por que existe: o extrator `extract_sus` identifica glaucoma pelo CID, e nas APAC de tratamento de glaucoma o
CID do arquivo PA está vazio em 0% no PR, ~50% no RS e ~99% em SC (análise 04.02). Este extrator lê os arquivos
PA do **bruto** (espelho imutável, etapa 01) e guarda todo registro cujo `PA_PROC_ID` está na lista de 28
procedimentos de `comum/procedimentos_glaucoma.py`, **com qualquer instrumento e qualquer CID**. A definição
de caso (quais procedimentos, quais instrumentos) é aplicada depois, na etapa 03; aqui se guarda o universo.

Campos guardados: uf, ano, mes (da competência do arquivo, como no extrator por CID), arquivo, docorig, proc,
cid_principal, cid_secundario, cid_glaucoma (H40/H42/Q150 no principal ou secundário), cid_preenchido,
codigo_municipio_6 (residência, PA_MUNPCN), mun_estab (PA_UFMUN), sexo, idade, raca_cor (códigos brutos),
pa_qtdpro, pa_valpro, autoriz (nº da APAC; zeros no BPA).

Conferência independente, por arquivo: (1) nº de registros do cabeçalho DBF = `registros_dbf` do manifesto do
bruto; (2) os registros guardados, por instrumento × CID de glaucoma, têm de bater com a varredura completa da
04.02 (`processed/sia_cobertura_cid.parquet`, grupo "glaucoma"), feita por outro script sobre os mesmos
arquivos. Divergência = a parte não é gravada.

Saída: `raw/sus/_proc_glaucoma/PA_{uf}_{aaaamm}{letra}.parquet` (uma parte por arquivo, retomável) e
`raw/sus/sia_glaucoma_procedimento.parquet` (consolidado). Temporários em DATA_ROOT_DIR, nunca no C:.

Uso: python -m src.extract_sia_procedimento [--workers 2]
"""
from __future__ import annotations

import argparse
import gc
import shutil
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from src.common.config import DATA_PROCESSED_DIR, DATA_ROOT_DIR, SUS_DIR
from src.common.procedimentos_glaucoma import PREFIXOS_CID, PROCEDIMENTOS

PARTES = SUS_DIR / "_proc_glaucoma"
SAIDA = SUS_DIR / "sia_glaucoma_procedimento.parquet"
TMP = DATA_ROOT_DIR / "_tmp_proc_glaucoma"
COBERTURA = DATA_PROCESSED_DIR / "sia_cobertura_cid.parquet"
PASSO = 500_000
OBRIGATORIOS = ("PA_PROC_ID", "PA_DOCORIG", "PA_CIDPRI", "PA_CIDSEC", "PA_MUNPCN", "PA_UFMUN")
OPCIONAIS = ("PA_SEXO", "PA_IDADE", "PA_RACACOR", "PA_QTDPRO", "PA_VALPRO", "PA_AUTORIZ")
SAIDA_COL = {"PA_PROC_ID": "proc", "PA_DOCORIG": "docorig", "PA_CIDPRI": "cid_principal", "PA_CIDSEC": "cid_secundario",
             "PA_MUNPCN": "codigo_municipio_6", "PA_UFMUN": "mun_estab", "PA_SEXO": "sexo", "PA_IDADE": "idade",
             "PA_RACACOR": "raca_cor", "PA_QTDPRO": "pa_qtdpro", "PA_VALPRO": "pa_valpro", "PA_AUTORIZ": "autoriz"}


def processar(args) -> dict:
    caminho, uf, ano, mes, letra, esperado, referencia = args
    from src.sus_glaucoma_csv import cabecalho_dbf
    import pyreaddbc

    nome = f"PA_{uf}_{ano}{mes:02d}{letra}.parquet"
    parte = PARTES / nome
    if parte.exists():
        return {"parte": nome, "estado": "pronto"}
    TMP.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="proc_", dir=TMP))
    mm = bloco = None
    t0 = time.time()
    try:
        dbf = tmp / "x.dbf"
        pyreaddbc.dbc2dbf(str(caminho), str(dbf))
        campos, n, hl, rl = cabecalho_dbf(dbf)
        if dbf.stat().st_size < hl + n * rl:
            return {"parte": nome, "estado": "ERRO", "erro": "DBF truncado"}
        if esperado is not None and n != esperado:
            return {"parte": nome, "estado": "ERRO", "erro": f"{n} registros no DBF, manifesto diz {esperado}"}
        dt = np.dtype([("_d", "S1")] + [(f"f{i}", f"S{l}") for i, (_, l) in enumerate(campos)])
        if dt.itemsize != rl:
            return {"parte": nome, "estado": "ERRO", "erro": "tamanho de registro divergente"}
        idx = {c: f"f{i}" for i, (c, _) in enumerate(campos)}
        faltam = [c for c in OBRIGATORIOS if c not in idx]
        if faltam:
            return {"parte": nome, "estado": "ERRO", "erro": f"sem campos {faltam}"}
        presentes = [c for c in OBRIGATORIOS + OPCIONAIS if c in idx]
        mm = np.memmap(dbf, dtype=dt, mode="r", offset=hl, shape=(n,))
        alvo = np.array([p.encode() for p in PROCEDIMENTOS], dtype="S10")
        tabelas = []
        for ini in range(0, n, PASSO):
            bloco = np.array(mm[ini:ini + PASSO][[idx[c] for c in presentes] + ["_d"]])
            sel = (bloco["_d"] != b"*") & np.isin(np.char.strip(bloco[idx["PA_PROC_ID"]]), alvo)
            if sel.any():
                b = bloco[sel]
                df = pd.DataFrame({SAIDA_COL[c]: np.char.decode(np.char.strip(b[idx[c]]), "latin-1") for c in presentes})
                tabelas.append(df)
            bloco = None
        mm = None
        cols = [SAIDA_COL[c] for c in OBRIGATORIOS + OPCIONAIS]
        out = pd.concat(tabelas, ignore_index=True) if tabelas else pd.DataFrame(columns=[SAIDA_COL[c] for c in presentes])
        for c in cols:
            if c not in out:
                out[c] = pd.NA
        out = out[cols]
        pri, sec = out.cid_principal.fillna(""), out.cid_secundario.fillna("")
        out["cid_glaucoma"] = pri.str.startswith(PREFIXOS_CID) | sec.str.startswith(PREFIXOS_CID)
        out["cid_preenchido"] = (pri != "") & (pri.str.strip("0") != "")
        out["codigo_municipio_6"] = out.codigo_municipio_6.str[:6]
        out = out.assign(uf=uf, ano=ano, mes=mes, arquivo=Path(caminho).name)

        # conferência contra a varredura independente da 04.02
        if referencia is not None:
            meu = out.groupby(["docorig", "cid_glaucoma"]).size()
            ref = referencia.groupby(["docorig", "cid_glaucoma"]).registros.sum()
            juntos = pd.concat([meu.rename("extraido"), ref.rename("varredura")], axis=1).fillna(0)
            if not (juntos.extraido == juntos.varredura).all():
                dif = juntos[juntos.extraido != juntos.varredura]
                return {"parte": nome, "estado": "ERRO", "erro": f"diverge da varredura 04.02: {dif.to_dict('index')}"}
        PARTES.mkdir(parents=True, exist_ok=True)
        out.to_parquet(parte, index=False)
        return {"parte": nome, "estado": "ok", "registros": n, "guardados": len(out), "seg": round(time.time() - t0, 1)}
    except Exception as e:  # noqa: BLE001
        return {"parte": nome, "estado": "ERRO", "erro": f"{type(e).__name__}: {e}"}
    finally:
        mm = bloco = None
        gc.collect()
        shutil.rmtree(tmp, ignore_errors=True)
        if tmp.exists():
            print(f"AVISO: temporário não apagado: {tmp}", flush=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--limite", type=int, default=None, help="só os N primeiros arquivos (teste)")
    ap.add_argument("--uf", default="RS,SC,PR")
    a = ap.parse_args(argv)
    from src.sus_glaucoma_csv import listar
    ufs = a.uf.split(",")
    itens = [i for i in listar(["PA"], list(range(2010, 2027))) if i[2] in ufs]
    if a.limite:
        itens = itens[:a.limite]
    if not COBERTURA.exists():
        raise SystemExit(f"✗ {COBERTURA} não existe: rode antes python -m src.analises.cobertura_cid_sia (referência independente).")
    cob = pd.read_parquet(COBERTURA, columns=["arquivo", "grupo", "docorig", "cid_glaucoma", "registros"])
    cob = cob[cob.grupo == "glaucoma"]
    ref = {k: g for k, g in cob.groupby("arquivo")}
    print(f"{len(itens)} arquivos PA; {len(PROCEDIMENTOS)} procedimentos; partes em {PARTES}", flush=True)
    tarefas = [(p, uf, ano, mes, letra, esp, ref.get(Path(p).name, cob.iloc[0:0])) for (_s, _t, uf, ano, mes, letra, p, esp) in itens]
    erros = 0
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        fut = [ex.submit(processar, t) for t in tarefas]
        for k, f in enumerate(as_completed(fut), 1):
            r = f.result()
            if r["estado"] == "ERRO":
                erros += 1
                print(f"✗ {r['parte']}: {r['erro']}", flush=True)
            if k % 20 == 0 or k == len(fut):
                print(f"  {k}/{len(fut)} ({time.time() - t0:.0f}s)", flush=True)
    if erros:
        print(f"✗ {erros} arquivo(s) com erro; nada consolidado. Rode de novo (as partes prontas são puladas).", flush=True)
        return 1
    if a.limite or a.uf != "RS,SC,PR":
        print("(teste parcial: consolidado não gravado)")
        return 0
    df = pd.concat([pd.read_parquet(p) for p in sorted(PARTES.glob("PA_*.parquet"))], ignore_index=True)
    for c in ("uf", "docorig", "proc", "arquivo", "sexo", "raca_cor"):
        df[c] = df[c].astype("category")
    df.to_parquet(SAIDA, index=False)
    print(f"✓ {SAIDA}: {len(df):,} registros de {df.arquivo.nunique()} arquivos; "
          f"sem CID de glaucoma: {int((~df.cid_glaucoma).sum()):,}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
