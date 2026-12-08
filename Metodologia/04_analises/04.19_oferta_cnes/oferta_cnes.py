"""Análise 04.19 — oftalmologistas e serviços habilitados em glaucoma/oftalmologia no CNES (plano 0012, tarefa 2).

Uso **descritivo, só para a discussão**. Nada daqui entra em modelo.

**Entrada:** bruto imutável do CNES (`bruto/datasus/CNES/200508_/Dados/PF` e `HB`, RS/SC/PR), competências de dezembro
de 2016 a 2025 (uma por ano). Cada arquivo é convertido (`pyreaddbc`) e o número de registros lidos tem de ser igual ao
`registros_dbf` do manifesto do bruto (prova de leitura; vazio é erro). Nada é baixado do DataSUS.

**Oftalmologistas (PF):**
- CBO 225265 (CBO 2002) e 223144 (código antigo), os dois "Médico oftalmologista" na tabela CBO do CNES
  (`Auxiliar/TAB_CNES.zip`, `CBO.dbf`);
- macrorregião pelo município do **estabelecimento** (`CODUFMUN`);
- **medidas** por macrorregião e ano:
  - vínculos (linhas);
  - profissionais distintos (CNS do profissional; sem CNS, o CPF criptografado. O identificador só existe em memória
    e no cache local como hash; nenhuma saída tem nome ou identificador);
  - vínculos com atendimento SUS (`PROF_SUS = 1`);
  - equivalente de tempo integral = Σ (`HORAOUTR` + `HORAHOSP` + `HORA_AMB`) ÷ 40.
- Profissional em mais de uma macrorregião conta em cada uma; quantos estão nessa situação é reportado.

**Habilitações (HB):** códigos de `HABILITA.DBF` (mesmo zip):
- glaucoma: 0506 (tratamento do glaucoma com medicamentos, Política Nacional de Atenção Oftalmológica) e 0508 (idem,
  CEAF);
- atenção em oftalmologia: 0501 a 0504.

Para cada uma: estabelecimentos habilitados por macrorregião e ano, e a primeira competência (`CMPT_INI`).

**Comparação 2022–2024, sem modelo:** densidades (soma dos 3 anos ÷ soma da população × 100 mil) × taxa padronizada e
O/E de pacientes (04.11) e % das pessoas esperadas em tratamento (04.09); Spearman com as 19 macrorregiões.

**Conferência externa:** total de oftalmologistas (CBO 225265, profissionais distintos) por UF em dez/2022 e dez/2024 ×
TabNet do CNES ("Profissionais – Indivíduos – segundo CBO 2002"), respostas guardadas em `bruto/tabnet/` com manifesto.
Critério fixado antes da comparação: falha se a razão sair de [1/3, 3] (ordem de grandeza). Se falhar: código 1.

Uso:
  python -m src.analises.oferta_cnes                    # usa o cache de `processed/` se existir
  python -m src.analises.oferta_cnes --reler            # relê os DBC do bruto
  python -m src.analises.oferta_cnes --baixar-tabnet    # consulta o TabNet e guarda a resposta no bruto (uma vez)
"""
from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import sys
import tempfile
import urllib.parse
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import Normalize
from scipy.stats import spearmanr

from src.bruto.comum import BRUTO_DIR, Manifesto, agora, sha256, somente_leitura
from src.common import cartografia as C
from src.common import taxas_glaucoma as T
from src.common.config import DATA_PROCESSED_DIR, DATA_ROOT_DIR, MAX_CPU_THREADS
from src.common.estilo_graficos import AZUL, CMAP_PCT, COR_UF, aplicar_estilo, decimal_br, salvar

AQUI = Path(__file__).resolve().parent
A = AQUI.parent
DADOS = BRUTO_DIR / "datasus" / "CNES" / "200508_" / "Dados"
TABNET = BRUTO_DIR / "tabnet"
TMP = DATA_ROOT_DIR / "_tmp_cnes"
CACHE_PF = DATA_PROCESSED_DIR / "cnes_oftalmologistas_vinculos.parquet"
CACHE_HB = DATA_PROCESSED_DIR / "cnes_habilitacoes_oftalmologia.parquet"
ANOS = list(range(2016, 2026))
CBO = {"225265": "CBO 2002", "223144": "CBO antigo"}
HAB = {"0501": "oftalmologia", "0502": "oftalmologia", "0503": "oftalmologia", "0504": "oftalmologia",
       "0506": "glaucoma", "0508": "glaucoma"}
