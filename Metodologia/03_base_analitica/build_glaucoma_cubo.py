"""Cubo de glaucoma para a aba "Glaucoma (registros)" do Explorer.

Lê o CSV detalhado do extrator (`raw/sus/sih_sia_glaucoma_detalhado.csv`, um registro por linha) e grava um cubo
agregado `processed/glaucoma_cubo.parquet` (+ `glaucoma_cubo_meta.json` com os rótulos). Não altera o CSV nem
o dataset central; é só uma visão para exploração.

Definição de caso (plano 0007, 2026-12-03): entram os registros com CID de glaucoma (CSV do extrator por CID) e,
do SIA, os registros SEM CID de glaucoma cujo procedimento é específico de glaucoma (lista revisada em
`00_planejamento/planos/0007/lista_procedimentos_glaucoma.csv`), em BPA individualizado ou APAC (instrumentos I,
P, S; o BPA consolidado fica fora), lidos de `raw/sus/sia_glaucoma_procedimento.parquet`. A dimensão
`origem_caso` diz como cada registro foi identificado: `cid`, `procedimento` ou `ambos`. Filtrar
`origem_caso ∈ {cid, ambos}` reproduz exatamente o cubo anterior (conferido no fim do script).

Dimensões: fonte (SIH/SIA), uf (da competência), macrorregiao (de RESIDÊNCIA), ano, mes, origem_caso, cid (4 caracteres;
"SEM" = sem CID de glaucoma),
cid_posicao (principal/secundário), tipo (derivado do CID), sexo, faixa_etaria, raca_cor, carater (SIH), proc.
Métricas: registros (linhas), qtd_proc (SIA: PA_QTDPRO), valor_rs (SIA: PA_VALPRO; SIH: VAL_TOT; R$ nominais),
dias_perm (SIH).

Regras de honestidade:
  - o CID usado é o principal se ele é de glaucoma; senão o secundário (`cid_posicao` diz qual). Nada é inventado.
  - `tipo` é só o rótulo do CID: H400 é "suspeito" (não é doença confirmada) e fica separado.
  - cada linha do SIA é um procedimento/dispensação, não uma pessoa; SIH é uma internação. Não há paciente.
  - nome do procedimento vem do SIGTAP (tabelas de 2008, 2010, 2015, 2020 e a mais recente); código que não
    consta em nenhuma aparece como tal, sem nome presumido.

Uso:  python -m src.build_glaucoma_cubo
"""
from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from src.common.config import (COMUM_DATA_DIR, DATA_PROCESSED_DIR, DATA_RAW_DIR, FIM_JANELA_ANALITICA, SUS_DIR,
                               na_janela_analitica)
from src.common.populacao_ibge import populacao_total
from src.common.procedimentos_glaucoma import INSTRUMENTOS_CASO, PROCEDIMENTOS, procedimentos_definicao

CSV = DATA_RAW_DIR / "sus" / "sih_sia_glaucoma_detalhado.csv"
CORRECAO_IDADE = DATA_PROCESSED_DIR / "sih_idade_unidade_correcao.parquet"
SAIDA = DATA_PROCESSED_DIR / "glaucoma_cubo.parquet"
SAIDA_MUN = DATA_PROCESSED_DIR / "glaucoma_cubo_mun.parquet"  # por município de residência, sem o mês (para o mapa); na_janela marca a janela analítica
SAIDA_POP = DATA_PROCESSED_DIR / "glaucoma_pop_mun.parquet"  # população por município e ano (só onde o IBGE cobre)
PROC_PARQUET = SUS_DIR / "sia_glaucoma_procedimento.parquet"  # extrator por procedimento (plano 0007)
CID_SEM = "SEM"  # registro sem CID de glaucoma, identificado pelo procedimento
META = DATA_PROCESSED_DIR / "glaucoma_cubo_meta.json"
REGIOES = COMUM_DATA_DIR / "regioes_saude_sul.csv"
SIGTAP = DATA_RAW_DIR.parent / "bruto" / "datasus" / "SIGTAP" / "downloads"
PREFIXOS = ("H40", "H42", "Q150")

