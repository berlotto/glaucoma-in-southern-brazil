"""Deslocamento até o tratamento de glaucoma (plano 0010, tarefa 4).

Mede, e não supõe, quanto do cuidado acontece fora da macrorregião de residência.

Fontes:
  - **Pacientes em tratamento (APAC, definição ampliada):** as mesmas APAC-mês da 04.11 (`pacientes_apac.apac_mes`,
    mesma regra única para APAC com linhas divergentes), com o município de residência (`PA_MUNPCN`) e o do
    estabelecimento (`PA_UFMUN`, coluna `mun_estab` da extração por procedimento). O município do estabelecimento é o
    da linha que a regra única mantém.
  - **Internações (SIH/RD):** residência (`MUNIC_RES`) e estabelecimento (`MUNIC_MOV`). `MUNIC_MOV` não está no
    extrator por CID; é lido aqui dos arquivos RD do bruto (RS, SC, PR, 2016–2025), com a mesma seleção do extrator
    (H40, H42, Q150 no diagnóstico principal ou secundário; registros apagados fora).

Limite de cobertura: só os arquivos de RS, SC e PR foram extraídos. Um residente do Sul tratado em outro estado do
país (SP, por exemplo) não aparece; "outro estado" quer dizer outro estado do Sul.

Distância: geodésica (elipsoide GRS80, o do SIRGAS 2000) entre os **centroides das áreas municipais** da malha
municipal do IBGE de 2022 (bruto), calculados em EPSG:5880 e levados a coordenadas geográficas. Não é a sede
municipal; num município grande, o centroide pode ficar longe da sede. Mesmo município = 0 km.

Saídas por macrorregião de residência e ano (2016–2025): % tratado na própria macrorregião, em outra do mesmo
estado e em outro estado; matriz origem × destino de 2022–2024 (contagens e % da linha); distância (mediana e
percentil 90, ponderadas por APAC-mês ou internação) por macrorregião de residência em 2022–2024; figuras.

Conferências (podem falhar; saída com código 1):
  1. total de APAC-mês desta análise = o da 04.11 (`apac_mes`), por UF × ano, exatamente;
  2. toda APAC-mês tem destino ou é contada como "estabelecimento ignorado" (reportada);
  3. a matriz de 2022–2024 soma o total do período, para APAC e para SIH;
  4. `PA_UFMUN` e `MUNIC_MOV` são o município do estabelecimento: em 2024-06, nos arquivos PA e RD de RS, SC e PR
     inteiros, o código do estabelecimento (`PA_CODUNI`, `CNES`) é procurado no cadastro do CNES (arquivos ST da mesma
     competência, `CODUFMUN`) e o município tem de coincidir em ≥ 99% dos registros encontrados;
  5. SIH: registros de glaucoma por arquivo RD = linhas do manifesto do extrator (`raw/sus/manifest.json`) e
     registros do cabeçalho DBF = manifesto do bruto.
Uso: python -m src.analises.deslocamento [--workers 3]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import Normalize

from src.common import cartografia as C
from src.common import taxas_glaucoma as T
from src.common.config import DATA_PROCESSED_DIR, DATA_ROOT_DIR, SUS_DIR, na_janela_analitica
from src.common.estilo_graficos import CMAP_PCT, COR_UF, aplicar_estilo, decimal_br, formatar_eixo_pct, salvar
from src.common.pacientes_apac import ARQUIVO, _faixa, apac_mes
from src.common.procedimentos_glaucoma import procedimentos_definicao

AQUI = Path(__file__).resolve().parent
TMP = DATA_ROOT_DIR / "_tmp_deslocamento"
CACHE_SIH = DATA_PROCESSED_DIR / "sih_glaucoma_residencia_estabelecimento.parquet"  # só códigos de município; --reler refaz
JANELA = (2016, 2025)
PERIODO = [2022, 2023, 2024]
PREFIXOS = (b"H40", b"H42", b"Q150")
CAT = ["própria macrorregião", "outra macrorregião do estado", "outro estado", "estabelecimento ignorado",
       "dispensação centralizada (local não identificável)"]
MIN_MAPA = 90  # menos de 30 por ano em média em 2022–2024: "—" no mapa (como as células pequenas da 04.02)
LIMIAR_CENTRAL = 0.99  # fração das APAC 06.04 do UF × ano num único município de estabelecimento
UF_COD = {"41": "PR", "42": "SC", "43": "RS"}
ESTAB_DIVERGENTE = None


# ------------------------------------------------------------------ APAC
def apac_destino() -> pd.DataFrame:
    incl, _ = procedimentos_definicao()
    d = pd.read_parquet(ARQUIVO, columns=["proc", "docorig", "autoriz", "codigo_municipio_6", "mun_estab", "idade", "ano", "mes"])
    d = d[d.docorig.isin(["P", "S"]) & d.proc.isin(list(incl))]
    d = d[na_janela_analitica(d.ano.astype(int), d.mes.astype(int))]  # janela analítica, como apac_mes (plano 0016: SIA 2026-09 entrou)
    div = int((d.groupby(["autoriz", "ano", "mes"]).mun_estab.nunique() > 1).sum())
    t0604 = d.assign(t=d.proc.astype(str).str.startswith("0604")).groupby(["autoriz", "ano", "mes"]).t.any().rename("t0604").reset_index()
    # mesma regra única de pacientes_apac.apac_mes (menor idade, depois menor município de residência)
    d = (d.sort_values(["autoriz", "ano", "mes", "idade", "codigo_municipio_6"], na_position="last")
         .drop_duplicates(["autoriz", "ano", "mes"]).rename(columns={"codigo_municipio_6": "municipio"}))
    d["municipio"] = d.municipio.astype(str)
    d["destino"] = d.mun_estab.astype(str).str.strip().str[:6]
    d = d.merge(t0604, on=["autoriz", "ano", "mes"], how="left", validate="one_to_one")
    d = d.merge(T.territorio(), on="municipio", how="inner")
    d["ano"] = d.ano.astype(int)
    d["mes"] = d.mes.astype(int)
    global ESTAB_DIVERGENTE
    ESTAB_DIVERGENTE = div
    return d[["autoriz", "ano", "mes", "municipio", "uf", "macrorregiao", "destino", "t0604"]]


# ------------------------------------------------------------------ SIH (bruto)
def ler_rd(args) -> dict:
    caminho, uf, ano, mes, esperado = args
    import pyreaddbc
    from src.sus_glaucoma_csv import cabecalho_dbf
    TMP.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="rd_", dir=TMP))
    try:
        dbf = tmp / "x.dbf"
        pyreaddbc.dbc2dbf(str(caminho), str(dbf))
        campos, n, hl, _ = cabecalho_dbf(dbf)
        dt = np.dtype([("_d", "S1")] + [(f"f{i}", f"S{l}") for i, (_, l) in enumerate(campos)])
        idx = {c: f"f{i}" for i, (c, _) in enumerate(campos)}
        mm = np.memmap(dbf, dtype=dt, mode="r", offset=hl, shape=(n,))
        b = np.array(mm[[idx["DIAG_PRINC"], idx["DIAG_SECUN"], idx["MUNIC_RES"], idx["MUNIC_MOV"], "_d"]])
        mm = None
        vivo = b["_d"] != b"*"
        pri, sec = np.char.strip(b[idx["DIAG_PRINC"]]), np.char.strip(b[idx["DIAG_SECUN"]])
        gl = np.zeros(n, bool)
        for p in PREFIXOS:
            gl |= np.char.startswith(pri, p) | np.char.startswith(sec, p)
        gl &= vivo
        dec = lambda c: np.char.decode(np.char.strip(b[idx[c]][gl]), "latin-1")  # noqa: E731
        df = pd.DataFrame({"municipio": [x[:6] for x in dec("MUNIC_RES")], "destino": [x[:6] for x in dec("MUNIC_MOV")]})
        return {"uf_arquivo": uf, "ano": ano, "mes": mes, "registros_dbf": n, "esperado": esperado, "glaucoma": int(gl.sum()),
                "df": df.assign(ano=ano, mes=mes, uf_arquivo=uf)}
    except Exception as e:  # noqa: BLE001
        return {"uf_arquivo": uf, "ano": ano, "mes": mes, "erro": f"{type(e).__name__}: {e}"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def sih_destino(workers: int, reler: bool = False):
    if CACHE_SIH.exists() and not reler:
        df = pd.read_parquet(CACHE_SIH)
        meta = json.loads(CACHE_SIH.with_suffix(".json").read_text(encoding="utf-8"))
        print(f"SIH: cache {CACHE_SIH.name} ({len(df):,} internações; {meta['arquivos']} arquivos lidos em {meta['lido_em']})")
        return df.merge(T.territorio(), on="municipio", how="inner"), meta["falhas"], meta["arquivos"]
    from src.sus_glaucoma_csv import listar
    itens = [(p, u, an, m, esp) for (_s, _t, u, an, m, _l, p, esp) in listar(["RD"], list(range(JANELA[0], JANELA[1] + 1))) if u in T.UFS]
    print(f"SIH: {len(itens)} arquivos RD", flush=True)
    res = []
    with ProcessPoolExecutor(workers) as ex:
        for f in as_completed([ex.submit(ler_rd, i) for i in itens]):
            res.append(f.result())
    erros = [f"{r['uf_arquivo']} {r['ano']}-{r['mes']}: {r['erro']}" for r in res if "erro" in r]
    man = json.loads((SUS_DIR / "manifest.json").read_text(encoding="utf-8"))
    falhas = []
    for r in res:
        if "erro" in r:
            continue
        k = f"SIH:{r['uf_arquivo']}:{r['ano']}:{r['mes']:02d}"
        if r["registros_dbf"] != r["esperado"]:
            falhas.append(f"{k}: DBF {r['registros_dbf']} ≠ bruto {r['esperado']}")
        if man.get(k, {}).get("linhas") != r["glaucoma"]:
            falhas.append(f"{k}: glaucoma {r['glaucoma']} ≠ extrator {man.get(k, {}).get('linhas')}")
    df = pd.concat([r["df"] for r in res if "df" in r], ignore_index=True)
    df.to_parquet(CACHE_SIH, index=False)
    CACHE_SIH.with_suffix(".json").write_text(json.dumps({"arquivos": len(itens), "falhas": erros + falhas,
                                                           "lido_em": pd.Timestamp.now().isoformat(timespec="seconds")}, ensure_ascii=False), encoding="utf-8")
    df = df.merge(T.territorio(), on="municipio", how="inner")
    return df, erros + falhas, len(itens)


# ------------------------------------------------------------------ conferência do estabelecimento (CNES)
def conferir_estabelecimento() -> dict:
    """Em 2024-06, município do estabelecimento no PA (PA_UFMUN) e no RD (MUNIC_MOV) × CODUFMUN do cadastro CNES (ST)."""
    import pyreaddbc
    from src.common.config import DATA_ROOT_DIR as R
    from src.extract_sus import _ler_dbf_colunas
    bruto = R / "bruto" / "datasus"
    TMP.mkdir(parents=True, exist_ok=True)
    out = {}
    for sist, pasta, prefixo, cod, mun in (("PA", "SIASUS/200801_/Dados", "PA", "PA_CODUNI", "PA_UFMUN"),
                                            ("RD", "SIHSUS/200801_/Dados", "RD", "CNES", "MUNIC_MOV")):
        tot, achou, igual = 0, 0, 0
        for uf in T.UFS:
            tmp = Path(tempfile.mkdtemp(prefix="cnes_", dir=TMP))
            try:
                for nome, cols in ((f"ST{uf}2406.dbc", ["CNES", "CODUFMUN"]), (f"{prefixo}{uf}2406.dbc", [cod, mun])):
                    base = bruto / "CNES/200508_/Dados/ST" if nome.startswith("ST") else bruto / pasta
                    pyreaddbc.dbc2dbf(str(base / nome), str(tmp / (nome + ".dbf")))
                st, _ = _ler_dbf_colunas(tmp / f"ST{uf}2406.dbc.dbf", ["CNES", "CODUFMUN"])
                x, _ = _ler_dbf_colunas(tmp / f"{prefixo}{uf}2406.dbc.dbf", [cod, mun])
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
            st = st.assign(CNES=st.CNES.astype(str).str.strip(), CODUFMUN=st.CODUFMUN.astype(str).str.strip().str[:6]).drop_duplicates("CNES")
            x = x.assign(k=x[cod].astype(str).str.strip(), m=x[mun].astype(str).str.strip().str[:6])
            j = x.merge(st, left_on="k", right_on="CNES", how="left")
            tot += len(j)
            achou += int(j.CODUFMUN.notna().sum())
            igual += int((j.CODUFMUN == j.m).sum())
        out[sist] = {"registros": tot, "estab_no_cnes": achou, "municipio_igual": igual, "pct_igual": 100 * igual / max(achou, 1)}
    return out


# ------------------------------------------------------------------ medidas
def centralizada(a: pd.DataFrame) -> tuple[pd.Series, pd.DataFrame]:
    """APAC-mês de dispensação 06.04 num UF × ano em que ≥ 99% delas têm o mesmo município de estabelecimento (UF do
    estabelecimento = UF do arquivo). Nesse caso o estabelecimento é o lançamento centralizado, não o local de atendimento."""
    x = a[a.t0604].assign(uf_estab=a.destino.str[:2].map(UF_COD))
    g = x.groupby(["uf_estab", "ano"]).destino
    top = g.agg(lambda s: s.value_counts(normalize=True).iloc[0]).rename("fracao_maior_destino")
    mun = g.agg(lambda s: s.value_counts().index[0]).rename("maior_destino")
    t = pd.concat([top, mun, g.size().rename("apac_mes_0604"), g.nunique().rename("municipios_destino")], axis=1).reset_index()
    t["centralizada"] = t.fracao_maior_destino >= LIMIAR_CENTRAL
    cen = t[t.centralizada].set_index(["uf_estab", "ano"]).index
    k = pd.MultiIndex.from_arrays([a.destino.str[:2].map(UF_COD), a.ano])
    return pd.Series(a.t0604.to_numpy() & k.isin(cen), index=a.index), t


def classificar(d: pd.DataFrame, ter: pd.DataFrame, central: pd.Series | None = None) -> pd.DataFrame:
    t = ter.rename(columns={"municipio": "destino", "uf": "uf_destino", "macrorregiao": "macro_destino"})
    d = d.merge(t[["destino", "uf_destino", "macro_destino"]], on="destino", how="left")
    valido = d.destino.str.fullmatch(r"\d{6}") & ~d.destino.eq("000000")
    d["uf_destino"] = d.uf_destino.fillna(d.destino.str[:2].map(lambda c: UF_COD.get(c, "fora do Sul")))
    d.loc[~valido, ["uf_destino", "macro_destino"]] = [None, None]
    cen = central.to_numpy() if central is not None else np.zeros(len(d), bool)
    d["categoria"] = np.select(
        [~valido, cen, d.macro_destino.eq(d.macrorregiao), d.uf_destino.eq(d.uf)],
        [CAT[3], CAT[4], CAT[0], CAT[1]], default=CAT[2])
    return d


def tabela_percentual(d: pd.DataFrame, por: list[str], peso: str | None = None) -> pd.DataFrame:
    w = d[peso] if peso else pd.Series(1, index=d.index)
    t = d.assign(w=w).groupby(por + ["categoria"]).w.sum().unstack("categoria", fill_value=0).reindex(columns=CAT, fill_value=0)
    t.columns = [f"n_{c}" for c in CAT]
    t["total"] = t.sum(axis=1)
    validos = t.total - t[f"n_{CAT[3]}"] - t[f"n_{CAT[4]}"]
    t["n_local_identificavel"] = validos
    for c in CAT[:3]:
        t[f"pct_{c}"] = 100 * t[f"n_{c}"] / validos.replace(0, np.nan)
    t["pct_fora_da_macrorregiao"] = t[f"pct_{CAT[1]}"] + t[f"pct_{CAT[2]}"]
    return t.reset_index()


def centroides() -> pd.DataFrame:
    import geopandas as gpd
    from src.common.taxas_glaucoma import MALHAS
    mun = pd.concat([gpd.read_file(MALHAS / f"{u}_municipio.geojson") for u in ("41", "42", "43")], ignore_index=True)
    mun = mun.set_crs(4674, allow_override=True)
    c = C.projetar(mun).geometry.centroid.to_crs(4674)
    return pd.DataFrame({"municipio": mun.codarea.astype(str).str[:6], "lon": c.x, "lat": c.y})


def distancias(d: pd.DataFrame, cen: pd.DataFrame) -> pd.Series:
    from pyproj import Geod
    g = Geod(ellps="GRS80")
    pares = d[["municipio", "destino"]].drop_duplicates()
    p = pares.merge(cen, on="municipio").merge(cen.rename(columns={"municipio": "destino", "lon": "lon2", "lat": "lat2"}), on="destino")
    _, _, km = g.inv(p.lon.to_numpy(), p.lat.to_numpy(), p.lon2.to_numpy(), p.lat2.to_numpy())
    p["km"] = km / 1000
    return d.merge(p[["municipio", "destino", "km"]], on=["municipio", "destino"], how="left").km.to_numpy()


def quantil_ponderado(x: pd.Series, q: float) -> float:
    x = x.dropna().sort_values()
    return float(np.nan) if x.empty else float(x.iloc[int(np.ceil(q * len(x))) - 1])


# ------------------------------------------------------------------ main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--reler", action="store_true", help="relê os arquivos RD do bruto em vez do cache")
    arg = ap.parse_args(argv)
    aplicar_estilo()
    conf = []
    ter = T.territorio()
    rot = T.rotulos_macro()

    # ---- APAC
    a = apac_destino()
    ref = apac_mes().groupby(["uf", "ano"]).size()
    meu = a.groupby(["uf", "ano"]).size()
    dif = int((meu.reindex(ref.index.union(meu.index), fill_value=0) - ref.reindex(ref.index.union(meu.index), fill_value=0)).abs().sum())
    conf.append({"conferencia": "1. APAC-mês desta análise = 04.11 (apac_mes), por UF × ano", "detalhe": f"{len(a):,} × {int(ref.sum()):,}; diferença {dif}",
                 "passou": dif == 0})
    cen, tcen = centralizada(a)
    tcen.round(4).to_csv(AQUI / "tab_dispensacao_centralizada.csv", sep=";", decimal=",", index=False)
    print(tcen[tcen.ano.between(*JANELA)].to_string())
    a = classificar(a, ter, cen)
    ign = int((a.categoria == CAT[3]).sum())
    conf.append({"conferencia": "2. APAC-mês com estabelecimento válido ou contada como ignorado", "detalhe":
                 f"ignorado {ign:,} de {len(a):,}; dispensação centralizada {int(cen.sum()):,}; outro estado fora do Sul {int((a.uf_destino == 'fora do Sul').sum())}; "
                 f"APAC-mês com estabelecimento divergente entre linhas {ESTAB_DIVERGENTE}",
                 "passou": int(a.categoria.isin(CAT).sum()) == len(a)})

    # ---- SIH
    s, falhas_sih, n_rd = sih_destino(arg.workers, arg.reler)
    conf.append({"conferencia": "5. SIH: glaucoma por arquivo RD = extrator; cabeçalho DBF = bruto", "detalhe": f"{n_rd} arquivos; falhas: {falhas_sih[:4]}",
                 "passou": not falhas_sih})
    s = classificar(s, ter)

    # ---- CNES
    ce = conferir_estabelecimento()
    conf.append({"conferencia": "4. PA_UFMUN e MUNIC_MOV = município do estabelecimento no CNES (2024-06, ≥ 99%)",
                 "detalhe": json.dumps({k: {kk: (round(vv, 3) if isinstance(vv, float) else vv) for kk, vv in v.items()} for k, v in ce.items()}, ensure_ascii=False),
                 "passou": all(v["pct_igual"] >= 99 and v["estab_no_cnes"] > 0 for v in ce.values())})

    # ---- distâncias
    cen = centroides()
    a["km"] = distancias(a, cen)
    s["km"] = distancias(s, cen)

    # ---- tabelas por macro × ano e UF × ano
    aj, sj = a[a.ano.between(*JANELA)], s[s.ano.between(*JANELA)]
    for nome, d in (("apac", aj), ("sih", sj)):
        tm = tabela_percentual(d, ["uf", "macrorregiao", "ano"])
        tm.insert(2, "nome", tm.macrorregiao.map(lambda m: rot.get(m, m)))
        tm.round(3).to_csv(AQUI / f"tab_{nome}_macro_ano.csv", sep=";", decimal=",", index=False)
        tabela_percentual(d, ["uf", "ano"]).round(3).to_csv(AQUI / f"tab_{nome}_uf_ano.csv", sep=";", decimal=",", index=False)

    # ---- matriz 2022–2024 e conferência 3
    ordem = sorted(ter.macrorregiao.unique(), key=lambda m: ({"RS": 0, "SC": 1, "PR": 2}[m[:2]], m))
    mats = {}
    for nome, d in (("apac", a), ("sih", s)):
        p = d[d.ano.isin(PERIODO)]
        dd = p.assign(macro_destino=p.macro_destino.fillna(pd.Series(np.where(p.categoria == CAT[3], "ignorado", "fora do Sul"), index=p.index)))
        dd.loc[dd.categoria == CAT[4], "macro_destino"] = "dispensação centralizada"
        m = dd.groupby(["macrorregiao", "macro_destino"]).size().unstack(fill_value=0)
        cols = list(ordem) + [c for c in ("dispensação centralizada", "fora do Sul", "ignorado") if c in m.columns]
        m = m.reindex(index=ordem, columns=cols, fill_value=0)
        conf.append({"conferencia": f"3. matriz 2022–2024 ({nome}) soma o total do período", "detalhe": f"{int(m.values.sum()):,} × {len(p):,}",
                     "passou": int(m.values.sum()) == len(p)})
        m.to_csv(AQUI / f"tab_matriz_{nome}_2022_2024_contagens.csv", sep=";")
        (100 * m.div(m.sum(axis=1), axis=0)).round(3).to_csv(AQUI / f"tab_matriz_{nome}_2022_2024_pct_linha.csv", sep=";", decimal=",")
        mats[nome] = m

    # ---- distância por macro de residência (2022–2024)
    lin = []
    for nome, d in (("apac", a), ("sih", s)):
        p = d[d.ano.isin(PERIODO) & d.km.notna() & ~d.categoria.isin(CAT[3:])]
        for (u, mac), g in p.groupby(["uf", "macrorregiao"]):
            lin.append({"fonte": nome, "uf": u, "macrorregiao": mac, "nome": rot.get(mac, mac), "n": len(g),
                        "km_mediana": quantil_ponderado(g.km, 0.5), "km_p90": quantil_ponderado(g.km, 0.9), "km_media": g.km.mean(),
                        "pct_mesmo_municipio": 100 * (g.municipio == g.destino).mean()})
        lin.append({"fonte": nome, "uf": "Sul", "macrorregiao": "Sul", "nome": "Sul", "n": len(p), "km_mediana": quantil_ponderado(p.km, 0.5),
                    "km_p90": quantil_ponderado(p.km, 0.9), "km_media": p.km.mean(), "pct_mesmo_municipio": 100 * (p.municipio == p.destino).mean()})
    dist = pd.DataFrame(lin)
    dist.round(2).to_csv(AQUI / "tab_distancia_macro_2022_2024.csv", sep=";", decimal=",", index=False)

    per = {nome: tabela_percentual(d[d.ano.isin(PERIODO)], ["macrorregiao"]).set_index("macrorregiao") for nome, d in (("apac", a), ("sih", s))}
    pd.concat({k: v for k, v in per.items()}, names=["fonte"]).round(3).to_csv(AQUI / "tab_propria_macro_2022_2024.csv", sep=";", decimal=",")

    figuras(per, mats, aj, sj, rot, ordem)

    pd.DataFrame(conf).to_csv(AQUI / "tab_conferencias.csv", sep=";", decimal=",", index=False)
    for c in conf:
        print(("✓" if c["passou"] else "✗"), c["conferencia"], "|", c.get("detalhe", ""))
    return 0 if all(c["passou"] for c in conf) else 1


def figuras(per, mats, aj, sj, rot, ordem):
    macros, estados = T.malha_macros()
    # 1. mapa
    fig, axs = C.painel_duplo(altura=5.6)
    norm = Normalize(0, 100)
    for ax, (k, tit) in zip(axs, (("apac", "Pacientes em tratamento (APAC)"), ("sih", "Internações (SIH)"))):
        v = per[k][f"pct_{CAT[0]}"].where(per[k].n_local_identificavel >= MIN_MAPA)
        C.mapa_valores(ax, macros, estados, v, CMAP_PCT, norm, tit, lambda v: decimal_br(v, 0) if pd.notna(v) else "—")
    fig.suptitle("Atendimento na própria macrorregião de residência, 2022–2024 (%)", fontsize=10, fontweight="bold", x=0.02, ha="left", y=0.995)
    C.barra_cor(fig, CMAP_PCT, norm, "% atendido em estabelecimento da própria macrorregião\n" + C.texto_classes("continua", 0, 100, lambda v: decimal_br(v, 0)),
                ret=(0.15, 0.20, 0.70, 0.018))
    fig.text(0.02, 0.035, "Paciente = APAC distinta por competência (definição ampliada); internação com CID de glaucoma. Residência × município do "
             "estabelecimento.\nSó estabelecimentos de RS, SC e PR (tratamento fora do Sul não aparece). Sem a dispensação de colírio de SC, lançada num único estabelecimento estadual.\n"
             "—: menos de 30 atendimentos por ano com local identificável.", fontsize=6, color="#555555")
    C.nota_figura(fig, x=0.02, y=0.0, fonte=6)
    salvar(fig, AQUI / "fig_mapa_propria_macro.png", dpi=300)
    plt.close(fig)

    # 2. heatmap da matriz (APAC, % da linha)
    m = mats["apac"].drop(columns=["dispensação centralizada", "fora do Sul", "ignorado"], errors="ignore")
    mp = 100 * m.div(m.sum(axis=1), axis=0)
    fig, ax = plt.subplots(figsize=(6.3, 7.0))
    fig.subplots_adjust(bottom=0.30, top=0.95, left=0.27, right=0.90)
    im = ax.imshow(mp.to_numpy(), cmap=CMAP_PCT, vmin=0, vmax=100, aspect="auto")
    nomes = [f"{c[:2]} · {rot.get(c, c).split(' · ')[-1]}" if c in rot else c for c in mp.columns]
    ax.set_xticks(range(len(mp.columns)), nomes, rotation=90, fontsize=5.6)
    ax.set_yticks(range(len(mp.index)), [f"{c[:2]} · {rot.get(c, c).split(' · ')[-1]}" for c in mp.index], fontsize=5.6)
    for i in range(mp.shape[0]):
        for j in range(mp.shape[1]):
            v = mp.iat[i, j]
            if v >= 0.5:
                ax.text(j, i, decimal_br(v, 0), ha="center", va="center", fontsize=4.6, color="white" if v > 60 else "#222222")
    lim = np.cumsum([sum(1 for c in ordem if c.startswith(u)) for u in ("RS", "SC")])
    for l in lim:
        ax.axhline(l - 0.5, color="#222222", lw=0.8)
        ax.axvline(l - 0.5, color="#222222", lw=0.8)
    ax.set_xlabel("Macrorregião do estabelecimento", fontsize=7)
    ax.set_ylabel("Macrorregião de residência", fontsize=7)
    ax.set_title("Origem × destino dos pacientes em tratamento, 2022–2024 (% da linha)", fontsize=9, loc="left")
    ax.grid(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
    cb.ax.tick_params(labelsize=6)
    cb.set_label("% dos pacientes-mês da macrorregião de residência", fontsize=6)
    fig.text(0.01, -0.02, "Paciente = APAC distinta por competência (definição ampliada), só com local de atendimento identificável: sem a dispensação\n"
             "de colírio de SC, lançada num único estabelecimento estadual. Ordem: RS, SC, PR. Valores abaixo de 0,5% omitidos.",
             fontsize=6, color="#555555")
    salvar(fig, AQUI / "fig_matriz_origem_destino.png", dpi=300)
    plt.close(fig)

    # 3. série da % fora da macrorregião por estado
    fig, ax = plt.subplots(figsize=(6.3, 3.6))
    for nome, d, ls in (("APAC", aj, "-"), ("SIH", sj, "--")):
        t = tabela_percentual(d, ["uf", "ano"])
        for u in T.UFS:
            if nome == "APAC" and u == "SC":
                continue  # SC: menos de 2% das APAC-mês têm local identificável (dispensação centralizada)
            x = t[t.uf == u]
            ax.plot(x.ano, x.pct_fora_da_macrorregiao, ls, color=COR_UF[u], lw=2 if ls == "-" else 1.1,
                    label=f"{u} · {'pacientes (APAC)' if nome == 'APAC' else 'internações (SIH)'}")
    ax.set_title("Atendimento fora da macrorregião de residência, por estado", fontsize=9.5, loc="left")
    ax.set_ylabel("% fora da macrorregião", fontsize=8)
    formatar_eixo_pct(ax)
    ax.set_ylim(0, 80)
    ax.legend(ncol=3, fontsize=6.3, frameon=False, loc="upper left")
    fig.text(0.01, -0.02, "Paciente = APAC distinta por competência (definição ampliada); internação com CID de glaucoma. Fora = outra macrorregião do "
             "estado ou outro estado do Sul. SC sem a linha de pacientes: a dispensação de colírio, quase todo o tratamento, é lançada num único estabelecimento estadual.", fontsize=6.5, color="#555555", wrap=True)
    salvar(fig, AQUI / "fig_serie_fora_macro.png", dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    sys.exit(main())