PERIODO = [2022, 2023, 2024]
TABNET_URL = "http://tabnet.datasus.gov.br/cgi/tabcgi.exe?cnes/cnv/prid02br.def"
TABNET_FORM = "http://tabnet.datasus.gov.br/cgi/deftohtm.exe?cnes/cnv/prid02br.def"
TABNET_OFTALMO = "125"  # valor da opção "Médico oftalmologista" em "Ocupações de Nível Superior" (CBO 2002)
TABNET_ANOS = [2022, 2024]
UF_NOME = {"41": "PR", "42": "SC", "43": "RS"}


# ------------------------------------------------------------------ leitura do bruto
def _ler(args):
    grupo, uf, ano, esperado = args
    from src.extract_sus import _ler_dbf_colunas
    import pyreaddbc
    nome = f"{grupo}{uf}{ano % 100:02d}12.dbc"
    TMP.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f"{grupo}_", dir=TMP))
    try:
        dbf = tmp / "x.dbf"
        pyreaddbc.dbc2dbf(str(DADOS / grupo / nome), str(dbf))
        if grupo == "PF":
            cols = ["CNES", "CODUFMUN", "CBO", "CNS_PROF", "CPF_PROF", "CPFUNICO", "PROF_SUS", "HORAOUTR", "HORAHOSP", "HORA_AMB"]
        else:
            cols = ["CNES", "CODUFMUN", "SGRUPHAB", "CMPT_INI", "CMPT_FIM", "PORTARIA"]
        df, n = _ler_dbf_colunas(dbf, cols)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    info = {"grupo": grupo, "uf": uf, "ano": ano, "arquivo": nome, "registros_lidos": int(n), "registros_manifesto": esperado}
    if grupo == "PF":
        df = df[df.CBO.isin(CBO)].copy()
        # CPF criptografado como identificador (em dez/2024, CNS, CPF, nome e registro no conselho dão a mesma contagem)
        ident = np.where(df.CPF_PROF.str.strip() != "", "cpf:" + df.CPF_PROF, "cns:" + df.CNS_PROF)
        df["id"] = [hashlib.sha256(x.encode("latin-1", "replace")).hexdigest()[:16] for x in ident]
        for c in ("HORAOUTR", "HORAHOSP", "HORA_AMB"):
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)
        df = df.assign(horas=df.HORAOUTR + df.HORAHOSP + df.HORA_AMB, sus=df.PROF_SUS == "1", cpfunico=df.CPFUNICO == "1")
        df = df[["CNES", "CODUFMUN", "CBO", "id", "sus", "horas", "cpfunico"]]
    else:
        df = df[df.SGRUPHAB.isin(HAB)].copy()
    info["linhas_selecionadas"] = len(df)
    return info, df.assign(uf=uf, ano=ano)


def ler_bruto(workers: int) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    man = Manifesto(BRUTO_DIR / "datasus")
    tarefas = []
    for grupo in ("PF", "HB"):
        for uf in T.UFS:
            for ano in ANOS:
                cam = f"CNES/200508_/Dados/{grupo}/{grupo}{uf}{ano % 100:02d}12.dbc"
                reg = man.estado.get(cam)
                if reg is None or not (DADOS / grupo / Path(cam).name).exists():
                    raise SystemExit(f"✗ {cam} não está no bruto (vazio é erro; baixe com python -m src.bruto.datasus --sistema CNES)")
                if sha256(DADOS / grupo / Path(cam).name) != reg["sha256"]:
                    raise SystemExit(f"✗ {cam}: SHA-256 diferente do manifesto")
                tarefas.append((grupo, uf, ano, reg.get("registros_dbf")))
    infos, pf, hb = [], [], []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for info, df in ex.map(_ler, tarefas):
            infos.append(info)
            (pf if info["grupo"] == "PF" else hb).append(df)
    leitura = pd.DataFrame(infos)
    return leitura, pd.concat(pf, ignore_index=True), pd.concat(hb, ignore_index=True)


