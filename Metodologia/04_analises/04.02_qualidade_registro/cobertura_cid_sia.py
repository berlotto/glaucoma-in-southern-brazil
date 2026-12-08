"""Cobertura do campo CID no SIA (análise 04.02, item 2): lê TODOS os registros dos arquivos PA do bruto.

Por que do bruto: o extrator (etapa 01) só guarda registros que já têm CID de glaucoma, então nele a
cobertura seria 100% por definição. Aqui o denominador são todos os registros ambulatoriais.

Para cada arquivo PA de RS, SC e PR (2010-01 a 2026-08, partes a/b incluídas, versão vigente pelo manifesto)
conta registros por:
  - ano, mês, UF do arquivo;
  - macrorregião do ESTABELECIMENTO (`PA_UFMUN`). Não é a de residência: o BPA consolidado não tem
    município de residência, então só o local de atendimento existe para todos os registros;
  - instrumento (`PA_DOCORIG`): C = BPA consolidado (sem CID nem paciente, por desenho), I = BPA
    individualizado, P = APAC principal, S = APAC secundária;
  - grupo de procedimento: `glaucoma` (procedimentos específicos: colírios para glaucoma 06.04 e
    tratamento/acompanhamento de glaucoma, pela lista do cubo), `oftalmologia` (02.11.06 diagnóstico,
    04.05 cirurgia, 03.03.05 tratamento do aparelho da visão), `outros`;
  - `cid_preenchido` (PA_CIDPRI não vazio e não só zeros) e `cid_glaucoma` (H40/H42/Q150 no principal ou
    secundário).

Saída: `DATA_ROOT_DIR/processed/sia_cobertura_cid.parquet` (+ partes em `processed/_partes_cobertura_cid/`,
uma por arquivo, para retomar). Conferência: soma dos registros de cada arquivo = nº de registros do cabeçalho
DBF = `registros_dbf` do manifesto; senão a parte não é gravada.

Uso: python -m src.analises.cobertura_cid_sia [--workers 2]
"""
from __future__ import annotations

import argparse
import gc
import json
import shutil
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from src.common.config import COMUM_DATA_DIR, DATA_PROCESSED_DIR, DATA_ROOT_DIR

PARTES = DATA_PROCESSED_DIR / "_partes_cobertura_cid"
SAIDA = DATA_PROCESSED_DIR / "sia_cobertura_cid.parquet"
TMP = DATA_ROOT_DIR / "_tmp_cobertura_cid"  # nunca o %TEMP% do C:
META_CUBO = DATA_PROCESSED_DIR / "glaucoma_cubo_meta.json"
PREF = (b"H40", b"H42", b"Q150")
PASSO = 500_000  # registros por bloco (memória)


def procs_glaucoma() -> list[bytes]:
    """Procedimentos específicos do cuidado do glaucoma, tirados dos nomes SIGTAP do cubo (etapa 03)."""
    nomes = json.loads(META_CUBO.read_text(encoding="utf-8"))["proc_nome"]
    sel = [p for p, n in nomes.items() if "GLAUCOMA" in n.upper() or (p.startswith("0604") and "OFT" in n.upper())]
    return sorted(p.encode() for p in sel)


def mapa_macro() -> dict[bytes, str]:
    r = pd.read_csv(COMUM_DATA_DIR / "regioes_saude_sul.csv", dtype=str)
    return {c[:6].encode(): f"{u}-{m}" for c, u, m in zip(r.codigo_municipio, r.uf, r.codigo_macrorregiao_saude)}


def processar(args) -> dict:
    caminho, uf, ano, mes, letra, esperado, glauc, macros = args
    from src.sus_glaucoma_csv import cabecalho_dbf
    import pyreaddbc

    nome = f"PA_{uf}_{ano}{mes:02d}{letra}.parquet"
    parte = PARTES / nome
    if parte.exists():
        return {"parte": nome, "estado": "pronto"}
    TMP.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="cob_", dir=TMP))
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
        for c in ("PA_UFMUN", "PA_PROC_ID", "PA_DOCORIG", "PA_CIDPRI", "PA_CIDSEC"):
            if c not in idx:
                return {"parte": nome, "estado": "ERRO", "erro": f"sem campo {c}"}
        mm = np.memmap(dbf, dtype=dt, mode="r", offset=hl, shape=(n,))
        glauc_arr = np.array(glauc, dtype="S10")
        tabelas = []
        for ini in range(0, n, PASSO):
            bloco = np.array(mm[ini:ini + PASSO][[idx["PA_UFMUN"], idx["PA_PROC_ID"], idx["PA_DOCORIG"], idx["PA_CIDPRI"], idx["PA_CIDSEC"], "_d"]])
            vivo = bloco["_d"] != b"*"
            proc = np.char.strip(bloco[idx["PA_PROC_ID"]])
            pri = np.char.strip(bloco[idx["PA_CIDPRI"]])
            sec = np.char.strip(bloco[idx["PA_CIDSEC"]])
            preenchido = (pri != b"") & (np.char.strip(pri, b"0") != b"")
            gl = np.zeros(len(bloco), dtype=bool)
            for p in PREF:
                gl |= np.char.startswith(pri, p) | np.char.startswith(sec, p)
            grupo = np.where(np.isin(proc, glauc_arr), "glaucoma",
                             np.where(np.char.startswith(proc, b"021106") | np.char.startswith(proc, b"0405") | np.char.startswith(proc, b"030305"),
                                      "oftalmologia", "outros"))
            mun = np.char.strip(bloco[idx["PA_UFMUN"]])
            df = pd.DataFrame({
                "macro_estab": pd.Series(mun).map(macros).fillna("fora do Sul / ignorado"),
                "docorig": np.char.decode(np.char.strip(bloco[idx["PA_DOCORIG"]]), "latin-1"),
                "grupo": grupo,
                "cid_preenchido": preenchido,
                "cid_glaucoma": gl,
            })[vivo]
            tabelas.append(df.value_counts().rename("registros").reset_index())
            bloco = None
        mm = None
        out = (pd.concat(tabelas).groupby(["macro_estab", "docorig", "grupo", "cid_preenchido", "cid_glaucoma"], as_index=False).registros.sum()
               if tabelas else pd.DataFrame(columns=["macro_estab", "docorig", "grupo", "cid_preenchido", "cid_glaucoma", "registros"]))
        apagados = n - int(out.registros.sum())
        out = out.assign(uf=uf, ano=ano, mes=mes, arquivo=Path(caminho).name)
        PARTES.mkdir(parents=True, exist_ok=True)
        out.to_parquet(parte, index=False)
        return {"parte": nome, "estado": "ok", "registros": n, "apagados": apagados, "seg": round(time.time() - t0, 1)}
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
    a = ap.parse_args(argv)
    from src.sus_glaucoma_csv import listar
    itens = [i for i in listar(["PA"], list(range(2010, 2027))) if i[2] in ("RS", "SC", "PR")]
    glauc = procs_glaucoma()
    macros = mapa_macro()
    print(f"{len(itens)} arquivos PA; {len(glauc)} procedimentos específicos de glaucoma; partes em {PARTES}", flush=True)
    tarefas = [(p, uf, ano, mes, letra, esp, glauc, macros) for (_s, _t, uf, ano, mes, letra, p, esp) in itens]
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
    df = pd.concat([pd.read_parquet(p) for p in sorted(PARTES.glob("PA_*.parquet"))], ignore_index=True)
    df.to_parquet(SAIDA, index=False)
    print(f"✓ {SAIDA}: {int(df.registros.sum()):,} registros de {df.arquivo.nunique()} arquivos", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