CID_ROTULO = {
    "H400": "H400 suspeito de glaucoma",
    "H401": "H401 primário de ângulo aberto",
    "H402": "H402 primário de ângulo fechado",
    "H403": "H403 secundário a trauma ocular",
    "H404": "H404 secundário a inflamação ocular",
    "H405": "H405 secundário a outros transtornos do olho",
    "H406": "H406 secundário a drogas",
    "H408": "H408 outros glaucomas",
    "H409": "H409 não especificado",
    "H40": "H40 sem subtipo (3 dígitos)",
    "Q150": "Q150 glaucoma congênito",
    "SEM": "Sem CID de glaucoma (identificado pelo procedimento)",
}


def tipo_do_cid(c: str) -> str:
    if c == "H400":
        return "Suspeito (H400)"
    if c == "H401":
        return "Ângulo aberto (H401)"
    if c == "H402":
        return "Ângulo fechado (H402)"
    if c in ("H403", "H404", "H405", "H406"):
        return "Secundário (H403–H406)"
    if c == "H408":
        return "Outros glaucomas (H408)"
    if c in ("H409", "H40"):
        return "Não especificado (H409/H40)"
    if c.startswith("H42"):
        return "Glaucoma em outra doença (H42)"
    if c == "Q150":
        return "Congênito (Q150)"
    if c == CID_SEM:
        return "Sem CID de glaucoma (procedimento)"
    return "Outro CID"


def nomes_sigtap() -> dict[str, str]:
    """Nome de cada procedimento; a tabela mais recente tem prioridade, as antigas completam o que saiu."""
    zips = sorted(SIGTAP.glob("TabelaUnificada_*.zip"))
    if not zips:
        return {}
    escolha = [zips[-1]] + [z for z in zips if z.name[16:22] in ("202001", "201501", "201001", "200801")][::-1]
    nomes: dict[str, str] = {}
    for z in escolha:
        with zipfile.ZipFile(z) as zf:
            for linha in io.TextIOWrapper(zf.open("tb_procedimento.txt"), encoding="latin-1"):
                cod = linha[:10]
                if cod.isdigit() and cod not in nomes:
                    nomes[cod] = linha[10:260].strip()
        print(f"  SIGTAP {z.name[16:22]}: {len(nomes)} procedimentos acumulados")
    return nomes


CHAVES = ["fonte", "uf", "macrorregiao", "ano", "mes", "origem_caso", "cid", "cid_posicao", "tipo", "sexo", "faixa_etaria",
          "raca_cor", "carater", "proc"]
METRICAS = dict(registros=("registros", "sum"), qtd_proc=("qtd_proc", "sum"), valor_rs=("valor_rs", "sum"), dias_perm=("dias_perm", "sum"))


def _agregar(d: pd.DataFrame, partes: list, partes_mun: list) -> None:
    d["tipo"] = d.cid.map(tipo_do_cid)
    partes.append(d.groupby(CHAVES, dropna=False, observed=True).agg(**METRICAS).reset_index())
    # o cubo municipal não tem mês: `na_janela` marca o que está até FIM_JANELA_ANALITICA (plano 0011)
    d["na_janela"] = na_janela_analitica(d.ano.astype(int), d.mes.astype(int))
    ch_mun = ["municipio"] + [c for c in CHAVES if c != "mes"] + ["na_janela"]
    partes_mun.append(d.groupby(ch_mun, dropna=False, observed=True).agg(**METRICAS).reset_index())


