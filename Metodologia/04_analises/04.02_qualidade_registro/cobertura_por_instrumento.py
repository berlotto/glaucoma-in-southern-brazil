"""Tabela 5 da dissertação: cobertura do diagnóstico por instrumento do SIA, um valor de `PA_DOCORIG` por linha
(plano 0009, tarefa 8).

Fonte: a varredura completa da 04.02 (`processed/sia_cobertura_cid.parquet`: todos os registros dos arquivos PA de
RS, SC e PR, 2010-01 a 2026-08). Mesma regra de "com diagnóstico" da tab2: `PA_CIDPRI` não vazio e não só zeros.

Coluna nova `campo_diagnostico_no_instrumento`, para separar 0% por construção de 0% por falta de preenchimento:
  - C (BPA consolidado): não — o instrumento não registra paciente nem diagnóstico;
  - I, P, S: sim;
  - A: sim (registros com CID preenchido existem);
  - B: o `PA_CIDPRI` vem sempre "0000"; nos dois arquivos inspecionados (SC 2014-06 e 2024-06) o CID da RAAS
    psicossocial aparece em `PA_CIDCAS` (preenchido em 14% e 27% dos registros B). Fica "não no PA_CIDPRI".
Nomes de A e B: identificados pelos procedimentos que carregam nesses dois arquivos (A: 03.01.05, atenção
domiciliar, só 2012–2016; B: 03.01.08, atenção psicossocial) — RAAS (Registro das Ações Ambulatoriais de Saúde).

Conferências (podem falhar; sai com código 1):
  1. soma das participações = 100%;
  2. total de registros = soma de `registros_dbf` dos arquivos PA vigentes de RS/SC/PR 2010-01 a 2026-08 no
     manifesto do bruto (referência independente da varredura) = 1.273.001.287 (o número citado na dissertação).
Saída: tab5_cobertura_por_instrumento.csv. Uso: python -m src.analises.cobertura_por_instrumento
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from src.common.config import DATA_PROCESSED_DIR, na_janela_analitica

AQUI = Path(__file__).resolve().parent
VARREDURA = DATA_PROCESSED_DIR / "sia_cobertura_cid.parquet"
TOTAL_CITADO = 1_277_185_843  # plano 0016: SIA republicado (era 1.273.001.287 até a v11.3)
NOMES = {
    "C": ("BPA consolidado", "não"),
    "I": ("BPA individualizado", "sim"),
    "P": ("APAC – procedimento principal", "sim"),
    "S": ("APAC – procedimento secundário", "sim"),
    "A": ("RAAS – atenção domiciliar (03.01.05; só 2012–2016)", "sim"),
    "B": ("RAAS – atenção psicossocial (03.01.08)", "não no PA_CIDPRI (CID em PA_CIDCAS)"),
}


def main() -> int:
    from src.sus_glaucoma_csv import listar
    d = pd.read_parquet(VARREDURA, columns=["docorig", "cid_preenchido", "registros", "ano", "mes"])
    d = d[na_janela_analitica(d.ano.astype(int), d.mes.astype(int))]  # janela analítica (plano 0011; a varredura lê também 2026-09)
    g = d.groupby("docorig").registros.sum()
    com = d[d.cid_preenchido].groupby("docorig").registros.sum().reindex(g.index, fill_value=0)
    t = pd.DataFrame({
        "pa_docorig": g.index,
        "instrumento": [NOMES.get(k, ("desconhecido", "?"))[0] for k in g.index],
        "registros": g.values,
        "pct_registros_sia": 100 * g.values / g.sum(),
        "pct_com_diagnostico": 100 * com.values / g.values,
        "campo_diagnostico_no_instrumento": [NOMES.get(k, ("", "?"))[1] for k in g.index],
    }).sort_values("registros", ascending=False)
    ref = sum(int(esp) for (_s, _t, uf, ano, mes, _l, _p, esp) in listar(["PA"], list(range(2010, 2027)))
              if uf in ("RS", "SC", "PR") and (ano < 2026 or mes <= 8))
    conf = [
        ("soma das participações = 100%", abs(t.pct_registros_sia.sum() - 100) < 1e-9, f"{t.pct_registros_sia.sum():.12f}"),
        ("total = registros_dbf do manifesto do bruto", int(t.registros.sum()) == ref, f"{int(t.registros.sum()):,} × {ref:,}"),
        (f"total = {TOTAL_CITADO:,} (citado)".replace(",", "."), int(t.registros.sum()) == TOTAL_CITADO, f"{int(t.registros.sum()):,}"),
        ("todo instrumento com nome", (t.instrumento != "desconhecido").all(), ", ".join(t.pa_docorig)),
    ]
    for nome, ok, det in conf:
        print("✓" if ok else "✗", nome, det)
    if not all(ok for _, ok, _ in conf):
        return 1
    t.round(4).to_csv(AQUI / "tab5_cobertura_por_instrumento.csv", sep=";", decimal=",", index=False)
    print(t.round(2).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
