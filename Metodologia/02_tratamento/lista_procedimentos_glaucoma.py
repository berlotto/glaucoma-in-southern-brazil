"""Lista dos 28 procedimentos de glaucoma para revisão clínica (plano 0007, tarefa 1).

Gera `00_planejamento/planos/0007/lista_procedimentos_glaucoma.csv` (separador ";", UTF-8 com BOM), uma linha
por procedimento de `comum/procedimentos_glaucoma.py`, com o que o revisor precisa para decidir se o
procedimento, sozinho, define um caso de glaucoma:

  - código, nome, grupo e subgrupo SIGTAP (tabela unificada mais recente do bruto);
  - instrumentos de registro permitidos pela SIGTAP (BPA-C, BPA-I, APAC…);
  - CIDs compatíveis na SIGTAP (`rl_procedimento_cid`): quantos, quantos são de glaucoma (H40/H42/Q150) e
    quais não são — se a SIGTAP só aceita CID de glaucoma, o procedimento é de glaucoma por regra de faturamento;
  - registros 2010-01 até o fim da janela analítica (`FIM_JANELA_ANALITICA`, 2026-08) por UF (todos os instrumentos), e quantos no BPA consolidado (fora da definição);
  - entre os registros em BPA-I e APAC: % com CID de glaucoma, % com outro CID preenchido (sinal de uso fora do
    glaucoma) e % sem CID, no total e por UF; os outros CIDs mais frequentes.

Colunas `decisao` (incluir / excluir / duvida) e `justificativa` ficam **vazias** para o revisor. Se o CSV já
existir, as decisões e justificativas preenchidas são preservadas: o script nunca apaga uma decisão.

Entrada: `raw/sus/sia_glaucoma_procedimento.parquet` (extrator por procedimento) e SIGTAP do bruto.
Uso: python -m src.lista_procedimentos_glaucoma
"""
from __future__ import annotations

import io
import sys
import zipfile

import pandas as pd

from src.common.config import DATA_ROOT_DIR, SUS_DIR, na_janela_analitica
from src.common.procedimentos_glaucoma import INSTRUMENTOS_CASO, LISTA_REVISAO, PREFIXOS_CID, PROCEDIMENTOS

SIGTAP = DATA_ROOT_DIR / "bruto" / "datasus" / "SIGTAP" / "downloads"
PROC = SUS_DIR / "sia_glaucoma_procedimento.parquet"
UFS = ("RS", "SC", "PR")


def _ler(zf, nome, campos):
    linhas = io.TextIOWrapper(zf.open(nome), encoding="latin-1").read().splitlines()
    return pd.DataFrame([{c: l[a:b].strip() for c, (a, b) in campos.items()} for l in linhas if l.strip()])


def sigtap() -> tuple[pd.DataFrame, str]:
    z = sorted(SIGTAP.glob("TabelaUnificada_*.zip"))[-1]
    with zipfile.ZipFile(z) as zf:
        proc = _ler(zf, "tb_procedimento.txt", {"codigo": (0, 10), "nome": (10, 260)})
        grupo = _ler(zf, "tb_grupo.txt", {"g": (0, 2), "grupo": (2, 102)})
        sub = _ler(zf, "tb_sub_grupo.txt", {"g": (0, 2), "s": (2, 4), "subgrupo": (4, 104)})
        cid = _ler(zf, "rl_procedimento_cid.txt", {"codigo": (0, 10), "cid": (10, 14)})
        reg = _ler(zf, "rl_procedimento_registro.txt", {"codigo": (0, 10), "r": (10, 12)})
        nreg = _ler(zf, "tb_registro.txt", {"r": (0, 2), "instr": (2, 52)})
    proc = proc[proc.codigo.isin(PROCEDIMENTOS)].copy()
    proc["g"], proc["s"] = proc.codigo.str[:2], proc.codigo.str[2:4]
    proc = proc.merge(grupo, on="g", how="left").merge(sub, on=["g", "s"], how="left")
    proc["grupo"] = proc.g + " " + proc.grupo.str.title()
    proc["subgrupo"] = proc.g + "." + proc.s + " " + proc.subgrupo.str.title()
    reg = reg.merge(nreg, on="r", how="left")
    instr = reg[reg.codigo.isin(PROCEDIMENTOS)].groupby("codigo").instr.apply(lambda x: ", ".join(sorted(set(x))))
    cid = cid[cid.codigo.isin(PROCEDIMENTOS)]
    cid["glauc"] = cid.cid.str.startswith(PREFIXOS_CID)
    cc = cid.groupby("codigo").agg(cids_compativeis_sigtap=("cid", "size"), cids_compativeis_glaucoma=("glauc", "sum"),
                                   cids_compativeis_outros=("cid", lambda x: ", ".join(sorted(c for c in x if not c.startswith(PREFIXOS_CID)))))
    proc = proc.set_index("codigo")[["nome", "grupo", "subgrupo"]].join(instr.rename("instrumentos_sigtap")).join(cc)
    return proc, z.name[16:22]


