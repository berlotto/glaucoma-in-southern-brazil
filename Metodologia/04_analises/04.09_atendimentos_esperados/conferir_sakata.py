"""Conferência da transcrição da Tabela 3 de Sakata et al. (2007) contra o PDF do bruto (plano 0011, tarefa 6).

Lê o PDF de `bruto/literatura/sakata_2007_iovs/` (SHA-256 conferido contra o manifesto), extrai o texto da página da
Tabela 3 com `pdftotext -layout` (poppler) e tira, por código, os casos e examinados de cada faixa etária:
  - glaucoma primário de ângulo aberto (POAG) e de ângulo fechado (PACG), homens e mulheres, como frações "casos/n";
  - no texto extraído a coluna de PACG em homens sai deslocada uma linha para cima; por isso ela é casada pelo
    denominador (o n de homens da faixa, que é o mesmo da coluna de POAG em homens), não pela posição.
Compara com `prevalencia_referencia.csv` (examinados, casos de ângulo aberto, casos de ângulo fechado) e com os totais
do texto do artigo (1.636 examinados; 56 casos com 3,4%; 40 POAG; 12 PACG). Qualquer divergência: código 1.

Com `--registrar` e tudo conferido, troca `verificado` para "sim" e `pagina` para "p. 4976" nas faixas de 40 anos ou
mais do CSV. Nenhum valor de prevalência muda.

Saída: `tab_conferencia_sakata.csv`. Uso: python -m src.analises.conferir_sakata [--registrar]
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd

from src.bruto.comum import BRUTO_DIR, sha256

AQUI = Path(__file__).resolve().parent
PASTA = BRUTO_DIR / "literatura"
CAMINHO = "sakata_2007_iovs/iovs-article-p4974.pdf"
PAGINA_PDF = 3          # página do PDF com a Tabela 3
PAGINA_REVISTA = "4976"  # número impresso no cabeçalho dessa página
FAIXAS = {"40": "40-49", "50": "50-59", "60": "60-69", "70": "70 ou mais"}
FRACAO = re.compile(r"(\d+)/(\d+)")


def texto_pdf(pdf: Path, pagina: int) -> str:
    exe = shutil.which("pdftotext")
    if not exe:
        raise SystemExit("✗ pdftotext (poppler) não encontrado no PATH.")
    r = subprocess.run([exe, "-layout", "-f", str(pagina), "-l", str(pagina), str(pdf), "-"], capture_output=True, check=True)
    return r.stdout.decode("utf-8", errors="replace")


def tabela3(txt: str) -> dict[str, dict]:
    ini = txt.index("TABLE 3.")
    fim = txt.index("Total", ini)
    fim = txt.index("\n", fim)
    linhas = txt[ini:fim].splitlines()
    todas = [(int(a), int(b)) for l in linhas for a, b in FRACAO.findall(l)]
    out = {}
    for l in linhas + []:
        m = re.match(r"\s*(40|50|60|70|Total)\b", l)
        if not m:
            continue
        fr = [(int(a), int(b)) for a, b in FRACAO.findall(l)]
        chave = m.group(1)
        # na linha da faixa: POAG homens, POAG mulheres, [PACG homens deslocado de outra faixa], PACG mulheres
        poag_h, poag_m = fr[0], fr[1]
        pacg_m = [f for f in fr[2:] if f[1] == poag_m[1]]
        pacg_h = [f for f in todas if f[1] == poag_h[1] and f != poag_h]
        if len(pacg_m) != 1 or len(pacg_h) != 1:
            raise SystemExit(f"✗ Tabela 3, faixa {chave}: não deu para separar as colunas de ângulo fechado ({l.strip()})")
        out[chave] = {"poag_h": poag_h, "poag_m": poag_m, "pacg_h": pacg_h[0], "pacg_m": pacg_m[0]}
    return out


def main(registrar: bool) -> int:
    man = {}
    with open(PASTA / "manifest.jsonl", encoding="utf-8") as f:
        for l in f:
            if l.strip():
                r = json.loads(l)
                man[r["caminho"]] = r
    pdf = PASTA / CAMINHO
    if sha256(pdf) != man[CAMINHO]["sha256"]:
        print("✗ o PDF do bruto não tem o SHA-256 do manifesto.")
        return 1
    txt = texto_pdf(pdf, PAGINA_PDF)
    t3 = tabela3(txt)
    csv = pd.read_csv(AQUI / "prevalencia_referencia.csv", sep=";", dtype=str)
    linhas = []

    def conf(item, pdf_v, ref_v):
        linhas.append({"item": item, "pdf": pdf_v, "referencia": ref_v, "passou": pdf_v == ref_v})

    conf(f"cabeçalho da página {PAGINA_PDF} do PDF tem a página {PAGINA_REVISTA} da revista",
         bool(re.search(rf"^\s*{PAGINA_REVISTA} Sakata et al\.", txt, re.M)), True)
    for k, faixa in FAIXAS.items():
        d = t3[k]
        exam = d["poag_h"][1] + d["poag_m"][1]
        aberto = d["poag_h"][0] + d["poag_m"][0]
        fechado = d["pacg_h"][0] + d["pacg_m"][0]
        if d["pacg_h"][1] + d["pacg_m"][1] != exam:
            conf(f"{faixa}: n de ângulo fechado = n de ângulo aberto", d["pacg_h"][1] + d["pacg_m"][1], exam)
        r = csv[csv.faixa_estudo == faixa].iloc[0]
        conf(f"{faixa}: examinados (H {d['poag_h'][1]} + M {d['poag_m'][1]})", exam, int(r.examinados))
        conf(f"{faixa}: ângulo aberto (H {d['poag_h'][0]} + M {d['poag_m'][0]})", aberto, int(r.casos_angulo_aberto))
        conf(f"{faixa}: ângulo fechado (H {d['pacg_h'][0]} + M {d['pacg_m'][0]})", fechado, int(r.casos_angulo_fechado))
    tot = t3["Total"]
    soma = {c: sum(t3[k][c][i] for k in FAIXAS) for c in ("poag_h", "poag_m", "pacg_h", "pacg_m") for i in (0,)}
    conf("Total da tabela: examinados", tot["poag_h"][1] + tot["poag_m"][1], 1636)
    conf("Total da tabela: ângulo aberto", tot["poag_h"][0] + tot["poag_m"][0], 40)
    conf("Total da tabela: ângulo fechado", tot["pacg_h"][0] + tot["pacg_m"][0], 12)
    conf("soma das faixas = total (ângulo aberto)", soma["poag_h"] + soma["poag_m"], tot["poag_h"][0] + tot["poag_m"][0])
    conf("soma das faixas = total (ângulo fechado)", soma["pacg_h"] + soma["pacg_m"], tot["pacg_h"][0] + tot["pacg_m"][0])
    inteiro = texto_pdf(pdf, 2) + texto_pdf(pdf, PAGINA_PDF)
    conf("texto: '56 subjects with a definite glaucoma' e 'prevalence of 3.4%'",
         "56 subjects with a definite glaucoma" in re.sub(r"\s+", " ", inteiro) and "prevalence of 3.4%" in re.sub(r"\s+", " ", inteiro), True)
    t = pd.DataFrame(linhas)
    t.to_csv(AQUI / "tab_conferencia_sakata.csv", sep=";", index=False)
    print(t.to_string(index=False))
    if not t.passou.all():
        print("✗ a transcrição diverge do PDF: nada foi registrado.")
        return 1
    print(f"✓ {len(t)} conferências: a transcrição bate com a Tabela 3 do PDF (p. {PAGINA_REVISTA}).")
    if registrar:
        m = csv.examinados.notna() & (csv.examinados != "")
        csv.loc[m, "verificado"] = "sim (conferido por código no PDF do bruto, plano 0011)"
        csv.loc[m, "pagina"] = f"p. {PAGINA_REVISTA}"
        csv.to_csv(AQUI / "prevalencia_referencia.csv", sep=";", index=False)
        print(f"✓ prevalencia_referencia.csv: verificado e página registrados em {int(m.sum())} linhas.")
    return 0


if __name__ == "__main__":
    sys.exit(main("--registrar" in sys.argv[1:]))
