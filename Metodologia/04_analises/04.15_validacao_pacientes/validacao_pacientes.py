"""Validação da contagem de pacientes em tratamento (plano 0010, tarefa 3).

O desfecho principal (04.11) supõe que **uma APAC distinta por competência = uma pessoa em tratamento no mês**.
Esta análise mede três riscos e gera contagens alternativas **como sensibilidade**; a contagem principal não muda.

3a. Mais de uma APAC por pessoa (laudos AM). Nos arquivos AM de RS, SC e PR do bruto (590 arquivos), laudos cujo
    procedimento principal (`AP_PRIPAL`) é de glaucoma: por UF × ano × competência (mês do arquivo), APAC distintas
    (`AP_AUTORIZ`), pessoas distintas (`AP_CNSPCN`, cartão SUS criptografado na fonte) e a distribuição de APAC por
    pessoa no mês (1, 2, 3+). O mês é a **competência do laudo** (`AP_CMP`), não o mês do arquivo: faltam arquivos AM em
    alguns meses e o arquivo seguinte traz laudos de várias competências (ex.: RS 2022-09, ~4 meses), o que inflaria a
    razão se a contagem fosse por arquivo. A contagem por arquivo sai em `tab_3a_arquivos_am.csv` (diagnóstico). O cartão vira hash em memória e nunca é gravado; só contagens saem do script.
    Se a razão APAC ÷ pessoa passar de 1,05 em algum UF × ano, gera a contagem por pessoa distinta onde o laudo existe:
    cada APAC-mês do PA recebe peso 1 ÷ (APAC da mesma pessoa no mesmo mês); APAC sem laudo AM fica com peso 1.
3b. A mesma APAC com 03.03 e 06.04 (PA): por UF × ano, APAC-mês com procedimentos dos dois regimes. Só estrutura.
3c. Dupla contagem entre regimes no RS: por município de residência × competência, A = APAC sem 06.04 (03.x, 02.11,
    04.05) e B = APAC com 06.04. A contagem atual é A + B (limite superior); o limite inferior é max(A, B)
    (sobreposição total de pessoas). Só o RS muda; para ter faixa etária, cada célula município × mês do RS recebe o
    fator max(A, B) ÷ (A + B), igual em todas as faixas.
3d. APAC só de consulta diagnóstica: APAC-mês cujo único procedimento da definição é 03.01.01.010-2. Contagem sem elas.

Efeito de cada variante nos números da dissertação (mesmas funções e regras da 04.09, 04.10 e 04.11):
  - % das pessoas esperadas em tratamento por UF em 2022, 2024 e 2025 (04.09, `casos_esperados`);
  - taxa padronizada e O/E das 19 macrorregiões em 2022–2024 e % da variância entre estados (04.11);
  - média mensal de pacientes em 2025 no Sul e por UF (ponto de partida da 04.10; as projeções não são refeitas).

Conferências (podem falhar; saída com código 1):
  1. a variante "atual" reproduz exatamente a 04.11 (tabela 2022–2024 e decomposição), a 04.09 (% das pessoas
     esperadas) e a média de 2025 da 04.10 (`projecao_explorer.json`);
  2. cada contagem alternativa ≤ a atual, célula a célula (município × faixa × mês);
  3. 3d reproduz as APAC só de consulta de 2024 publicadas no README da 04.09 (PR 10.920, RS 2.212, SC 7). Aquela
     tabela conta pela UF do arquivo (estabelecimento), não pela residência; a conferência reconta do mesmo jeito.
     O efeito da 3d usa a residência, como o desfecho;
  4. 3a: os laudos AM lidos batem com o número de registros do manifesto (cabeçalho DBF), arquivo a arquivo.

Uso: python -m src.analises.validacao_pacientes [--workers 4] [--sem-am]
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

from src.common import taxas_glaucoma as T
from src.common.config import DATA_ROOT_DIR, METODOLOGIA_DIR, na_janela_analitica
from src.common.pacientes_apac import ARQUIVO, apac_mes
from src.common.procedimentos_glaucoma import PROCEDIMENTOS, procedimentos_definicao

AQUI = Path(__file__).resolve().parent
A = METODOLOGIA_DIR / "04_analises"
TMP = DATA_ROOT_DIR / "_tmp_validacao_pacientes"
CONSULTA = "0301010102"
LIMIAR_3A = 1.05
P2 = [2022, 2023, 2024]
ANOS_0409 = [2022, 2024, 2025]
REF_CONSULTA_2024 = {"PR": 10920, "RS": 2212, "SC": 7}  # README da 04.09


# ------------------------------------------------------------------ 3a: laudos AM
def ler_am(args):
    caminho, uf, ano, mes, esperado = args
    import pyreaddbc
    from src.extract_sus import _ler_dbf_colunas
    TMP.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="am_", dir=TMP))
    try:
        dbf = tmp / "x.dbf"
        pyreaddbc.dbc2dbf(str(caminho), str(dbf))
        df, n = _ler_dbf_colunas(dbf, ["AP_PRIPAL", "AP_AUTORIZ", "AP_CNSPCN", "AP_CMP"])
        if esperado is not None and n != esperado:
            return {"erro": f"{Path(caminho).name}: {n} registros, manifesto {esperado}"}
        g = df[df.AP_PRIPAL.isin(PROCEDIMENTOS)]
        cns = g.AP_CNSPCN.fillna("").astype(str).str.strip()
        h = np.where(cns.to_numpy() != "", pd.util.hash_array(cns.to_numpy(dtype=object)), np.uint64(0))
        cmp = g.AP_CMP.astype(str).str.strip()
        x = pd.DataFrame({"autoriz": pd.to_numeric(g.AP_AUTORIZ.astype(str).str.strip(), errors="coerce").to_numpy(),
                          "cns": h.astype("uint64"), "cmp_ano": pd.to_numeric(cmp.str[:4], errors="coerce").to_numpy(),
                          "cmp_mes": pd.to_numeric(cmp.str[4:6], errors="coerce").to_numpy()})
        sem_num = int(x.autoriz.isna().sum())
        x = x.dropna().astype({"autoriz": "int64", "cmp_ano": "int16", "cmp_mes": "int8"}).drop_duplicates()
        lin = {"uf": uf, "ano_arquivo": ano, "mes_arquivo": mes, "registros_arquivo": n, "laudos_glaucoma": len(g),
               "laudos_sem_numero_apac": sem_num, "apac": int(x.autoriz.nunique()),
               "competencias_no_arquivo": int(x[["cmp_ano", "cmp_mes"]].drop_duplicates().shape[0])}
        return {"linha": lin, "pares": x.assign(uf=uf)}
    except Exception as e:  # noqa: BLE001
        return {"erro": f"{Path(caminho).name}: {type(e).__name__}: {e}"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def por_competencia(p: pd.DataFrame) -> pd.DataFrame:
    """APAC e pessoas distintas por UF × competência do laudo (AP_CMP), juntando todos os arquivos AM."""
    out = []
    for (uf, an, m), g in p.groupby(["uf", "cmp_ano", "cmp_mes"]):
        com = g[g.cns != 0]
        pp = com.groupby("cns").autoriz.nunique()
        out.append({"uf": uf, "ano": int(an), "mes": int(m), "apac": int(g.autoriz.nunique()),
                    "apac_sem_cartao": int(g.autoriz.nunique() - com.autoriz.nunique()), "apac_com_cartao": int(com.autoriz.nunique()),
                    "pessoas": int(len(pp)), "pessoas_1_apac": int((pp == 1).sum()), "pessoas_2_apac": int((pp == 2).sum()),
                    "pessoas_3mais_apac": int((pp >= 3).sum()), "apac_com_2_cartoes": int((com.groupby("autoriz").cns.nunique() > 1).sum())})
    return pd.DataFrame(out)


def laudos_am(workers: int):
    from src.sus_glaucoma_csv import listar
    # só a janela analítica (plano 0018): o bruto tem o AM de 2026-09
    itens = [(p, uf, an, m, esp) for (_s, _t, uf, an, m, _l, p, esp) in listar(["AM"], list(range(2010, 2027)))
             if uf in T.UFS and na_janela_analitica(an, m)]
    print(f"3a: {len(itens)} arquivos AM", flush=True)
    linhas, pares, erros = [], [], []
    with ProcessPoolExecutor(workers) as ex:
        for k, f in enumerate(as_completed([ex.submit(ler_am, i) for i in itens]), 1):
            r = f.result()
            if "erro" in r:
                erros.append(r["erro"])
            else:
                linhas.append(r["linha"])
                pares.append(r["pares"])
            if k % 50 == 0:
                print(f"  {k}/{len(itens)}", flush=True)
    return pd.DataFrame(linhas), (pd.concat(pares, ignore_index=True) if pares else pd.DataFrame()), erros, len(itens)


# ------------------------------------------------------------------ PA: procedimentos por APAC-mês
def flags_apac_mes() -> pd.DataFrame:
    incl, _ = procedimentos_definicao()
    d = pd.read_parquet(ARQUIVO, columns=["proc", "docorig", "autoriz", "ano", "mes"])
    d = d[d.docorig.isin(["P", "S"]) & d.proc.isin(list(incl))]
    p = d.proc.astype(str)
    d = d.assign(t0303=p.str.startswith("0303"), t0604=p.str.startswith("0604"), tcons=p.eq(CONSULTA), toutro=~p.eq(CONSULTA))
    f = d.groupby(["autoriz", "ano", "mes"])[["t0303", "t0604", "tcons", "toutro"]].any().reset_index()
    f["so_consulta"] = f.tcons & ~f.toutro
    f["ano"] = f.ano.astype(int)
    f["mes"] = f.mes.astype(int)
    return f


def consulta_2024_uf_arquivo() -> pd.Series:
    """APAC-mês só de consulta em 2024 pela UF do arquivo PA (estabelecimento), como na tabela do README da 04.09."""
    incl, _ = procedimentos_definicao()
    d = pd.read_parquet(ARQUIVO, columns=["proc", "docorig", "autoriz", "uf", "ano", "mes"])
    d = d[(d.ano == 2024) & d.docorig.isin(["P", "S"]) & d.proc.isin(list(incl))]
    p = d.proc.astype(str)
    g = d.assign(c=p.eq(CONSULTA), o=~p.eq(CONSULTA)).groupby(["uf", "autoriz", "mes"], observed=True)[["c", "o"]].any().reset_index()
    return g[g.c & ~g.o].groupby("uf", observed=True).size()


# ------------------------------------------------------------------ medidas da dissertação para uma variante
def base(a: pd.DataFrame) -> pd.DataFrame:
    return a.groupby(["municipio", "uf", "macrorregiao", "faixa_etaria", "ano", "mes"]).peso.sum().rename("pacientes").reset_index()


def medidas(b: pd.DataFrame, esperados_uf: pd.DataFrame) -> dict:
    from src.analises.pacientes_macrorregiao import media_mensal
    pop, w = T.populacao(), T.peso_padrao()
    reg = media_mensal(b, ["uf", "macrorregiao", "faixa_etaria", "ano"])
    reg = reg[(reg.ano <= 2025) & (reg.faixa_etaria != "Não informado")]
    r_, p_ = reg[reg.ano.isin(P2)], pop[pop.ano.isin(P2)]
    x = T.taxas(r_, p_, ["macrorregiao"], w).set_index("macrorregiao")
    oe = T.observado_esperado(r_, p_, "macrorregiao").set_index("macrorregiao")
    x = x.join(oe[["esperado", "oe"]])
    y, g = np.log(x.taxa_padronizada), x.index.str[:2]
    entre = sum(len(y[g == u]) * (y[g == u].mean() - y.mean()) ** 2 for u in T.UFS)
    pct_entre = 100 * entre / ((y - y.mean()) ** 2).sum()
    uf = media_mensal(b, ["uf", "ano"]).set_index(["uf", "ano"]).registros
    sul = media_mensal(b, ["ano"]).set_index("ano").registros
    pct = {}
    for (u, an), e in esperados_uf.items():
        v = sul.get(an, np.nan) if u == "Sul" else uf.get((u, an), np.nan)
        pct[(u, an)] = 100 * v / e
    m2025 = {"Sul": sul.get(2025)} | {u: uf.get((u, 2025)) for u in T.UFS}
    return {"macro": x[["taxa_padronizada", "oe"]], "pct_entre": pct_entre, "pct_esperados": pct, "media_2025": m2025}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--sem-am", action="store_true", help="pula a leitura dos laudos AM (3a); só para desenvolvimento")
    arg = ap.parse_args(argv)
    conf = []

    a = apac_mes()
    f = flags_apac_mes()
    a = a.merge(f, on=["autoriz", "ano", "mes"], how="left", validate="one_to_one")
    assert a.t0303.notna().all()
    print(f"APAC-mês: {len(a):,}")

    # ---------------- 3b
    t3b = a.groupby(["uf", "ano"]).agg(apac_mes=("autoriz", "size"), com_0303=("t0303", "sum"), com_0604=("t0604", "sum"),
                                       com_0303_e_0604=("t0303", lambda s: int((s & a.loc[s.index, "t0604"]).sum()))).reset_index()
    t3b["pct_com_os_dois"] = 100 * t3b.com_0303_e_0604 / t3b.apac_mes
    t3b.round(3).to_csv(AQUI / "tab_3b_apac_0303_e_0604_uf_ano.csv", sep=";", decimal=",", index=False)

    # ---------------- 3c (RS)
    a["grupo"] = np.where(a.t0604, "B", "A")
    c = a.groupby(["uf", "macrorregiao", "municipio", "ano", "mes", "grupo"]).size().unstack("grupo", fill_value=0).reset_index()
    c["atual"] = c.A + c.B
    c["limite_inferior"] = np.maximum(c.A, c.B)
    c["fator"] = c.limite_inferior / c.atual
    for por, nome in ((["uf", "ano"], "uf_ano"), (["macrorregiao", "ano"], "macro_ano")):
        s = c[c.uf == "RS"] if nome == "macro_ano" else c
        t = s.groupby(por)[["A", "B", "atual", "limite_inferior"]].sum().reset_index()
        meses = c.groupby("ano").mes.nunique()
        for k in ("A", "B", "atual", "limite_inferior"):
            t[k + "_media_mensal"] = t[k] / t.ano.map(meses)
        t["pct_reducao"] = 100 * (1 - t.limite_inferior / t.atual)
        t.round(3).to_csv(AQUI / f"tab_3c_limite_inferior_{nome}.csv", sep=";", decimal=",", index=False)
    fator = c.set_index(["municipio", "ano", "mes"]).fator

    # ---------------- 3d
    t3d = a.groupby(["uf", "ano"]).agg(apac_mes=("autoriz", "size"), so_consulta=("so_consulta", "sum")).reset_index()
    t3d["pct_so_consulta"] = 100 * t3d.so_consulta / t3d.apac_mes
    t3d.round(3).to_csv(AQUI / "tab_3d_so_consulta_uf_ano.csv", sep=";", decimal=",", index=False)
    tm = a.groupby(["macrorregiao", "ano"]).agg(apac_mes=("autoriz", "size"), so_consulta=("so_consulta", "sum")).reset_index()
    tm["pct_so_consulta"] = 100 * tm.so_consulta / tm.apac_mes
    tm.round(3).to_csv(AQUI / "tab_3d_so_consulta_macro_ano.csv", sep=";", decimal=",", index=False)
    r24 = consulta_2024_uf_arquivo()
    dif = {u: int(r24.get(u, -1)) - v for u, v in REF_CONSULTA_2024.items()}
    conf.append({"conferencia": "3d: APAC só de consulta em 2024, pela UF do arquivo = README da 04.09 (PR 10.920, RS 2.212, SC 7)",
                 "detalhe": str({u: int(r24.get(u, -1)) for u in REF_CONSULTA_2024}), "passou": all(v == 0 for v in dif.values())})

    # ---------------- variantes (peso por APAC-mês)
    var = {"atual": a.assign(peso=1.0)}
    rs = a.uf.eq("RS")
    fa = fator.reindex(pd.MultiIndex.from_frame(a[["municipio", "ano", "mes"]])).to_numpy()
    var["3c_limite_inferior_RS"] = a.assign(peso=np.where(rs, fa, 1.0))
    var["3d_sem_consulta"] = a.assign(peso=np.where(a.so_consulta, 0.0, 1.0))

    # ---------------- 3a
    t3a_ano = None
    if not arg.sem_am:
        am, pares, erros, n_arq = laudos_am(arg.workers)
        conf.append({"conferencia": "3a: laudos AM lidos = registros do manifesto (cabeçalho DBF), arquivo a arquivo",
                     "detalhe": f"{len(am)} de {n_arq} arquivos; erros: {erros[:3]}", "passou": not erros and len(am) == n_arq})
        if erros:
            print("✗ AM:", erros[:5])
        am.sort_values(["uf", "ano_arquivo", "mes_arquivo"]).to_csv(AQUI / "tab_3a_arquivos_am.csv", sep=";", decimal=",", index=False)
        pares = pares.drop_duplicates(["uf", "autoriz", "cns", "cmp_ano", "cmp_mes"])
        cm = por_competencia(pares).sort_values(["uf", "ano", "mes"])
        cm["razao_apac_pessoa"] = cm.apac_com_cartao / cm.pessoas.replace(0, np.nan)
        cm.to_csv(AQUI / "tab_3a_apac_por_pessoa_uf_mes.csv", sep=";", decimal=",", index=False)
        s = ["apac", "apac_sem_cartao", "apac_com_cartao", "pessoas", "pessoas_1_apac", "pessoas_2_apac", "pessoas_3mais_apac", "apac_com_2_cartoes"]
        t3a_ano = cm.groupby(["uf", "ano"])[s].sum().reset_index()  # somas de APAC-mês e pessoa-mês no ano
        t3a_ano["meses"] = cm.groupby(["uf", "ano"]).size().to_numpy()
        t3a_ano["razao_apac_pessoa"] = t3a_ano.apac_com_cartao / t3a_ano.pessoas.replace(0, np.nan)
        t3a_ano["razao_max_mes"] = cm.groupby(["uf", "ano"]).razao_apac_pessoa.max().to_numpy()
        t3a_ano["pct_pessoas_2mais"] = 100 * (t3a_ano.pessoas_2_apac + t3a_ano.pessoas_3mais_apac) / t3a_ano.pessoas.replace(0, np.nan)
        t3a_ano.round(4).to_csv(AQUI / "tab_3a_apac_por_pessoa_uf_ano.csv", sep=";", decimal=",", index=False)
        acima = t3a_ano[t3a_ano.razao_apac_pessoa > LIMIAR_3A]
        print(f"3a: UF × ano com razão > {LIMIAR_3A} (por competência do laudo): {len(acima)}")
        print(acima[["uf", "ano", "razao_apac_pessoa"]].to_string())
        if len(acima):
            # APAC → pessoa (hash) pela competência do laudo; casa com a APAC-mês do PA na mesma competência e, se não
            # houver laudo naquela competência, em qualquer outra (o número da APAC é de um paciente só)
            com = pares[pares.cns != 0]
            pm = com.drop_duplicates(["autoriz", "cmp_ano", "cmp_mes"]).rename(columns={"cmp_ano": "ano", "cmp_mes": "mes"})[["autoriz", "ano", "mes", "cns"]]
            pg = com.drop_duplicates("autoriz")[["autoriz", "cns"]].rename(columns={"cns": "cns_g"})
            x = a[["autoriz", "ano", "mes"]].copy()
            x["aut_n"] = pd.to_numeric(x.autoriz, errors="coerce").astype("Int64")
            x = x.merge(pm.rename(columns={"autoriz": "aut_n"}).astype({"ano": int, "mes": int}), on=["aut_n", "ano", "mes"], how="left")
            x = x.merge(pg.rename(columns={"autoriz": "aut_n"}), on="aut_n", how="left")
            x["pessoa"] = x.cns.fillna(x.cns_g)
            n_por = x.dropna(subset=["pessoa"]).groupby(["pessoa", "ano", "mes"]).autoriz.transform("size")
            peso = pd.Series(1.0, index=x.index)
            peso.loc[n_por.index] = 1.0 / n_por
            assert len(x) == len(a)
            var["3a_pessoa_distinta"] = a.assign(peso=peso.to_numpy())
            lig = x.pessoa.notna().groupby(a.uf.to_numpy()).mean()
            conf.append({"conferencia": "3a: APAC-mês do PA com laudo AM (cartão) encontrado, por UF (informativo)",
                         "detalhe": str((100 * lig).round(1).to_dict()), "passou": True})
        del pares

    # ---------------- efeito nos números da dissertação
    t9 = pd.read_csv(A / "04.09_atendimentos_esperados" / "tab_esperado_uf_ano.csv", sep=";", decimal=",")
    esp = t9[t9.ano.isin(ANOS_0409)].set_index(["uf", "ano"]).casos_esperados
    res, bases = {}, {}
    for k, v in var.items():
        bases[k] = base(v)
        res[k] = medidas(bases[k], esp)
        print(f"{k}: entre estados {res[k]['pct_entre']:.1f}%; Sul 2025 {res[k]['media_2025']['Sul']:.0f}")

    # conferência 1: 'atual' reproduz 04.11, 04.09 e 04.10
    t11 = pd.read_csv(A / "04.11_pacientes_macrorregiao" / "tab_pacientes_macro_2022_2024.csv", sep=";", decimal=",").set_index("macrorregiao")
    d11 = pd.read_csv(A / "04.11_pacientes_macrorregiao" / "tab_decomposicao_variancia_pacientes.csv", sep=";", decimal=",")
    ref_entre = float(d11.loc[d11.periodo == "2022–2024", "pct_variancia_entre_estados"].iloc[0])
    at = res["atual"]
    dt = (at["macro"].taxa_padronizada - t11.taxa_padronizada).abs().max()
    do = (at["macro"].oe - t11.oe).abs().max()
    conf.append({"conferencia": "1a. atual = 04.11: taxa padronizada e O/E das 19 macrorregiões (2022–2024) e % entre estados",
                 "detalhe": f"dif. máx. taxa {dt:.5f}, O/E {do:.5f}; entre estados {at['pct_entre']:.3f} × {ref_entre:.3f}",
                 "passou": bool(len(at["macro"]) == 19 and dt < 1e-3 and do < 1e-3 and abs(at["pct_entre"] - ref_entre) < 1e-3)})
    p9 = t9.set_index(["uf", "ano"]).pct_esperados_em_tratamento
    dp = max(abs(v - p9[k]) for k, v in at["pct_esperados"].items())
    conf.append({"conferencia": "1b. atual = 04.09: % das pessoas esperadas em tratamento (UF e Sul; 2022, 2024, 2025)",
                 "detalhe": f"dif. máx. {dp:.5f} p.p.", "passou": bool(dp < 1e-3)})
    pj = json.loads((A / "04.10_projecao_demanda" / "projecao_explorer.json").read_text(encoding="utf-8"))
    ref25 = _media_2025_0410(pj)
    d25 = {u: (at["media_2025"][u] - ref25[u]) for u in ref25}
    # o JSON grava 1 casa decimal: a diferença admissível é meia unidade da última casa (0,05)
    conf.append({"conferencia": "1c. atual = 04.10: média mensal de 2025 (Sul e UF), lida do projecao_explorer.json (1 casa decimal)",
                 "detalhe": str({u: round(float(v), 4) for u, v in d25.items()}), "passou": bool(ref25 and all(abs(v) <= 0.05 for v in d25.values()))})

    # conferência 2: alternativa ≤ atual, célula a célula
    chave = ["municipio", "faixa_etaria", "ano", "mes"]
    b0 = bases["atual"].set_index(chave).pacientes
    for k, b in bases.items():
        if k == "atual":
            continue
        bb = b.set_index(chave).pacientes.reindex(b0.index, fill_value=0)
        n_viol = int((bb > b0 + 1e-9).sum())
        conf.append({"conferencia": f"2. {k} ≤ atual em cada célula município × faixa × mês", "detalhe": f"{n_viol} células acima de {len(b0)}",
                     "passou": n_viol == 0})

    # ---------------- tabelas de efeito
    lin = []
    for k, r in res.items():
        for (u, an), v in r["pct_esperados"].items():
            lin.append({"variante": k, "medida": "% das pessoas esperadas em tratamento (04.09)", "territorio": u, "periodo": str(an), "valor": v})
        for u, v in r["media_2025"].items():
            lin.append({"variante": k, "medida": "média mensal de pacientes 2025 (04.10, ponto de partida)", "territorio": u, "periodo": "2025", "valor": v})
        lin.append({"variante": k, "medida": "% da variância entre estados (04.11)", "territorio": "Sul", "periodo": "2022–2024", "valor": r["pct_entre"]})
        mx = r["macro"]
        lin.append({"variante": k, "medida": "taxa padronizada, amplitude máx/mín (04.11)", "territorio": "Sul", "periodo": "2022–2024",
                    "valor": mx.taxa_padronizada.max() / mx.taxa_padronizada.min()})
    ef = pd.DataFrame(lin)
    ef = ef.merge(ef[ef.variante == "atual"][["medida", "territorio", "periodo", "valor"]].rename(columns={"valor": "valor_atual"}),
                  on=["medida", "territorio", "periodo"])
    ef["diferenca"] = ef.valor - ef.valor_atual
    ef["pct_mudanca"] = 100 * ef.diferenca / ef.valor_atual
    ef.round(4).to_csv(AQUI / "tab_efeito_numeros_dissertacao.csv", sep=";", decimal=",", index=False)
    rot = T.rotulos_macro()
    mac = pd.concat({k: r["macro"] for k, r in res.items()}, axis=1)
    mac.columns = [f"{m}_{k}" for k, m in mac.columns]
    mac.insert(0, "nome", mac.index.map(lambda m: rot.get(m, m)))
    mac.round(4).to_csv(AQUI / "tab_efeito_macro_2022_2024.csv", sep=";", decimal=",")

    pd.DataFrame(conf).to_csv(AQUI / "tab_conferencias.csv", sep=";", decimal=",", index=False)
    for c_ in conf:
        print(("✓" if c_["passou"] else "✗"), c_["conferencia"], "|", c_.get("detalhe", ""))
    return 0 if all(c_["passou"] for c_ in conf) else 1


def _media_2025_0410(pj: dict) -> dict:
    """Média mensal observada de 2025 por território no JSON da 04.10 (estrutura lida, não suposta)."""
    out = {}
    for nome, v in pj["territorios"].items():
        obs = v["observado"]
        if 2025 in obs["anos"]:
            out[nome] = float(obs["valor"][obs["anos"].index(2025)])
    return out


if __name__ == "__main__":
    sys.exit(main())