# ------------------------------------------------------------------ TabNet (referência externa)
def baixar_tabnet() -> None:
    form = urllib.request.urlopen(TABNET_FORM, timeout=120).read().decode("latin-1")
    nomes = re.findall(r'NAME="(S[^"]+)"', form)
    man = Manifesto(TABNET)
    TABNET.mkdir(parents=True, exist_ok=True)
    for ano in TABNET_ANOS:
        arq = f"pfbr{ano % 100:02d}12.dbf"
        campos = [("Linha", "Unidade_da_Federação"), ("Coluna", "--Não-Ativa--"), ("Incremento", "Quantidade"), ("Arquivos", arq)]
        campos += [(n, TABNET_OFTALMO if n == "SOcupações_de_Nível_Superior" else "TODAS_AS_CATEGORIAS__") for n in nomes]
        campos += [("formato", "table"), ("mostre", "Mostra")]
        corpo = urllib.parse.urlencode(campos, encoding="latin-1").encode()
        resp = urllib.request.urlopen(urllib.request.Request(TABNET_URL, data=corpo), timeout=180).read()
        caminho = f"cnes_prid02_oftalmologista_uf_{ano}12.html"
        destino = TABNET / caminho
        if destino.exists():
            print(f"  {caminho} já existe no bruto; não sobrescrevo")
            continue
        destino.write_bytes(resp)
        somente_leitura(destino)
        man.registrar({"caminho": caminho, "arquivo": caminho, "url": TABNET_URL, "tipo": "tabnet_html",
                       "consulta": "Linha=UF; Incremento=Quantidade; Ocupações de Nível Superior = Médico oftalmologista (CBO 2002); "
                                   f"Arquivos={arq}; demais filtros = todas as categorias",
                       "tamanho": destino.stat().st_size, "sha256": sha256(destino), "baixado_em": agora(), "versao": 1})
        print(f"  ✓ {destino}")


def ler_tabnet() -> pd.DataFrame:
    man = Manifesto(TABNET)
    linhas = []
    for ano in TABNET_ANOS:
        caminho = f"cnes_prid02_oftalmologista_uf_{ano}12.html"
        if caminho not in man.estado:
            raise SystemExit(f"✗ referência do TabNet ausente ({caminho}); rode com --baixar-tabnet")
        if sha256(TABNET / caminho) != man.estado[caminho]["sha256"]:
            raise SystemExit(f"✗ {caminho}: SHA-256 diferente do manifesto")
        txt = re.sub(r"<[^>]+>", " ", (TABNET / caminho).read_text(encoding="latin-1"))
        txt = re.sub(r"\s+", " ", txt)
        for cod, uf in UF_NOME.items():
            m = re.search(rf"\b{cod} [^\d]+? ([\d\.]+) ", txt)
            if not m:
                raise SystemExit(f"✗ {caminho}: UF {cod} não encontrada")
            linhas.append({"ano": ano, "uf": uf, "tabnet_individuos": int(m.group(1).replace(".", ""))})
    return pd.DataFrame(linhas)


# ------------------------------------------------------------------ medidas
def populacao_macro() -> pd.DataFrame:
    p = pd.read_parquet(T.POP)
    p["ano"] = p.ano.astype(int)
    p["municipio"] = p.municipio.astype(str)
    p = p[p.ano.isin(ANOS)].drop(columns=["uf", "macrorregiao"], errors="ignore").merge(T.territorio(), on="municipio", how="inner")
    p40 = p[p.faixa_etaria.isin(["40-49 anos", "50-59 anos", "60-69 anos", "70-79 anos", "80+ anos"])]
    return pd.concat([p.groupby(["macrorregiao", "ano"]).populacao.sum().rename("populacao"),
                      p40.groupby(["macrorregiao", "ano"]).populacao.sum().rename("populacao_40mais")], axis=1)