def ler_cid(mapa: dict, incluidos: set, partes: list, partes_mun: list) -> tuple[int, pd.Series]:
    """Registros identificados por CID (CSV do extrator). Devolve (total, registros SIA com procedimento da lista de 28 por ano)."""
    cols = ["fonte_dado", "uf", "ano", "mes", "codigo_municipio_6", "cid_principal", "cid_secundario", "sexo_desc", "faixa_etaria",
            "raca_cor_desc", "proc_rea", "pa_proc_id", "pa_qtdpro", "pa_valpro", "val_tot", "dias_perm", "car_int", "dt_inter", "dt_saida", "idade"]
    # Unidade da idade no SIH (plano 0009, tarefa 9): o extrator lê IDADE como anos, mas COD_IDADE diz dias, meses ou
    # anos acima de 100 em 607 registros de glaucoma. A tabela de correção (`conferir_idade_sih`, lida do bruto) traz a
    # faixa certa de cada um; cada chave tem de casar com exatamente um registro do CSV, senão aborta.
    if not CORRECAO_IDADE.exists():
        raise SystemExit(f"✗ {CORRECAO_IDADE} não existe: rode python -m src.conferir_idade_sih")
    cor = pd.read_parquet(CORRECAO_IDADE)
    cor["chave"] = (cor.uf + "|" + cor.ano.astype(int).astype(str) + "|" + cor.mes.astype(int).astype(str) + "|" + cor.municipio + "|" + cor.dt_inter
                    + "|" + cor.dt_saida + "|" + cor.proc_rea + "|" + cor.cid_principal + "|" + pd.to_numeric(cor.idade_bruta).astype(int).astype(str))
    if cor.chave.duplicated().any():
        raise SystemExit("✗ chave duplicada na tabela de correção da idade do SIH")
    faixa_cor = cor.set_index("chave").faixa_correta
    corrigidos = mudaram = 0
    total = 0
    com_proc = []
    for ch in pd.read_csv(CSV, sep=";", encoding="utf-8-sig", usecols=cols, dtype=str, chunksize=500_000):
        total += len(ch)
        p = ch.cid_principal.fillna("").str.strip()
        s = ch.cid_secundario.fillna("").str.strip()
        p_ok = p.str.startswith(PREFIXOS)
        s_ok = s.str.startswith(PREFIXOS)
        if (~(p_ok | s_ok)).any():
            raise SystemExit(f"✗ {int((~(p_ok | s_ok)).sum())} registros sem CID de glaucoma no CSV: extrator e filtro divergem.")
        cid = np.where(p_ok, p, s)
        proc = ch.proc_rea.fillna(ch.pa_proc_id).fillna("sem código")
        sia = ch.fonte_dado == "SIA"
        com_proc.append(ch.ano[sia & proc.isin(PROCEDIMENTOS)].astype(int).value_counts())
        d = pd.DataFrame(
            {
                "fonte": ch.fonte_dado,
                "uf": ch.uf,
                "macrorregiao": ch.codigo_municipio_6.map(mapa).fillna("fora do Sul / ignorado"),
                "ano": ch.ano.astype("int16"),
                "mes": ch.mes.astype("int8"),
                "origem_caso": np.where(sia & proc.isin(incluidos), "ambos", "cid"),
                "cid": pd.Series(cid, index=ch.index).str[:4],
                "cid_posicao": np.where(p_ok, "principal", "secundário"),
                "sexo": ch.sexo_desc.fillna("Ignorado"),
                "faixa_etaria": ch.faixa_etaria.fillna("Não informado"),
                "raca_cor": ch.raca_cor_desc.fillna("Sem informação"),
                "carater": ch.car_int.map({"01": "eletivo", "02": "urgência"}).fillna(pd.Series(np.where(ch.fonte_dado == "SIH", "outro/ignorado", "—"), index=ch.index)),
                "proc": proc,
                "registros": 1,
                "qtd_proc": pd.to_numeric(ch.pa_qtdpro, errors="coerce"),
                "valor_rs": pd.to_numeric(ch.pa_valpro, errors="coerce").fillna(pd.to_numeric(ch.val_tot, errors="coerce")),
                "dias_perm": pd.to_numeric(ch.dias_perm, errors="coerce"),
                "municipio": ch.codigo_municipio_6.fillna("ignorado"),
            }
        )
        sih = ch.fonte_dado == "SIH"
        if sih.any():
            c = ch[sih]
            chave = (c.uf + "|" + c.ano.astype(int).astype(str) + "|" + c.mes.astype(int).astype(str) + "|" + c.codigo_municipio_6.fillna("") + "|"
                     + c.dt_inter.fillna("") + "|" + c.dt_saida.fillna("") + "|" + c.proc_rea.fillna("") + "|" + c.cid_principal.fillna("") + "|"
                     + pd.to_numeric(c.idade, errors="coerce").fillna(-1).astype(int).astype(str))
            nova = chave.map(faixa_cor)
            ok = nova.notna()
            corrigidos += int(ok.sum())
            mudaram += int((nova[ok] != d.loc[ok[ok].index, "faixa_etaria"]).sum())
            d.loc[ok[ok].index, "faixa_etaria"] = nova[ok]
        _agregar(d, partes, partes_mun)
        print(f"  CID: {total:,} linhas lidas")
    if corrigidos != len(faixa_cor):
        raise SystemExit(f"✗ correção da idade do SIH: {corrigidos} registros casados, a tabela tem {len(faixa_cor)}")
    print(f"  idade do SIH: {corrigidos} registros com unidade ≠ anos corrigidos; {mudaram} mudaram de faixa etária")
    return total, pd.concat(com_proc).groupby(level=0).sum().sort_index()


