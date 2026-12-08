"""Auditoria e inventário de todo o bruto (plano 0004, passo 9). Só leitura sobre as fontes.

Para cada fonte (`bruto/<fonte>/` com `manifest.jsonl`), confere:
  1. todo arquivo registrado no manifesto (todas as linhas, inclusive versões antigas) existe, tem o
     `tamanho` registrado e está marcado como somente leitura;
  2. nenhum arquivo no disco ficou fora do manifesto (órfão) e não sobrou `.part` de download
     interrompido. Exceções conhecidas, que são metadados e não dados: `manifest.jsonl`, `.trava`
     e `_catalogo/` (foto do catálogo do WOUDC usada para montar a lista);
  3. SHA-256: por padrão, uma amostra fixa (semente 42) de até `--amostra` arquivos por fonte;
     com `--sha`, todos (centenas de GB: horas).
Fonte com `.trava` está sendo baixada: é auditada, mas `.part` e arquivos novos ainda sem
registro nela são esperados, então o resultado dela sai como provisório e não reprova a auditoria.

Saída: tabela por fonte e grupo no terminal, e em `bruto/_auditoria/<data>/` um `inventario.csv`
(um arquivo por linha: fonte, caminho, arquivo, versão, tamanho, SHA, baixado_em, estado) e um
`resumo.md`. Código de saída 1 se houver qualquer problema em fonte não travada.

Uso:
    python -m src.bruto.auditoria
    python -m src.bruto.auditoria --sha
    python -m src.bruto.auditoria --fonte datasus nasa --amostra 500
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import stat
from collections import defaultdict
from datetime import date
from pathlib import Path

from src.bruto.comum import BRUTO_DIR, agora, sha256

METADADOS = {"manifest.jsonl", ".trava"}
PASTAS_METADADOS = ("_catalogo/",)
CAMPOS_GRUPO = ("colecao", "sistema", "categoria", "tipo")


def _linhas(manifesto: Path) -> list[dict]:
    out = []
    with open(manifesto, encoding="utf-8") as f:
        for n, linha in enumerate(f, 1):
            if linha.strip():
                try:
                    out.append(json.loads(linha))
                except json.JSONDecodeError:
                    print(f"  ⚠️ {manifesto}: linha {n} ilegível")
    return out


def _grupo(fonte: str, r: dict) -> str:
    if fonte == "temis" and "serie" in r:
        return f"{r['serie']}/{r['produto']}"
    for c in CAMPOS_GRUPO:
        if r.get(c):
            return str(r[c])
    partes = [p for p in r["caminho"].split("/") if not p.startswith("_")]
    return partes[0] if len(partes) > 1 else "(raiz)"


def auditar(fonte: str, amostra: int, sha_tudo: bool) -> tuple[dict, list[dict]]:
    pasta = BRUTO_DIR / fonte
    travada = (pasta / ".trava").exists()
    linhas = _linhas(pasta / "manifest.jsonl") if (pasta / "manifest.jsonl").exists() else []
    atual = {r["caminho"]: r for r in linhas}            # estado = última linha por caminho
    registrados: dict[str, dict] = {}
    for r in linhas:                                      # todos os arquivos já registrados
        registrados[r["arquivo"]] = r

    problemas: list[str] = []
    inventario: list[dict] = []
    for arq, r in registrados.items():
        p = pasta / arq
        if not p.exists():
            estado = "SUMIU"
        elif p.stat().st_size != r["tamanho"]:
            estado = f"TAMANHO {p.stat().st_size} != {r['tamanho']}"
        elif p.stat().st_mode & stat.S_IWRITE:
            estado = "GRAVAVEL"
        else:
            estado = "ok"
        if estado != "ok":
            problemas.append(f"{estado}: {arq}")
        inventario.append({"fonte": fonte, "grupo": _grupo(fonte, r), "caminho": r["caminho"], "arquivo": arq,
                           "versao": r.get("versao", 1), "vigente": atual[r["caminho"]]["arquivo"] == arq,
                           "tamanho": r["tamanho"], "sha256": r["sha256"], "baixado_em": r.get("baixado_em", ""),
                           "url": r.get("url", ""), "estado": estado})

    orfaos, partes = [], []
    for raiz, dirs, nomes in os.walk(pasta):
        for n in nomes:
            rel = Path(raiz, n).relative_to(pasta).as_posix()
            if rel in METADADOS or rel.startswith(PASTAS_METADADOS) or rel in registrados:
                continue
            (partes if n.endswith(".part") else orfaos).append(rel)
    problemas += [f"ORFAO: {o}" for o in orfaos] + [f"PART: {p}" for p in partes]

    candidatos = [i for i in inventario if i["estado"] == "ok"]
    if not sha_tudo:
        candidatos = random.Random(42).sample(candidatos, min(amostra, len(candidatos)))
    sha_ruins = 0
    for i in candidatos:
        if sha256(pasta / i["arquivo"]) != i["sha256"]:
            i["estado"] = "SHA_DIFERENTE"
            problemas.append(f"SHA_DIFERENTE: {i['arquivo']}")
            sha_ruins += 1

    datas = sorted(i["baixado_em"] for i in inventario if i["baixado_em"])
    resumo = {"fonte": fonte, "travada": travada, "arquivos": len(inventario),
              "vigentes": sum(i["vigente"] for i in inventario),
              "versoes_antigas": sum(not i["vigente"] for i in inventario),
              "bytes": sum(i["tamanho"] for i in inventario), "sha_conferidos": len(candidatos),
              "orfaos": len(orfaos), "parts": len(partes), "problemas": problemas,
              "baixado_de": datas[0][:10] if datas else "", "baixado_ate": datas[-1][:10] if datas else "",
              "grupos": defaultdict(lambda: [0, 0])}
    for i in inventario:
        g = resumo["grupos"][i["grupo"]]
        g[0] += 1
        g[1] += i["tamanho"]
    return resumo, inventario


def _gb(b: int) -> str:
    return f"{b / 1e9:,.2f} GB".replace(",", "X").replace(".", ",").replace("X", ".")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fonte", nargs="+", help="só estas fontes (padrão: todas as pastas com manifesto ou trava)")
    ap.add_argument("--amostra", type=int, default=200, help="arquivos por fonte com SHA-256 recalculado")
    ap.add_argument("--sha", action="store_true", help="recalcula o SHA-256 de todos os arquivos")
    a = ap.parse_args(argv)

    fontes = a.fonte or sorted(p.name for p in BRUTO_DIR.iterdir() if p.is_dir() and not p.name.startswith("_")
                               and ((p / "manifest.jsonl").exists() or (p / ".trava").exists()))
    resumos, inventario = [], []
    for f in fontes:
        print(f"Auditando {f}…", flush=True)
        r, inv = auditar(f, a.amostra, a.sha)
        resumos.append(r)
        inventario += inv

    saida = BRUTO_DIR / "_auditoria" / date.today().isoformat()
    saida.mkdir(parents=True, exist_ok=True)
    with open(saida / "inventario.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(inventario[0]) if inventario else ["fonte"])
        w.writeheader()
        w.writerows(inventario)

    md = [f"# Auditoria do bruto — {agora()}", "",
          f"SHA-256: {'todos os arquivos' if a.sha else f'amostra fixa (semente 42) de até {a.amostra} por fonte'}.", "",
          "| Fonte | Grupo | Arquivos | Tamanho |", "|---|---|---:|---:|"]
    for r in resumos:
        for g, (n, b) in sorted(r["grupos"].items()):
            md.append(f"| {r['fonte']} | {g} | {n:,} | {_gb(b)} |".replace(",", "."))
    md += ["", "| Fonte | Arquivos (vigentes + versões antigas) | Tamanho | Baixado entre | SHA conferidos | Órfãos | .part | Problemas | Situação |",
           "|---|---|---:|---|---:|---:|---:|---:|---|"]
    falhou = False
    for r in resumos:
        ok = not r["problemas"]
        situacao = "✅" if ok else ("⏳ baixando (provisório)" if r["travada"] else "❌")
        falhou |= not ok and not r["travada"]
        md.append(f"| {r['fonte']} | {r['arquivos']:,} ({r['vigentes']:,} + {r['versoes_antigas']}) | {_gb(r['bytes'])} | "
                  f"{r['baixado_de']} → {r['baixado_ate']} | {r['sha_conferidos']:,} | {r['orfaos']} | {r['parts']} | "
                  f"{len(r['problemas'])} | {situacao} |".replace(",", "."))
    total = sum(r["bytes"] for r in resumos)
    md += ["", f"**Total:** {sum(r['arquivos'] for r in resumos):,} arquivos, {_gb(total)}.".replace(",", ".")]
    for r in resumos:
        if r["problemas"]:
            md += ["", f"## Problemas em {r['fonte']}{' (baixando)' if r['travada'] else ''}", ""]
            md += [f"- `{p}`" for p in r["problemas"][:50]]
            if len(r["problemas"]) > 50:
                md.append(f"- … e mais {len(r['problemas']) - 50}")
    (saida / "resumo.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    print(f"\nInventário e resumo em {saida}")
    return 1 if falhou else 0


if __name__ == "__main__":
    raise SystemExit(main())
