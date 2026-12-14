"""Conferência dos números de uma versão da dissertação contra as saídas do repositório (plano 0018, tarefa 3).

Adaptação do `conferencia_v9.py` (plano 0011), que fica como está, para a numeração da v11.4 em diante:
  - **as tabelas são achadas pelo CSV de rastreabilidade** (`04_analises/rastreabilidade_dissertacao.csv`): cada
    conferência é escrita para um arquivo de saída, e o número da tabela no .docx vem do CSV. Se a numeração mudar e o
    CSV for regerado, a conferência acompanha; se o arquivo não estiver no CSV, a tabela é dada como "sem rastreio";
  - cobre todas as tabelas e quadros com saída de código (numeração da v11.11, plano 0026: Tabelas 3, 4, 5, 7 a 24;
    Quadros 1, 3 e 4); as Tabelas 11 e 12 (04.20) são lidas pelo cabeçalho;
  - texto (seções da v11.11, plano 0026; entre parênteses, o número até a v11.10): 6.4 (cobertura do diagnóstico), 6.9
    (antiga 7.1), 7.2 (antiga 7.3; os totais da janela: 30,5%, 44,7%, 14,5–67,9%, 0–98,5%), 7.3 (7.4), 7.10 (7.11,
    parágrafos da seção descritiva), 7.12 (7.13, internação × cirurgia), 7.13 a 7.18 (7.14 a 7.19), 8.4, Conclusão,
    Resumo e Abstract.

Só **lê** o .docx (cópia em `DATA_ROOT_DIR/tmp/<nome>/`). O valor do documento é tirado da célula ou do texto (expressão
regular) e comparado com a saída arredondada ao **mesmo número de casas que o documento mostra** (igual = o número do
documento é um arredondamento válido do valor gravado). Situação: igual / diferente / sem saída (número que não vem de
uma saída do repositório) / não encontrado (a expressão não achou o número no texto: a frase mudou).

Nada é corrigido no .docx: as divergências vão para o pesquisador.

Saída: `--saida <csv>`; sem ela, `DATA_ROOT_DIR/tmp/<nome do .docx>/conferencia_<versão>.csv` (ao lado da cópia do .docx).
Sai com código 1 se algum item for "diferente" ou "não encontrado" (plano 0019).
Lê o .docx só com a biblioteca padrão (`zipfile` + `xml.etree`), com as mesmas regras de texto do `python-docx` 1.2
(conferido em `planos/0019/003_leitor_docx.py`).
Uma saída lida não é regerada pelo pipeline: `04.04_taxas_idade/_definicao_cid/tab6_taxas_uf_ano.csv` (taxa do PR em
2022 só por diagnóstico, citada no texto; saída arquivada do plano 0007).
Uso: python -m src.common.conferencia_dissertacao <caminho do .docx> [--saida <csv>]
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import pandas as pd

from src.common.config import DATA_PROCESSED_DIR, DATA_ROOT_DIR, METODOLOGIA_DIR, PLANOS_DIR, na_janela_analitica

A = METODOLOGIA_DIR / "04_analises"
CAT = METODOLOGIA_DIR / "03_base_analitica" / "catalogo_dados"
RASTRO = A / "rastreabilidade_dissertacao.csv"
NUM = r"[−-]?\+?\d{1,3}(?:\.\d{3})*(?:,\d+)?"
NUM_EN = r"[−-]?\+?\d{1,3}(?:,\d{3})*(?:\.\d+)?"
MESES = ["jan.", "fev.", "mar.", "abr.", "maio", "jun.", "jul.", "ago.", "set.", "out.", "nov.", "dez."]


# ---------------------------------------------------------------- leitura
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _texto_run(r) -> str:
    """Texto de um `w:r`, com as mesmas regras do `python-docx` 1.2 (`CT_R.text`): `w:t`; `w:tab` e `w:ptab` → tab;
    `w:cr` e `w:br` de quebra de linha → nova linha (quebra de página ou coluna não entra); `w:noBreakHyphen` → hífen."""
    out = []
    for e in r:
        if e.tag == W + "t":
            out.append(e.text or "")
        elif e.tag in (W + "tab", W + "ptab"):
            out.append("\t")
        elif e.tag == W + "cr" or (e.tag == W + "br" and e.get(W + "type", "textWrapping") == "textWrapping"):
            out.append("\n")
        elif e.tag == W + "noBreakHyphen":
            out.append("-")
    return "".join(out)


def _texto_p(p) -> str:
    """Texto de um `w:p`: só os `w:r` e `w:hyperlink` filhos diretos, como o `Paragraph.text` do `python-docx`."""
    out = []
    for e in p:
        if e.tag == W + "r":
            out.append(_texto_run(e))
        elif e.tag == W + "hyperlink":
            out.append("".join(_texto_run(r) for r in e if r.tag == W + "r"))
    return "".join(out)


def _linhas_tabela(tbl) -> list[list[str]]:
    """Linhas de um `w:tbl` como o `Table.rows`/`_Row.cells` do `python-docx`: célula com `gridSpan` n aparece n vezes;
    célula com `vMerge` "continue" (ou sem valor) repete a célula de cima na mesma posição da grade."""
    grades: list[dict[int, tuple[int, object]]] = []  # por linha: posição na grade → (gridSpan, w:tc com o conteúdo)
    linhas = []
    for tr in (e for e in tbl if e.tag == W + "tr"):
        trpr = tr.find(W + "trPr")
        gb = trpr.find(W + "gridBefore") if trpr is not None else None
        pos = int(gb.get(W + "val")) if gb is not None else 0
        grade, cel = {}, []
        for tc in (e for e in tr if e.tag == W + "tc"):
            tcpr = tc.find(W + "tcPr")
            gs = tcpr.find(W + "gridSpan") if tcpr is not None else None
            span = int(gs.get(W + "val")) if gs is not None else 1
            vm = tcpr.find(W + "vMerge") if tcpr is not None else None
            alvo = tc
            if vm is not None and (vm.get(W + "val") or "continue") == "continue":
                # a célula de cima na mesma posição da grade já guarda a célula com o conteúdo (python-docx: `_tc_above`)
                if not grades or pos not in grades[-1]:
                    raise ValueError(f"vMerge sem célula acima na posição {pos}")
                alvo = grades[-1][pos][1]
            grade[pos] = (span, alvo)
            texto = "\n".join(_texto_p(p) for p in alvo if p.tag == W + "p").strip()
            cel += [texto] * span
            pos += span
        grades.append(grade)
        linhas.append(cel)
    return linhas


def ler_docx(caminho: Path) -> list:
    """Parágrafos e tabelas do corpo do .docx, na ordem. Só a biblioteca padrão (plano 0019: sem `python-docx`, que
    não está no `Pipfile.lock`); conferido igual ao `python-docx` na v11.4 e na v11.5 (`planos/0019/003_leitor_docx.py`)."""
    copia = DATA_ROOT_DIR / "tmp" / caminho.stem / caminho.name
    copia.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(caminho, copia)
    with zipfile.ZipFile(copia) as z:
        raiz = ET.fromstring(z.read("word/document.xml"))
    blocos = []
    for el in raiz.find(W + "body"):
        if el.tag == W + "p":
            t = _texto_p(el).strip()
            if t:
                blocos.append(("P", t))
        elif el.tag == W + "tbl":
            blocos.append(("T", _linhas_tabela(el)))
    return blocos


def tabela(blocos, titulo: str) -> list[list[str]]:
    for i, (k, x) in enumerate(blocos):
        if k == "P" and x.startswith(titulo + " –"):
            for k2, x2 in blocos[i + 1:i + 4]:
                if k2 == "T":
                    return x2
    raise SystemExit(f"✗ {titulo} não encontrada no .docx")


def secao(blocos, ini: str, fim: str) -> str:
    i = next(n for n, (k, x) in enumerate(blocos) if k == "P" and x.startswith(ini))
    j = next(n for n, (k, x) in enumerate(blocos) if k == "P" and x.startswith(fim) and n > i)
    return "\n".join(x for k, x in blocos[i:j] if k == "P")


def num(s: str) -> tuple[float, int]:
    """'1.234,5' → (1234.5, 1); '−3,7' → (-3.7, 1); '7,1%' → (7.1, 1)."""
    m = re.search(NUM, s.replace("−", "−"))
    if not m:
        raise ValueError(s)
    t = m.group(0).replace("−", "-").replace("+", "").replace(".", "")
    casas = len(t.split(",")[1]) if "," in t else 0
    return float(t.replace(",", ".")), casas


def sem_acento(s: str) -> str:
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")


def en(s: str | None) -> str | None:
    """Número no formato inglês ('34,000'; '7.1') → formato do documento em português ('34.000'; '7,1')."""
    if s is None:
        return None
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


# ---------------------------------------------------------------- saídas
def csv(rel: str, base: Path = A, **kw) -> pd.DataFrame:
    return pd.read_csv(base / rel, sep=kw.pop("sep", ";"), decimal=kw.pop("decimal", ","), **kw)


def rastro() -> dict[str, list[str]]:
    """arquivo de saída (relativo a 04_analises/ ou a Metodologia/) → elementos do .docx que o citam."""
    t = pd.read_csv(RASTRO, sep=";", dtype=str)
    out: dict[str, list[str]] = {}
    for _, r in t.iterrows():
        arq = str(r.arquivo_saida).replace("Metodologia/04_analises/", "").replace("Metodologia/", "")
        m = re.match(r"^(Tabela|Quadro|Gráfico|Figura) \d+", str(r.elemento))
        if m:
            out.setdefault(arq, []).append(m.group(0))
    return out


class Conf:
    def __init__(self):
        self.linhas = []

    def add(self, elemento: str, item: str, doc: str | None, saida: float | str | None, fonte: str, escala: float = 1.0):
        if doc is None:
            self.linhas.append((elemento, item, "", "" if saida is None else saida, fonte, "não encontrado"))
            return
        if saida is None or (isinstance(saida, float) and np.isnan(saida)):
            self.linhas.append((elemento, item, doc, "", fonte, "sem saída"))
            return
        if isinstance(saida, str):
            self.linhas.append((elemento, item, doc, saida, fonte, "igual" if saida.strip().lower() == doc.strip().lower() else "diferente"))
            return
        v, casas = num(doc)
        bruto = float(saida) * escala
        s = round(bruto, casas)
        ok = abs(bruto - v) <= 0.5 * 10 ** (-casas) + 1e-9
        txt = f"{s:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
        meio = ok and s != v
        self.linhas.append((elemento, item, doc, txt, fonte, "igual (empate no arredondamento do valor gravado)" if meio else "igual" if ok else "diferente"))


def cap(texto: str, padrao: str) -> str | None:
    m = re.search(padrao, texto)
    return m.group(1) if m else None


# ---------------------------------------------------------------- tabelas
def conferir(b) -> pd.DataFrame:
    c = Conf()
    R = rastro()

    def n(arq: str) -> str | None:
        """Número da tabela ou quadro do arquivo, pelo CSV de rastreabilidade."""
        el = [e for e in R.get(arq, []) if e.startswith(("Tabela", "Quadro"))]
        return el[0] if el else None

    def tab(arq: str):
        t = n(arq)
        if t is None:
            c.add("(sem rastreio)", arq, None, None, "arquivo fora do CSV de rastreabilidade")
            return None, None
        return t, tabela(b, t)

    # Tabela 3 — projeção IBGE (04.04)
    T, t = tab("04.04_taxas_idade/tab_projecao_ibge_2024_60mais.csv")
    if t:
        p = csv("04.04_taxas_idade/tab_projecao_ibge_2024_60mais.csv").set_index(["local", "ano"])
        nomes = {"Brasil": "Brasil", "Região Sul": "Sul", "Paraná": "PR", "Rio Grande do Sul": "RS", "Santa Catarina": "SC"}
        for r in t[1:]:
            k = (nomes.get(r[0], r[0]), int(r[1]))
            if k not in p.index:
                k = (r[0], int(r[1]))
            for j, col in ((2, "populacao_total"), (3, "populacao_60_mais"), (4, "proporcao_60_mais_pct")):
                c.add(T, f"{r[0]} {r[1]}: {col}", r[j], p.at[k, col] if k in p.index else None, "04.04 tab_projecao_ibge_2024_60mais.csv")
    # Tabela 4 — macrorregiões (04.13)
    T, t = tab("04.13_area_estudo/tab_macrorregioes_referencia.csv")
    if t:
        m = csv("04.13_area_estudo/tab_macrorregioes_referencia.csv").set_index("rotulo")
        # colunas pelo cabeçalho (plano 0022: a v11.10 acrescentou área e densidade antes da coluna de 60+)
        cab = [sem_acento(h).lower() for h in t[0]]
        pos = {}
        for col, chave in (("municipios", "municipios"), ("regioes_saude", "regioes de saude"), ("populacao_censo_2022", "populacao"),
                           ("area_km2", "area"), ("densidade_hab_km2", "densidade"), ("pct_60_mais_2022", "60 anos")):
            achou = [j for j, h in enumerate(cab) if h.startswith(chave)]
            if achou:
                pos[col] = achou[0]
        for r in t[1:]:
            if not r[0].isdigit():
                c.add(T, "total: municípios", r[pos["municipios"]], m.municipios.sum(), "04.13 (soma)")
                c.add(T, "total: regiões de saúde", r[pos["regioes_saude"]], m.regioes_saude.sum(), "04.13 (soma)")
                c.add(T, "total: população", r[pos["populacao_censo_2022"]], m.populacao_censo_2022.sum(), "04.13 (soma)")
                if "area_km2" in pos:
                    c.add(T, "total: área (km²)", r[pos["area_km2"]], m.area_km2.sum(), "04.13 (soma)")
                if "densidade_hab_km2" in pos:
                    c.add(T, "total: densidade (população ÷ área)", r[pos["densidade_hab_km2"]],
                          m.populacao_censo_2022.sum() / m.area_km2.sum(), "04.13 (soma)")
                continue
            x = m.loc[int(r[0])]
            c.add(T, f"{r[0]}. nome (sem acento: a base territorial do DATASUS não tem acento)", sem_acento(r[2]), sem_acento(str(x.macrorregiao)), "04.13")
            for col, j in pos.items():
                c.add(T, f"{r[0]}. {col}", r[j], x[col], "04.13 tab_macrorregioes_referencia.csv")
    # Quadro 1 — fontes (catálogo): período usado das fontes do SUS e datas de acesso
    T, t = tab("03_base_analitica/catalogo_dados/quadro_fontes.csv")
    if t:
        q = csv("quadro_fontes.csv", base=CAT, decimal=".")
        chave = {"AIH reduzida": ["SIH — AIH"], "arquivos PA": ["SIA — produção"], "arquivos AM": ["SIA — laudos"],
                 "PF e HB": ["CNES — profissionais", "CNES — habilitações"], "TabNet": ["TabNet CNES", "TabNet SIA"],
                 "Tabela de procedimentos": ["SIGTAP"], "Estimativas anuais": ["IBGE — estimativas"], "Censo Demográfico 2010": ["IBGE — Censo Demográfico 2010"],
                 "Censo Demográfico 2022": ["IBGE — Censo Demográfico 2022"], "Projeções": ["IBGE — Projeções"], "Malha": ["IBGE — malha"],
                 "região e macrorregião": ["DATASUS — município"]}

        def datas(s: str) -> set:
            return {(int(d), int(mm)) for _, mm, d in re.findall(r"(\d{4})-(\d{2})-(\d{2})", s)}

        def datas_doc(s: str) -> set:
            out, partes = set(), re.findall(r"(\d{1,2})(?: e (\d{1,2}))? (" + "|".join(re.escape(x) for x in MESES) + ")", s)
            for d1, d2, mes in partes:
                for d in (d1, d2):
                    if d:
                        out.add((int(d), MESES.index(mes) + 1))
            # "15 nov. a 6 dez." → só os extremos; o CSV também guarda só os extremos
            return out
        for r in t[1:]:
            k = next((v for kk, v in chave.items() if kk in r[0] + " " + r[1]), None)
            if k is None:
                c.add(T, f"{r[0][:40]}: acesso", r[4], None, "fonte não mapeada no catálogo")
                continue
            linhas = q[q.fonte.str.startswith(tuple(k))]
            ds = set().union(*[datas(str(x)) for x in linhas.data_acesso])
            dd = datas_doc(r[4])
            c.add(T, f"{r[0][:40]}: acesso em (dias)", r[4], r[4] if dd == ds else f"catálogo: {sorted(ds)}", "quadro_fontes.csv data_acesso")
            if k[0].startswith(("SIH", "SIA")):
                per = str(linhas.periodo_usado.iloc[0])
                a1, m1, a2, m2 = re.search(r"(\d{4})-(\d{2}) a (\d{4})-(\d{2})", per).groups()
                esperado = f"{MESES[int(m1) - 1]} {a1} a {MESES[int(m2) - 1]} {a2}"
                c.add(T, f"{r[0][:40]}: período usado", r[3].split(" (")[0], esperado, "quadro_fontes.csv periodo_usado")
    # Tabela 5 — fluxograma (04.14)
    T, t = tab("04.14_fluxo_selecao/tab_fluxo_selecao.csv")
    if t:
        f = csv("04.14_fluxo_selecao/tab_fluxo_selecao.csv").set_index("etapa")
        t5 = {r[0].split(".")[0]: r[2] for r in t[1:]}
        ref5 = {"1": f.at["A", "saida"], "2": f.at["C", "saida"], "3": f.at["D", "saida"], "4": f.at["D", "excluidos"],
                "5": f.at["E", "saida"], "6": f.at["F", "excluidos"], "7": f.at["F", "saida"], "8": f.at["G", "excluidos"],
                "9": f.at["G", "saida"], "10": f.at["P1", "saida"], "11": f.at["P2", "saida"]}
        for k, v in ref5.items():
            c.add(T, f"etapa {k}", t5.get(k), v, "04.14 tab_fluxo_selecao.csv")
    # Tabela 7 — instrumento (04.02)
    T, t = tab("04.02_qualidade_registro/tab5_cobertura_por_instrumento.csv")
    if t:
        i5 = csv("04.02_qualidade_registro/tab5_cobertura_por_instrumento.csv")
        nomes7 = {"individualizado": "I", "consolidado": "C", "procedimento principal": "P", "procedimento secundário": "S",
                  "psicossocial": "B", "domiciliar": "A"}
        campo = lambda s: "em outro campo" if str(s).startswith("não no PA_CIDPRI") else str(s)
        for r in t[1:]:
            k = next((v for kk, v in nomes7.items() if kk in r[0]), None)
            if r[0] == "Total":
                c.add(T, "total %", r[1], i5.pct_registros_sia.sum(), "04.02 tab5")
                continue
            x = i5[i5.pa_docorig == k]
            if x.empty:
                c.add(T, r[0], r[1], None, "instrumento não achado em tab5")
                continue
            c.add(T, f"{r[0][:40]}: % dos registros", r[1], x.pct_registros_sia.iloc[0], "04.02 tab5_cobertura_por_instrumento.csv")
            c.add(T, f"{r[0][:40]}: % com diagnóstico", r[2], x.pct_com_diagnostico.iloc[0], "04.02 tab5_cobertura_por_instrumento.csv")
            c.add(T, f"{r[0][:40]}: campo", r[3], campo(x.campo_diagnostico_no_instrumento.iloc[0]), "04.02 tab5 (\"não no PA_CIDPRI (CID em PA_CIDCAS)\" = em outro campo)")
    # Tabela 8 — definição de caso, 2010–2025 (04.08)
    T, t = tab("04.08_definicao_caso/tab_comparacao_uf_ano.csv")
    if t:
        u = csv("04.08_definicao_caso/tab_comparacao_uf_ano.csv")
        u = u[u.ano <= 2025].groupby("uf")[["so_cid", "ampliada"]].sum()
        if "Sul" not in u.index:
            u.loc["Sul"] = u.sum()
        nomes = {"Paraná": "PR", "Rio Grande do Sul": "RS", "Santa Catarina": "SC", "Sul": "Sul"}
        for r in t[1:]:
            k = nomes[r[0]]
            c.add(T, f"{r[0]}: só por diagnóstico", r[1], u.at[k, "so_cid"], "04.08 tab_comparacao_uf_ano.csv (≤ 2025)")
            c.add(T, f"{r[0]}: ampliada", r[2], u.at[k, "ampliada"], "04.08 tab_comparacao_uf_ano.csv (≤ 2025)")
            c.add(T, f"{r[0]}: razão", r[3], u.at[k, "ampliada"] / u.at[k, "so_cid"], "04.08 (ampliada ÷ só CID)")
    # Tabela 9 — conteúdo da APAC, 2024 (o CSV de rastreabilidade aponta o README da 04.09: recalculado do arquivo de procedimentos)
    T, t = tab("04.09_atendimentos_esperados/README.md")
    if t:
        t9 = conteudo_apac_2024()
        linhas9 = {"Apenas consulta": "so_consulta", "Consulta e tratamento": "consulta_e_tratamento", "Tratamento (03.03)": "tratamento",
                   "Dispensação": "dispensacao"}
        cols9 = {1: "PR", 2: "RS", 3: "SC"}
        for r in t[1:]:
            k = next((v for kk, v in linhas9.items() if r[0].startswith(kk)), None)
            for j, uf in cols9.items():
                c.add(T, f"{r[0][:35]} {uf}", r[j], t9.at[k, uf] if k else None, "arquivo de procedimentos, 2024, APAC-mês pela UF do arquivo (recalculado)")
    # Tabela 10 — hipótese secundária (04.18)
    T, t = tab("04.18_teste_sexo_codigo/tab_resultados.csv")
    if t:
        h = csv("04.18_teste_sexo_codigo/tab_resultados.csv")
        mapa10 = {"Principal": "Principal", "Só Santa Catarina": "S1", "Família de Poisson": "S2", "Pacientes": "S3", "2022 a 2024": "S4",
                  "Preditor com termos": "S5"}
        for r in t[1:]:
            pref = next((v for kk, v in mapa10.items() if r[0].startswith(kk)), None)
            x = h[h.analise.str.startswith(pref)] if pref else h.iloc[0:0]
            if x.empty:
                c.add(T, r[0], r[1], None, "análise não achada em tab_resultados")
                continue
            x = x.iloc[0]
            for j, (v, i_, s_) in ((1, ("I", "I_inf", "I_sup")), (2, ("hm_H40.1", "hm_H40.1_inf", "hm_H40.1_sup")), (3, ("hm_H40.2", "hm_H40.2_inf", "hm_H40.2_sup"))):
                vv = re.findall(NUM, r[j].replace("−", "−"))
                for k_, col in enumerate((v, i_, s_)):
                    c.add(T, f"{r[0][:30]}: {col}", vv[k_], x[col], "04.18 tab_resultados.csv")
            c.add(T, f"{r[0][:30]}: H0", r[4], "rejeitada" if str(x.h0_rejeitada) == "True" else "não rejeitada", "04.18 tab_resultados.csv")
    # Tabela 11 — por macrorregião, 2016–2025 (04.20; plano 0023): colunas pelo cabeçalho de duas linhas
    T, t = tab("04.20_descritiva_distribuicao/tab_descritiva_macro_ano.csv")
    if t:
        da = csv("04.20_descritiva_distribuicao/tab_descritiva_macro_ano.csv").set_index(["variavel", "macrorregiao"])
        ref = csv("04.13_area_estudo/tab_macrorregioes_referencia.csv").set_index("rotulo")
        grupo = [sem_acento(h).lower() for h in t[0]]
        medida = [sem_acento(h).lower() for h in t[1]]
        cols = []  # (posição, variável, medida)
        for j, (g_, m_) in enumerate(zip(grupo, medida)):
            var = "a" if g_.startswith("pacientes") else "b" if g_.startswith("registros") else None
            med = "mediana" if m_.startswith("mediana") else "minmax" if m_.startswith("minimo") else "cv" if m_.startswith("cv") else None
            if var and med:
                cols.append((j, var, med))
        if len(cols) != 6:
            c.add(T, "cabeçalho (6 colunas: mediana, mín.–máx. e CV de pacientes e registros)", None, len(cols), "cabeçalho do .docx")
        for r in t[2:]:
            if not r[0].isdigit():
                continue
            cd = ref.at[int(r[0]), "codigo"]
            c.add(T, f"{r[0]}. UF", r[1], str(ref.at[int(r[0]), "uf"]), "04.13 (nº do mapa → UF)")
            c.add(T, f"{r[0]}. nome (sem acento)", sem_acento(r[2]).lower(), sem_acento(str(ref.at[int(r[0]), "macrorregiao"])).lower(), "04.13 (nº do mapa → nome)")
            for j, var, med in cols:
                x = da.loc[(var, cd)]
                rot = f"{r[0]}. {'pacientes' if var == 'a' else 'registros'}"
                vv = re.findall(NUM, r[j])
                if med == "mediana":
                    c.add(T, f"{rot}: mediana", vv[0], x.mediana, "04.20 tab_descritiva_macro_ano.csv")
                    c.add(T, f"{rot}: IIQ (q3 − q1)", vv[1] if len(vv) > 1 else None, x.q3 - x.q1, "04.20 tab_descritiva_macro_ano.csv")
                elif med == "minmax":
                    c.add(T, f"{rot}: mínimo", vv[0], x.minimo, "04.20 tab_descritiva_macro_ano.csv")
                    c.add(T, f"{rot}: máximo", vv[1] if len(vv) > 1 else None, x.maximo, "04.20 tab_descritiva_macro_ano.csv")
                else:
                    c.add(T, f"{rot}: CV (%)", vv[0], x.cv_pct, "04.20 tab_descritiva_macro_ano.csv")
    # Tabela 12 — distribuição entre as 19 macrorregiões, 2022–2024 (04.20; plano 0023): linhas e colunas pelos rótulos
    T, t = tab("04.20_descritiva_distribuicao/tab_descritiva_entre_macros.csv")
    if t:
        de_ = csv("04.20_descritiva_distribuicao/tab_descritiva_entre_macros.csv").set_index("variavel")
        di_ = csv("04.20_descritiva_distribuicao/tab_distribuicao.csv").set_index(["variavel", "escala"])
        cab = [sem_acento(h).lower() for h in t[0]]
        colv = {j: ("a" if h.startswith("pacientes") else "b" if h.startswith("registros") else "c" if h.startswith("pessoas esperadas") else None)
                for j, h in enumerate(cab)}
        colv = {j: v for j, v in colv.items() if v}
        if sorted(colv.values()) != ["a", "b", "c"]:
            c.add(T, "cabeçalho (pacientes, registros, pessoas esperadas)", None, str(sorted(colv.values())), "cabeçalho do .docx")
        linhas12 = [("media", "entre", "media"), ("desvio-padrao", "entre", "dp"), ("mediana", "entre", "mediana"),
                    ("intervalo interquartil", "entre", "iiq"), ("minimo", "entre", "minimo"), ("maximo", "entre", "maximo"),
                    ("razao maximo/minimo", "entre", "razao_max_min"), ("coeficiente de variacao", "entre", "cv_pct"),
                    ("assimetria, escala original", "entre", "assimetria"), ("assimetria, escala logaritmica", "log", "assimetria"),
                    ("curtose em excesso, escala original", "entre", "curtose_excesso"),
                    ("curtose em excesso, escala logaritmica", "log", "curtose_excesso"),
                    ("shapiro–wilk, escala original", "original", "W"), ("shapiro–wilk, escala logaritmica", "log", "W")]
        vistos = set()
        for r in t[1:]:
            rot = sem_acento(r[0]).lower()
            # o rótulo mais longo que casa ("mediana" começa com "media")
            achou = max(((k, fonte, col) for k, fonte, col in linhas12 if rot.startswith(k)), key=lambda z: len(z[0]), default=None)
            if achou is None:
                c.add(T, f"linha '{r[0]}'", r[0], "sem linha correspondente na saída", "04.20")
                continue
            k, fonte, col = achou
            vistos.add(k)
            for j, var in colv.items():
                if fonte == "entre":
                    c.add(T, f"{r[0]}: {var}", r[j], de_.at[var, col], "04.20 tab_descritiva_entre_macros.csv")
                elif col == "W":
                    vv = re.findall(NUM, r[j])
                    c.add(T, f"{r[0]}: {var} W", vv[0], di_.at[(var, fonte), "W"], "04.20 tab_distribuicao.csv")
                    c.add(T, f"{r[0]}: {var} p", vv[1] if len(vv) > 1 else None, di_.at[(var, fonte), "p"], "04.20 tab_distribuicao.csv")
                else:
                    c.add(T, f"{r[0]}: {var}", r[j], di_.at[(var, fonte), col], "04.20 tab_distribuicao.csv")
        for k, _, _ in linhas12:
            if k not in vistos:
                c.add(T, f"linha esperada '{k}'", None, "está na saída", "04.20")
    # Tabela 13 — consolidada (04.06)
    T, t = tab("04.06_desigualdade/tab_macrorregioes_consolidada.csv")
    if t:
        tc = csv("04.06_desigualdade/tab_macrorregioes_consolidada.csv", comment="#").set_index("rotulo")
        for r in t[1:]:
            nn = int(r[0].split(".")[0])
            x = tc.loc[nn]
            nm = r[0][:30]
            c.add(T, f"{nm}: reg. 2010–12", r[1], x.taxa_pad_reg_2010_2012, "04.06 consolidada")
            c.add(T, f"{nm}: reg. 2022–24", r[2], x.taxa_pad_reg_2022_2024, "04.06 consolidada")
            oe = re.findall(NUM, r[3])
            c.add(T, f"{nm}: O/E reg.", oe[0], x.oe_reg_2022_2024, "04.06 consolidada")
            c.add(T, f"{nm}: O/E reg. IC inf", oe[1], x.oe_reg_ic95_inf, "04.06 consolidada")
            c.add(T, f"{nm}: O/E reg. IC sup", oe[2], x.oe_reg_ic95_sup, "04.06 consolidada")
            c.add(T, f"{nm}: O/E reg. sem H40.0", r[4], x.oe_reg_sem_h400, "04.06 consolidada")
            c.add(T, f"{nm}: taxa pac.", r[5], x.pac_taxa_padronizada, "04.06 consolidada")
            oe = re.findall(NUM, r[6])
            c.add(T, f"{nm}: O/E pac.", oe[0], x.pac_oe, "04.06 consolidada")
            c.add(T, f"{nm}: O/E pac. IC inf", oe[1], x.pac_oe_ic95_inf, "04.06 consolidada")
            c.add(T, f"{nm}: O/E pac. IC sup", oe[2], x.pac_oe_ic95_sup, "04.06 consolidada")
            c.add(T, f"{nm}: % esp.", r[7], x.pct_esperados_em_tratamento, "04.06 consolidada ← 04.09 tab_oe_externo")
    # Tabela 14 — procedimentos e referências (04.05)
    T, t = tab("04.05_validade/tab9_taxas_procedimento.csv")
    if t:
        tp = csv("04.05_validade/tab9_taxas_procedimento.csv").set_index("uf")
        ri = csv("04.05_validade/referencias_internacionais.csv")
        ufs = {"Rio Grande do Sul": "RS", "Santa Catarina": "SC", "Paraná": "PR", "Sul": "Sul"}
        for r in t[1:]:
            k = next((v for kk, v in ufs.items() if r[0].startswith(kk + ",")), None)
            if k:
                for j, col in ((1, "trabec"), (2, "cirurgias"), (3, "cirurgias_laser"), (4, "internacoes")):
                    c.add(T, f"{r[0][:25]}: {col}", r[j], tp.at[k, col] if k in tp.index else None, "04.05 tab9_taxas_procedimento.csv")
                continue
            pais = r[0].split(",")[0]
            for j, col in ((1, "trabec"), (2, "cirurgias"), (3, "cirurgias_laser"), (4, "internacoes")):
                if r[j] in ("–", "-", ""):
                    continue
                x = ri[(ri.pais == pais) & (ri.par_fig9 == col)]
                c.add(T, f"{pais}: {col}", re.search(NUM, r[j]).group(0), x.valor_por_100mil.iloc[0] if len(x) else None, "04.05 referencias_internacionais.csv")
    # Tabela 15 — 04.09
    e = csv("04.09_atendimentos_esperados/tab_esperado_uf_ano.csv").set_index(["uf", "ano"])
    T, t = tab("04.09_atendimentos_esperados/tab_esperado_uf_ano.csv")
    if t:
        cols = ["PR", "RS", "SC", "Sul"]
        for r in t[1:]:
            for j, uf in enumerate(cols, 1):
                if r[0].isdigit():
                    c.add(T, f"{uf} {r[0]}: % esperados", r[j], e.at[(uf, int(r[0])), "pct_esperados_em_tratamento"], "04.09 tab_esperado_uf_ano.csv")
                elif r[0].startswith("Pacientes"):
                    c.add(T, f"{uf} 2025: pacientes por mês", r[j], e.at[(uf, 2025), "pacientes_mes_medio"], "04.09 tab_esperado_uf_ano.csv")
                elif r[0].startswith("Pessoas"):
                    c.add(T, f"{uf} 2025: pessoas esperadas", r[j], e.at[(uf, 2025), "casos_esperados"], "04.09 tab_esperado_uf_ano.csv")
    # Tabela 16 — 04.10
    p = csv("04.10_projecao_demanda/tab_projecao_2030_2040_2050.csv")
    pS = p[p.territorio == "Sul"]
    T, t = tab("04.10_projecao_demanda/tab_projecao_2030_2040_2050.csv")
    if t:
        c.add(T, "2025 observado", t[1][1], e.at[("Sul", 2025), "pacientes_mes_medio"], "04.09 tab_esperado_uf_ano.csv")
        c.add(T, "2025 teto", t[1][4], e.at[("Sul", 2025), "casos_esperados"], "04.09 tab_esperado_uf_ano.csv (casos esperados 2025)")
        for r in t[2:]:
            a = int(r[0])
            g = lambda cen, teto=None: pS[(pS.cenario == cen) & (pS.ano == a) & ((pS.teto_cenario == float(teto.replace(",", "."))) if teto else True)].iloc[0]
            d, l, cb = g("demografico"), g("tendencia linear"), g("cobertura", "3,4")
            c.add(T, f"{a} demográfico", r[1], d.valor, "04.10 tab_projecao")
            for col, linha, nome in ((2, l, "linear"), (3, cb, "cobertura")):
                v = re.findall(NUM, r[col])
                c.add(T, f"{a} {nome}", v[0], linha.valor, "04.10 tab_projecao")
                c.add(T, f"{a} {nome} IC inf", v[1], linha.inf, "04.10 tab_projecao")
                c.add(T, f"{a} {nome} IC sup", v[2], linha.sup, "04.10 tab_projecao")
            c.add(T, f"{a} teto", r[4], cb.teto, "04.10 tab_projecao")
    # Tabela 17 — 04.10 validação
    v = csv("04.10_projecao_demanda/tab_validacao_fora_amostra.csv").set_index(["territorio", "modelo"])
    T, t = tab("04.10_projecao_demanda/tab_validacao_fora_amostra.csv")
    if t:
        terr = {"Sul": "Sul", "Rio Grande do Sul": "RS", "Santa Catarina": "SC", "Paraná": "PR"}
        for r in t[1:]:
            for j, mm in enumerate(["linear", "exponencial", "logistica", "gompertz"], 1):
                x = re.findall(NUM, r[j].replace("−", "−"))
                c.add(T, f"{r[0]} {mm}: MAPE", x[0], v.at[(terr[r[0]], mm), "mape_36_meses_pct"], "04.10 tab_validacao_fora_amostra.csv")
                c.add(T, f"{r[0]} {mm}: erro 2025", x[1], v.at[(terr[r[0]], mm), "erro_2025_pct"], "04.10 tab_validacao_fora_amostra.csv")
    # Tabela 18 — 04.15
    T, t = tab("04.15_validacao_pacientes/tab_efeito_numeros_dissertacao.csv")
    if t:
        ef = csv("04.15_validacao_pacientes/tab_efeito_numeros_dissertacao.csv")
        var = ["atual", "3c_limite_inferior_RS", "3d_sem_consulta"]

        def ef_v(variante, medida, terr_, per, col="valor"):
            s = ef[(ef.variante == variante) & ef.medida.str.startswith(medida) & (ef.territorio == terr_) & (ef.periodo.astype(str) == per)]
            return s.iloc[0][col]
        for r in t[1:]:
            for j, vv in enumerate(var, 1):
                if r[j] in ("–", "-", ""):
                    continue
                if r[0].startswith("Pacientes em tratamento"):
                    c.add(T, f"{r[0][:40]} ({vv})", r[j], ef_v(vv, "média mensal", "Sul", "2025"), "04.15 tab_efeito_numeros_dissertacao.csv")
                elif r[0].startswith("Variação"):
                    terr_ = {"Sul": "Sul", "Rio Grande do Sul": "RS", "Paraná": "PR"}[re.search(r"no (.+), 2025", r[0]).group(1)]
                    c.add(T, f"{r[0]} ({vv})", r[j], ef_v(vv, "% das pessoas", terr_, "2025", "pct_mudanca"), "04.15 pct_mudanca")
                elif r[0].startswith("Parcela"):
                    c.add(T, f"parte entre estados ({vv})", r[j], ef_v(vv, "% da variância", "Sul", "2022–2024"), "04.15")
                elif r[0].startswith("Amplitude"):
                    c.add(T, f"amplitude ({vv})", r[j], ef_v(vv, "taxa padronizada, amplitude", "Sul", "2022–2024"), "04.15")
    # Tabela 19 — 04.16
    T, t = tab("04.16_deslocamento/tab_propria_macro_2022_2024.csv")
    ref = csv("04.13_area_estudo/tab_macrorregioes_referencia.csv").set_index("rotulo").codigo
    if t:
        pr = csv("04.16_deslocamento/tab_propria_macro_2022_2024.csv")
        for r in t[1:]:
            cod = ref[int(r[0].split(".")[0])]
            for fonte, col_p, col_n in (("apac", 1, 2), ("sih", 3, 4)):
                x = pr[(pr.fonte == fonte) & (pr.macrorregiao == cod)]
                nn = int(x.n_local_identificavel.iloc[0]) if len(x) else 0
                c.add(T, f"{r[0][:30]} {fonte}: n com local", r[col_n], nn, "04.16 tab_propria_macro_2022_2024.csv")
                if r[col_p] in ("—", "-"):
                    c.add(T, f"{r[0][:30]} {fonte}: % própria (traço = n < 90)", "—", "—" if nn < 90 else "valor", "04.16 (regra do traço)")
                else:
                    c.add(T, f"{r[0][:30]} {fonte}: % própria", r[col_p], x["pct_própria macrorregião"].iloc[0], "04.16 tab_propria_macro_2022_2024.csv")
    # Tabela 20 — 04.17
    cm = pd.read_csv(A / "04.17_modelo_espacial/saida/comparacao_modelos.csv").set_index("modelo")
    T, t = tab("04.17_modelo_espacial/saida/comparacao_modelos.csv")
    if t:
        mapa18 = {"Aditivo: estado, BYM2 e RW2": "principal (estado + BYM2 + RW2)", "Sem efeito de área": "sem efeito de área (estado + RW2)",
                  "Sem efeito de estado": "sem efeito de estado (BYM2 + RW2)"}
        for r in t[1:]:
            k = mapa18.get(r[0]) or "interação Knorr-Held tipo " + r[0].split("tipo ")[1]
            for j, col in ((1, "waic"), (2, "dic"), (3, "lcpo")):
                c.add(T, f"{r[0]}: {col.upper()}", r[j], cm.at[k, col], "04.17 saida/comparacao_modelos.csv")
    # Tabela 21 — 04.17, regra e post hoc
    de = pd.read_csv(A / "04.17_modelo_espacial/saida/decisoes.csv").set_index("modelo")
    dm = pd.read_csv(A / "04.17_modelo_espacial/saida/decomposicao_melhor_interacao.csv").set_index("janela")
    ph = pd.read_csv(A / "04.17_modelo_espacial/saida_posthoc/t2_t3_quantidades_padrao.csv").set_index("analise")
    T, t = tab("04.17_modelo_espacial/saida/decisoes.csv")
    if t:
        mapa19 = {"Modelo aditivo (referência)": "principal", "Soma anual de pacientes-mês": "s1 soma de pacientes-mês",
                  "Registros, com H40.0": "s2a registros com H40.0", "Registros, sem H40.0": "s2b registros sem H40.0",
                  "Família de Poisson": "s3 Poisson", "Limite inferior do RS": "s4a limite inferior do RS (3c)",
                  "Sem consulta diagnóstica": "s4b sem consulta diagnóstica (3d)", "Região de saúde (69 áreas)": "região de saúde (69 áreas)"}
        post = {"interação tipo II": ("Knorr-Held II (binomial negativa)", "2016_2025"), "tipo IV, Poisson": ("Knorr-Held IV (Poisson)", "2016_2025"),
                "tipo IV, prioris escaladas": ("Knorr-Held IV (priores escalados)", "2016_2025"),
                "aditivo sem efeito de estado": ("aditivo sem efeito de estado", "2016_2025"),
                "tipo IV sem efeito de estado": ("Knorr-Held IV sem efeito de estado", "2016_2025"),
                "tipo IV sem anos de implantação": ("Knorr-Held IV sem os anos de implantação (NA)", "2016_2025"),
                "tipo IV, janela 2018–2025": ("Knorr-Held IV na janela 2018–2025", "2018_2025")}
        for r in t[1:]:
            fr = re.findall(NUM, r[2])
            if r[0].startswith("Interação tipo IV"):
                x = dm.loc["2016–2025"]
                c.add(T, "tipo IV: fração", fr[0], x.fracao_mediana, "04.17 decomposicao_melhor_interacao.csv")
                c.add(T, "tipo IV: IC inf", fr[1], x.q025, "04.17 decomposicao_melhor_interacao.csv")
                c.add(T, "tipo IV: IC sup", fr[2], x.q975, "04.17 decomposicao_melhor_interacao.csv")
                c.add(T, "tipo IV: P(fração < 0,5)", r[3], x.p_menor_05, "04.17 decomposicao_melhor_interacao.csv")
                c.add(T, "tipo IV: H1", r[4], "sim" if x.p_menor_05 > 0.95 else "não", "regra: P > 0,95")
                continue
            if r[0].startswith("Post hoc: "):
                nome, jan = post.get(r[0][len("Post hoc: "):], (None, None))
                if nome is None or nome not in ph.index:
                    c.add(T, r[0], r[2], None, "linha post hoc não mapeada")
                    continue
                x = ph.loc[nome]
                fonte = "04.17 saida_posthoc/t2_t3_quantidades_padrao.csv"
                c.add(T, f"{r[0]}: fração", fr[0], x[f"fracao_{jan}"], fonte)
                c.add(T, f"{r[0]}: IC inf", fr[1], x[f"fracao_{jan}_q025"], fonte)
                c.add(T, f"{r[0]}: IC sup", fr[2], x[f"fracao_{jan}_q975"], fonte)
                c.add(T, f"{r[0]}: P(fração < 0,5)", r[3], x[f"p_menor_05_{jan}"], fonte)
                c.add(T, f"{r[0]}: H1", r[4], "sim" if x[f"p_menor_05_{jan}"] > 0.95 else "não", "regra: P > 0,95")
                if r[5] not in ("–", "-"):
                    el, rd = re.findall(NUM, r[5])
                    c.add(T, f"{r[0]}: elevadas", el, x.n_elevado, fonte)
                    c.add(T, f"{r[0]}: reduzidas", rd, x.n_reduzido, fonte)
                continue
            x = de.loc[mapa19[r[0]]]
            c.add(T, f"{r[0]}: σ q2,5%", r[1], x.sigma_q025, "04.17 decisoes.csv")
            c.add(T, f"{r[0]}: fração", fr[0], x.fracao_estado_mediana, "04.17 decisoes.csv")
            c.add(T, f"{r[0]}: IC inf", fr[1], x.fracao_estado_q025, "04.17 decisoes.csv")
            c.add(T, f"{r[0]}: IC sup", fr[2], x.fracao_estado_q975, "04.17 decisoes.csv")
            c.add(T, f"{r[0]}: P(fração < 0,5)", r[3], x.p_fracao_menor_05, "04.17 decisoes.csv")
            c.add(T, f"{r[0]}: H1", r[4], "sim" if x.h1_sustentada else "não", "04.17 decisoes.csv")
            el, rd = re.findall(NUM, r[5])
            c.add(T, f"{r[0]}: elevadas", el, x.n_elevado, "04.17 decisoes.csv")
            c.add(T, f"{r[0]}: reduzidas", rd, x.n_reduzido, "04.17 decisoes.csv")
    # Tabela 22 — 04.17: RR aditivo (rr_area) e tipo IV e estabilidade (t5_classificacao)
    rr = pd.read_csv(A / "04.17_modelo_espacial/saida/rr_area.csv")
    rr = rr[rr.modelo == "principal"].set_index("area")
    t5 = pd.read_csv(A / "04.17_modelo_espacial/saida_posthoc/t5_classificacao.csv").set_index("area")
    T, t = tab("04.17_modelo_espacial/saida/rr_area.csv")
    if t:
        cls = {"registro elevado": "Acima", "registro reduzido": "Abaixo", "sem diferença detectada": "Sem diferença"}
        for r in t[1:]:
            a = int(r[0].split(".")[0])
            x, y = rr.loc[a], t5.loc[a]
            v3 = re.findall(NUM, r[1])
            c.add(T, f"{r[0][:25]}: RR aditivo", v3[0], x.rr_mediana, "04.17 saida/rr_area.csv")
            c.add(T, f"{r[0][:25]}: RR aditivo IC inf", v3[1], x.rr_q025, "04.17 saida/rr_area.csv")
            c.add(T, f"{r[0][:25]}: RR aditivo IC sup", v3[2], x.rr_q975, "04.17 saida/rr_area.csv")
            c.add(T, f"{r[0][:25]}: classe aditivo", r[2], cls[x.classificacao], "04.17 saida/rr_area.csv")
            v3 = re.findall(NUM, r[3])
            c.add(T, f"{r[0][:25]}: RR tipo IV", v3[0], y.rr_kh4, "04.17 saida_posthoc/t5_classificacao.csv")
            c.add(T, f"{r[0][:25]}: RR tipo IV IC inf", v3[1], y.rr_kh4_q025, "04.17 saida_posthoc/t5_classificacao.csv")
            c.add(T, f"{r[0][:25]}: RR tipo IV IC sup", v3[2], y.rr_kh4_q975, "04.17 saida_posthoc/t5_classificacao.csv")
            c.add(T, f"{r[0][:25]}: classe tipo IV", r[4], cls[y.classe_kh4], "04.17 saida_posthoc/t5_classificacao.csv")
            est = "sim" if (y.elevada_em_ambos_e_todas_sensibilidades or y.reduzida_em_ambos_e_todas_sensibilidades) else ""
            c.add(T, f"{r[0][:25]}: estável", r[5] or "(vazio)", est or "(vazio)", "04.17 saida_posthoc/t5_classificacao.csv")
    # Tabela 23 — 04.19
    T, t = tab("04.19_oferta_cnes/tab_comparacao_2022_2024.csv")
    if t:
        o = csv("04.19_oferta_cnes/tab_comparacao_2022_2024.csv").set_index("macrorregiao")
        for r in t[1:]:
            cod = ref[int(r[0].split(".")[0])]
            x = o.loc[cod]
            for j, col in ((1, "eti_100mil"), (2, "profissionais_distintos_100mil"), (3, "vinculos_100mil"),
                           (4, "estab_habilitados_glaucoma_media_anual"), (5, "taxa_padronizada_pacientes")):
                c.add(T, f"{r[0][:25]}: {col}", r[j], x[col], "04.19 tab_comparacao_2022_2024.csv")
    # Quadro 3 — lista de procedimentos (planos/0007)
    T, t = tab("00_planejamento/planos/0007/lista_procedimentos_glaucoma.csv")
    if t:
        lp = pd.read_csv(PLANOS_DIR / "0007" / "lista_procedimentos_glaucoma.csv", sep=";", decimal=",", dtype={"codigo": str},
                         encoding="utf-8-sig").set_index("codigo")
        for r in t[1:]:
            cod = re.sub(r"\D", "", r[0])
            if cod not in lp.index:
                c.add(T, r[0], r[2], None, "código fora da lista")
                continue
            x = lp.loc[cod]
            c.add(T, f"{r[0]}: registros", r[2], x.registros_total, "planos/0007/lista_procedimentos_glaucoma.csv")
            if r[3] not in ("–", "-", ""):
                c.add(T, f"{r[0]}: % com diagnóstico de glaucoma", r[3], x.pct_cid_glaucoma, "planos/0007/lista_procedimentos_glaucoma.csv")
    # Quadro 4 — dicionário da tabela do modelo; Tabela 24 (25 até a v11.10) — exemplo
    T, t = tab("03_base_analitica/catalogo_dados/dicionario_base_analitica.csv")
    if t:
        dic = csv("dicionario_base_analitica.csv", base=CAT, decimal=".")
        dic = dic[dic.tabelas.astype(str).str.contains("tab_entrada_modelo")].set_index("variavel")
        for r in t[1:]:
            ok = r[0] in dic.index
            c.add(T, f"variável {r[0]}", r[0], r[0] if ok else "fora do dicionário", "catalogo_dados/dicionario_base_analitica.csv")
            if ok:
                c.add(T, f"{r[0]}: descrição", r[1], str(dic.at[r[0], "descricao"]), "catalogo_dados/dicionario_base_analitica.csv")
    T, t = tab("03_base_analitica/catalogo_dados/exemplo_tabela_modelo.csv")
    if t:
        ex = csv("exemplo_tabela_modelo.csv", base=CAT).set_index(["nome", "ano"])
        for r in t[1:]:
            k = (r[0], int(r[1]))
            for j, col in ((2, "media_mensal"), (3, "esperado_media_mensal"), (4, "pacientes_mes"), (5, "populacao"), (6, "registros"),
                           (7, "esperado_registros")):
                c.add(T, f"{r[0]} {r[1]}: {col}", r[j], ex.at[k, col] if k in ex.index else None, "catalogo_dados/exemplo_tabela_modelo.csv")
    texto(b, c, e, p, v, cm, de, dm, rr, t5)
    return pd.DataFrame(c.linhas, columns=["elemento", "item", "valor_docx", "valor_saida", "fonte", "situacao"])


def conteudo_apac_2024() -> pd.DataFrame:
    """Tabela 9: APAC-mês de 2024 pela UF do arquivo PA, segundo o conteúdo (consulta 03.01, tratamento 03.03, colírio 06.04)."""
    from src.common.pacientes_apac import ARQUIVO
    from src.common.procedimentos_glaucoma import procedimentos_definicao
    incl, _ = procedimentos_definicao()
    d = pd.read_parquet(ARQUIVO, columns=["proc", "docorig", "autoriz", "uf", "ano", "mes"])
    d = d[(d.ano == 2024) & d.docorig.isin(["P", "S"]) & d.proc.isin(list(incl))]
    p = d.proc.astype(str)
    g = d.assign(c=p.str.startswith("0301"), t=p.str.startswith("0303"), f=p.str.startswith("0604")).groupby(
        ["uf", "autoriz", "mes"], observed=True)[["c", "t", "f"]].any().reset_index()
    cat = np.select([g.f, g.c & g.t, g.t, g.c], ["dispensacao", "consulta_e_tratamento", "tratamento", "so_consulta"], "outro")
    return g.assign(cat=cat).groupby(["cat", "uf"], observed=True).size().unstack(fill_value=0)


def cobertura_sia() -> dict:
    """Totais da varredura do PA na janela (mesmo cálculo da 04.02, `qualidade_registro.item2`, sem gravar nada)."""
    FORA = "fora do Sul / ignorado"  # mesmo rótulo da 04.02 (qualidade_registro.FORA)
    d = pd.read_parquet(DATA_PROCESSED_DIR / "sia_cobertura_cid.parquet")
    d = d[na_janela_analitica(d.ano.astype(int), d.mes.astype(int))]
    d = d[d.macro_estab != FORA]
    out = {}
    for nome, x in (("todos", d), ("oftalmo", d[d.grupo.isin(["oftalmologia", "glaucoma"])])):
        tot = x.groupby(["macro_estab", "ano"]).registros.sum().unstack()
        com = x[x.cid_preenchido].groupby(["macro_estab", "ano"]).registros.sum().unstack().reindex_like(tot).fillna(0)
        pct = (com / tot * 100).where(tot >= 30)
        out[nome] = {"sul": 100 * x[x.cid_preenchido].registros.sum() / x.registros.sum(), "min": float(np.nanmin(pct.to_numpy())),
                     "max": float(np.nanmax(pct.to_numpy()))}
    ap = d[(d.grupo == "glaucoma") & d.docorig.isin(["P", "S"])]
    out["apac_sem_cid"] = int(ap[~ap.cid_preenchido].registros.sum())
    out["apac_com_cid"] = int(ap[ap.cid_preenchido].registros.sum())
    out["apac_pct_cid"] = 100 * d[d.docorig.isin(["P", "S"]) & d.cid_preenchido].registros.sum() / d[d.docorig.isin(["P", "S"])].registros.sum()
    return out


def cid_e_procedimento() -> dict:
    """Registros do SIA com CID de glaucoma e procedimento da lista (a conferência entre extratores do cubo), na janela e no arquivo."""
    from src.common.pacientes_apac import ARQUIVO
    d = pd.read_parquet(ARQUIVO, columns=["ano", "mes", "cid_glaucoma"])
    d = d[d.cid_glaucoma]
    return {"janela": int(na_janela_analitica(d.ano.astype(int), d.mes.astype(int)).sum()), "arquivo": len(d)}


# ---------------------------------------------------------------- texto
def texto(b, c: Conf, e, p, v, cm, de, dm, rr, t5) -> None:
    cod = csv("04.13_area_estudo/tab_macrorregioes_referencia.csv").set_index("rotulo").codigo  # nº do mapa → código
    f = csv("04.14_fluxo_selecao/tab_fluxo_selecao.csv").set_index("etapa")
    g = lambda terr, cen, a, teto="3,4": p[(p.territorio == terr) & (p.cenario == cen) & (p.ano == a) & ((p.teto_cenario == float(teto.replace(",", "."))) if cen != "demografico" else True)].iloc[0]

    # 6.4 — cobertura do diagnóstico nas APAC por estado (v11.11, plano 0026)
    s64 = secao(b, "6.4.", "6.5.")
    cid = csv("04.02_qualidade_registro/tab2_cid_apac_glaucoma_uf_ano.csv").set_index("ano")
    c.add("6.4", "APAC de glaucoma com diagnóstico: Paraná (máximo até 2025, %)", cap(s64, r"cobertura de (" + NUM + r")% no Paraná"), cid.loc[:2025, "PR"].max(), "04.02 tab2 uf_ano")
    msc = cid.loc[2015:2025, "SC"].max()
    c.add("6.4", "APAC de glaucoma com diagnóstico: Santa Catarina 'quase 100%' (máximo 2015–2025 entre 99% e 100%)", cap(s64, r"a (quase 100)% em Santa Catarina"),
          "quase 100" if 99 <= msc < 100 else f"{msc:.1f}", f"04.02 tab2 uf_ano (máximo {msc:.1f}%)")

    # 6.9 (antiga 7.1; o primeiro parágrafo da 6.9 da v11.11 é o conteúdo da 7.1 da v11.10)
    s = secao(b, "6.9.", "6.10.")
    T = "6.9"
    ce = cid_e_procedimento()
    c.add(T, "CID e procedimento nos dois extratores, janela", cap(s, r"idêntico \((" + NUM + r") registros\)"), ce["janela"],
          "arquivo de procedimentos, cid_glaucoma, até 2026-08 (= conferência do cubo, que cobre o arquivo inteiro: " + f"{ce['arquivo']:,})".replace(",", "."))

    # 7.2 (7.3 até a v11.10; totais da janela inteira)
    s = secao(b, "7.2.", "7.3.")
    T = "7.2"
    cs = cobertura_sia()
    c.add(T, "registros ambulatoriais com diagnóstico, Sul (%)", cap(s, r"(" + NUM + r")% dos registros ambulatoriais do Sul"), cs["todos"]["sul"], "varredura do PA (04.02), janela")
    c.add(T, "macrorregião-ano: mínimo (%)", cap(s, r"variação de (" + NUM + r")% a " + NUM + r"% entre macrorregiões"), cs["todos"]["min"], "varredura do PA (04.02), células ≥ 30")
    c.add(T, "macrorregião-ano: máximo (%)", cap(s, r"variação de " + NUM + r"% a (" + NUM + r")% entre macrorregiões"), cs["todos"]["max"], "varredura do PA (04.02), células ≥ 30")
    c.add(T, "oftalmológicos com diagnóstico (%)", cap(s, r"oftalmológicos a proporção é de (" + NUM + r")%"), cs["oftalmo"]["sul"], "varredura do PA (04.02), janela")
    c.add(T, "oftalmológicos: mínimo (%)", cap(s, r"com variação de (" + NUM + r")% a " + NUM + r"%\. A Tabela"), cs["oftalmo"]["min"], "varredura do PA (04.02), células ≥ 30")
    c.add(T, "oftalmológicos: máximo (%)", cap(s, r"com variação de " + NUM + r"% a (" + NUM + r")%\. A Tabela"), cs["oftalmo"]["max"], "varredura do PA (04.02), células ≥ 30")
    i5 = csv("04.02_qualidade_registro/tab5_cobertura_por_instrumento.csv").set_index("pa_docorig")
    c.add(T, "APAC (procedimento principal) com diagnóstico (%)", cap(s, r"As APAC trazem diagnóstico em (" + NUM + r")%"), i5.at["P", "pct_com_diagnostico"], "04.02 tab5 (APAC principal, como na Tabela 7)")
    c.add(T, "RS 2016 (%)", cap(s, r"entre (" + NUM + r")% em 2016"), cid.at[2016, "RS"], "04.02 tab2 uf_ano")
    c.add(T, "RS 2025 (%)", cap(s, r"em 2016 e (" + NUM + r")% em 2025"), cid.at[2025, "RS"], "04.02 tab2 uf_ano")
    c.add(T, "SC 2015 (%)", cap(s, r"entre (" + NUM + r")% em 2015"), cid.at[2015, "SC"], "04.02 tab2 uf_ano")
    c.add(T, "SC fim da série (2023–2026) mínimo (%)", cap(s, r"2015 e (" + NUM + r")% a " + NUM + r"% em Santa"), cid.loc[2023:2026, "SC"].min(), "04.02 tab2 uf_ano (anos ≥ 99%: 2023 em diante)")
    c.add(T, "SC fim da série (2023–2026) máximo (%)", cap(s, r"2015 e " + NUM + r"% a (" + NUM + r")% em Santa"), cid.loc[2023:2026, "SC"].max(), "04.02 tab2 uf_ano")
    c.add(T, "PR máximo da série (%)", cap(s, r"preenchido em (" + NUM + r")% dos registros do Paraná"), cid.loc[:2025, "PR"].max(), "04.02 tab2 uf_ano (≤ 2025)")
    cm2 = csv("04.02_qualidade_registro/tab2_cid_apac_glaucoma_macro_ano.csv", index_col=0)
    nulos = [a for a in cid.index if (cid.loc[a, ["PR", "RS", "SC"]] == 0).all()]
    c.add(T, "anos com proporção nula nos três estados", cap(s, r"Entre (\d{4} e \d{4}) a proporção é nula nos três"),
          f"{min(nulos)} e {max(nulos)}" if nulos == list(range(min(nulos), max(nulos) + 1)) else ", ".join(map(str, nulos)),
          "04.02 tab2 uf_ano (anos com 0,0 nos três; 2014: RS 5,4)")
    lin = lambda nome: cm2.loc[[i for i in cm2.index if i == f"RS · {nome}"][0]]
    anos = lambda a0, a1: [str(a) for a in range(a0, a1 + 1)]
    ss = pd.concat([lin("Serra")[anos(2016, 2025)], lin("Sul")[anos(2016, 2025)]])
    c.add(T, "Serra e Sul (RS): mínimo 2016–2025 (%)", cap(s, r"Serra e Sul, no Rio Grande do Sul, ficam em (" + NUM + r")%"), ss.min(),
          "04.02 tab2 macro_ano (período não declarado no texto; 2016–2025, como o RS na mesma frase)")
    va = lin("Vales")
    ate = max(a for a in range(2016, 2026) if (va[anos(2016, a)] == 100).all())
    c.add(T, "Vales (RS): último ano com 100% desde 2016", cap(s, r"Vales também até (\d{4})"), str(ate), "04.02 tab2 macro_ano")
    c.add(T, "Vales (RS): mínimo depois (2023–2025, %)", cap(s, r"com (" + NUM + r")% a " + NUM + r"% depois"), va[anos(ate + 1, 2025)].min(), "04.02 tab2 macro_ano")
    c.add(T, "Vales (RS): máximo depois (2023–2025, %)", cap(s, r"com " + NUM + r"% a (" + NUM + r")% depois"), va[anos(ate + 1, 2025)].max(), "04.02 tab2 macro_ano")
    met = cm2.loc[[i for i in cm2.index if "Metropolitana" in i][0], anos(2017, 2025)]
    c.add(T, "Metropolitana 2017–2025 mínimo (%)", cap(s, r"permanece entre (" + NUM + r")% e " + NUM + r"% de 2017 a 2025"), met.min(), "04.02 tab2 macro_ano")
    c.add(T, "Metropolitana 2017–2025 máximo (%)", cap(s, r"permanece entre " + NUM + r"% e (" + NUM + r")% de 2017 a 2025"), met.max(), "04.02 tab2 macro_ano")
    c.add(T, "APAC de glaucoma sem diagnóstico", cap(s, r"Ao todo, (" + NUM + r") registros de autorização"), cs["apac_sem_cid"], "varredura do PA (04.02), janela")
    c.add(T, "APAC de glaucoma com diagnóstico", cap(s, r"contra (" + NUM + r") que têm"), cs["apac_com_cid"], "varredura do PA (04.02), janela")

    # 7.3 (7.4 até a v11.10)
    s = secao(b, "7.3.", "7.4.")
    T = "7.3"
    c.add(T, "base por diagnóstico", cap(s, r"passa de (" + NUM + r") para"), f.at["C", "saida"], "04.14 etapa C")
    c.add(T, "base ampliada", cap(s, r"para (" + NUM + r") registros"), f.at["E", "saida"], "04.14 etapa E")
    c.add(T, "só por procedimento", cap(s, r"dos quais (" + NUM + r") são"), f.at["D", "saida"], "04.14 etapa D")
    u = csv("04.08_definicao_caso/tab_comparacao_uf_ano.csv")
    u = u[u.ano <= 2025]
    uu = u.groupby("uf")[["so_cid", "ampliada"]].sum()
    c.add(T, "acréscimo Sul 2010–2025 (%)", cap(s, r"o acréscimo é de (" + NUM + r")%"), 100 * (uu.ampliada.sum() / uu.so_cid.sum() - 1), "04.08 (≤ 2025)")
    for uf, pad in (("PR", r"tem (" + NUM + r") vezes os registros"), ("RS", r"Rio Grande do Sul, (" + NUM + r") vez"), ("SC", r"Santa Catarina, (" + NUM + r") vez")):
        c.add(T, f"razão {uf}", cap(s, pad), uu.at[uf, "ampliada"] / uu.at[uf, "so_cid"], "04.08 (≤ 2025)")
    r_ = u.set_index(["uf", "ano"]).razao_ampliada_cid
    c.add(T, "PR 2016+ razão mínima", cap(s, r"tem de (" + NUM + r") a " + NUM + r" vezes"), r_.loc["PR"].loc[2016:2025].min(), "04.08 razao_ampliada_cid")
    c.add(T, "PR 2016+ razão máxima", cap(s, r"tem de " + NUM + r" a (" + NUM + r") vezes"), r_.loc["PR"].loc[2016:2025].max(), "04.08 razao_ampliada_cid")
    c.add(T, "RS razão mínima", cap(s, r"razão fica entre (" + NUM + r") e"), r_.loc["RS"].loc[2011:2025].min(), "04.08 razao_ampliada_cid (2011–2025; período não declarado no texto, 2010 = 5,16 fora)")
    c.add(T, "RS razão máxima", cap(s, r"razão fica entre " + NUM + r" e (" + NUM + r") e diminui"), r_.loc["RS"].loc[2011:2025].max(), "04.08 razao_ampliada_cid (2011–2025; período não declarado no texto, 2010 = 5,16 fora)")
    c.add(T, "SC 2016+ razão mínima", cap(s, r"fica entre (" + NUM + r") e " + NUM + r" desde 2016"), r_.loc["SC"].loc[2016:2025].min(), "04.08 razao_ampliada_cid")
    c.add(T, "SC 2016+ razão máxima", cap(s, r"fica entre " + NUM + r" e (" + NUM + r") desde 2016"), r_.loc["SC"].loc[2016:2025].max(), "04.08 razao_ampliada_cid")
    rp = csv("04.08_definicao_caso/tab_recuperados_procedimento.csv", dtype={"proc": str}).set_index("proc")
    c.add(T, "recuperados: acompanhamento", cap(s, r"responde por (" + NUM + r") deles"), rp.at["0303050012", "total"], "04.08 tab_recuperados_procedimento.csv")
    c.add(T, "recuperados: acompanhamento PR", cap(s, r"deles, (" + NUM + r") no Paraná"), rp.at["0303050012", "PR"], "04.08 tab_recuperados_procedimento.csv")
    c.add(T, "recuperados: consulta", cap(s, r"reavaliação por (" + NUM + r")"), rp.at["0301010102", "total"], "04.08 tab_recuperados_procedimento.csv")
    c.add(T, "recuperados: teste de provocação", cap(s, r"glaucoma soma (" + NUM + r") registros"), rp.at["0211060208", "total"], "04.08 tab_recuperados_procedimento.csv")
    c.add(T, "recuperados: teste de provocação RS", cap(s, r"recuperados, (" + NUM + r") no Rio Grande"), rp.at["0211060208", "RS"], "04.08 tab_recuperados_procedimento.csv")
    lp = pd.read_csv(PLANOS_DIR / "0007" / "lista_procedimentos_glaucoma.csv", sep=";", decimal=",", dtype={"codigo": str}, encoding="utf-8-sig").set_index("codigo")
    c.add(T, "teste de provocação: outro CID (%)", cap(s, r"lista: (" + NUM + r")% dos seus"), lp.at["0211060208", "pct_outro_cid"], "planos/0007 lista (Quadro 3)")
    t6 = csv("04.04_taxas_idade/tab6_taxas_uf_ano.csv").set_index(["uf", "ano"])
    c.add(T, "PR 2022 só diagnóstico (por 100 mil)", cap(s, r"2022 passa de (" + NUM + r") para"),
          csv("04.04_taxas_idade/_definicao_cid/tab6_taxas_uf_ano.csv").set_index(["uf", "ano"]).at[("PR", 2022), "taxa_padronizada"],
          "04.04 _definicao_cid/tab6_taxas_uf_ano.csv (definição só por diagnóstico, guardada no plano 0007)")
    c.add(T, "PR 2022 ampliada (por 100 mil)", cap(s, r"2022 passa de " + NUM + r" para (" + NUM + r") registros"), t6.at[("PR", 2022), "taxa_padronizada"], "04.04 tab6_taxas_uf_ano.csv")

    # 7.10 (7.11 até a v11.10) — parágrafos da seção descritiva (04.20 e série anual da 04.11; plano 0023)
    s11 = secao(b, "7.10.", "7.11.")
    T = "7.10"
    da = csv("04.20_descritiva_distribuicao/tab_descritiva_macro_ano.csv").set_index(["variavel", "macrorregiao"])
    de_ = csv("04.20_descritiva_distribuicao/tab_descritiva_entre_macros.csv").set_index("variavel")
    di_ = csv("04.20_descritiva_distribuicao/tab_distribuicao.csv").set_index(["variavel", "escala"])
    sd = csv("04.20_descritiva_distribuicao/tab_superdispersao.csv")
    pa = csv("04.11_pacientes_macrorregiao/tab_pacientes_macro_ano.csv").set_index(["macrorregiao", "ano"]).taxa_padronizada
    F20, F11 = "04.20 tab_descritiva_macro_ano.csv", "04.11 tab_pacientes_macro_ano.csv (taxa_padronizada)"
    c.add(T, "Vale do Itajaí: CV pacientes (%)", cap(s11, r"Vale do Itajaí tem coeficiente de variação de (" + NUM + r")%"), da.at[("a", "SC-4216"), "cv_pct"], F20)
    c.add(T, "Vale do Itajaí: CV registros (%)", cap(s11, r"pacientes e de (" + NUM + r")% na de registros"), da.at[("b", "SC-4216"), "cv_pct"], F20)
    c.add(T, "Foz do Rio Itajaí: CV pacientes (%)", cap(s11, r"Foz do Rio Itajaí, de (" + NUM + r")% na de pacientes"), da.at[("a", "SC-4215"), "cv_pct"], F20)
    c.add(T, "Serra (RS): taxa de pacientes 2016", cap(s11, r"na Serra, a taxa de pacientes vai de (" + NUM + r") por"), pa.at[("RS-4310", 2016)], F11)
    c.add(T, "Serra (RS): taxa de pacientes 2025", cap(s11, r"em 2016 a (" + NUM + r") em 2025"), pa.at[("RS-4310", 2025)], F11)
    c.add(T, "Sul (RS): taxa de pacientes 2016", cap(s11, r"e no Sul, de (" + NUM + r") a"), pa.at[("RS-4309", 2016)], F11)
    c.add(T, "Sul (RS): taxa de pacientes 2025", cap(s11, r"e no Sul, de " + NUM + r" a (" + NUM + r")"), pa.at[("RS-4309", 2025)], F11)
    c.add(T, "Serra (RS): CV pacientes (%)", cap(s11, r"\((" + NUM + r")% na Serra"), da.at[("a", "RS-4310"), "cv_pct"], F20)
    c.add(T, "Sul (RS): CV pacientes (%)", cap(s11, r"na Serra e (" + NUM + r")% no Sul\)"), da.at[("a", "RS-4309"), "cv_pct"], F20)
    c.add(T, "Serra e Sul (RS): CV pacientes acima de 50%", cap(s11, r"passa de (" + NUM + r")% \("),
          "50" if min(da.at[("a", "RS-4310"), "cv_pct"], da.at[("a", "RS-4309"), "cv_pct"]) > 50 else "não", F20 + " (os dois CV > 50)")
    c.add(T, "Serra Catarinense: CV pacientes (%)", cap(s11, r"Serra Catarinense chega a (" + NUM + r")%"), da.at[("a", "SC-4218"), "cv_pct"], F20)
    medb, meda = da.loc["b"].mediana, da.loc["a"].mediana
    c.add(T, "Serra (RS): mediana da taxa de registros", cap(s11, r"taxa de registros do Sul, (" + NUM + r") por"), medb.at["RS-4310"], F20)
    c.add(T, "Serra (RS): a maior mediana de registros das 19", cap(s11, r"tem a (maior) mediana da taxa de registros"),
          "maior" if medb.idxmax() == "RS-4310" else f"{int(medb.rank(ascending=False).at['RS-4310'])}ª maior", F20)
    c.add(T, "Serra (RS): mediana da taxa de pacientes", cap(s11, r"uma das menores de pacientes, (" + NUM + r")"), meda.at["RS-4310"], F20)
    pos = int(meda.rank(method="min").at["RS-4310"])
    c.add(T, "Serra (RS): 'uma das menores' medianas de pacientes (posição entre as 19, da menor)", cap(s11, r"e (uma das menores) de pacientes"),
          "uma das menores" if pos <= 3 else f"{pos}ª menor", F20 + f" ({pos}ª menor)")
    F = "04.20 tab_descritiva_entre_macros.csv"
    for var, pad_m, pad_md in (("a", r"com (" + NUM + r") contra " + NUM + r" pacientes", r"com " + NUM + r" contra (" + NUM + r") pacientes"),
                               ("b", r"(" + NUM + r") contra " + NUM + r" registros", r"pacientes por 100\.000, " + NUM + r" contra (" + NUM + r") registros"),
                               ("c", r"e (" + NUM + r")% contra " + NUM + r"% das pessoas", r"e " + NUM + r"% contra (" + NUM + r")% das pessoas")):
        c.add(T, f"média ({var})", cap(s11, pad_m), de_.at[var, "media"], F)
        c.add(T, f"mediana ({var})", cap(s11, pad_md), de_.at[var, "mediana"], F)
    c.add(T, "razão máx./mín.: menor das três", cap(s11, r"menor valor vai de (" + NUM + r") a"), de_.razao_max_min.min(), F)
    c.add(T, "razão máx./mín.: maior das três", cap(s11, r"menor valor vai de " + NUM + r" a (" + NUM + r")"), de_.razao_max_min.max(), F)
    po, pl = di_.xs("original", level="escala"), di_.xs("log", level="escala")
    F = "04.20 tab_distribuicao.csv"
    c.add(T, "Shapiro–Wilk original: menor p", cap(s11, r"nas três medidas \(p de (" + NUM + r") a"), po.p.min(), F)
    c.add(T, "Shapiro–Wilk original: maior p", cap(s11, r"nas três medidas \(p de " + NUM + r" a (" + NUM + r")\)"), po.p.max(), F)
    c.add(T, "assimetria no log: menor", cap(s11, r"assimetria cai para (" + NUM + r") a"), pl.assimetria.min(), F)
    c.add(T, "assimetria no log: maior", cap(s11, r"assimetria cai para " + NUM + r" a (" + NUM + r")"), pl.assimetria.max(), F)
    c.add(T, "Shapiro–Wilk log: menor p", cap(s11, r"não a rejeita \(p de (" + NUM + r") a"), pl.p.min(), F)
    c.add(T, "Shapiro–Wilk log: maior p", cap(s11, r"não a rejeita \(p de " + NUM + r" a (" + NUM + r")\)"), pl.p.max(), F)
    w_ = cap(s11, r"com W de (" + NUM + r") nas duas")
    c.add(T, "W original, pacientes (a)", w_, po.at["a", "W"], F)
    c.add(T, "W original, % esperados (c)", w_, po.at["c", "W"], F)
    c.add(T, "curtose em excesso no log, registros (b)", cap(s11, r"curtose em excesso de (" + NUM + r")"), pl.at["b", "curtose_excesso"], F)
    ent = csv("04.11_pacientes_macrorregiao/tab_pacientes_macro_2022_2024.csv").set_index("macrorregiao").taxa_padronizada
    top2 = set(ent.sort_values(ascending=False).index[:2])
    c.add(T, "cauda direita (pacientes): as duas maiores", cap(s11, r"puxada pela (Noroeste do Paraná e pela Sul de Santa Catarina)"),
          "Noroeste do Paraná e pela Sul de Santa Catarina" if top2 == {"PR-4106", "SC-4210"} else ", ".join(sorted(top2)),
          "04.11 tab_pacientes_macro_2022_2024.csv (valores da 04.20, a)")
    # o "oito" do salto (plano 0023, sem saída) saiu do texto no plano 0024: a frase agora remete ao Gráfico 15, sem número
    rot = {"pacientes-mês": r"de (" + NUM + r") para a soma anual", "registros por ano": r"e de (" + NUM + r") para os registros anuais",
           "média mensal": r"de (" + NUM + r") para a média mensal de pacientes"}
    for chave, pad in rot.items():
        lin = sd[sd.contagem.str.startswith(chave)]
        c.add(T, f"superdispersão: {chave} (χ² de Pearson ÷ gl)", cap(s11, pad), lin.razao_pearson_gl.iloc[0] if len(lin) else None, "04.20 tab_superdispersao.csv")

    # 7.12 (7.13 até a v11.10) — internação e cirurgia não são medidas independentes (04.05 item 9b; plano 0026)
    s12 = secao(b, "7.12.", "7.13.")
    T = "7.12"
    sb = csv("04.05_validade/tab9b_sobreposicao_internacao_cirurgia.csv").set_index("territorio").loc["Sul"]
    F9 = "04.05 tab9b_sobreposicao_internacao_cirurgia.csv (Sul)"
    c.add(T, "internações 2022–2024 com cirurgia da Tabela 14", cap(s12, r"(" + NUM + r") das " + NUM + r" internações de 2022"), sb.internacoes_com_cirurgia_ou_laser, F9)
    c.add(T, "internações SIH 2022–2024", cap(s12, r"das (" + NUM + r") internações de 2022"), sb.internacoes_sih, F9)
    c.add(T, "internações com cirurgia (%)", cap(s12, r"\((" + NUM + r")%\) têm como procedimento"), 100 * sb.internacoes_com_cirurgia_ou_laser / sb.internacoes_sih, F9 + " (razão das contagens)")
    c.add(T, "SIH nas trabeculectomias (%)", cap(s12, r"o SIH responde por (" + NUM + r")% das trabeculectomias"), 100 * sb.trabec_sih / (sb.trabec_sia + sb.trabec_sih), F9 + " (razão das contagens)")

    # 7.13 (7.14 até a v11.10)
    m = csv("04.09_atendimentos_esperados/tab_oe_externo_macro_2022_2024.csv").set_index("macrorregiao")
    s14 = secao(b, "7.13.", "7.14.")
    T = "7.13"
    c.add(T, "pacientes por mês 2025, Sul (cerca de)", cap(s14, r"cerca de (" + NUM + r") pessoas estavam"), round(e.at[("Sul", 2025), "pacientes_mes_medio"], -2), "04.09")
    c.add(T, "% esperados Sul 2025", cap(s14, r"no Sul, (" + NUM + r")% das cerca"), e.at[("Sul", 2025), "pct_esperados_em_tratamento"], "04.09")
    c.add(T, "esperados Sul 2025 (mil)", cap(s14, r"cerca de (" + NUM + r") mil esperadas"), e.at[("Sul", 2025), "casos_esperados"] / 1000, "04.09")
    c.add(T, "estados: mínimo 2025", cap(s14, r"entre (" + NUM + r")% e"), min(e.at[(u_, 2025), "pct_esperados_em_tratamento"] for u_ in ("PR", "RS", "SC")), "04.09")
    c.add(T, "estados: máximo 2025", cap(s14, r"entre " + NUM + r"% e (" + NUM + r")%"), max(e.at[(u_, 2025), "pct_esperados_em_tratamento"] for u_ in ("PR", "RS", "SC")), "04.09")
    c.add(T, "RS 2014", cap(s14, r"passa de (" + NUM + r")% para"), e.at[("RS", 2014), "pct_esperados_em_tratamento"], "04.09")
    c.add(T, "RS 2025", cap(s14, r"passa de " + NUM + r"% para (" + NUM + r")%"), e.at[("RS", 2025), "pct_esperados_em_tratamento"], "04.09")
    c.add(T, "só primário, Sul 2025", cap(s14, r"Sul em 2025 é de (" + NUM + r")%"), e.at[("Sul", 2025), "pct_esperados_em_tratamento_primario"], "04.09 (*_primario)")
    c.add(T, "macro mínimo 2022–24 (RS · Sul)", cap(s14, r"vai de (" + NUM + r")%, na macrorregião Sul"), m.at["RS-4309", "pct_esperados_em_tratamento"], "04.09 tab_oe_externo")
    c.add(T, "macro máximo 2022–24 (PR · Noroeste)", cap(s14, r"a (" + NUM + r")%, na Noroeste"), m.at["PR-4106", "pct_esperados_em_tratamento"], "04.09 tab_oe_externo")
    c.add(T, "SC · Sul 2022–24", cap(s14, r"Sul de Santa Catarina \((" + NUM + r")%\)"), m.at[cod[12], "pct_esperados_em_tratamento"], "04.09 tab_oe_externo")
    acima5 = sorted(m.index[m.pct_esperados_em_tratamento > 5])
    c.add(T, "macrorregiões acima de 5% (texto: Noroeste PR e Sul SC)", f"{cod[2]}, {cod[12]}" if "Ficam acima de 5% a Noroeste do Paraná e a Sul de Santa Catarina" in s14 else None, ", ".join(acima5), "04.09 tab_oe_externo")
    abaixo2 = sorted(m.index[m.pct_esperados_em_tratamento < 2])
    c.add(T, "nº de macrorregiões abaixo de 2% (texto lista 8)", "8" if "Ficam abaixo de 2%" in s14 else None, len(abaixo2), "04.09 tab_oe_externo")
    # "a proporção baixa não equivale a cobertura de 3,8%" saiu da 7.13 na v11.11; o 3,8% segue na 8.3 (conferido abaixo) e na Conclusão
    tp = csv("04.09_atendimentos_esperados/tab_pacientes_apac.csv")
    pd22 = tp[(tp.uf == "SC") & (tp.ano == 2022)].pacientes_distintos.iloc[0]
    c.add(T, "SC 2022: média mensal de APAC", cap(s14, r"média mensal de (" + NUM + r") APAC"), e.at[("SC", 2022), "pacientes_mes_medio"], "04.09 tab_esperado_uf_ano")
    c.add(T, "SC 2022: pacientes com laudo", cap(s14, r"dos (" + NUM + r") pacientes distintos"), pd22, "04.09 tab_pacientes_apac")
    c.add(T, "SC 2022: média ÷ pacientes (%)", cap(s14, r"corresponde a (" + NUM + r")%"), 100 * e.at[("SC", 2022), "pacientes_mes_medio"] / pd22, "04.09")

    # 7.14 (7.15 até a v11.10)
    pl = csv("04.10_projecao_demanda/tab_parametros_logistica.csv")
    pl = pl[pl.f == 3.4].set_index("territorio")
    cm10 = csv("04.10_projecao_demanda/tab_comparacao_modelos.csv").set_index(["territorio", "modelo"])
    s15 = secao(b, "7.14.", "7.15.")
    T = "7.14"
    c.add(T, "2050 demográfico", cap(s15, r"(" + NUM + r") pacientes por mês só com"), g("Sul", "demografico", 2050).valor, "04.10 tab_projecao")
    c.add(T, "2050 linear", cap(s15, r"envelhecimento, (" + NUM + r") com a tendência"), g("Sul", "tendencia linear", 2050).valor, "04.10 tab_projecao")
    c.add(T, "2050 cobertura", cap(s15, r"linear e (" + NUM + r") com a expansão"), g("Sul", "cobertura", 2050).valor, "04.10 tab_projecao")
    c.add(T, "2025 observado", cap(s15, r"contra (" + NUM + r") em 2025"), e.at[("Sul", 2025), "pacientes_mes_medio"], "04.09")
    c.add(T, "envelhecimento acrescenta (%)", cap(s15, r"acrescenta (" + NUM + r")%"), 100 * (g("Sul", "demografico", 2050).valor / e.at[("Sul", 2025), "pacientes_mes_medio"] - 1), "04.10 ÷ 04.09")
    c.add(T, "reta: pacientes por ano (cerca de)", cap(s15, r"cerca de (" + NUM + r") pacientes por ano"), round((g("Sul", "tendencia linear", 2050).valor - e.at[("Sul", 2025), "pacientes_mes_medio"]) / 25, -2), "04.10 ÷ 25 anos")
    c.add(T, "reta: % do teto 2050", cap(s15, r"chega a 2050 com (" + NUM + r")% do teto"), 100 * g("Sul", "tendencia linear", 2050).razao_teto, "04.10 razao_teto (3 casas)")
    c.add(T, "logística: % do teto 2050", cap(s15, r"e chega a (" + NUM + r")% do teto"), 100 * g("Sul", "cobertura", 2050).razao_teto, "04.10 razao_teto (3 casas)")
    c.add(T, "sistema entre X% (cobertura 2025 da logística)", cap(s15, r"sistema entre (" + NUM + r")% e"), 100 * pl.at["Sul", "cobertura_2025"], "04.10 tab_parametros_logistica cobertura_2025")
    c.add(T, "e Y% do teto (pacientes 2025 ÷ esperados)", cap(s15, r"sistema entre " + NUM + r"% e (" + NUM + r")% do teto"), e.at[("Sul", 2025), "pct_esperados_em_tratamento"], "04.09 pct_esperados_em_tratamento Sul 2025")
    for nome, mod in (("reta", "linear"), ("Gompertz", "gompertz"), ("logística", "logistica"), ("exponencial", "exponencial")):
        pad = {"reta": r"retidos \((" + NUM + r")%\)", "Gompertz": r"contra (" + NUM + r")% da Gompertz",
               "logística": r"(" + NUM + r")% da logística e", "exponencial": r"(" + NUM + r")% da exponencial"}[nome]
        c.add(T, f"MAPE Sul {nome}", cap(s15, pad), v.at[("Sul", mod), "mape_36_meses_pct"], "04.10 validação")
    c.add(T, "logística superestimou 2025 Sul", cap(s15, r"média de 2025 em (" + NUM + r")%"), v.at[("Sul", "logistica"), "erro_2025_pct"], "04.10 validação")
    c.add(T, "reta subestimou 2025 Sul", cap(s15, r"a reta a subestimou em (" + NUM + r")%"), -v.at[("Sul", "linear"), "erro_2025_pct"], "04.10 validação")
    c.add(T, "logística RS 2025", cap(s15, r"superestimou 2025 em (" + NUM + r")%"), v.at[("RS", "logistica"), "erro_2025_pct"], "04.10 validação")
    sc = [v.at[("SC", mm), "mape_36_meses_pct"] for mm in ("linear", "exponencial", "logistica", "gompertz")]
    prr = [v.at[("PR", mm), "mape_36_meses_pct"] for mm in ("linear", "exponencial", "logistica", "gompertz")]
    c.add(T, "SC MAPE mínimo", cap(s15, r"parecido, entre (" + NUM + r")%"), min(sc), "04.10 validação")
    c.add(T, "SC MAPE máximo", cap(s15, r"parecido, entre " + NUM + r"% e (" + NUM + r")%"), max(sc), "04.10 validação")
    c.add(T, "PR MAPE mínimo", cap(s15, r"Paraná erraram entre (" + NUM + r")%"), min(prr), "04.10 validação")
    c.add(T, "PR MAPE máximo", cap(s15, r"Paraná erraram entre " + NUM + r"% e (" + NUM + r")%"), max(prr), "04.10 validação")
    tri = re.findall(r"2040 são (" + NUM + r"), (" + NUM + r") e (" + NUM + r")", s15)
    for i, f_ in enumerate(("2,5", "3,4", "4,3")):
        c.add(T, f"2040 com teto {f_}", tri[0][i] if tri else None, g("Sul", "cobertura", 2040, f_).valor, "04.10 tab_projecao")
    c.add(T, "2050 razão ao teto, mínimo", cap(s15, r"teto vai de (" + NUM + r")%"), 100 * g("Sul", "cobertura", 2050, "4,3").razao_teto, "04.10 tab_projecao")
    c.add(T, "2050 razão ao teto, máximo", cap(s15, r"teto vai de " + NUM + r"% a (" + NUM + r")%"), 100 * g("Sul", "cobertura", 2050, "2,5").razao_teto, "04.10 tab_projecao")
    c.add(T, "AIC Sul linear", cap(s15, r"menor AIC \((" + NUM + r"),"), cm10.at[("Sul", "linear"), "aic"], "04.10 tab_comparacao_modelos")
    c.add(T, "AIC Sul logística", cap(s15, r"contra (" + NUM + r") da logística\)"), cm10.at[("Sul", "logistica"), "aic"], "04.10 tab_comparacao_modelos")
    c.add(T, "φ AR(1) logística Sul", cap(s15, r"coeficiente de (" + NUM + r") na logística"), cm10.at[("Sul", "logistica"), "phi_ar1"], "04.10 tab_comparacao_modelos")
    for uf, pad in (("RS", r"chega a (" + NUM + r")% do seu teto"), ("SC", r"contra (" + NUM + r")% em Santa Catarina"), ("PR", r"e (" + NUM + r")% no Paraná")):
        c.add(T, f"{uf}: logística 2050 ÷ teto", cap(s15, pad), 100 * g(uf, "cobertura", 2050).razao_teto, "04.10 tab_projecao (razão com 3 casas)")
    c.add(T, "SC linear 2050", cap(s15, r"Santa Catarina chega a (" + NUM + r")"), g("SC", "tendencia linear", 2050).valor, "04.10 tab_projecao")
    c.add(T, "PR linear 2050", cap(s15, r"o Paraná a (" + NUM + r") pacientes"), g("PR", "tendencia linear", 2050).valor, "04.10 tab_projecao")

    # 7.15 (7.16 até a v11.10)
    s16 = secao(b, "7.15.", "7.16.")
    T = "7.15"
    a3 = csv("04.15_validacao_pacientes/tab_3a_apac_por_pessoa_uf_ano.csv")
    a3 = a3[a3.apac > 0]
    sc_ = a3[(a3.uf == "SC") & a3.ano.between(2015, 2025)]
    rs_ = a3[(a3.uf == "RS") & a3.ano.between(2016, 2025)]
    c.add(T, "SC razão APAC/pessoa mínima", cap(s16, r"entre (" + NUM + r") e " + NUM + r" em Santa Catarina"), sc_.razao_apac_pessoa.min(), "04.15 tab_3a uf_ano")
    c.add(T, "SC razão máxima", cap(s16, r"entre " + NUM + r" e (" + NUM + r") em Santa Catarina"), sc_.razao_apac_pessoa.max(), "04.15 tab_3a uf_ano")
    c.add(T, "RS razão mínima", cap(s16, r"entre (" + NUM + r") e " + NUM + r" no Rio Grande"), rs_.razao_apac_pessoa.min(), "04.15 tab_3a uf_ano")
    c.add(T, "RS razão máxima", cap(s16, r"entre " + NUM + r" e (" + NUM + r") no Rio Grande"), rs_.razao_apac_pessoa.max(), "04.15 tab_3a uf_ano")
    c.add(T, "máximo mensal (RS 2016–2025)", cap(s16, r"máximo mensal de (" + NUM + r")"), rs_.razao_max_mes.max(), "04.15 tab_3a uf_ano")
    l3 = csv("04.15_validacao_pacientes/tab_3c_limite_inferior_uf_ano.csv").set_index(["uf", "ano"])
    for a, pad in ((2022, r"em (" + NUM + r")% em 2022"), (2024, r"2022, (" + NUM + r")% em 2024"), (2025, r"e (" + NUM + r")% em 2025")):
        c.add(T, f"RS limite inferior {a}", cap(s16, pad), l3.at[("RS", a), "pct_reducao"], "04.15 tab_3c uf_ano")
    d3 = csv("04.15_validacao_pacientes/tab_3d_so_consulta_uf_ano.csv").set_index(["uf", "ano"])
    c.add(T, "PR só consulta 2024", cap(s16, r"eram (" + NUM + r")% das APAC-mês do Paraná"), d3.at[("PR", 2024), "pct_so_consulta"], "04.15 tab_3d uf_ano")
    c.add(T, "RS só consulta 2024", cap(s16, r"Paraná, (" + NUM + r")% das do Rio Grande"), d3.at[("RS", 2024), "pct_so_consulta"], "04.15 tab_3d uf_ano")
    ef = csv("04.15_validacao_pacientes/tab_efeito_numeros_dissertacao.csv")
    pm = lambda uf: ef[(ef.variante == "3d_sem_consulta") & ef.medida.str.startswith("% das") & (ef.territorio == uf) & (ef.periodo.astype(str) == "2025")].pct_mudanca.iloc[0]
    c.add(T, "3d PR 2025", cap(s16, r"em (" + NUM + r")% no Paraná"), -pm("PR"), "04.15 pct_mudanca")
    c.add(T, "3d RS 2025", cap(s16, r"Paraná, (" + NUM + r")% no Rio Grande do Sul e"), -pm("RS"), "04.15 pct_mudanca")
    c.add(T, "3d Sul 2025", cap(s16, r"e (" + NUM + r")% no Sul"), -pm("Sul"), "04.15 pct_mudanca")
    dv = csv("04.11_pacientes_macrorregiao/tab_decomposicao_variancia_pacientes.csv").set_index("periodo")
    c.add(T, "parte entre estados, atual", cap(s16, r"entre estados de (" + NUM + r")%"), dv.at["2022–2024", "pct_variancia_entre_estados"], "04.11")
    c.add(T, "parte entre estados, 3c", cap(s16, r"entre estados de " + NUM + r"% para (" + NUM + r")%"),
          ef[(ef.variante == "3c_limite_inferior_RS") & ef.medida.str.startswith("% da var")].valor.iloc[0], "04.15")

    # 7.16 (7.17 até a v11.10)
    s17 = secao(b, "7.16.", "7.17.")
    T = "7.16"
    ap = csv("04.16_deslocamento/tab_apac_uf_ano.csv").set_index(["uf", "ano"])
    sh = csv("04.16_deslocamento/tab_sih_uf_ano.csv").set_index(["uf", "ano"])
    pr_ = csv("04.16_deslocamento/tab_propria_macro_2022_2024.csv")
    apr = pr_[(pr_.fonte == "apac") & pr_.macrorregiao.str[:2].isin(["PR", "RS"])]
    c.add(T, "APAC na própria, PR/RS mínimo", cap(s17, r"de (" + NUM + r")% a " + NUM + r"% dos pacientes"), apr["pct_própria macrorregião"].min(), "04.16 tab_propria")
    c.add(T, "APAC na própria, PR/RS máximo", cap(s17, r"de " + NUM + r"% a (" + NUM + r")% dos pacientes"), apr["pct_própria macrorregião"].max(), "04.16 tab_propria")
    c.add(T, "Vales", cap(s17, r"Vales, no Rio Grande do Sul \((" + NUM + r")%\)"), apr.loc[apr.macrorregiao == cod[5], "pct_própria macrorregião"].iloc[0], "04.16 tab_propria")
    c.add(T, "PR fora 2016", cap(s17, r"caiu de (" + NUM + r")% em 2016"), ap.at[("PR", 2016), "pct_fora_da_macrorregiao"], "04.16 tab_apac_uf_ano")
    c.add(T, "PR fora 2025", cap(s17, r"para (" + NUM + r")% em 2025 no Paraná"), ap.at[("PR", 2025), "pct_fora_da_macrorregiao"], "04.16 tab_apac_uf_ano")
    c.add(T, "RS fora 2016", cap(s17, r"e de (" + NUM + r")% para " + NUM + r"% no Rio Grande"), ap.at[("RS", 2016), "pct_fora_da_macrorregiao"], "04.16 tab_apac_uf_ano")
    c.add(T, "RS fora 2025", cap(s17, r"e de " + NUM + r"% para (" + NUM + r")% no Rio Grande"), ap.at[("RS", 2025), "pct_fora_da_macrorregiao"], "04.16 tab_apac_uf_ano")
    dist = csv("04.16_deslocamento/tab_distancia_macro_2022_2024.csv")
    c.add(T, "SIH fora 2025 PR", cap(s17, r"foi de (" + NUM + r")% no Paraná"), sh.at[("PR", 2025), "pct_fora_da_macrorregiao"], "04.16 tab_sih_uf_ano")
    c.add(T, "SIH fora 2025 RS", cap(s17, r"Paraná, (" + NUM + r")% no Rio Grande"), sh.at[("RS", 2025), "pct_fora_da_macrorregiao"], "04.16 tab_sih_uf_ano")
    c.add(T, "SIH fora 2025 SC", cap(s17, r"e (" + NUM + r")% em Santa Catarina"), sh.at[("SC", 2025), "pct_fora_da_macrorregiao"], "04.16 tab_sih_uf_ano")
    nw = pr_[(pr_.fonte == "sih") & (pr_.macrorregiao == "PR-4106")]
    c.add(T, "Noroeste PR: internações fora", cap(s17, r"internou (" + NUM + r")% dos seus"), nw.pct_fora_da_macrorregiao.iloc[0] if len(nw) else None, "04.16 tab_propria")
    sc_fora = pr_[(pr_.fonte == "sih") & pr_.macrorregiao.str.startswith("SC") & (pr_.macrorregiao != cod[15]) & (pr_.n_local_identificavel > 0)]
    c.add(T, "SC fora da Grande Florianópolis: internações fora, mínimo", cap(s17, r"de (" + NUM + r")% a " + NUM + r"% das internações"), sc_fora.pct_fora_da_macrorregiao.min(), "04.16 tab_propria (SC sem a Grande Florianópolis)")
    c.add(T, "SC fora da Grande Florianópolis: internações fora, máximo", cap(s17, r"de " + NUM + r"% a (" + NUM + r")% das internações"), sc_fora.pct_fora_da_macrorregiao.max(), "04.16 tab_propria (SC sem a Grande Florianópolis)")
    go = dist[(dist.fonte == "sih") & (dist.macrorregiao == cod[14])]
    c.add(T, "distância SIH Grande Oeste (mediana, km)", cap(s17, r"chega a (" + NUM + r") km"), go.km_mediana.iloc[0] if len(go) else None, "04.16 tab_distancia")

    # 7.17 (7.18 até a v11.10)
    s18 = secao(b, "7.17.", "7.18.")
    T = "7.17"
    x = de.loc["principal"]
    c.add(T, "σ mediana", cap(s18, r"mediana posterior de (" + NUM + r")"), x.sigma_mediana, "04.17 decisoes")
    c.add(T, "σ IC inf", cap(s18, r"95% de (" + NUM + r") a"), x.sigma_q025, "04.17 decisoes")
    c.add(T, "σ IC sup", cap(s18, r"95% de " + NUM + r" a (" + NUM + r")"), x.sigma_q975, "04.17 decisoes")
    c.add(T, "WAIC sem área", cap(s18, r"cai de (" + NUM + r"), sem efeito"), x.waic_sem_area, "04.17 decisoes")
    c.add(T, "WAIC principal", cap(s18, r"para (" + NUM + r"), com ele"), x.waic_modelo, "04.17 decisoes")
    c.add(T, "diferença WAIC com/sem estado", cap(s18, r"o WAIC difere em (" + NUM + r")"), abs(cm.at["principal (estado + BYM2 + RW2)", "waic"] - cm.at["sem efeito de estado (BYM2 + RW2)", "waic"]), "04.17 comparacao_modelos")
    c.add(T, "WAIC tipo IV", cap(s18, r"WAIC de (" + NUM + r"), seguido"), cm.at["interação Knorr-Held tipo IV", "waic"], "04.17 comparacao_modelos")
    w = dm.loc["2016–2025"]
    c.add(T, "fração tipo IV", cap(s18, r"responde por (" + NUM + r") da variância"), w.fracao_mediana, "04.17 decomposicao")
    c.add(T, "fração tipo IV IC inf", cap(s18, r"com intervalo de (" + NUM + r") a " + NUM + r", e a probabilidade"), w.q025, "04.17 decomposicao")
    c.add(T, "fração tipo IV IC sup", cap(s18, r"com intervalo de " + NUM + r" a (" + NUM + r"), e a probabilidade"), w.q975, "04.17 decomposicao")
    c.add(T, "P tipo IV", cap(s18, r"menor que 0,5 é de (" + NUM + r")"), w.p_menor_05, "04.17 decomposicao")
    for jan in ("2016–2018", "2023–2025"):
        y = dm.loc[jan]
        trio = re.search(r"(" + NUM + r") \((" + NUM + r") a (" + NUM + r")\) em " + jan, s18)
        for k, col in enumerate(("fracao_mediana", "q025", "q975"), 1):
            c.add(T, f"fração tipo IV {jan} ({col})", trio.group(k) if trio else None, y[col], "04.17 decomposicao")
    c.add(T, "registros: fração mínima (%)", cap(s18, r"explica de (" + NUM + r")% a"), 100 * de.loc["s2a registros com H40.0"].fracao_estado_mediana, "04.17 decisoes")
    c.add(T, "registros: fração máxima (%)", cap(s18, r"explica de " + NUM + r"% a (" + NUM + r")%"), 100 * de.loc["s2b registros sem H40.0"].fracao_estado_mediana, "04.17 decisoes")
    c.add(T, "região de saúde (%)", cap(s18, r"o estado explica (" + NUM + r")%\."), 100 * de.loc["região de saúde (69 áreas)"].fracao_estado_mediana, "04.17 decisoes")
    for area, pad in ((2, r"risco relativo de (" + NUM + r")"), (12, r"Sul de Santa Catarina \((" + NUM + r")\)"), (13, r"catarinense \((" + NUM + r")\)"),
                      (1, r"Norte do Paraná \((" + NUM + r")\)")):
        c.add(T, f"RR área {area} (rr_area)", cap(s18, pad), rr.at[area, "rr_mediana"], "04.17 saida/rr_area.csv")
    c.add(T, "nº elevadas", "4" if "aponta quatro" in s18 else None, int((rr.classificacao == "registro elevado").sum()), "04.17 rr_area")
    c.add(T, "nº reduzidas", "9" if "Nove ficam abaixo" in s18 else None, int((rr.classificacao == "registro reduzido").sum()), "04.17 rr_area")
    dr = pd.read_csv(A / "04.17_modelo_espacial/saida/diagnostico_resumo.csv").set_index("medida").valor
    c.add(T, "células fora do IC preditivo", cap(s18, r"Das 190 células, (" + NUM + r") "), dr["células com y fora do IC 95% preditivo"], "04.17 diagnostico_resumo.csv")
    c.add(T, "células fora do IC (%)", cap(s18, r"\((" + NUM + r")%\) ficam fora"), 100 * dr["células com y fora do IC 95% preditivo"] / 190, "04.17 diagnostico_resumo.csv")
    c.add(T, "PIT KS p", cap(s18, r"uniforme \(p = (" + NUM + r")\)"), dr["PIT: p do teste de Kolmogorov-Smirnov contra uniforme"], "04.17 diagnostico_resumo.csv")

    # 7.18 (7.19 até a v11.10)
    s19 = secao(b, "7.18.", "8. DISCUSSÃO")
    T = "7.18"
    o = csv("04.19_oferta_cnes/tab_comparacao_2022_2024.csv").set_index("macrorregiao")
    sp = csv("04.19_oferta_cnes/tab_spearman_2022_2024.csv").set_index(["oferta", "medida_tratamento"])
    c.add(T, "ETI mínimo (Centro-Oeste RS)", cap(s19, r"vai de (" + NUM + r") por 100\.000"), o.eti_100mil.min(), "04.19 tab_comparacao")
    c.add(T, "ETI máximo (Grande Florianópolis)", cap(s19, r"a (" + NUM + r") na Grande Florianópolis"), o.eti_100mil.max(), "04.19 tab_comparacao")
    c.add(T, "variação ETI (vezes)", cap(s19, r"varia cerca de (" + NUM + r") vezes"), o.eti_100mil.max() / o.eti_100mil.min(), "04.19 tab_comparacao (máx ÷ mín)")
    c.add(T, "profissionais mínimo", cap(s19, r"distintos, vai de (" + NUM + r") a"), o.profissionais_distintos_100mil.min(), "04.19 tab_comparacao")
    c.add(T, "profissionais máximo", cap(s19, r"distintos, vai de " + NUM + r" a (" + NUM + r")"), o.profissionais_distintos_100mil.max(), "04.19 tab_comparacao")
    c.add(T, "vínculos mínimo", cap(s19, r"vínculos, de (" + NUM + r") a"), o.vinculos_100mil.min(), "04.19 tab_comparacao")
    c.add(T, "vínculos máximo", cap(s19, r"vínculos, de " + NUM + r" a (" + NUM + r")"), o.vinculos_100mil.max(), "04.19 tab_comparacao")
    for oferta, pad_r, pad_p in (("eti_100mil", r"tempo integral é de (" + NUM + r")", r"tempo integral é de " + NUM + r" \(p = (" + NUM + r")\)"),
                                 ("profissionais_distintos_100mil", r"distintos, (" + NUM + r") \(p", r"distintos, " + NUM + r" \(p = (" + NUM + r")\)"),
                                 ("estab_habilitados_glaucoma_media_anual", r"habilitados, (" + NUM + r") \(p", r"habilitados, " + NUM + r" \(p = (" + NUM + r")\)"),
                                 ("vinculos_100mil", r"chega a (" + NUM + r") \(p", r"chega a " + NUM + r" \(p = (" + NUM + r")\)")):
        z = sp.loc[(oferta, "taxa_padronizada_pacientes")]
        c.add(T, f"Spearman {oferta}", cap(s19, pad_r), z.spearman_rho, "04.19 tab_spearman_2022_2024.csv")
        c.add(T, f"p {oferta}", cap(s19, pad_p), z.p_valor, "04.19 tab_spearman_2022_2024.csv")

    # 8.3 — o mesmo 3,8% e a faixa entre estados (localizador novo do item que saiu da 7.13; plano 0026)
    s83 = secao(b, "8.3.", "8.4.")
    c.add("8.3", "% esperados em tratamento, Sul 2025", cap(s83, r"o seu valor, (" + NUM + r")% num mês"), e.at[("Sul", 2025), "pct_esperados_em_tratamento"], "04.09")
    est = {u_: e.at[(u_, 2025), "pct_esperados_em_tratamento"] for u_ in ("PR", "RS", "SC")}
    c.add("8.3", "estados 2025: mínimo (RS)", cap(s83, r"de (" + NUM + r")% no Rio Grande do Sul"), est["RS"] if min(est, key=est.get) == "RS" else None, "04.09 (RS é o menor dos três)")
    c.add("8.3", "estados 2025: máximo", cap(s83, r"no Rio Grande do Sul a (" + NUM + r")% no Paraná"), est["PR"] if max(est, key=est.get) == "PR" else None, "04.09 (PR é o maior dos três)")

    # 8.4 — variância entre e dentro dos estados por triênio, tipo IV (04.17 post hoc, t1; plano 0026)
    s84 = secao(b, "8.4.", "8.5.")
    T = "8.4"
    vt = pd.read_csv(A / "04.17_modelo_espacial/saida_posthoc/t1_variancia_trienio.csv").set_index(["modelo", "janela"]).loc["Knorr-Held IV"]
    FT = "04.17 saida_posthoc/t1_variancia_trienio.csv (Knorr-Held IV, mediana)"
    c.add(T, "fração do estado, tipo IV, 2016–2025 (%)", cap(s84, r"com o estado explicando (" + NUM + r")% da variância"), 100 * w.fracao_mediana, "04.17 decomposicao")
    c.add(T, "variância dentro dos estados 2016–2018", cap(s84, r"também diminuiu, de (" + NUM + r") para"), vt.at["2016–2018", "sq_dentro.mediana"], FT)
    c.add(T, "variância dentro dos estados 2023–2025", cap(s84, r"também diminuiu, de " + NUM + r" para (" + NUM + r")"), vt.at["2023–2025", "sq_dentro.mediana"], FT)
    c.add(T, "variância entre estados 2016–2018", cap(s84, r"que caiu de (" + NUM + r") para"), vt.at["2016–2018", "sq_entre.mediana"], FT)
    c.add(T, "variância entre estados 2023–2025", cap(s84, r"que caiu de " + NUM + r" para (" + NUM + r")"), vt.at["2023–2025", "sq_entre.mediana"], FT)
    c.add(T, "RS 2014: % das esperadas em tratamento", cap(s84, r"passou de (" + NUM + r")% em 2014"), e.at[("RS", 2014), "pct_esperados_em_tratamento"], "04.09")
    c.add(T, "RS 2025: % das esperadas em tratamento", cap(s84, r"em 2014 para (" + NUM + r")% em 2025"), e.at[("RS", 2025), "pct_esperados_em_tratamento"], "04.09")
    c.add(T, "região de saúde: fração do estado (%)", cap(s84, r"o estado explica (" + NUM + r")% da variação"), 100 * de.loc["região de saúde (69 áreas)"].fracao_estado_mediana, "04.17 decisoes")

    # 9 — Conclusão (plano 0026)
    s9 = secao(b, "9. CONCLUSÃO", "10. REFERÊNCIA")
    T = "9"
    obs25 = e.at[("Sul", 2025), "pacientes_mes_medio"]
    c.add(T, "taxa de pacientes 2022–2024: amplitude entre macrorregiões (vezes)", cap(s9, r"varia (" + NUM + r") vezes"), dv.at["2022–2024", "amplitude_sul_max_min"], "04.11 decomposição")
    c.add(T, "% esperados em tratamento, Sul 2025", cap(s9, r"esperadas, (" + NUM + r")% num mês típico"), e.at[("Sul", 2025), "pct_esperados_em_tratamento"], "04.09")
    c.add(T, "envelhecimento até 2050 (%)", cap(s9, r"elevaria em (" + NUM + r")%"), 100 * (g("Sul", "demografico", 2050).valor / obs25 - 1), "04.10 ÷ 04.09")
    c.add(T, "tendência linear 2050 ÷ 2025 (vezes)", cap(s9, r"leva a (" + NUM + r") vezes o volume de 2025"), g("Sul", "tendencia linear", 2050).valor / obs25, "04.10 tab_projecao ÷ 04.09 Sul 2025")
    c.add(T, "cenário de cobertura 2050 (mil pacientes por mês)", cap(s9, r"a (" + NUM + r") mil pacientes por mês"), g("Sul", "cobertura", 2050).valor / 1000, "04.10 tab_projecao (teto 3,4%)")

    # Resumo e Abstract
    res = b[next(i for i, (k, x_) in enumerate(b) if k == "P" and x_ == "RESUMO") + 1][1]
    abs_ = b[next(i for i, (k, x_) in enumerate(b) if k == "P" and x_ == "ABSTRACT") + 1][1]
    cid = csv("04.02_qualidade_registro/tab2_cid_apac_glaucoma_uf_ano.csv").set_index("ano")
    hm = csv("04.17_modelo_espacial/saida_posthoc/t4_mrr.csv", sep=",", decimal=".") if (A / "04.17_modelo_espacial/saida_posthoc/t4_mrr.csv").exists() else None
    itens = [
        ("APAC com diagnóstico, PR (máximo 2016–2025)", r"preenchido em (" + NUM + r")% dos registros do Paraná", r"filled in (" + NUM_EN + r")% of records in Paraná", cid.loc[2016:2025].PR.max(), "04.02 tab2 uf_ano"),
        ("RS mínimo (2016–2025)", r"em (" + NUM + r")% a " + NUM + r"% dos do Rio Grande", r"Paraná, (" + NUM_EN + r")% to", cid.loc[2016:2025].RS.min(), "04.02 tab2 uf_ano"),
        ("RS máximo (2016–2025)", r"em " + NUM + r"% a (" + NUM + r")% dos do Rio Grande", r"% to (" + NUM_EN + r")% in Rio Grande", cid.loc[2016:2025].RS.max(), "04.02 tab2 uf_ano"),
        ("SC mínimo (2015–2025)", r"em (" + NUM + r")% a " + NUM + r"% dos de Santa", r"and (" + NUM_EN + r")% to " + NUM_EN + r"% in Santa", cid.loc[2015:2025].SC.min(), "04.02 tab2 uf_ano"),
        ("SC máximo (2015–2025)", r"em " + NUM + r"% a (" + NUM + r")% dos de Santa", r"and " + NUM_EN + r"% to (" + NUM_EN + r")% in Santa", cid.loc[2015:2025].SC.max(), "04.02 tab2 uf_ano"),
        ("base por CID (milhões)", r"passou de (" + NUM + r") para", r"grew from (" + NUM_EN + r") to", f.at["C", "saida"] / 1e6, "04.14 etapa C"),
        ("base ampliada (milhões)", r"para (" + NUM + r") milhões", r"to (" + NUM_EN + r") million", f.at["E", "saida"] / 1e6, "04.14 etapa E"),
        ("amplitude pacientes 2022–24", r"variou (" + NUM + r") vezes", r"varied (" + NUM_EN + r")-fold", dv.at["2022–2024", "amplitude_sul_max_min"], "04.11 decomposição"),
        ("razão de taxas mediana (MRR) entre macrorregiões do mesmo estado", r"razão de taxas mediana de (" + NUM + r")", r"median rate ratio of (" + NUM_EN + r")", None, ""),
        ("fração do estado tipo IV", r"metade da variação \((" + NUM + r")\)", r"half of the variation \((" + NUM_EN + r")\)", w.fracao_mediana, "04.17 decomposicao"),
        ("Spearman ETI", r"Spearman de (" + NUM + r")", r"Spearman (" + NUM_EN + r")", sp.loc[("eti_100mil", "taxa_padronizada_pacientes")].spearman_rho, "04.19 tab_spearman"),
        ("% esperados Sul 2025", r"Em 2025, (" + NUM + r")% das pessoas", r"In 2025, (" + NUM_EN + r")% of the people", e.at[("Sul", 2025), "pct_esperados_em_tratamento"], "04.09"),
        ("estados mínimo", r"de (" + NUM + r")% a " + NUM + r"% conforme", r"from (" + NUM_EN + r")% to " + NUM_EN + r"% by state", min(e.at[(u_, 2025), "pct_esperados_em_tratamento"] for u_ in ("PR", "RS", "SC")), "04.09"),
        ("estados máximo", r"de " + NUM + r"% a (" + NUM + r")% conforme", r"from " + NUM_EN + r"% to (" + NUM_EN + r")% by state", max(e.at[(u_, 2025), "pct_esperados_em_tratamento"] for u_ in ("PR", "RS", "SC")), "04.09"),
        ("2050 mínimo (mil)", r"vão de (" + NUM + r") mil", r"range from (" + NUM_EN + r")", g("Sul", "demografico", 2050).valor / 1000, "04.10"),
        ("2050 máximo (mil)", r"a (" + NUM + r") mil pacientes", r"to (" + NUM_EN + r") patients", g("Sul", "cobertura", 2050).valor / 1000, "04.10"),
        ("2050 linear (mil)", r"indica (" + NUM + r") mil", r"indicates (" + NUM_EN + r")", g("Sul", "tendencia linear", 2050).valor / 1000, "04.10"),
    ]
    if hm is not None:
        mrr_col = next((col for col in hm.columns if "mrr" in col.lower() and "med" in col.lower()), None)
        linha = hm[hm.iloc[:, 0].astype(str).str.contains("IV")] if mrr_col else None
        itens[8] = (itens[8][0], itens[8][1], itens[8][2], float(linha[mrr_col].iloc[0]) if linha is not None and len(linha) else None,
                    "04.17 saida_posthoc/t4_mrr.csv (tipo IV)")
    for nome, pt, en_, val, fonte in itens:
        c.add("Resumo", nome, cap(res, pt), val, fonte)
        vdoc = cap(abs_, en_)
        if vdoc is not None and nome.endswith("(mil)"):
            vdoc = en(vdoc).replace(".000", "")  # 34,000 → 34
        else:
            vdoc = en(vdoc)
        c.add("Abstract", nome, vdoc, val, fonte)


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Conferência dos números da dissertação contra as saídas do repositório.")
    ap.add_argument("docx", type=Path, help="dissertação (.docx), só leitura")
    ap.add_argument("--saida", type=Path, help="CSV de resultado (padrão: DATA_ROOT_DIR/tmp/<nome do .docx>/conferencia_<versão>.csv)")
    a = ap.parse_args()
    caminho = a.docx
    b = ler_docx(caminho)
    t = conferir(b)
    versao = re.search(r"v[\d.]+(?=\.docx$)", caminho.name)
    saida = a.saida or DATA_ROOT_DIR / "tmp" / caminho.stem / f"conferencia_{versao.group(0) if versao else caminho.stem}.csv"
    saida.parent.mkdir(parents=True, exist_ok=True)
    t.to_csv(saida, sep=";", index=False, encoding="utf-8-sig")
    print(t.situacao.value_counts().to_string())
    print(t[~t.situacao.str.startswith("igual")].to_string(index=False))
    print(f"✓ {len(t)} itens → {saida}")
    # código 1 se algum número diverge ou não foi achado (plano 0019: a conferência tem de poder falhar)
    ruins = t[t.situacao.str.startswith(("diferente", "não encontrado"))]
    if len(ruins):
        print(f"✗ {len(ruins)} itens diferentes ou não encontrados")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
