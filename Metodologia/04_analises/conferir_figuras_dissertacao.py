"""Conferência das figuras da dissertação contra os PNG do repositório (plano 0016, tarefa 1).

Roda antes de cada versão nova da dissertação. Só LÊ o .docx (zip aberto em modo leitura; nada é gravado nele).

Para cada imagem do corpo do .docx, na ordem do documento:
  1. pega a legenda que a precede ("Gráfico 19 – ...", "Figura 3 – ...");
  2. calcula o SHA-256 dos bytes da imagem embutida;
  3. procura esse hash entre os PNG de `04_analises/` (ou da pasta dada em `--pngs`).

Divergência (o script sai com código 1 e lista legenda, arquivo esperado e arquivo encontrado) quando a imagem:
  - não corresponde a nenhum PNG atual;
  - corresponde a uma versão guardada (qualquer pasta que comece com "_", como `_antes_*` e `_definicao_*`);
  - está sob uma legenda cujo número não está no CSV de rastreabilidade, ou cujo arquivo no CSV não é o encontrado,
    ou cujo SHA-256 registrado no CSV não é o da imagem.
Também é divergência uma figura do CSV que não aparece no .docx, e uma imagem sem legenda antes.

Referência independente: os bytes das imagens do .docx contra os bytes dos PNG gerados pelos scripts. O CSV de
rastreabilidade (gerado por `python -m src.common.rastreabilidade`) diz qual arquivo deve estar sob cada número.

Uso (só biblioteca padrão, para rodar também na cópia `versao_final_metodologia/`):
    python Metodologia/04_analises/conferir_figuras_dissertacao.py <dissertacao.docx> [--pngs <pasta 04_analises>] [--csv <rastreabilidade>]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CSV_PADRAO = AQUI / "rastreabilidade_dissertacao.csv"
PREFIXO_CSV = "Metodologia/04_analises/"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
LEGENDA = re.compile(r"^(Tabela|Gráfico|Figura|Quadro)\s+(\d+)\s*[–—-]\s*(.*)$")


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def ler_docx(caminho: Path) -> tuple[list[dict], list[dict]]:
    """(legendas, imagens) na ordem do documento. Cada imagem leva a última legenda que a precede."""
    with zipfile.ZipFile(caminho, "r") as z:
        rels = ET.fromstring(z.read("word/_rels/document.xml.rels"))
        alvo = {r.get("Id"): r.get("Target") for r in rels}
        corpo = ET.fromstring(z.read("word/document.xml")).find(W + "body")
        legendas, imagens, atual = [], [], None
        for p in corpo.iter(W + "p"):
            texto = "".join(t.text or "" for t in p.iter(W + "t")).strip()
            m = LEGENDA.match(texto)
            if m:
                atual = {"elemento": f"{m[1]} {m[2]}", "tipo": m[1], "legenda": texto}
                legendas.append(atual)
            for b in p.iter(A + "blip"):
                destino = alvo[b.get(R + "embed")]
                dados = z.read("word/" + destino.lstrip("/").removeprefix("word/"))
                imagens.append({"elemento": atual["elemento"] if atual else None,
                                "legenda": atual["legenda"] if atual else "(imagem sem legenda antes)",
                                "midia": destino, "sha256": sha256(dados)})
    return legendas, imagens


def ler_rastreabilidade(caminho: Path) -> dict[str, dict]:
    """Primeira tabela do CSV (até a linha em branco), só as linhas com PNG: elemento → linha."""
    linhas = caminho.read_text(encoding="utf-8").splitlines()
    fim = linhas.index("") if "" in linhas else len(linhas)
    return {l["elemento"]: l for l in csv.DictReader(linhas[:fim], delimiter=";") if l["arquivo_saida"].endswith(".png")}


def indexar_pngs(raiz: Path) -> dict[str, list[tuple[str, bool]]]:
    """SHA-256 → [(caminho relativo a 04_analises, é versão guardada?)]."""
    idx: dict[str, list[tuple[str, bool]]] = {}
    for p in sorted(raiz.rglob("*.png")):
        rel = p.relative_to(raiz)
        guardada = any(parte.startswith("_") for parte in rel.parts[:-1])
        idx.setdefault(sha256(p.read_bytes()), []).append((rel.as_posix(), guardada))
    return idx


def conferir(docx: Path, pngs: Path, csv_path: Path) -> tuple[list[dict], list[dict]]:
    _, imagens = ler_docx(docx)
    rastro = ler_rastreabilidade(csv_path)
    idx = indexar_pngs(pngs)
    resultado, divergencias, vistos = [], [], set()
    for im in imagens:
        el = im["elemento"]
        esperado_linha = rastro.get(el) if el else None
        esperado = esperado_linha["arquivo_saida"].removeprefix(PREFIXO_CSV) if esperado_linha else "(número fora do CSV)"
        achados = idx.get(im["sha256"], [])
        atuais = [c for c, g in achados if not g]
        guardados = [c for c, g in achados if g]
        if el:
            vistos.add(el)
        problema = ""
        if el is None:
            problema = "imagem sem legenda antes"
        elif not atuais and guardados:
            problema = "corresponde a versão guardada"
        elif not atuais:
            problema = "não corresponde a nenhum PNG"
        elif esperado_linha is None:
            problema = "número da legenda não está no CSV de rastreabilidade"
        elif esperado not in atuais:
            problema = "arquivo do CSV não é o encontrado"
        elif esperado_linha.get("sha256") and esperado_linha["sha256"] != im["sha256"]:
            problema = "SHA-256 do CSV não é o da imagem"
        linha = {"elemento": el or "", "legenda": im["legenda"], "arquivo_esperado": esperado,
                 "arquivo_encontrado": "; ".join(atuais + guardados) or "(nenhum)", "sha256": im["sha256"], "problema": problema}
        resultado.append(linha)
        if problema:
            divergencias.append(linha)
    for el, l in rastro.items():
        if el not in vistos:
            d = {"elemento": el, "legenda": l.get("legenda", ""), "arquivo_esperado": l["arquivo_saida"].removeprefix(PREFIXO_CSV),
                 "arquivo_encontrado": "(ausente no .docx)", "sha256": "", "problema": "figura do CSV ausente no .docx"}
            resultado.append(d)
            divergencias.append(d)
    return resultado, divergencias


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("docx", type=Path, help="dissertação (.docx), só leitura")
    ap.add_argument("--pngs", type=Path, default=AQUI, help="pasta 04_analises com os PNG (padrão: a deste script)")
    ap.add_argument("--csv", type=Path, default=CSV_PADRAO, help="CSV de rastreabilidade")
    ap.add_argument("--saida", type=Path, help="grava o resultado imagem a imagem neste CSV (fora do .docx)")
    a = ap.parse_args()
    resultado, divergencias = conferir(a.docx, a.pngs, a.csv)
    n_img = sum(1 for r in resultado if r["arquivo_encontrado"] != "(ausente no .docx)")
    if a.saida:
        with open(a.saida, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(resultado[0]), delimiter=";")
            w.writeheader()
            w.writerows(resultado)
    for d in divergencias:
        print(f"✗ {d['elemento'] or '?':<11} {d['problema']}\n    legenda:    {d['legenda'][:110]}\n"
              f"    esperado:   {d['arquivo_esperado']}\n    encontrado: {d['arquivo_encontrado']}")
    ok = n_img - sum(1 for d in divergencias if d["arquivo_encontrado"] != "(ausente no .docx)")
    print(f"{a.docx.name}: {ok} de {n_img} imagens conferidas; {len(divergencias)} divergência(s)")
    if divergencias:
        print("divergentes:", ", ".join(d["elemento"] or "?" for d in divergencias))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
