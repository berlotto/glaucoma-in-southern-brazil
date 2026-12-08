"""Auditoria dos dados de glaucoma do DataSUS (plano 0003, passo 10). Só leitura.

Criada depois de achar, em 2026-11-07, 644 competências gravadas como "zero casos" que tinham
casos no DataSUS. As checagens precisam conseguir falhar com dado errado mas plausível:

  1. Completude: toda competência do período com arquivo no FTP tem entrada no manifesto com
     prova de leitura (`linhas_brutas > 0`) e exatamente as mesmas partes do FTP.
  1b. Cabeçalho: `linhas_brutas` de toda competência == nº de registros declarado no cabeçalho DBF
     de cada `.dbc` no FTP, lido aqui com código próprio (pega parquet truncado no cache do pysus,
     achado em 2026-11-08: PAPR2110 com 646 linhas × 2.457.308, e arquivo republicado pelo DataSUS).
  2. Integridade: o shard em disco tem o número de linhas que o manifesto diz.
  3. Plausibilidade (SIA, 2012+): nenhuma competência com 0 casos, nem com queda > 80% contra a
     mediana dos 6 meses de cada lado. Exceção só com explicação registrada em EXCECOES.
  4. Recontagem independente: competências sorteadas (semente fixa) recontadas direto do `.dbc`
     do FTP, com um leitor DBF próprio (largura fixa, sem pysus e sem o código do extrator);
     tem de bater exatamente com o shard.
  5. Antes × depois: compara com o inventário `Metodologia/00_planejamento/planos/0003/manifesto_antes.csv`.

Uso:
    python -m src.auditar_sus                  # tudo, com 24 recontagens no FTP
    python -m src.auditar_sus --amostra 0      # sem recontagem (rápido)
Sai com código 1 se alguma checagem falhar.
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from src.common.config import STUDY_START_DATE, SUS_DIR, today
from src.extract_sus import (
    FTP_DIRS, MANIFEST_PATH, SHARDS_DIR, _com_retentativa, _ftp_conectar, _stem, partes_esperadas_ftp, shard_comprovado,
)

from src.common.config import PLANOS_DIR
ANTES = PLANOS_DIR / "0003" / "manifesto_antes.csv"
SAIDA_ANTES_DEPOIS = PLANOS_DIR / "0003" / "antes_depois.csv"
SAIDA_RELATORIO = PLANOS_DIR / "0003" / "auditoria.json"
UFS = ("RS", "SC", "PR")
FONTES = ("SIH", "SIA")
SEMENTE = 20261108
PREFIXOS = ("H40", "H42", "Q150")          # repetidos aqui de propósito: não importar do extrator
CAMPOS_CID = {"SIH": ("DIAG_PRINC", "DIAG_SECUN"), "SIA": ("PA_CIDPRI", "PA_CIDSEC")}
QUEDA_MAX = 0.80
ANO_PLAUS = 2012
# (fonte, uf, "AAAA-MM") -> explicação. Só entra aqui o que foi investigado e documentado.
EXCECOES: dict[tuple[str, str, str], str] = {}


# ----------------------------------------------------------------------------------------------
def competencias(ultima: tuple[int, int]):
    a, m = STUDY_START_DATE.year, 1
    while (a, m) <= ultima:
        yield a, m
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)


def ultima_publicada() -> tuple[int, int]:
    """Última competência com SIH e SIA publicados para as três UFs."""
    from src.extract_sus import _listagem_ftp
    ult = []
    for fonte in FONTES:
        grupo = "RD" if fonte == "SIH" else "PA"
        for uf in UFS:
            datas = [(2000 + int(n[4:6]), int(n[6:8])) for n, _ in _listagem_ftp(FTP_DIRS[(fonte, True)])
                     if n.upper().startswith(grupo + uf) and n[4:8].isdigit()]
            ult.append(max(datas))
    return min(ult)


def ler_dbf_cid(dbf: Path, campos: tuple[str, ...]) -> tuple[int, int]:
    """Leitor DBF mínimo, independente do dbfread: (registros não apagados, registros com glaucoma)."""
    raw = np.fromfile(dbf, dtype=np.uint8)
    n = int.from_bytes(raw[4:8].tobytes(), "little")
    tam_cab = int.from_bytes(raw[8:10].tobytes(), "little")
    tam_reg = int.from_bytes(raw[10:12].tobytes(), "little")
    pos, desloc, campos_pos = 32, 1, {}
    while raw[pos] != 0x0D:
        nome = raw[pos:pos + 11].tobytes().split(b"\x00")[0].decode("latin-1")
        largura = int(raw[pos + 16])
        campos_pos[nome] = (desloc, largura)
        desloc += largura
        pos += 32
    if desloc != tam_reg:
        raise ValueError(f"{dbf.name}: soma das larguras {desloc} != tamanho do registro {tam_reg}")
    regs = raw[tam_cab:tam_cab + n * tam_reg].reshape(n, tam_reg)
    vivos = regs[:, 0] != ord("*")
    hit = np.zeros(n, dtype=bool)
    for c in campos:
        if c not in campos_pos:
            continue
        d, w = campos_pos[c]
        col = np.char.upper(np.char.strip(regs[:, d:d + w].copy().view(f"S{w}").ravel().astype(str)))
        hit |= np.char.startswith(col, PREFIXOS[0]) | np.char.startswith(col, PREFIXOS[1]) | np.char.startswith(col, PREFIXOS[2])
    return int(vivos.sum()), int((hit & vivos).sum())


def cabecalho_ftp(f, caminho: str) -> int:
    """Nº de registros do cabeçalho DBF de um `.dbc` (bytes 4–7), baixando só os primeiros 32 bytes.
    Escrito aqui de propósito, sem usar `registros_ftp` do extrator."""
    import ftplib
    f.voidcmd("TYPE I")
    conn = f.transfercmd(f"RETR {caminho}")
    buf = b""
    try:
        while len(buf) < 32:
            d = conn.recv(32 - len(buf))
            if not d:
                break
            buf += d
    finally:
        conn.close()
    try:
        f.voidresp()
    except ftplib.all_errors:
        pass
    if len(buf) < 32 or buf[0] != 0x03:
        raise RuntimeError(f"cabeçalho inválido em {caminho}")
    return int.from_bytes(buf[4:8], "little")


def recontar_ftp(fonte: str, uf: str, ano: int, mes: int) -> tuple[int, int, list[str]]:
    from pyreaddbc import dbc2dbf
    tmp = Path(tempfile.mkdtemp(prefix="auditoria_", dir=str(SUS_DIR)))
    brutos = glau = 0
    nomes = []
    try:
        for nome, _ in partes_esperadas_ftp(fonte, uf, ano, mes):
            dbc, dbf = tmp / nome, tmp / (Path(nome).stem + ".dbf")

            def baixar():
                f = _ftp_conectar()
                try:
                    with open(dbc, "wb") as fh:
                        f.retrbinary(f"RETR {FTP_DIRS[(fonte, ano >= 2008)]}/{nome}", fh.write)
                finally:
                    f.close()
            _com_retentativa(baixar, nome)
            dbc2dbf(str(dbc), str(dbf))
            b, g = ler_dbf_cid(dbf, CAMPOS_CID[fonte])
            brutos += b
            glau += g
            nomes.append(_stem(nome))
            dbc.unlink()
            dbf.unlink()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return brutos, glau, nomes


# ----------------------------------------------------------------------------------------------
def auditar(amostra: int) -> dict:
    man = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    ult = ultima_publicada()
    print(f"Período auditado: {STUDY_START_DATE.year}-01 a {ult[0]}-{ult[1]:02d}")
    falhas, linhas = [], []
    ftp = _ftp_conectar()

    for fonte in FONTES:
        for uf in UFS:
            for a, m in competencias(ult):
                k = f"{fonte}:{uf}:{a}:{m:02d}"
                e = man.get(k)
                partes = sorted(_stem(n) for n, _ in partes_esperadas_ftp(fonte, uf, a, m))
                if not partes:
                    falhas.append(f"[completude] {k}: sem arquivo no FTP")
                    continue
                if not shard_comprovado(e):
                    falhas.append(f"[completude] {k}: sem prova de leitura no manifesto ({'ausente' if not e else 'linhas_brutas/arquivos/registros_ftp faltando ou divergentes'})")
                    continue
                if sorted(e["arquivos"]) != partes:
                    falhas.append(f"[completude] {k}: partes {e['arquivos']} != FTP {partes}")
                diretorio = FTP_DIRS[(fonte, a >= 2008)]
                nomes_ftp = [n for n, _ in partes_esperadas_ftp(fonte, uf, a, m)]

                def ler_cab():
                    nonlocal ftp
                    try:
                        return sum(cabecalho_ftp(ftp, f"{diretorio}/{n}") for n in nomes_ftp)
                    except Exception:
                        try:
                            ftp.close()
                        except Exception:
                            pass
                        ftp = _ftp_conectar()
                        raise
                cab = _com_retentativa(ler_cab, f"cabeçalho {k}")
                if cab != e["linhas_brutas"]:
                    falhas.append(f"[cabeçalho] {k}: extrator leu {e['linhas_brutas']} registros, cabeçalho no FTP declara {cab}")
                n_shard = len(pd.read_parquet(e["filepath"]))
                if n_shard != e["linhas"]:
                    falhas.append(f"[integridade] {k}: shard tem {n_shard} linhas, manifesto diz {e['linhas']}")
                linhas.append(dict(fonte=fonte, uf=uf, ano=a, mes=m, casos=e["linhas"], brutos=e["linhas_brutas"], origem=e.get("origem")))

    d = pd.DataFrame(linhas)
    # plausibilidade
    sia = d[(d.fonte == "SIA")].sort_values(["uf", "ano", "mes"]).copy()
    for uf, g in sia.groupby("uf"):
        c = g.casos.to_numpy(dtype=float)
        for i, r in enumerate(g.itertuples()):
            if r.ano < ANO_PLAUS:
                continue
            viz = np.r_[c[max(0, i - 6):i], c[i + 1:i + 7]]
            med = float(np.median(viz)) if len(viz) else np.nan
            chave = ("SIA", uf, f"{r.ano}-{r.mes:02d}")
            problema = None
            if r.casos == 0:
                problema = "0 casos"
            elif med > 0 and r.casos < (1 - QUEDA_MAX) * med:
                problema = f"{r.casos} casos contra mediana {med:.0f} dos vizinhos"
            if problema and chave not in EXCECOES:
                falhas.append(f"[plausibilidade] SIA:{uf}:{r.ano}:{r.mes:02d}: {problema}")

    # recontagem independente
    recont = []
    if amostra:
        rng = random.Random(SEMENTE)
        estratos = {}
        for r in d.itertuples():
            estratos.setdefault((r.fonte, r.uf, "ate2016" if r.ano <= 2016 else "2017+"), []).append(r)
        por_estrato = max(1, amostra // len(estratos))
        sorteio = [x for k in sorted(estratos) for x in rng.sample(estratos[k], min(por_estrato, len(estratos[k])))]
        for r in sorteio:
            brutos, glau, nomes = recontar_ftp(r.fonte, r.uf, r.ano, r.mes)
            ok = brutos == r.brutos and glau == r.casos
            recont.append(dict(chave=f"{r.fonte}:{r.uf}:{r.ano}:{r.mes:02d}", ftp_brutos=brutos, ftp_glaucoma=glau,
                               manifesto_brutos=int(r.brutos), manifesto_glaucoma=int(r.casos), ok=ok))
            print(f"  recontagem {recont[-1]['chave']}: FTP {glau}/{brutos} × extrator {r.casos}/{r.brutos} {'OK' if ok else 'DIFERENTE'}", flush=True)
            if not ok:
                falhas.append(f"[recontagem] {recont[-1]['chave']}: FTP {glau} casos/{brutos} registros, extrator {r.casos}/{r.brutos}")

    # antes × depois
    ad = None
    if ANTES.exists():
        antes = pd.read_csv(ANTES, dtype={"mes": str})
        antes["ano"] = antes.ano.astype(int)
        antes["mes"] = antes.mes.astype(int)
        ad = d.merge(antes[["fonte", "uf", "ano", "mes", "linhas"]].rename(columns={"linhas": "casos_antes"}),
                     on=["fonte", "uf", "ano", "mes"], how="left")
        ad["diferenca"] = ad.casos - ad.casos_antes
        ad.to_csv(SAIDA_ANTES_DEPOIS, index=False)

    res = dict(periodo=f"{STUDY_START_DATE.year}-01 a {ult[0]}-{ult[1]:02d}", competencias=len(d), falhas=falhas,
               recontagens=recont, origem=d.origem.value_counts().to_dict() if len(d) else {})
    if ad is not None:
        res["antes_depois"] = {
            "zeros_antes": int((ad.casos_antes == 0).sum()), "zeros_depois": int((ad.casos == 0).sum()),
            "zeros_antes_que_tem_casos": int(((ad.casos_antes == 0) & (ad.casos > 0)).sum()),
            "mudaram": int((ad.diferenca.fillna(1) != 0).sum()),
            "casos_antes": int(ad.casos_antes.sum()), "casos_depois": int(ad.casos.sum()),
            "por_fonte_uf_ano": ad.groupby(["fonte", "uf", "ano"])[["casos_antes", "casos"]].sum().astype(int).reset_index().to_dict("records"),
        }
    SAIDA_RELATORIO.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--amostra", type=int, default=24, help="competências recontadas direto do FTP (0 = nenhuma)")
    a = ap.parse_args(argv)
    res = auditar(a.amostra)
    print(f"\n{res['competencias']} competências auditadas ({res['periodo']}); origem: {res['origem']}")
    if "antes_depois" in res:
        x = res["antes_depois"]
        print(f"Antes × depois: zeros {x['zeros_antes']} → {x['zeros_depois']}; {x['zeros_antes_que_tem_casos']} zeros antigos têm casos; "
              f"casos {x['casos_antes']:,} → {x['casos_depois']:,}; {x['mudaram']} competências mudaram")
    if res["falhas"]:
        print(f"\n✗ {len(res['falhas'])} FALHA(S):")
        for f in res["falhas"][:60]:
            print("  ", f)
        return 1
    print("\n✓ Auditoria passou.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
