"""CSV legível com TODOS os registros de glaucoma do bruto do DataSUS (SIH e SIA), de 1992 a hoje, RS+SC+PR.

Lê `bruto/datasus/` (somente leitura) e grava, em `<DATA_ROOT>/sus_glaucoma_csv/`:
  - `sih_glaucoma.csv`   (SIH: RD, RJ e SP)
  - `sia_glaucoma.csv`   (SIA: PA, BI e os tipos de APAC/RAAS que têm CID)
  - `RELATORIO.md`       (o que entrou, o que não dá para filtrar e por quê, conferências)
  - `_partes/`           (um CSV por arquivo .dbc; a execução interrompida recomeça de onde parou)

Critério de caso: algum campo de diagnóstico da linha começa com H40, H42 ou Q150 (CID-10) ou, no SIH até 1997,
com 0365/365 (CID-9). Todos os campos de CID da linha são testados (principal, secundário, causa associada,
DIAGSEC1-9 etc.); `cid_campos_casados` diz quais bateram. Nada é inferido: linha sem campo de CID no arquivo
(SIA PA 1994–1999, SIH SP 1997–2007, SIH ER) não pode ser filtrada e é listada no relatório.

Colunas: harmonizadas entre os tipos (CID, procedimento com nome do SIGTAP, residência, idade, sexo, raça/cor, datas,
quantidade, valor) + `outros_campos` (`CAMPO=valor;…`, só o que não está vazio nem zero, para não perder nada).
Privacidade: CNS/CPF e data de nascimento NÃO são gravados. O CNS vem do DataSUS já codificado; entra apenas o
hash dele (`paciente_hash`, 16 hex) para contar pacientes distintos onde o campo existe.

Leitura: DBF de largura fixa lido com numpy (memmap) depois de descomprimir o .dbc com pyreaddbc num temporário.
Cada arquivo é conferido: tamanho = cabeçalho + registros × tamanho do registro, e nº de registros = o do manifesto.

Uso:
    python -m src.sus_glaucoma_csv                      # tudo (horas; HDD)
    python -m src.sus_glaucoma_csv --tipos RD AM --anos 2024 2025   # parte
    python -m src.sus_glaucoma_csv --so-juntar           # só reúne as partes já prontas nos 2 CSVs
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import gc
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from src.common.config import COMUM_DATA_DIR, DATA_ROOT_DIR

BRUTO = DATA_ROOT_DIR / "bruto" / "datasus"
SAIDA = DATA_ROOT_DIR / "sus_glaucoma_csv"
# DBF descomprimido temporário: no disco de dados, nunca no %TEMP% do C: (em 2026-11-28
# 2.712 DBFs vazaram para o %TEMP%, 88 GB, e encheram o C:).
TMP_DBF = DATA_ROOT_DIR / "_tmp_sus_glaucoma_csv"
PARTES = SAIDA / "_partes"
SIGTAP_DIR = BRUTO / "SIGTAP" / "downloads"
MUNICIPIOS = COMUM_DATA_DIR / "municipios_sul.csv"

SIH_TIPOS = ("RD", "RJ", "SP")  # ER não tem CID
SIA_TIPOS = ("AB", "ABO", "ACF", "AD", "AM", "AMP", "AN", "AQ", "AR", "ATD", "BI", "PA", "PS", "SAD")
ORDEM = ("RD", "RJ", "SP", "AM", "AD", "AB", "ABO", "ACF", "AMP", "AN", "AQ", "AR", "ATD", "PS", "SAD", "PA", "BI")
PREF10 = (b"H40", b"H42", b"Q150")
PREF9 = (b"0365", b"365")
PADRAO_NOME = re.compile(r"^([A-Za-z]+?)(RS|SC|PR)(\d\d)(\d\d)([a-z]?)\.dbc$", re.I)

# Campos de diagnóstico: todo campo com CID/DIAG no nome, menos os que não são diagnóstico do paciente.
NAO_DIAGNOSTICO = {"CID_MORTE"}  # causa de morte: não é o diagnóstico do atendimento (mantido em outros_campos)

# Apelidos: primeira coluna existente e não vazia vale. Chave = coluna do CSV.
ALIAS = {
    "procedimento_codigo": ["PROC_REA", "SP_PROCREA", "PA_PROC_ID", "PA_CODPRO", "PROC_ID", "AP_PRIPAL"],
    "procedimento_solicitado": ["PROC_SOLIC"],
    "municipio_residencia": ["MUNIC_RES", "PA_MUNPCN", "MUNPAC", "AP_MUNPCN"],
    "municipio_estabelecimento": ["MUNIC_MOV", "PA_UFMUN", "UFMUN", "AP_UFMUN", "PA_MUNAT"],
    "cnes_ou_cnpj_estabelecimento": ["CNES", "CGC_HOSP", "SP_CGCHOSP", "PA_CODUNI", "CODUNI", "AP_CODUNI", "CNES_EXEC"],
    "sexo": ["SEXO", "PA_SEXO", "SEXOPAC", "AP_SEXO"],
    "idade": ["IDADE", "PA_IDADE", "IDADEPAC", "AP_NUIDADE"],
    "idade_unidade_cod": ["COD_IDADE", "TPIDADEPAC", "AP_COIDADE"],
    "raca_cor": ["RACA_COR", "PA_RACACOR", "RACACOR", "AP_RACACOR"],
    "data_inicio": ["DT_INTER", "SP_DTINTER", "DT_ATEND", "AP_DTINIC", "PA_DATPR"],
    "data_fim": ["DT_SAIDA", "SP_DTSAIDA", "AP_DTFIM"],
    "documento": ["N_AIH", "SP_NAIH", "AP_AUTORIZ", "PA_AUTORIZ", "PA_NUMAPA", "AUTORIZ"],
    "carater_atendimento": ["CAR_INT", "CATEND", "AP_CATEND", "PA_TIPATE"],
    "quantidade": ["QT_APROV", "PA_QTDPRO", "SP_QTD_ATO", "QT_APRES", "PA_QTDAPR"],
    "valor": ["VAL_TOT", "SP_VALATO", "VL_APROV", "PA_VALPRO", "AP_VL_AP", "VL_APRES", "PA_VALAPR"],
    "dias_permanencia": ["DIAS_PERM"],
}
PACIENTE = ["CNS_PAC", "AP_CNSPCN"]
NUNCA_GRAVAR = {"CNS_PAC", "AP_CNSPCN", "DTNASC", "NASC", "CPF_AUT", "GESTOR_CPF"}  # + qualquer nome com CPF
SEXO = {"M": "Masculino", "F": "Feminino", "1": "Masculino", "3": "Feminino", "0": "Ignorado", "9": "Ignorado", "2": "Feminino"}
RACA = {"01": "Branca", "02": "Preta", "03": "Parda", "04": "Amarela", "05": "Indígena", "99": "Sem informação", "": "Sem informação"}

COLUNAS = (
    ["sistema", "tipo_arquivo", "uf_arquivo", "ano", "mes", "arquivo", "cid_campos_casados", "cid_principal", "cid_secundario", "cid_outros"]
    + ["procedimento_codigo", "procedimento_nome", "procedimento_solicitado", "documento", "paciente_hash"]
    + ["municipio_residencia", "municipio_residencia_nome", "uf_residencia", "municipio_estabelecimento", "cnes_ou_cnpj_estabelecimento"]
    + ["sexo", "sexo_desc", "idade", "idade_unidade_cod", "raca_cor", "raca_cor_desc", "carater_atendimento"]
    + ["data_inicio", "data_fim", "dias_permanencia", "quantidade", "valor", "outros_campos"]
)


# ───────────────────────── leitura do DBF ─────────────────────────
def cabecalho_dbf(dbf: Path):
    with open(dbf, "rb") as f:
        h = f.read(32)
        n = struct.unpack("<I", h[4:8])[0]
        hl = struct.unpack("<H", h[8:10])[0]
        rl = struct.unpack("<H", h[10:12])[0]
        f.seek(0)
        raw = f.read(hl)
    campos, i = [], 32
    while i + 32 <= len(raw) and raw[i] != 0x0D:
        nome = raw[i:i + 11].split(b"\0")[0].decode("latin-1").strip() or f"_vazio{len(campos)}"
        campos.append((nome, raw[i + 16]))
        i += 32
    return campos, n, hl, rl


def casa(col: np.ndarray, prefixos) -> np.ndarray:
    """Máscara das linhas cuja coluna (S<n>) começa com algum dos prefixos (comparando bytes, sem alocar strings)."""
    col = np.ascontiguousarray(col)
    n = col.dtype.itemsize
    m = col.view(np.uint8).reshape(-1, n)
    out = np.zeros(len(col), dtype=bool)
    for p in prefixos:
        if len(p) > n:
            continue
        ok = np.ones(len(col), dtype=bool)
        for j, b in enumerate(p):
            ok &= m[:, j] == b
        out |= ok
    return out


def dec(a) -> str:
    return a.decode("latin-1").strip() if isinstance(a, (bytes, np.bytes_)) else str(a).strip()


def so_zeros(v: str) -> bool:
    return v == "" or set(v) <= {"0", " ", "."}


# ───────────────────────── nomes (SIGTAP, municípios) ─────────────────────────
_SIGTAP: dict[str, str] | None = None
_MUN: dict[str, tuple[str, str]] | None = None


def nomes_sigtap() -> dict[str, str]:
    global _SIGTAP
    if _SIGTAP is None:
        import io
        import zipfile

        _SIGTAP = {}
        zips = sorted(SIGTAP_DIR.glob("TabelaUnificada_*.zip"))
        escolha = ([zips[-1]] if zips else []) + [z for z in zips if z.name[16:22] in ("202001", "201501", "201001", "200801")][::-1]
        for z in escolha:
            with zipfile.ZipFile(z) as zf:
                for linha in io.TextIOWrapper(zf.open("tb_procedimento.txt"), encoding="latin-1"):
                    cod = linha[:10]
                    if cod.isdigit() and cod not in _SIGTAP:
                        _SIGTAP[cod] = linha[10:260].strip()
    return _SIGTAP


def municipio(cod6: str) -> tuple[str, str]:
    global _MUN
    if _MUN is None:
        _MUN = {}
        if MUNICIPIOS.exists():
            for l in MUNICIPIOS.read_text(encoding="utf-8").splitlines()[1:]:
                c, nome, uf = (l.split(",") + ["", "", ""])[:3]
                _MUN[c[:6]] = (nome, uf)
    return _MUN.get(cod6[:6], ("", ""))


# ───────────────────────── processar um arquivo ─────────────────────────
def processar(args) -> dict:
    sistema, tipo, uf, ano, mes, letra, caminho, esperado = args
    nome_parte = f"{sistema}_{tipo}_{uf}_{ano}{mes:02d}{letra}.csv"
    parte = PARTES / tipo / nome_parte
    if parte.exists():
        return {"parte": nome_parte, "estado": "pronto", "tipo": tipo, "ano": ano}
    parte.parent.mkdir(parents=True, exist_ok=True)
    import pyreaddbc

    TMP_DBF.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="sus_gl_", dir=TMP_DBF))
    mm = bloco = m = None
    t0 = time.time()
    try:
        dbf = tmp / "x.dbf"
        pyreaddbc.dbc2dbf(str(caminho), str(dbf))
        campos, n, hl, rl = cabecalho_dbf(dbf)
        tam = dbf.stat().st_size
        if tam < hl + n * rl:
            return {"parte": nome_parte, "estado": "ERRO", "erro": f"DBF truncado: {tam} < {hl + n * rl}", "tipo": tipo, "ano": ano}
        if esperado is not None and n != esperado:
            return {"parte": nome_parte, "estado": "ERRO", "erro": f"{n} registros no DBF, manifesto diz {esperado}", "tipo": tipo, "ano": ano}
        nomes = [c for c, _ in campos]
        cid_campos = [c for c in nomes if ("CID" in c or c.startswith("DIAG")) and not c.endswith("MORTE")]
        if not cid_campos:
            parte.write_text("", encoding="utf-8")
            return {"parte": nome_parte, "estado": "sem_cid", "registros": n, "tipo": tipo, "ano": ano}
        dt = np.dtype([("_d", "S1")] + [(f"f{i}", f"S{l}") for i, (_, l) in enumerate(campos)])
        if dt.itemsize != rl:
            return {"parte": nome_parte, "estado": "ERRO", "erro": f"tamanho do registro {dt.itemsize} ≠ {rl}", "tipo": tipo, "ano": ano}
        idx = {c: f"f{i}" for i, c in enumerate(nomes)}
        mm = np.memmap(dbf, dtype=dt, mode="r", offset=hl, shape=(n,))
        pref = PREF10 + (PREF9 if sistema == "SIH" and ano <= 1997 else ())
        linhas = []
        passo = 2_000_000
        for ini in range(0, n, passo):
            bloco = mm[ini:ini + passo]
            m = np.zeros(len(bloco), dtype=bool)
            for c in cid_campos:
                m |= casa(bloco[idx[c]], pref)
            m &= bloco["_d"] != b"*"
            if m.any():
                linhas.append(np.array(bloco[m]))
        # `bloco` e `m` são views do memmap: enquanto existirem, o Windows mantém o
        # arquivo mapeado e o rmtree falha em silêncio (foi o vazamento de 2026-11-28).
        del mm, bloco, m
        mm = bloco = m = None
        regs = np.concatenate(linhas) if linhas else np.empty(0, dtype=dt)
        df = harmonizar(regs, idx, nomes, cid_campos, sistema, tipo, uf, ano, mes, Path(caminho).name, pref)
        df.to_csv(parte, sep=";", index=False, encoding="utf-8-sig", quoting=csv.QUOTE_MINIMAL)
        return {"parte": nome_parte, "estado": "ok", "registros": n, "glaucoma": len(df), "tipo": tipo, "ano": ano, "seg": round(time.time() - t0, 1)}
    except Exception as e:  # noqa: BLE001 — o relatório lista; a execução segue
        return {"parte": nome_parte, "estado": "ERRO", "erro": f"{type(e).__name__}: {e}", "tipo": tipo, "ano": ano}
    finally:
        mm = bloco = m = None
        gc.collect()
        shutil.rmtree(tmp, ignore_errors=True)
        if tmp.exists():
            print(f"AVISO: temporário não apagado: {tmp}", flush=True)


def harmonizar(regs, idx, nomes, cid_campos, sistema, tipo, uf, ano, mes, arquivo, pref) -> pd.DataFrame:
    if len(regs) == 0:
        return pd.DataFrame(columns=COLUNAS)
    col = {c: np.char.strip(np.char.decode(regs[idx[c]], "latin-1")) for c in nomes}
    n = len(regs)
    sig = nomes_sigtap()
    # CID: campos que casaram em cada linha, principal, secundário e os demais
    casados, outros = [], []
    princ = next((c for c in ("DIAG_PRINC", "SP_CIDPRI", "PA_CIDPRI", "AP_CIDPRI", "CIDPRI", "CO_CIDPRIM") if c in col), None)
    sec = next((c for c in ("DIAG_SECUN", "DIAG_SEC", "SP_CIDSEC", "PA_CIDSEC", "AP_CIDSEC", "CIDASSOC", "CO_CIDSEC") if c in col), None)
    pb = [p.decode() for p in pref]
    for i in range(n):
        ca, ot = [], []
        for c in cid_campos:
            v = col[c][i]
            if not v or so_zeros(v):
                continue
            if v.startswith(tuple(pb)):
                ca.append(f"{c}={v}")
            if c not in (princ, sec):
                ot.append(f"{c}={v}")
        casados.append("|".join(ca))
        outros.append("|".join(ot))
    saida = {c: [""] * n for c in COLUNAS}
    saida["sistema"], saida["tipo_arquivo"], saida["uf_arquivo"] = [sistema] * n, [tipo] * n, [uf] * n
    saida["ano"], saida["mes"], saida["arquivo"] = [ano] * n, [mes] * n, [arquivo] * n
    saida["cid_campos_casados"] = casados
    saida["cid_principal"] = list(col[princ]) if princ else [""] * n
    saida["cid_secundario"] = list(col[sec]) if sec else [""] * n
    saida["cid_outros"] = outros
    usados = set(cid_campos) | set(NUNCA_GRAVAR) | {c for c in nomes if "CPF" in c}
    for dest, lista in ALIAS.items():
        saida[dest] = [""] * n
        for c in lista:
            if c in col:
                usados.add(c)
        vals = [list(col[c]) for c in lista if c in col]
        saida[dest] = [next((v[i] for v in vals if v[i] and not (dest in ("procedimento_codigo", "municipio_residencia") and so_zeros(v[i]))), "") for i in range(n)]
    # paciente: hash do CNS codificado pelo DataSUS (nunca o valor original)
    pc = next((c for c in PACIENTE if c in col), None)
    if pc:
        saida["paciente_hash"] = [hashlib.sha256(bytes(regs[idx[pc]][i])).hexdigest()[:16] if col[pc][i] else "" for i in range(n)]
    saida["procedimento_nome"] = [sig.get(v, "") for v in saida["procedimento_codigo"]]
    mr = [municipio(v) if v else ("", "") for v in saida["municipio_residencia"]]
    saida["municipio_residencia_nome"], saida["uf_residencia"] = [m[0] for m in mr], [m[1] for m in mr]
    saida["sexo_desc"] = [SEXO.get(v.upper(), "Ignorado" if v else "") for v in saida["sexo"]]
    saida["raca_cor_desc"] = [RACA.get(v, f"Código {v}") for v in saida["raca_cor"]]
    # tudo o que sobrou e não está vazio/zero
    resto = [c for c in nomes if c not in usados]
    ex = []
    for i in range(n):
        ex.append(";".join(f"{c}={col[c][i]}" for c in resto if col[c][i] and not so_zeros(col[c][i])))
    saida["outros_campos"] = ex
    return pd.DataFrame(saida, columns=COLUNAS)


# ───────────────────────── orquestração ─────────────────────────
def listar(tipos, anos):
    man = {}
    with open(BRUTO / "manifest.jsonl", encoding="utf-8") as f:
        for l in f:
            if l.strip():
                try:
                    r = json.loads(l)
                except json.JSONDecodeError:
                    continue
                man[r["caminho"]] = r
    por_comp = {}
    for cam, r in man.items():
        base = os.path.basename(cam)
        m = PADRAO_NOME.match(base)
        if not m or r["sistema"] not in ("SIH", "SIA"):
            continue
        tipo, uf, yy, mm, letra = m.group(1).upper(), m.group(2).upper(), int(m.group(3)), int(m.group(4)), m.group(5).lower()
        if tipo not in (SIH_TIPOS + SIA_TIPOS) or (r["sistema"] == "SIH" and tipo not in SIH_TIPOS) or (r["sistema"] == "SIA" and tipo not in SIA_TIPOS):
            continue
        ano = (1900 if yy > 50 else 2000) + yy
        if tipos and tipo not in tipos or anos and ano not in anos:
            continue
        chave = (r["sistema"], tipo, uf, ano, mm, letra)
        if chave not in por_comp or r.get("versao", 1) > por_comp[chave][1].get("versao", 1):
            por_comp[chave] = (BRUTO / r["arquivo"], r)  # versão vigente (republicado: _republicados/<data>/)
    itens = [(s, t, u, a, m, l, p, r.get("registros_dbf")) for (s, t, u, a, m, l), (p, r) in por_comp.items()]
    return sorted(itens, key=lambda x: (ORDEM.index(x[1]), x[3], x[4], x[2]))


def juntar(relatorio: list[dict] | None = None):
    SAIDA.mkdir(parents=True, exist_ok=True)
    for sistema, tipos in (("sih", SIH_TIPOS), ("sia", SIA_TIPOS)):
        destino = SAIDA / f"{sistema}_glaucoma.csv"
        tmp = destino.with_suffix(".tmp")
        total = 0
        with open(tmp, "w", encoding="utf-8-sig", newline="") as out:
            out.write(";".join(COLUNAS) + "\n")
            for t in [x for x in ORDEM if x in tipos]:
                for p in sorted((PARTES / t).glob("*.csv")) if (PARTES / t).exists() else []:
                    if p.stat().st_size == 0:
                        continue
                    with open(p, encoding="utf-8-sig") as f:
                        next(f, None)
                        for l in f:
                            out.write(l)
                            total += 1
        os.replace(tmp, destino)
        print(f"✓ {destino} ({total:,} linhas)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tipos", nargs="*", help="só estes tipos de arquivo (RD, RJ, SP, PA, BI, AM…)")
    ap.add_argument("--anos", nargs="*", type=int)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--so-juntar", action="store_true")
    a = ap.parse_args(argv)
    if a.so_juntar:
        juntar()
        return 0
    itens = listar(set(a.tipos) if a.tipos else None, set(a.anos) if a.anos else None)
    print(f"{len(itens)} arquivos; partes em {PARTES}", flush=True)
    resultados = []
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(processar, it) for it in itens]
        for k, f in enumerate(as_completed(futs), 1):
            r = f.result()
            resultados.append(r)
            if r["estado"] == "ERRO":
                print(f"✗ {r['parte']}: {r['erro']}", flush=True)
            if k % 25 == 0 or k == len(itens):
                print(f"  {k}/{len(itens)} ({time.time() - t0:.0f}s)", flush=True)
    SAIDA.mkdir(parents=True, exist_ok=True)
    (SAIDA / "_resultados.json").write_text(json.dumps(resultados, ensure_ascii=False), encoding="utf-8")
    erros = [r for r in resultados if r["estado"] == "ERRO"]
    juntar(resultados)
    print(f"{len(erros)} arquivo(s) com erro" if erros else "✓ sem erros")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
