"""Procedimentos SIGTAP específicos do cuidado do glaucoma: a lista e a definição de caso (plano 0007).

`PROCEDIMENTOS` são os 28 procedimentos usados em 04.02 (`cobertura_cid_sia.py`) para medir a cobertura do CID:
"GLAUCOMA" no nome SIGTAP, ou colírio oftálmico do subgrupo 06.04 presente nos registros com CID de glaucoma.
A lista foi congelada aqui em 2026-12-03 para que o extrator (etapa 01) não dependa mais do cubo. É o
universo **extraído**, não a definição de caso: quais deles definem um caso de glaucoma é decisão clínica,
registrada na coluna `decisao` de `00_planejamento/planos/0007/lista_procedimentos_glaucoma.csv`.

Enquanto a revisão não acontece, `procedimentos_definicao()` inclui todos os que não estão marcados como
`excluir` e avisa que a definição é provisória.

Instrumentos (`PA_DOCORIG`) que entram na definição por procedimento: I (BPA individualizado), P e S (APAC
principal e secundária). O BPA consolidado (C) fica fora por decisão do plano 0007: não tem município de
residência nem paciente, então o registro não pode ser atribuído a uma macrorregião nem deduplicado.
"""
from __future__ import annotations

import csv

from src.common.config import PLANOS_DIR

PROCEDIMENTOS: tuple[str, ...] = (
    "0211060208", "0301010102", "0303050012", "0303050039", "0303050047", "0303050055", "0303050063",
    "0303050071", "0303050080", "0303050098", "0303050101", "0303050110", "0303050152", "0303050160",
    "0303050179", "0303050187", "0303050195", "0303050209", "0405050135", "0405050356", "0604650019",
    "0604650027", "0604650035", "0604660014", "0604660022", "0604670010", "0604730012", "0604740018",
)
INSTRUMENTOS_CASO: tuple[str, ...] = ("I", "P", "S")
LISTA_REVISAO = PLANOS_DIR / "0007" / "lista_procedimentos_glaucoma.csv"
PREFIXOS_CID = ("H40", "H42", "Q150")


def decisoes() -> dict[str, str]:
    """Código → decisão clínica ('incluir', 'excluir', 'duvida' ou '' se ainda não revisado)."""
    if not LISTA_REVISAO.exists():
        return {p: "" for p in PROCEDIMENTOS}
    with open(LISTA_REVISAO, encoding="utf-8-sig", newline="") as f:
        d = {r["codigo"]: (r.get("decisao") or "").strip().lower() for r in csv.DictReader(f, delimiter=";")}
    faltam = set(PROCEDIMENTOS) - set(d)
    if faltam:
        raise SystemExit(f"✗ {LISTA_REVISAO.name} sem os procedimentos {sorted(faltam)}")
    return d


def procedimentos_definicao() -> tuple[tuple[str, ...], bool]:
    """(procedimentos que definem caso, provisório?). Provisório = algum ainda sem decisão ou em dúvida."""
    d = decisoes()
    incluidos = tuple(p for p in PROCEDIMENTOS if d.get(p, "") != "excluir")
    provisorio = any(d.get(p, "") in ("", "duvida") for p in PROCEDIMENTOS)
    return incluidos, provisorio
