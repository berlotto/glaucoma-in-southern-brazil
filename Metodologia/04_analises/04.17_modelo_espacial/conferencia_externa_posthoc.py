"""POST HOC (plano 0013, tarefa 6): conferência externa das contagens suspeitas apontadas pelo parecer estatístico.

1. RS, 2015–2018: quantidade apresentada no TabNet do SIA (por local de atendimento, mês de processamento) dos 24
   procedimentos 03.03.05 e 06.04 da lista do plano 0007 × soma de `pa_qtdpro` da extração por procedimento, pela UF do
   arquivo, nos mesmos procedimentos e meses. O salto de 2016 para 2017 está no SIA publicado?
2. PR · Macrorregional Norte, 2021–2024: o mesmo para a macrorregião de atendimento (TabNet filtrado por "4105
   Macrorregional Norte"; extração pelo município do estabelecimento). Mais: arquivos PA do PR no manifesto do bruto
   (partes, versões, republicação) e APAC-mês de residentes da macrorregião por município do estabelecimento.

Critério fixado antes (planos/0013/000_especificacao.md): a extração reproduz o TabNet se a razão mensal ficar em
[0,98, 1,02] em todos os meses. Fora disso: investigar; se for erro de extração, código 1 (para).

As respostas do TabNet ficam em `bruto/tabnet/` com manifesto (`--baixar`, uma vez). Saídas em `saida_posthoc/t6_*.csv`.
Uso: python -m src.analises.conferencia_externa_posthoc [--baixar]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

import pandas as pd

from src.bruto.comum import BRUTO_DIR, Manifesto, agora, sha256, somente_leitura
from src.common import taxas_glaucoma as T
from src.common.pacientes_apac import ARQUIVO
from src.common.procedimentos_glaucoma import procedimentos_definicao

AQUI = Path(__file__).resolve().parent
SAI = AQUI / "saida_posthoc"
TABNET = BRUTO_DIR / "tabnet"
PROCS = ['0303050012', '0303050039', '0303050047', '0303050055', '0303050063', '0303050071', '0303050080', '0303050098',
         '0303050101', '0303050110', '0303050152', '0303050160', '0303050179', '0303050187', '0303050195', '0303050209',
         '0604650019', '0604650027', '0604650035', '0604660014', '0604660022', '0604670010', '0604730012', '0604740018']
CONSULTAS = {
    "sia_qa_rs_2015_2018_glaucoma.html": ("RS", [2015, 2016, 2017, 2018], None),
    "sia_qa_pr_macro4105_2021_2024_glaucoma.html": ("PR", [2021, 2022, 2023, 2024], ("SMacrorregião_de_Saúde", "4105 MACRORREGIONAL NORTE")),
}
MES = {"Janeiro": 1, "Fevereiro": 2, "Mar&ccedil;o": 3, "Abril": 4, "Maio": 5, "Junho": 6, "Julho": 7, "Agosto": 8,
       "Setembro": 9, "Outubro": 10, "Novembro": 11, "Dezembro": 12}


def baixar() -> None:
    man = Manifesto(TABNET)
    TABNET.mkdir(parents=True, exist_ok=True)
    for arq, (uf, anos, filtro) in CONSULTAS.items():
        if arq in man.estado:
            print(f"  {arq} já está no bruto")
            continue
        form = urllib.request.urlopen(f"http://tabnet.datasus.gov.br/cgi/deftohtm.exe?sia/cnv/qa{uf}.def", timeout=180).read().decode("latin-1")
        nomes = re.findall(r'NAME="(S[^"]+)"', form)
        sel = form[form.index('NAME="SProcedimento"'):]
        sel = sel[:sel.index("</SELECT>")]
        mp = {c: v for v, c in re.findall(r'VALUE="(\d+)">(\d{10})', sel) if c in PROCS}
        if len(mp) != len(PROCS):
            raise SystemExit(f"✗ {uf}: {len(mp)} de {len(PROCS)} procedimentos no formulário do TabNet")
        fval = None
        if filtro:
            s2 = form[form.index(f'NAME="{filtro[0]}"'):]
            s2 = s2[:s2.index("</SELECT>")]
            fval = [v for v, n in re.findall(r'VALUE="([^"]+)">([^<\n]+)', s2) if n.strip() == filtro[1]]
        campos = [("Linha", "Ano/mês_processamento"), ("Coluna", "--Não-Ativa--"), ("Incremento", "Qtd.apresentada")]
        campos += [("Arquivos", f"qa{uf.lower()}{a % 100:02d}{m:02d}.dbf") for a in anos for m in range(1, 13)]
        for n in nomes:
            if n == "SProcedimento":
                campos += [(n, v) for v in mp.values()]
            elif filtro and n == filtro[0]:
                campos += [(n, v) for v in fval]
            else:
                campos.append((n, "TODAS_AS_CATEGORIAS__"))
        campos += [("formato", "table"), ("mostre", "Mostra")]
        resp = urllib.request.urlopen(urllib.request.Request(f"http://tabnet.datasus.gov.br/cgi/tabcgi.exe?sia/cnv/qa{uf}.def",
                                                             data=urllib.parse.urlencode(campos, encoding="latin-1").encode()), timeout=600).read()
        destino = TABNET / arq
        destino.write_bytes(resp)
        somente_leitura(destino)
        man.registrar({"caminho": arq, "arquivo": arq, "url": f"http://tabnet.datasus.gov.br/cgi/tabcgi.exe?sia/cnv/qa{uf}.def", "tipo": "tabnet_html",
                       "consulta": f"SIA por local de atendimento, {uf}; Linha=Ano/mês processamento; Incremento=Qtd.apresentada; "
                                   f"procedimentos={','.join(PROCS)}; anos={anos}; filtro={filtro}",
                       "tamanho": destino.stat().st_size, "sha256": sha256(destino), "baixado_em": agora(), "versao": 1})
        print(f"  ✓ {destino}")


def serie(arq: str) -> pd.Series:
    man = Manifesto(TABNET)
    if arq not in man.estado or sha256(TABNET / arq) != man.estado[arq]["sha256"]:
        raise SystemExit(f"✗ {arq} ausente no bruto ou com SHA-256 diferente (rode com --baixar)")
    s = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", (TABNET / arq).read_text(encoding="latin-1")))
    out = {(int(a), MES[n]): (0 if v == "-" else int(v.replace(".", ""))) for n, a, v in
           re.findall(r"(Janeiro|Fevereiro|Mar&ccedil;o|Abril|Maio|Junho|Julho|Agosto|Setembro|Outubro|Novembro|Dezembro)/(\d{4}) ([\d\.\-]+)", s)}
    return pd.Series(out, name="tabnet_qtd_apresentada")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baixar", action="store_true")
    a = ap.parse_args(argv)
    if a.baixar:
        baixar()
    SAI.mkdir(exist_ok=True)
    d = pd.read_parquet(ARQUIVO, columns=["proc", "docorig", "autoriz", "uf", "ano", "mes", "pa_qtdpro", "mun_estab", "codigo_municipio_6"])
    d["ano"] = d.ano.astype(int)
    d["mes"] = d.mes.astype(int)
    d["qtd"] = pd.to_numeric(d.pa_qtdpro, errors="coerce")
    ter = T.territorio().set_index("municipio")
    d["macro_estab"] = d.mun_estab.astype(str).str[:6].map(ter.macrorregiao)
    g = d[d.proc.isin(PROCS)]
    conf, codigo = [], 0
    comps = {
        "RS 2015–2018 (UF do arquivo)": ("sia_qa_rs_2015_2018_glaucoma.html", g[(g.uf == "RS") & g.ano.between(2015, 2018)]),
        "PR · Macrorregional Norte 2021–2024 (município do estabelecimento)": ("sia_qa_pr_macro4105_2021_2024_glaucoma.html",
                                                                              g[(g.uf == "PR") & (g.macro_estab == "PR-4105") & g.ano.between(2021, 2024)]),
    }
    tabs = []
    for nome, (arq, x) in comps.items():
        tb = serie(arq)
        ex = x.groupby(["ano", "mes"]).qtd.sum().rename("extracao_qtd_apresentada")
        t = pd.concat([tb, ex], axis=1)
        t.index = t.index.set_names(["ano", "mes"])
        t["razao"] = t.extracao_qtd_apresentada / t.tabnet_qtd_apresentada
        t = t.reset_index().assign(comparacao=nome)
        tabs.append(t)
        ok = bool(len(t) == 48 and t.razao.between(0.98, 1.02).all())
        conf.append({"conferencia": f"{nome}: razão extração ÷ TabNet em [0,98, 1,02] nos 48 meses", "meses": len(t),
                     "razao_min": t.razao.min(), "razao_max": t.razao.max(), "passou": ok})
        if not ok:
            codigo = 1
    pd.concat(tabs).to_csv(SAI / "t6_tabnet_mensal.csv", index=False)
    pd.concat(tabs).groupby(["comparacao", "ano"])[["tabnet_qtd_apresentada", "extracao_qtd_apresentada"]].sum().reset_index().to_csv(SAI / "t6_tabnet_anual.csv", index=False)
    # bruto: arquivos PA do PR 2021–2024
    linhas = defaultdict(list)
    with open(BRUTO_DIR / "datasus" / "manifest.jsonl", encoding="utf-8") as f:
        for l in f:
            r = json.loads(l)
            m = re.search(r"SIASUS/200801_/Dados/PAPR(\d\d)(\d\d)([a-z]?)\.dbc$", r["caminho"])
            if m and 2021 <= 2000 + int(m.group(1)) <= 2024:
                linhas[(2000 + int(m.group(1)), int(m.group(2)))].append(r)
    br = pd.DataFrame([{"ano": k[0], "mes": k[1], "partes": len({r["caminho"] for r in v}), "linhas_manifesto": len(v),
                        "versao_max": max(r.get("versao", 1) for r in v), "registros_dbf": sum(r["registros_dbf"] for r in v)} for k, v in sorted(linhas.items())])
    br.to_csv(SAI / "t6_bruto_pa_pr_2021_2024.csv", index=False)
    conf.append({"conferencia": "PA do PR 2021–2024 no bruto: 48 competências, uma parte cada, sem republicação", "meses": len(br),
                 "razao_min": None, "razao_max": None, "passou": bool(len(br) == 48 and (br.partes == 1).all() and (br.versao_max == 1).all() and (br.linhas_manifesto == 1).all())})
    incl, _ = procedimentos_definicao()
    ap_ = d[(d.uf == "PR") & d.docorig.isin(["P", "S"]) & d.proc.isin(list(incl)) & d.ano.between(2021, 2024)]
    ap_ = ap_[ap_.codigo_municipio_6.astype(str).str[:6].map(ter.macrorregiao) == "PR-4105"].drop_duplicates(["autoriz", "ano", "mes"])
    mu = ap_.groupby([ap_.mun_estab.astype(str).str[:6].rename("municipio_estabelecimento"), "ano"]).size().unstack("ano").fillna(0).astype(int)
    mu.sort_values(2021, ascending=False).to_csv(SAI / "t6_pr_norte_apac_mes_por_municipio_estab.csv")
    conf = pd.DataFrame(conf)
    conf.to_csv(SAI / "t6_conferencias.csv", index=False)
    print(conf.to_string(index=False))
    print(mu.sort_values(2021, ascending=False).head(6).to_string())
    return codigo


if __name__ == "__main__":
    sys.exit(main())
