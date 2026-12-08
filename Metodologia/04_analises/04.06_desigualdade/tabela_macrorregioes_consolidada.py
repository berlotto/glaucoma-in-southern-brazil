"""Tabela consolidada por macrorregião (plano 0009, tarefa 3). **Nada é recalculado:** cada coluna é lida da tabela
de origem e o script confere, célula a célula, que o valor gravado é idêntico ao da origem (lendo a origem de novo,
como texto, pelo código da macrorregião, sem passar pela junção usada para montar a tabela).

Origens:
  - rótulo (nº do mapa de referência): 04.13/tab_macrorregioes_referencia.csv
  - taxa padronizada de registros 2010–2012 e 2022–2024: 04.06/tab10_taxa_padronizada_macro.csv
  - O/E interno de registros 2022–2024 com IC 95% de Byar, e O/E sem H40.0: 04.06/tab12_observado_esperado_2022_2024.csv
  - pacientes em tratamento 2022–2024 (soma das médias mensais dos 3 anos, taxa padronizada, O/E interno e IC):
    04.11/tab_pacientes_macro_2022_2024.csv
  - % das pessoas esperadas (prevalência de referência) em tratamento: 04.09/tab_oe_externo_macro_2022_2024.csv
  - rodapé: decomposição da variância de 2022–2024 em registros (04.06/tab11) e pacientes (04.11).
Única coluna derivada: `pac_media_mensal` = soma das médias mensais dos 3 anos ÷ 3 (a origem grava a soma); a
conferência verifica que × 3 reproduz a origem.

Saídas: tab_macrorregioes_consolidada.csv e tab_macrorregioes_consolidada.md (a versão em Markdown vai no README).
Uso: python -m src.analises.tabela_macrorregioes_consolidada
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import pandas as pd

from src.common.estilo_graficos import decimal_br

AQUI = Path(__file__).resolve().parent
A = AQUI.parent
F = {
    "ref": A / "04.13_area_estudo" / "tab_macrorregioes_referencia.csv",
    "tab10": AQUI / "tab10_taxa_padronizada_macro.csv",
    "tab12": AQUI / "tab12_observado_esperado_2022_2024.csv",
    "tab11": AQUI / "tab11_decomposicao_variancia.csv",
    "pac": A / "04.11_pacientes_macrorregiao" / "tab_pacientes_macro_2022_2024.csv",
    "dec_pac": A / "04.11_pacientes_macrorregiao" / "tab_decomposicao_variancia_pacientes.csv",
    "ext": A / "04.09_atendimentos_esperados" / "tab_oe_externo_macro_2022_2024.csv",
}
# coluna da consolidada → (arquivo, nº da coluna no CSV bruto [0 = código], linhas de cabeçalho a pular)
MAPA = {
    "rotulo": ("ref", 0, 1, 3),  # (arquivo, coluna do valor, cabeçalho, coluna da chave)
    "taxa_pad_reg_2010_2012": ("tab10", 6, 3, 0),
    "taxa_pad_reg_2022_2024": ("tab10", 12, 3, 0),
    "oe_reg_2022_2024": ("tab12", 4, 3, 0),
    "oe_reg_ic95_inf": ("tab12", 5, 3, 0),
    "oe_reg_ic95_sup": ("tab12", 6, 3, 0),
    "oe_reg_sem_h400": ("tab12", 9, 3, 0),
    "pac_soma_medias_mensais_3anos": ("pac", 2, 1, 0),
    "pac_taxa_padronizada": ("pac", 5, 1, 0),
    "pac_oe": ("pac", 7, 1, 0),
    "pac_oe_ic95_inf": ("pac", 8, 1, 0),
    "pac_oe_ic95_sup": ("pac", 9, 1, 0),
    "pct_esperados_em_tratamento": ("ext", 15, 1, 0),  # era 14 até o plano 0010 inserir casos_esperados_primario
}
# Cabeçalho esperado na coluna lida por posição, para os CSV de cabeçalho simples (plano 0011): se a origem ganhar ou
# perder colunas, a conferência para com a mensagem certa em vez de comparar com outra coluna.
CABECALHO = {"rotulo": "rotulo", "pac_soma_medias_mensais_3anos": "pacientes_media_mensal_soma_anos",
             "pac_taxa_padronizada": "taxa_padronizada", "pac_oe": "oe", "pac_oe_ic95_inf": "ic95_inf",
             "pac_oe_ic95_sup": "ic95_sup", "pct_esperados_em_tratamento": "pct_esperados_em_tratamento"}


def num(x: str) -> float:
    return float(x.replace(",", "."))


def bruto(chave: str) -> dict[str, str]:
    """{código da macrorregião: texto da célula} lido direto do CSV (sem pandas)."""
    arq, col, pula, colk = MAPA[chave]
    with open(F[arq], encoding="utf-8") as f:
        todas = list(csv.reader(f, delimiter=";"))
    if chave in CABECALHO and todas[0][col] != CABECALHO[chave]:
        raise SystemExit(f"✗ {F[arq].name}: a coluna {col} é '{todas[0][col]}', esperada '{CABECALHO[chave]}' (a origem mudou de forma)")
    linhas = todas[pula:]
    return {r[colk]: r[col] for r in linhas if r and r[colk]}


def main() -> int:
    ref = pd.read_csv(F["ref"], sep=";", decimal=",")
    t10 = pd.read_csv(F["tab10"], sep=";", decimal=",", header=[0, 1], index_col=0)
    t12 = pd.read_csv(F["tab12"], sep=";", decimal=",", header=[0, 1], index_col=0)
    pac = pd.read_csv(F["pac"], sep=";", decimal=",").set_index("macrorregiao")
    ext = pd.read_csv(F["ext"], sep=";", decimal=",").set_index("macrorregiao")
    t = ref.set_index("codigo")[["uf", "macrorregiao", "rotulo"]].rename(columns={"macrorregiao": "nome"})
    t["taxa_pad_reg_2010_2012"] = t10[("2010–2012", "taxa_padronizada")]
    t["taxa_pad_reg_2022_2024"] = t10[("2022–2024", "taxa_padronizada")]
    t["oe_reg_2022_2024"] = t12[("todos", "oe")]
    t["oe_reg_ic95_inf"] = t12[("todos", "ic95_inf")]
    t["oe_reg_ic95_sup"] = t12[("todos", "ic95_sup")]
    t["oe_reg_sem_h400"] = t12[("sem_h400", "oe")]
    t["pac_soma_medias_mensais_3anos"] = pac.pacientes_media_mensal_soma_anos
    t["pac_media_mensal"] = pac.pacientes_media_mensal_soma_anos / 3
    t["pac_taxa_padronizada"] = pac.taxa_padronizada
    t["pac_oe"] = pac.oe
    t["pac_oe_ic95_inf"] = pac.ic95_inf
    t["pac_oe_ic95_sup"] = pac.ic95_sup
    t["pct_esperados_em_tratamento"] = ext.pct_esperados_em_tratamento
    t = t.reset_index().rename(columns={"codigo": "macrorregiao"}).sort_values(["uf", "nome"]).reset_index(drop=True)

    # conferência célula a célula contra o texto das origens
    erros = []
    for col in MAPA:
        orig = bruto(col)
        for _, r in t.iterrows():
            if r.macrorregiao not in orig:
                erros.append(f"{col} {r.macrorregiao}: ausente na origem")
            elif num(orig[r.macrorregiao]) != float(r[col]):
                erros.append(f"{col} {r.macrorregiao}: {r[col]} ≠ origem {orig[r.macrorregiao]}")
    soma = bruto("pac_soma_medias_mensais_3anos")
    for _, r in t.iterrows():
        if abs(r.pac_media_mensal * 3 - num(soma[r.macrorregiao])) > 1e-9:
            erros.append(f"pac_media_mensal {r.macrorregiao}: × 3 ≠ origem")
    n_cel = len(t) * (len(MAPA) + 1)
    if len(t) != 19 or t.isna().any().any():
        erros.append(f"{len(t)} linhas; células vazias: {int(t.isna().sum().sum())}")
    if erros:
        print("✗ conferência falhou:\n  " + "\n  ".join(erros[:30]))
        return 1
    print(f"✓ {n_cel} células conferidas contra as tabelas de origem (19 macrorregiões × {len(MAPA) + 1} colunas)")

    dec_reg = pd.read_csv(F["tab11"], sep=";", decimal=",").set_index("periodo").loc["2022–2024", "pct_variancia_entre_estados"]
    dec_pac = pd.read_csv(F["dec_pac"], sep=";", decimal=",").set_index("periodo").loc["2022–2024", "pct_variancia_entre_estados"]
    rodape = (f"Decomposição da variância do log da taxa padronizada entre as 19 macrorregiões, 2022–2024: entre estados "
              f"{decimal_br(dec_reg, 1)}% em registros (04.06, tab11) e {decimal_br(dec_pac, 1)}% em pacientes em tratamento (04.11).")
    t.to_csv(AQUI / "tab_macrorregioes_consolidada.csv", sep=";", decimal=",", index=False)
    with open(AQUI / "tab_macrorregioes_consolidada.csv", "a", encoding="utf-8") as f:
        f.write(f"# {rodape}\n")

    def d(v, c=1):
        return decimal_br(v, c)

    md = ["| UF | Nº | Macrorregião | Taxa reg. 2010–12 | Taxa reg. 2022–24 | O/E reg. (IC 95%) | O/E reg. sem H40.0 | Pacientes/mês | Taxa pac. | O/E pac. (IC 95%) | % esperados em tratamento |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in t.iterrows():
        md.append(f"| {r.uf} | {r.rotulo} | {r.nome} | {d(r.taxa_pad_reg_2010_2012, 0)} | {d(r.taxa_pad_reg_2022_2024, 0)} | "
                  f"{d(r.oe_reg_2022_2024, 2)} ({d(r.oe_reg_ic95_inf, 2)}–{d(r.oe_reg_ic95_sup, 2)}) | {d(r.oe_reg_sem_h400, 2)} | "
                  f"{d(r.pac_media_mensal, 0)} | {d(r.pac_taxa_padronizada, 1)} | {d(r.pac_oe, 2)} ({d(r.pac_oe_ic95_inf, 2)}–{d(r.pac_oe_ic95_sup, 2)}) | "
                  f"{d(r.pct_esperados_em_tratamento, 1)} |")
    md.append("")
    md.append(rodape)
    (AQUI / "tab_macrorregioes_consolidada.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