def medidas_pf(pf: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    g = pf.groupby(["macrorregiao", "ano"])
    m = pd.DataFrame({"vinculos": g.size(), "profissionais_distintos": g.id.nunique(), "vinculos_sus": g.sus.sum(),
                      "eti": g.horas.sum() / 40})
    multi = pf.groupby(["ano", "id"]).macrorregiao.nunique()
    mult = pd.DataFrame({"profissionais_distintos_sul": pf.groupby("ano").id.nunique(),
                         "em_mais_de_uma_macrorregiao": (multi > 1).groupby("ano").sum(),
                         "em_mais_de_um_estado": (pf.groupby(["ano", "id"]).uf.nunique() > 1).groupby("ano").sum()})
    return m, mult


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reler", action="store_true")
    ap.add_argument("--baixar-tabnet", action="store_true")
    ap.add_argument("--workers", type=int, default=max(1, min(MAX_CPU_THREADS, 6)))
    a = ap.parse_args(argv)
    aplicar_estilo()
    if a.baixar_tabnet:
        baixar_tabnet()

    if a.reler or not (CACHE_PF.exists() and CACHE_HB.exists() and (AQUI / "tab_leitura_bruto.csv").exists()):
        leitura, pf, hb = ler_bruto(a.workers)
        leitura.to_csv(AQUI / "tab_leitura_bruto.csv", sep=";", index=False)
        pf.to_parquet(CACHE_PF, index=False)
        hb.to_parquet(CACHE_HB, index=False)
    leitura = pd.read_csv(AQUI / "tab_leitura_bruto.csv", sep=";")
    pf, hb = pd.read_parquet(CACHE_PF), pd.read_parquet(CACHE_HB)

    conf = []
    ok_leitura = bool((leitura.registros_lidos == leitura.registros_manifesto).all() and (leitura.registros_lidos > 0).all())
    conf.append({"conferencia": "prova de leitura: registros lidos = registros_dbf do manifesto, em cada um dos 30 PF e 30 HB (nenhum vazio)",
                 "detalhe": f"{int((leitura.registros_lidos == leitura.registros_manifesto).sum())} de {len(leitura)}", "passou": ok_leitura})

    ter = T.territorio()
    for df in (pf, hb):
        df["municipio"] = df.CODUFMUN.astype(str).str[:6]
    pf = pf.merge(ter[["municipio", "macrorregiao"]], on="municipio", how="left")
    hb = hb.merge(ter[["municipio", "macrorregiao"]], on="municipio", how="left")
    sem_macro = int(pf.macrorregiao.isna().sum()) + int(hb.macrorregiao.isna().sum())
    conf.append({"conferencia": "todo vínculo e habilitação tem município do estabelecimento numa macrorregião do Sul",
                 "detalhe": f"{sem_macro} sem macrorregião", "passou": sem_macro == 0})
    pf, hb = pf.dropna(subset=["macrorregiao"]), hb.dropna(subset=["macrorregiao"])

    # referência externa: TabNet × profissionais distintos com CBO 225265 por UF
    tb = ler_tabnet()
    nos = pf[pf.CBO == "225265"].groupby(["ano", "uf"]).id.nunique().rename("profissionais_distintos_0419").reset_index()
    vin = pf[pf.CBO == "225265"].groupby(["ano", "uf"]).size().rename("vinculos_0419").reset_index()
    # o TabNet "Indivíduos" conta cada CPF uma vez, numa ocupação só (CPFUNICO = 1); reprodução exata desse critério
    uni = pf[(pf.CBO == "225265") & pf.cpfunico].groupby(["ano", "uf"]).id.nunique().rename("distintos_cpfunico_0419").reset_index()
    tb = tb.merge(nos, on=["ano", "uf"]).merge(vin, on=["ano", "uf"]).merge(uni, on=["ano", "uf"])
    tb["razao_distintos_tabnet"] = tb.profissionais_distintos_0419 / tb.tabnet_individuos
    tb["razao_vinculos_tabnet"] = tb.vinculos_0419 / tb.tabnet_individuos
    tb.round(4).to_csv(AQUI / "tab_conferencia_tabnet.csv", sep=";", decimal=",", index=False)
    ok_tb = bool(tb.razao_distintos_tabnet.between(1 / 3, 3).all())
    conf.append({"conferencia": "profissionais distintos (CBO 225265) por UF × TabNet, dez/2022 e dez/2024: razão em [1/3, 3]",
                 "detalhe": "; ".join(f"{r.uf} {r.ano}: {r.profissionais_distintos_0419} × {r.tabnet_individuos}" for r in tb.itertuples()), "passou": ok_tb})
    ok_exato = bool((tb.distintos_cpfunico_0419 == tb.tabnet_individuos).all())
    conf.append({"conferencia": "com o critério do TabNet (CBO 225265 na linha CPFUNICO = 1), profissionais distintos = TabNet, exatamente",
                 "detalhe": "; ".join(f"{r.uf} {r.ano}: {r.distintos_cpfunico_0419} × {r.tabnet_individuos}" for r in tb.itertuples()), "passou": ok_exato})
    conf = pd.DataFrame(conf)
    conf.to_csv(AQUI / "tab_conferencias.csv", sep=";", index=False)
    print(conf.to_string(index=False))
    print(tb.to_string(index=False))
    if not conf.passou.all():
        print("✗ conferência falhou: a análise para aqui.")
        return 1

    # ----- oftalmologistas por macrorregião e ano
    pop = populacao_macro()
    m, mult = medidas_pf(pf)
    m = m.join(pop, how="right").fillna({"vinculos": 0, "profissionais_distintos": 0, "vinculos_sus": 0, "eti": 0})
    for c in ("vinculos", "profissionais_distintos", "vinculos_sus", "eti"):
        m[f"{c}_100mil"] = m[c] / m.populacao * 1e5
        m[f"{c}_100mil_40mais"] = m[c] / m.populacao_40mais * 1e5
    rot = T.rotulos_macro()
    m = m.reset_index()
    m.insert(1, "nome", m.macrorregiao.map(rot))
    m.round(3).to_csv(AQUI / "tab_oftalmologistas_macro_ano.csv", sep=";", decimal=",", index=False)
    mult["pct_em_mais_de_uma_macrorregiao"] = 100 * mult.em_mais_de_uma_macrorregiao / mult.profissionais_distintos_sul
    cbo = pf.groupby(["ano", "CBO"]).size().unstack("CBO").fillna(0)
    mult = mult.join(cbo.rename(columns={k: f"vinculos_cbo_{k}" for k in cbo.columns}))
    mult.round(3).to_csv(AQUI / "tab_oftalmologistas_sul_ano.csv", sep=";", decimal=",")

    # ----- habilitações
    hb["tipo"] = hb.SGRUPHAB.map(HAB)
    hab_ma = hb.groupby(["macrorregiao", "ano", "tipo"]).CNES.nunique().unstack("tipo").fillna(0)
    hab_ma = hab_ma.reindex(pd.MultiIndex.from_product([sorted(rot), ANOS], names=["macrorregiao", "ano"])).fillna(0).astype(int)
    hab_ma.columns = [f"estab_habilitados_{c}" for c in hab_ma.columns]
    hab_ma = hab_ma.reset_index()
    hab_ma.insert(1, "nome", hab_ma.macrorregiao.map(rot))
    hab_ma.to_csv(AQUI / "tab_habilitacoes_macro_ano.csv", sep=";", index=False)
    prim = (hb.groupby(["CNES", "SGRUPHAB"]).agg(macrorregiao=("macrorregiao", "first"), uf=("uf", "first"),
                                                 primeira_cmpt_ini=("CMPT_INI", "min"), primeiro_ano_no_arquivo=("ano", "min"),
                                                 ultimo_ano_no_arquivo=("ano", "max")).reset_index())
    prim["tipo"] = prim.SGRUPHAB.map(HAB)
    prim.insert(3, "nome_macrorregiao", prim.macrorregiao.map(rot))
    prim.sort_values(["SGRUPHAB", "macrorregiao", "primeira_cmpt_ini"]).to_csv(AQUI / "tab_habilitacoes_estabelecimentos.csv", sep=";", index=False)
    port = hb.groupby(["SGRUPHAB", "PORTARIA"]).CNES.nunique().rename("estabelecimentos").reset_index().sort_values(["SGRUPHAB", "estabelecimentos"], ascending=[True, False])
    port.to_csv(AQUI / "tab_habilitacoes_portarias.csv", sep=";", index=False)

    # ----- comparação 2022–2024
    p3 = m[m.ano.isin(PERIODO)].groupby("macrorregiao")[["vinculos", "profissionais_distintos", "eti", "populacao", "populacao_40mais"]].sum()
    comp = pd.DataFrame({"nome": p3.index.map(rot)}, index=p3.index)
    for c in ("vinculos", "profissionais_distintos", "eti"):
        comp[f"{c}_100mil"] = p3[c] / p3.populacao * 1e5
    comp["eti_100mil_40mais"] = p3.eti / p3.populacao_40mais * 1e5
    h3 = hab_ma[hab_ma.ano.isin(PERIODO)].groupby("macrorregiao")[["estab_habilitados_glaucoma", "estab_habilitados_oftalmologia"]].mean()
    comp = comp.join(h3.rename(columns=lambda c: c + "_media_anual"))
    pac = pd.read_csv(A / "04.11_pacientes_macrorregiao" / "tab_pacientes_macro_2022_2024.csv", sep=";", decimal=",").set_index("macrorregiao")
    ext = pd.read_csv(A / "04.09_atendimentos_esperados" / "tab_oe_externo_macro_2022_2024.csv", sep=";", decimal=",").set_index("macrorregiao")
    comp["taxa_padronizada_pacientes"] = pac.taxa_padronizada
    comp["oe_pacientes"] = pac.oe
    comp["pct_esperados_em_tratamento"] = ext.pct_esperados_em_tratamento
    if comp.isna().any().any() or len(comp) != 19:
        raise SystemExit("✗ tabela de comparação incompleta")
    comp.round(4).to_csv(AQUI / "tab_comparacao_2022_2024.csv", sep=";", decimal=",")
    cors = []
    for x in ("vinculos_100mil", "profissionais_distintos_100mil", "eti_100mil", "estab_habilitados_glaucoma_media_anual"):
        for y in ("taxa_padronizada_pacientes", "oe_pacientes", "pct_esperados_em_tratamento"):
            r = spearmanr(comp[x], comp[y])
            cors.append({"oferta": x, "medida_tratamento": y, "spearman_rho": r.statistic, "p_valor": r.pvalue, "n": len(comp)})
    cors = pd.DataFrame(cors)
    cors.round(4).to_csv(AQUI / "tab_spearman_2022_2024.csv", sep=";", decimal=",", index=False)
    print(comp.round(2).to_string())
    print(cors.round(3).to_string(index=False))
    print(mult.round(2).to_string())

    figuras(comp)
    return 0


def figuras(comp: pd.DataFrame) -> None:
    macros, estados = T.malha_macros()
    fig, ax = plt.subplots(figsize=(C.LARGURA_15CM, 6.2))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.92, bottom=0.25)
    v = comp.eti_100mil
    norm = Normalize(0, float(v.max()))
    C.mapa_valores(ax, macros, estados, v, CMAP_PCT, norm, "", lambda x: decimal_br(x, 1) if pd.notna(x) else "—", fonte=6.5)
    cb = C.barra_cor(fig, CMAP_PCT, norm, "Oftalmologistas em equivalente de tempo integral (40 h) por 100 mil habitantes\n"
                     + C.texto_classes("continua", 0, float(v.max()), lambda x: decimal_br(x, 1)), ret=(0.15, 0.205, 0.70, 0.016), fonte=6.2)
    cb.ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: decimal_br(x, 1)))
    fig.suptitle("Oftalmologistas no CNES por macrorregião de saúde, média de 2022 a 2024", x=0.02, y=0.985, ha="left", va="top", fontweight="bold", fontsize=9)
    fig.text(0.02, 0.04, "Vínculos de médico oftalmologista (CBO 225265) no Cadastro Nacional de Estabelecimentos de Saúde, competência de dezembro;\n"
             "carga horária semanal somada ÷ 40, pelo município do estabelecimento. Vínculo não é profissional: a densidade é limite superior.",
             fontsize=5.8, color="#555555")
    C.nota_figura(fig, x=0.02, y=0.0, fonte=5.6)
    salvar(fig, AQUI / "fig_mapa_oftalmologistas_eti.png", dpi=300)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 6))
    uf = comp.index.str[:2]
    for u in T.UFS:
        s = comp[uf == u]
        ax.scatter(s.eti_100mil, s.taxa_padronizada_pacientes, color=COR_UF[u], s=55, label=u, zorder=3)
        for k, r in s.iterrows():
            ax.annotate(r.nome.split(" · ")[1], (r.eti_100mil, r.taxa_padronizada_pacientes), xytext=(4, 3), textcoords="offset points", fontsize=7.5, color="#333333")
    rho = spearmanr(comp.eti_100mil, comp.taxa_padronizada_pacientes)
    ax.set_xlabel("Oftalmologistas em equivalente de tempo integral por 100 mil habitantes")
    ax.set_ylabel("Pacientes em tratamento num mês por 100 mil hab. (padronizada)")
    ax.set_title("Oferta de oftalmologistas e pacientes em tratamento de glaucoma por macrorregião, 2022 a 2024")
    ax.legend(loc="upper left")
    fig.text(0.06, -0.02, f"Correlação de Spearman = {decimal_br(rho.statistic, 2)} (19 macrorregiões). Associação ecológica e descritiva, sem leitura causal; "
             "o serviço habilitado é o que emite a autorização de procedimento.", fontsize=8, color="#555555")
    salvar(fig, AQUI / "fig_dispersao_oftalmologistas_pacientes.png")
    plt.close(fig)


if __name__ == "__main__":
    sys.exit(main())