def ler_procedimento(mapa: dict, incluidos: set, partes: list, partes_mun: list) -> tuple[int, dict]:
    """Registros identificados só pelo procedimento: sem CID de glaucoma, instrumento I/P/S, procedimento incluído."""
    from src.extract_sus import RACA_COR_MAP, SEXO_MAP, _faixa_etaria, _traduz

    if not PROC_PARQUET.exists():
        raise SystemExit(f"✗ {PROC_PARQUET} não existe. Rode python -m src.extract_sia_procedimento.")
    cols = ["uf", "ano", "mes", "docorig", "proc", "cid_glaucoma", "codigo_municipio_6", "sexo", "idade", "raca_cor", "pa_qtdpro", "pa_valpro"]
    t = pd.read_parquet(PROC_PARQUET, columns=cols)
    for c in ("uf", "docorig", "proc", "sexo", "raca_cor"):
        t[c] = t[c].astype(str)
    info = {
        "extraidos": len(t),
        "com_cid_glaucoma_por_ano": t[t.cid_glaucoma].ano.astype(int).value_counts().sort_index(),
        "sem_cid_consolidado": int((~t.cid_glaucoma & (t.docorig == "C")).sum()),
        "sem_cid_outros_instrumentos": int((~t.cid_glaucoma & ~t.docorig.isin(INSTRUMENTOS_CASO + ("C",))).sum()),
        "sem_cid_procedimento_excluido": int((~t.cid_glaucoma & t.docorig.isin(INSTRUMENTOS_CASO) & ~t.proc.isin(incluidos)).sum()),
    }
    t = t[~t.cid_glaucoma & t.docorig.isin(INSTRUMENTOS_CASO) & t.proc.isin(incluidos)]
    n = len(t)
    idade = pd.to_numeric(t.idade, errors="coerce")
    d = pd.DataFrame(
        {
            "fonte": "SIA",
            "uf": t.uf,
            "macrorregiao": t.codigo_municipio_6.map(mapa).fillna("fora do Sul / ignorado"),
            "ano": t.ano.astype("int16"),
            "mes": t.mes.astype("int8"),
            "origem_caso": "procedimento",
            "cid": CID_SEM,
            "cid_posicao": "—",
            "sexo": t.sexo.map(lambda c: _traduz(c, SEXO_MAP)),
            "faixa_etaria": idade.map(_faixa_etaria),
            "raca_cor": t.raca_cor.map(lambda c: _traduz(c if c not in ("", "nan", "<NA>") else None, RACA_COR_MAP)).replace("Não informado", "Sem informação"),
            "carater": "—",
            "proc": t.proc,
            "registros": 1,
            "qtd_proc": pd.to_numeric(t.pa_qtdpro, errors="coerce"),
            "valor_rs": pd.to_numeric(t.pa_valpro, errors="coerce"),
            "dias_perm": np.nan,
            "municipio": t.codigo_municipio_6.fillna("ignorado"),
        }
    )
    _agregar(d, partes, partes_mun)
    print(f"  procedimento: {n:,} registros sem CID de glaucoma entram pela definição ampliada")
    return n, info