COLUNAS = ["uf", "ano", "mes", "docorig", "proc", "cid_principal", "cid_glaucoma", "cid_preenchido"]


def ler(caminho) -> pd.DataFrame:
    """Lê o arquivo de procedimentos com as colunas usadas, todas as competências (o recorte é de quem chama)."""
    t = pd.read_parquet(caminho, columns=COLUNAS)
    t["proc"] = t.proc.astype(str)
    t["mes"] = t.mes.astype(int)
    return t


def agregar(t: pd.DataFrame, s: pd.DataFrame, versao: str, faltam: set) -> pd.DataFrame:
    """Colunas de contagem e porcentagem da lista, para o recorte de registros `t` (uma linha por procedimento)."""
    t["uf"] = t.uf.astype(str)
    t["docorig"] = t.docorig.astype(str)
    out = pd.DataFrame(index=pd.Index(PROCEDIMENTOS, name="codigo"))
    out = out.join(s)
    if faltam:
        out.loc[sorted(faltam), "nome"] = out.loc[sorted(faltam), "nome"].fillna("(fora da SIGTAP " + versao + ")")
    g = t.groupby("proc")
    out["primeiro_ano"] = g.ano.min()
    out["ultimo_ano"] = g.ano.max()
    for uf in UFS:
        out[f"registros_{uf}"] = t[t.uf == uf].groupby("proc").size()
    out["registros_total"] = g.size()
    out["registros_bpa_consolidado"] = t[t.docorig == "C"].groupby("proc").size()
    caso = t[t.docorig.isin(INSTRUMENTOS_CASO)]
    gc_ = caso.groupby("proc")
    out["registros_bpa_i_apac"] = gc_.size()
    out["pct_cid_glaucoma"] = 100 * gc_.cid_glaucoma.mean()
    outro = caso.cid_preenchido & ~caso.cid_glaucoma
    out["pct_outro_cid"] = 100 * outro.groupby(caso.proc).mean()
    out["pct_sem_cid"] = 100 * (~caso.cid_preenchido & ~caso.cid_glaucoma).groupby(caso.proc).mean()
    for uf in UFS:
        cu = caso[caso.uf == uf]
        out[f"pct_cid_glaucoma_{uf}"] = 100 * cu.groupby("proc").cid_glaucoma.mean()
    top = caso[outro].groupby("proc").cid_principal.agg(lambda x: ", ".join(f"{c} ({n})" for c, n in x.value_counts().head(4).items()))
    out["outros_cids_mais_frequentes"] = top
    for c in [c for c in out.columns if c.startswith("registros_")]:
        out[c] = out[c].fillna(0).astype(int)
    for c in [c for c in out.columns if c.startswith("pct_")]:
        out[c] = out[c].round(1)
    return out


def main() -> int:
    if not PROC.exists():
        raise SystemExit(f"✗ {PROC} não existe. Rode python -m src.extract_sia_procedimento.")
    s, versao = sigtap()
    faltam = set(PROCEDIMENTOS) - set(s.index)
    t = ler(PROC)
    # plano 0018: só a janela analítica. Desde o plano 0016 o arquivo traz o SIA de 2026-09, fora da janela.
    t = t[na_janela_analitica(t.ano, t.mes)]
    out = agregar(t, s, versao, faltam)
    out["decisao"] = ""
    out["justificativa"] = ""
    if LISTA_REVISAO.exists():
        antes = pd.read_csv(LISTA_REVISAO, sep=";", dtype=str, encoding="utf-8-sig").set_index("codigo")
        for c in ("decisao", "justificativa"):
            if c in antes:
                out[c] = antes[c].reindex(out.index).fillna("")
        print(f"  decisões preservadas: {int((out.decisao != '').sum())}")
    LISTA_REVISAO.parent.mkdir(parents=True, exist_ok=True)
    out.reset_index().to_csv(LISTA_REVISAO, sep=";", index=False, encoding="utf-8-sig", decimal=",")
    print(f"✓ {LISTA_REVISAO} ({len(out)} procedimentos; SIGTAP {versao}; {int(out.registros_total.sum()):,} registros)")
    print(out[["nome", "registros_total", "registros_bpa_consolidado", "pct_cid_glaucoma", "pct_outro_cid", "pct_sem_cid", "cids_compativeis_sigtap",
               "cids_compativeis_glaucoma"]].to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
