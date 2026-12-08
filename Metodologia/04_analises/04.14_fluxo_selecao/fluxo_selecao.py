"""Fluxograma de seleção dos registros e dos pacientes (plano 0009, tarefa 4; retomado no plano 0010, tarefa 5).

Cada etapa tem entrada, excluídos (com o motivo) e saída, e a soma fecha: entrada − excluídos = saída. Cada contagem
vem da sua fonte, não da etapa anterior:
  A. registros nos arquivos do bruto: SIH/RD e SIA/PA de RS, SC e PR, 2010-01 a 2026-08 (`registros_dbf` do manifesto
     do bruto, versão mais recente de cada arquivo);
  B. registros lidos pelo extrator por CID (`linhas_brutas` do manifesto do extrator);
  C. com CID de glaucoma (H40, H42, Q150; principal ou secundário): `linhas` do manifesto do extrator e linhas do CSV;
  D. SIA sem CID de glaucoma com procedimento da lista, por instrumento (extração por procedimento);
  E. base da definição ampliada = C + D = total do cubo;
  F. residência no Sul; G. 2010–2025 (2026 incompleto e sem população);
  P1. APAC-mês (pacientes em tratamento): APAC distintas por competência com procedimento da definição, residência no
      Sul (`pacientes_apac.apac_mes`); P2. janela do modelo 2016–2025.

Conferências (podem falhar; código 1): A = B em cada arquivo (prova de leitura); C = linhas do CSV do extrator;
D por instrumento = registros "procedimento" do cubo; E = total do cubo; entrada − excluídos = saída em cada etapa.
Saídas: `tab_fluxo_selecao.csv`, `fig_fluxo_selecao.png`.
Uso: python -m src.analises.fluxo_selecao
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from src.common.config import DATA_PROCESSED_DIR, SUS_DIR
from src.common.estilo_graficos import aplicar_estilo, milhar_br, salvar

AQUI = Path(__file__).resolve().parent
CUBO = DATA_PROCESSED_DIR / "glaucoma_cubo.parquet"
META = DATA_PROCESSED_DIR / "glaucoma_cubo_meta.json"
PROC = SUS_DIR / "sia_glaucoma_procedimento.parquet"
UFS = ("RS", "SC", "PR")


def main() -> int:
    from src.sus_glaucoma_csv import listar
    aplicar_estilo()
    conf, etapas = [], []

    # A e B
    itens = [i for i in listar(["RD", "PA"], list(range(2010, 2027))) if i[2] in UFS and (i[3] < 2026 or i[4] <= 8)]
    bruto_tot = {}  # soma das partes (a, b, c…) de cada competência
    for (_s, t, u, a, m, _l, _p, esp) in itens:
        k = ("SIH" if t == "RD" else "SIA", u, a, m)
        bruto_tot[k] = bruto_tot.get(k, 0) + (esp or 0)
    man = json.loads((SUS_DIR / "manifest.json").read_text(encoding="utf-8"))
    dif = []
    lidos = cid = 0
    for (f, u, a, m), n in bruto_tot.items():
        e = man.get(f"{f}:{u}:{a}:{m:02d}", {})
        lidos += e.get("linhas_brutas", 0)
        cid += e.get("linhas", 0)
        if e.get("linhas_brutas") != n:
            dif.append(f"{f} {u} {a}-{m:02d}: bruto {n} × extrator {e.get('linhas_brutas')}")
    A = sum(bruto_tot.values())
    conf.append({"conferencia": "A = B: registros do bruto = lidos pelo extrator, competência a competência", "passou": not dif,
                 "detalhe": f"{len(bruto_tot)} competências × fonte × UF; {len(dif)} divergentes: {dif[:4]}"})
    meta = json.loads(META.read_text(encoding="utf-8"))
    # competências depois de 2026-08 que o extrator já tem (o SIH de 2026-09 foi publicado depois): fora da janela
    depois = {k: v.get("linhas", 0) for k, v in man.items() if (int(k.split(":")[2]), int(k.split(":")[3])) > (2026, 8) and v.get("linhas")}
    fora_jan = sum(depois.values())
    conf.append({"conferencia": "C + competências depois de 2026-08 = linhas do CSV do extrator (meta do cubo)", "passou": cid + fora_jan == meta["linhas_csv"],
                 "detalhe": f"{cid:,} + {fora_jan:,} ({', '.join(depois)}) × {meta['linhas_csv']:,}"})

    # D
    p = pd.read_parquet(PROC, columns=["docorig", "cid_glaucoma", "ano", "mes"])
    sem_tudo = p[~p.cid_glaucoma]
    D_tudo = int((sem_tudo.docorig.astype(str) != "C").sum())  # arquivo inteiro: é o que o meta do cubo conta
    # janela analítica (plano 0016: o SIA de 2026-09 entrou e traz registros só por procedimento fora da janela)
    sem = sem_tudo[(sem_tudo.ano.astype(int) < 2026) | (sem_tudo.mes.astype(int) <= 8)]
    por_inst = sem.docorig.astype(str).value_counts()
    D_ent, D_c = int(len(sem)), int(por_inst.get("C", 0))
    D = D_ent - D_c
    D_fora = D_tudo - D

    # E, F, G
    c = pd.read_parquet(CUBO, columns=["fonte", "origem_caso", "macrorregiao", "ano", "mes", "registros"])
    c["macrorregiao"] = c.macrorregiao.astype(str)
    depois_cubo = int(c.loc[(c.ano.astype(int) == 2026) & (c.mes.astype(int) > 8), "registros"].sum())
    conf.append({"conferencia": "registros do cubo depois de 2026-08 = os do extrator + os só por procedimento (fora da janela)",
                 "passou": depois_cubo == fora_jan + D_fora, "detalhe": f"{depois_cubo:,} × {fora_jan:,} + {D_fora:,}"})
    c = c[(c.ano.astype(int) < 2026) | (c.mes.astype(int) <= 8)]
    E = int(c.registros.sum())
    proc_cubo = int(c.loc[c.origem_caso.astype(str) == "procedimento", "registros"].sum())
    conf.append({"conferencia": "D (I + P + S, sem CID de glaucoma) = registros 'procedimento' do cubo; arquivo inteiro = meta do cubo",
                 "passou": D == proc_cubo and D_tudo == meta["registros_procedimento"],
                 "detalhe": f"{D:,} × {proc_cubo:,}; {D_tudo:,} × {meta['registros_procedimento']:,}"})
    conf.append({"conferencia": "E = C + D = total do cubo", "passou": E == cid + D, "detalhe": f"{E:,} × {cid + D:,}"})
    fora = int(c.loc[c.macrorregiao == "fora do Sul / ignorado", "registros"].sum())
    F = E - fora
    a2026 = int(c.loc[(c.macrorregiao != "fora do Sul / ignorado") & (c.ano.astype(int) == 2026), "registros"].sum())
    G = F - a2026
    sih_g = int(c.loc[(c.macrorregiao != "fora do Sul / ignorado") & (c.ano.astype(int) <= 2025) & (c.fonte.astype(str) == "SIH"), "registros"].sum())

    # pacientes
    from src.common.pacientes_apac import apac_mes
    ap = apac_mes()
    ap = ap[(ap.ano < 2026) | (ap.mes <= 8)]
    P1 = len(ap)
    P1_2026 = int((ap.ano == 2026).sum())
    P1_pre = int((ap.ano < 2016).sum())
    P2 = P1 - P1_2026 - P1_pre

    etapas = [
        ("A", "Registros nos arquivos SIH/RD e SIA/PA de RS, SC e PR, 2010-01 a 2026-08", A, 0, "", A),
        ("B", "Lidos pelo extrator (prova de leitura)", A, A - lidos, "não lidos", lidos),
        ("C", "Com CID de glaucoma (H40, H42, Q15.0; principal ou secundário)", lidos, lidos - cid, "sem CID de glaucoma", cid),
        ("D", "SIA sem CID de glaucoma com procedimento específico de glaucoma", D_ent, D_c, "BPA consolidado (sem paciente)", D),
        ("E", "Base da definição ampliada (C + D)", cid + D, 0, "", E),
        ("F", "Residência no Sul", E, fora, "residência fora do Sul ou ignorada", F),
        ("G", "Registros 2010–2025 (base descritiva)", F, a2026, "2026 (ano incompleto, sem população)", G),
        ("P1", "Pacientes em tratamento: APAC distintas por competência, residência no Sul, 2010–2026", P1, 0, "", P1),
        ("P2", "APAC-mês na janela do modelo, 2016–2025", P1, P1_2026 + P1_pre, f"2010–2015 ({milhar_br(P1_pre)}) e 2026 ({milhar_br(P1_2026)})", P2),
    ]
    t = pd.DataFrame(etapas, columns=["etapa", "descricao", "entrada", "excluidos", "motivo_exclusao", "saida"])
    t["fecha"] = t.entrada - t.excluidos == t.saida
    conf.append({"conferencia": "entrada − excluídos = saída em todas as etapas", "passou": bool(t.fecha.all()), "detalhe": ", ".join(t.etapa[~t.fecha]) or "todas"})
    t.to_csv(AQUI / "tab_fluxo_selecao.csv", sep=";", index=False)
    pd.DataFrame(conf).to_csv(AQUI / "tab_conferencias.csv", sep=";", index=False)
    print(t.to_string())
    print(f"SIH em G: {sih_g:,}; D por instrumento: {por_inst.to_dict()}")

    # figura
    fig, ax = plt.subplots(figsize=(6.3, 7.4))
    fig.subplots_adjust(left=0.02, right=0.98, top=0.95, bottom=0.05)
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    caixas = [("A", 0.95), ("B", 0.85), ("C", 0.75), ("E", 0.55), ("F", 0.45), ("G", 0.35)]
    pos = dict(caixas)
    tt = t.set_index("etapa")

    def caixa(x, y, texto, w=0.52, h=0.07, fc="#FFFFFF", fs=6.4):
        ax.add_patch(plt.Rectangle((x - w / 2, y - h / 2), w, h, fc=fc, ec="#222222", lw=0.8))
        ax.text(x, y, texto, ha="center", va="center", fontsize=fs)

    def seta(y1, y2, x=0.32):
        ax.annotate("", xy=(x, y2 + 0.035), xytext=(x, y1 - 0.035), arrowprops=dict(arrowstyle="-|>", lw=0.8, color="#222222"))

    curto = {"A": "Registros nos arquivos SIH e SIA\n(RS, SC, PR; 2010-01 a 2026-08)", "B": "Lidos pelo extrator", "C": "Com CID de glaucoma",
             "E": "Base da definição ampliada", "F": "Residência no Sul", "G": "Base descritiva, 2010–2025"}
    for k, y in caixas:
        caixa(0.32, y, f"{curto[k]}\nn = {milhar_br(tt.loc[k, 'saida'])}")
    for (k1, y1), (k2, y2) in zip(caixas[:3], caixas[1:3]):
        seta(y1, y2)
    seta(0.75, 0.55)
    seta(0.55, 0.45)
    seta(0.45, 0.35)
    # exclusões à direita
    for k in ("C", "F", "G"):
        y = (pos[{"C": "B", "F": "E", "G": "F"}[k]] + pos[k]) / 2
        ax.annotate("", xy=(0.62, y), xytext=(0.32, y), arrowprops=dict(arrowstyle="-|>", lw=0.6, color="#555555"))
        mot = tt.loc[k, "motivo_exclusao"].replace(" (ano incompleto", "\n(ano incompleto").replace(" ou ignorada", "\nou ignorada")
        caixa(0.81, y, f"Excluídos: {mot}\nn = {milhar_br(tt.loc[k, 'excluidos'])}", w=0.37, h=0.065, fc="#F4F4F4", fs=5.8)
    # D entra na E
    caixa(0.81, 0.65, f"SIA sem CID de glaucoma, com procedimento\nespecífico em BPA-I ou APAC\nn = {milhar_br(D)}\n(fora: BPA consolidado, n = {milhar_br(D_c)})", w=0.37, h=0.085, fs=5.8)
    ax.annotate("", xy=(0.58, 0.565), xytext=(0.84, 0.61), arrowprops=dict(arrowstyle="-|>", lw=0.8, color="#222222"))

    # pacientes
    caixa(0.32, 0.20, f"Pacientes em tratamento: APAC distintas por\ncompetência, residência no Sul, 2010–2026\nAPAC-mês = {milhar_br(P1)}", h=0.08)
    caixa(0.32, 0.07, f"Janela do modelo, 2016–2025\nAPAC-mês = {milhar_br(P2)}", h=0.06)
    seta(0.20 - 0.005, 0.07 + 0.005)
    caixa(0.81, 0.135, f"Excluídos: 2010–2015 e 2026\nn = {milhar_br(P1_2026 + P1_pre)}", w=0.37, h=0.05, fc="#F4F4F4", fs=5.8)
    ax.annotate("", xy=(0.62, 0.135), xytext=(0.32, 0.135), arrowprops=dict(arrowstyle="-|>", lw=0.6, color="#555555"))
    ax.text(0.02, 0.27, "Subconjunto: APAC com procedimento da definição", fontsize=6.4, color="#555555", style="italic")
    ax.set_title("Seleção dos registros e dos pacientes em tratamento de glaucoma", fontsize=9.5, loc="left")
    fig.text(0.02, 0.0, "Registro = linha do SIH (internação) ou do SIA (procedimento ou dispensação). APAC-mês = uma autorização distinta numa "
             "competência.\nFonte: DATASUS (SIH/SUS e SIA/SUS).", fontsize=6, color="#555555")
    salvar(fig, AQUI / "fig_fluxo_selecao.png", dpi=300)
    plt.close(fig)

    for c_ in conf:
        print(("✓" if c_["passou"] else "✗"), c_["conferencia"], "|", c_["detalhe"])
    return 0 if all(c_["passou"] for c_ in conf) else 1


if __name__ == "__main__":
    sys.exit(main())