def main() -> int:
    if not CSV.exists():
        print(f"✗ {CSV} não existe. Gere com python -m src.extract_sus.")
        return 1
    reg = pd.read_csv(REGIOES, dtype=str)
    reg["mun6"] = reg.codigo_municipio.str[:6]
    macro_rotulo = {}
    mapa = {}
    for r in reg.itertuples():
        chave = f"{r.uf}-{r.codigo_macrorregiao_saude}"
        mapa[r.mun6] = chave
        macro_rotulo[chave] = f"{r.uf} · {r.macrorregiao_saude.title()}"

    incluidos_t, provisorio = procedimentos_definicao()
    incluidos = set(incluidos_t)
    print(f"  definição por procedimento: {len(incluidos)} de {len(PROCEDIMENTOS)} procedimentos"
          + (" (PROVISÓRIA: a revisão clínica da lista ainda não foi feita)" if provisorio else ""))
    partes, partes_mun = [], []
    total_cid, cid_com_proc = ler_cid(mapa, incluidos, partes, partes_mun)
    total_proc, info = ler_procedimento(mapa, incluidos, partes, partes_mun)

    # Conferência entre fontes independentes: registros do SIA com CID de glaucoma e procedimento da lista,
    # no CSV do extrator por CID (pysus/FTP) × no extrator por procedimento (bruto). Têm de ser iguais ano a ano.
    comp = pd.concat([cid_com_proc.rename("extrator_cid"), info["com_cid_glaucoma_por_ano"].rename("extrator_proc")], axis=1).fillna(0)
    if not (comp.extrator_cid == comp.extrator_proc).all():
        print(comp[comp.extrator_cid != comp.extrator_proc])
        raise SystemExit("✗ os dois extratores divergem nos registros com CID de glaucoma e procedimento da lista.")
    print(f"  ✓ CID × procedimento conferidos ano a ano ({int(comp.extrator_cid.sum()):,} registros com os dois critérios)")

    total = total_cid + total_proc
    cubo = pd.concat(partes, ignore_index=True).groupby(CHAVES, dropna=False, observed=True).sum().reset_index()
    soma = int(cubo.registros.sum())
    if soma != total:
        raise SystemExit(f"✗ o cubo soma {soma:,} registros e as entradas têm {total:,}: agregação perdeu linhas.")
    if int(cubo[cubo.origem_caso.isin(["cid", "ambos"])].registros.sum()) != total_cid:
        raise SystemExit("✗ filtrar origem_caso ∈ {cid, ambos} não reproduz o CSV do extrator por CID.")
    for c in CHAVES:
        if c not in ("ano", "mes"):
            cubo[c] = cubo[c].astype("category")
    for c in ("registros", "qtd_proc", "valor_rs", "dias_perm"):
        cubo[c] = cubo[c].astype("float64")
    cubo.to_parquet(SAIDA, index=False)

    chaves_mun = ["municipio"] + [c for c in CHAVES if c != "mes"] + ["na_janela"]
    cubo_mun = pd.concat(partes_mun, ignore_index=True).groupby(chaves_mun, dropna=False, observed=True).sum().reset_index()
    soma_mun = int(cubo_mun.registros.sum())
    if soma_mun != total:
        raise SystemExit(f"✗ o cubo municipal soma {soma_mun:,} registros e as entradas têm {total:,}.")
    # Conferência da marca de janela contra o cubo com mês (independente da marca): fora da janela, por fonte e ano.
    fora_mes = cubo[~na_janela_analitica(cubo.ano.astype(int), cubo.mes.astype(int))].groupby(["fonte", "ano"], observed=True).registros.sum()
    cubo_mun["na_janela"] = cubo_mun.na_janela.astype(bool)
    fora_mun = cubo_mun[~cubo_mun.na_janela].groupby(["fonte", "ano"], observed=True).registros.sum()
    d_mes = {(str(f), int(a)): float(v) for (f, a), v in fora_mes.items() if v > 0}
    d_mun = {(str(f), int(a)): float(v) for (f, a), v in fora_mun.items() if v > 0}
    if d_mes != d_mun:
        raise SystemExit(f"✗ a marca na_janela do cubo municipal não bate com o cubo com mês: {d_mes} × {d_mun}")
    print(f"  ✓ fora da janela analítica (depois de {FIM_JANELA_ANALITICA[0]}-{FIM_JANELA_ANALITICA[1]:02d}): "
          f"{int(fora_mun.sum()):,} registros {d_mun}, iguais no cubo com mês e no municipal")
    for c in chaves_mun:
        if c not in ("ano", "na_janela"):
            cubo_mun[c] = cubo_mun[c].astype("category")
    for c in ("registros", "qtd_proc", "valor_rs", "dias_perm"):
        cubo_mun[c] = cubo_mun[c].astype("float64")
    cubo_mun.to_parquet(SAIDA_MUN, index=False)
    print(f"✓ {SAIDA_MUN} ({len(cubo_mun):,} linhas; soma = entradas)")

    # População por município e ano (IBGE; 2023 interpolado entre 2022 e 2024, `comum/populacao_ibge.py`).
    # 2026 e valores ausentes ficam de fora: nunca são preenchidos aqui.
    ibge = populacao_total()
    pop = pd.DataFrame({
        "municipio": ibge.municipio,
        "ano": ibge.ano.astype("int16"),
        "populacao_estimada": ibge.populacao_estimada.astype("float64"),
        "origem": ibge.origem,
    }).sort_values(["municipio", "ano"], ignore_index=True)
    pop.to_parquet(SAIDA_POP, index=False)
    print(f"✓ {SAIDA_POP} ({len(pop):,} pares município-ano; anos {pop.ano.min()}–{pop.ano.max()}, "
          f"ausentes: {sorted(set(range(2010, 2027)) - set(pop.ano.unique()))}; 2023 interpolado)")

    nomes = nomes_sigtap()
    procs = sorted(set(cubo.proc.astype(str)) | set(PROCEDIMENTOS))
    cids = sorted(set(cubo.cid.astype(str)))
    meta = {
        "gerado_de": [str(CSV), str(PROC_PARQUET)],
        "linhas_csv": total_cid,
        "registros_procedimento": total_proc,
        "linhas_cubo": len(cubo),
        "fim_janela_analitica": f"{FIM_JANELA_ANALITICA[0]}-{FIM_JANELA_ANALITICA[1]:02d}",
        "cid_rotulo": {c: CID_ROTULO.get(c, c) for c in cids},
        "macro_rotulo": macro_rotulo,
        "proc_nome": {p: nomes.get(p, "(código fora das tabelas SIGTAP consultadas)") for p in procs},
        "definicao_caso": {
            "procedimentos_lista": list(PROCEDIMENTOS),
            "procedimentos_incluidos": sorted(incluidos),
            "provisoria": provisorio,
            "instrumentos": list(INSTRUMENTOS_CASO),
            "fora_consolidado_sem_cid": info["sem_cid_consolidado"],
            "fora_outros_instrumentos_sem_cid": info["sem_cid_outros_instrumentos"],
            "fora_procedimento_excluido_sem_cid": info["sem_cid_procedimento_excluido"],
        },
    }
    META.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    sem_nome = sum(1 for p in procs if p not in nomes)
    print(f"✓ {SAIDA} ({len(cubo):,} linhas; {total_cid:,} por CID + {total_proc:,} só por procedimento = {total:,}); "
          f"{len(procs)} procedimentos, {sem_nome} sem nome no SIGTAP")
    print(f"  fora da definição (sem CID): BPA consolidado {info['sem_cid_consolidado']:,}; outros instrumentos "
          f"{info['sem_cid_outros_instrumentos']:,}; procedimento excluído {info['sem_cid_procedimento_excluido']:,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
