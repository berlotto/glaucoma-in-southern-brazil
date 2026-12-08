"""Quadro de fontes com data de acesso (plano 0009, tarefa 6).

Uma linha por fonte: órgão, sistema ou tabela, padrão de arquivo, endereço completo, período baixado, período
usado, variáveis usadas, ferramenta de leitura e **data de acesso**. As datas, os endereços e os períodos baixados
saem dos manifestos (`bruto/datasus/manifest.jsonl`, `bruto/ibge/manifest.jsonl`, `raw/sus/manifest.json`), nunca
de memória; onde há downloads em dias diferentes, o intervalo. Versões das ferramentas: `Pipfile.lock`.

Conferência (pode falhar; sai com código 1): toda fonte do quadro tem ao menos um registro de manifesto. Uma fonte
sem manifesto entra no quadro marcada "SEM MANIFESTO" (não se inventa data).
Saída: `catalogo_dados/quadro_fontes.csv`. Uso: python -m src.quadro_fontes
"""
from __future__ import annotations

import json
import re
import sys

import pandas as pd

from src.common.config import DATA_ROOT_DIR, METODOLOGIA_DIR

RAIZ = METODOLOGIA_DIR.parent
BRUTO = DATA_ROOT_DIR / "bruto"
SAIDA = METODOLOGIA_DIR / "03_base_analitica" / "catalogo_dados" / "quadro_fontes.csv"


def versoes() -> dict:
    lock = json.loads((RAIZ / "Pipfile.lock").read_text(encoding="utf-8"))["default"]
    return {k: v.get("version", "").lstrip("=") for k, v in lock.items()}


def jsonl(nome):
    return [json.loads(l) for l in (BRUTO / nome / "manifest.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


def intervalo(datas) -> str:
    d = sorted(x[:10] for x in datas if x)
    return "" if not d else (d[0] if d[0] == d[-1] else f"{d[0]} a {d[-1]}")


def competencias(caminhos, rx) -> str:
    comp = []
    for p in caminhos:
        m = re.search(rx, p)
        if m:
            yy, mm = int(m.group(1)), int(m.group(2))
            comp.append(((1900 if yy > 50 else 2000) + yy, mm))
    if not comp:
        return ""
    a, b = min(comp), max(comp)
    return f"{a[0]}-{a[1]:02d} a {b[0]}-{b[1]:02d}"


def main() -> int:
    v = versoes()
    ds, ib = jsonl("datasus"), jsonl("ibge")
    raw = json.loads((DATA_ROOT_DIR / "raw" / "sus" / "manifest.json").read_text(encoding="utf-8"))
    leitor = f"pyreaddbc {v.get('pyreaddbc', '?')} (dbc→dbf) + leitor DBF próprio (numpy {v.get('numpy', '?')}, memmap)"
    fontes = []

    def ds_fonte(fonte, sistema, rx_nome, var, usado, extra_datas=(), ferramenta=leitor):
        regs = [r for r in ds if re.search(rx_nome, r["caminho"])]
        dirs = sorted({r["url"].rsplit("/", 1)[0] + "/" for r in regs})
        fontes.append({"fonte": fonte, "orgao": "Ministério da Saúde / DATASUS", "sistema_ou_tabela": sistema,
                       "arquivo_ou_padrao": rx_nome.replace("\\", ""), "endereco": "; ".join(dirs),
                       "periodo_baixado": competencias([r["caminho"] for r in regs], r"(\d\d)(\d\d)[a-z]?\.dbc$"),
                       "periodo_usado": usado, "variaveis_usadas": var, "ferramenta_leitura": ferramenta,
                       "data_acesso": intervalo([r["baixado_em"] for r in regs] + list(extra_datas)),
                       "registros_manifesto": len(regs) + len(extra_datas)})

    sih_raw = [x.get("capturado_em") for k, x in raw.items() if k.startswith("SIH")]
    sia_raw = [x.get("capturado_em") for k, x in raw.items() if k.startswith("SIA")]
    ds_fonte("SIH — AIH reduzida (RD)", "SIHSUS", r"SIHSUS/.*/RD(RS|SC|PR)\d{4}\.dbc", "DIAG_PRINC, DIAG_SECUN, MUNIC_RES, IDADE, COD_IDADE, SEXO, RACA_COR, "
             "PROC_REA, VAL_TOT, DIAS_PERM, CAR_INT, DT_INTER, DT_SAIDA", "2010-01 a 2026-08", sih_raw,
             leitor + f"; extração por CID: pysus {v.get('pysus', '?')} e FTP direto (`extract_sus`)")
    ds_fonte("SIA — produção ambulatorial (PA)", "SIASUS", r"SIASUS/.*/PA(RS|SC|PR)\d{4}[a-z]?\.dbc", "PA_PROC_ID, PA_DOCORIG, PA_CIDPRI, PA_CIDSEC, PA_MUNPCN, "
             "PA_UFMUN, PA_IDADE, PA_SEXO, PA_RACACOR, PA_QTDPRO, PA_VALPRO, PA_AUTORIZ", "2010-01 a 2026-08", sia_raw,
             leitor + f"; extração por CID: pysus {v.get('pysus', '?')} e FTP direto (`extract_sus`)")
    ds_fonte("SIA — laudos de APAC de medicamentos (AM)", "SIASUS", r"SIASUS/.*/AM(RS|SC|PR)\d{4}\.dbc",
             "AP_PRIPAL, AP_CIDPRI, AP_CNSPCN (criptografado; só contagens), AP_MUNPCN, AP_AUTORIZ", "2010-01 a 2026-08 (conferências)")
    sig = [r for r in ds if r["caminho"].startswith("SIGTAP/")]
    fontes.append({"fonte": "SIGTAP — tabela de procedimentos", "orgao": "Ministério da Saúde / DATASUS", "sistema_ou_tabela": "SIGTAP",
                   "arquivo_ou_padrao": "TabelaUnificada_AAAAMM_*.zip (e demais arquivos da pasta downloads)",
                   "endereco": "; ".join(sorted({r["url"].rsplit("/", 1)[0] + "/" for r in sig})[:2]),
                   "periodo_baixado": f"{len(sig)} arquivos", "periodo_usado": "competências 2008-01, 2010-01, 2015-01, 2020-01 e a mais recente (nomes dos procedimentos)",
                   "variaveis_usadas": "código e nome do procedimento", "ferramenta_leitura": f"pandas {v.get('pandas', '?')} (zip + txt de largura fixa)",
                   "data_acesso": intervalo([r["baixado_em"] for r in sig]), "registros_manifesto": len(sig)})

    # CNES (plano 0012, 04.19): PF e HB de dezembro, 2016–2025, RS/SC/PR, e a tabela auxiliar (CBO, HABILITA)
    ds_fonte("CNES — profissionais (PF)", "CNES", r"CNES/200508_/Dados/PF/PF(RS|SC|PR)(1[6-9]|2[0-5])12\.dbc",
             "CNES, CODUFMUN, CBO (225265 e 223144), CNS_PROF/CPF_PROF (criptografados; só contagens), CPFUNICO, PROF_SUS, "
             "HORAOUTR, HORAHOSP, HORA_AMB", "dezembro de 2016 a 2025 (04.19)")
    ds_fonte("CNES — habilitações (HB)", "CNES", r"CNES/200508_/Dados/HB/HB(RS|SC|PR)(1[6-9]|2[0-5])12\.dbc",
             "CNES, CODUFMUN, SGRUPHAB, CMPT_INI, CMPT_FIM, PORTARIA", "dezembro de 2016 a 2025 (04.19)",
             [r["baixado_em"] for r in ds if r["caminho"] == "CNES/200508_/Auxiliar/TAB_CNES.zip"],
             leitor + "; tabelas CBO.dbf e HABILITA.DBF de Auxiliar/TAB_CNES.zip")

    # TabNet (consultas guardadas em bruto/tabnet/ com manifesto; referência externa das conferências)
    tn = jsonl("tabnet")

    def tn_fonte(fonte, prefixo, usado, var):
        regs = [r for r in tn if r["caminho"].startswith(prefixo)]
        fontes.append({"fonte": fonte, "orgao": "Ministério da Saúde / DATASUS", "sistema_ou_tabela": "TabNet",
                       "arquivo_ou_padrao": "; ".join(r["caminho"] for r in regs),
                       "endereco": "; ".join(sorted({r["url"] for r in regs})), "periodo_baixado": " | ".join(r["consulta"][:160] for r in regs),
                       "periodo_usado": usado, "variaveis_usadas": var,
                       "ferramenta_leitura": "urllib (POST ao tabcgi.exe) + expressões regulares sobre o HTML",
                       "data_acesso": intervalo([r["baixado_em"] for r in regs]), "registros_manifesto": len(regs)})

    tn_fonte("TabNet CNES — profissionais, indivíduos segundo CBO 2002", "cnes_",
             "dez/2022 e dez/2024 (conferência externa da 04.19)", "médicos oftalmologistas (CBO 225265) por UF")
    tn_fonte("TabNet SIA — produção ambulatorial por local de atendimento", "sia_",
             "RS 2015–2018 e PR · Macrorregional Norte 2021–2024 (conferência externa post hoc, plano 0013)",
             "quantidade apresentada por mês de processamento, 24 procedimentos 03.03.05 e 06.04 da lista de glaucoma")

    def ib_fonte(fonte, sistema, prefixo, var, usado, ferramenta):
        regs = [r for r in ib if r["caminho"].startswith(prefixo)]
        urls = sorted({re.sub(r"/n6/in%20n3%20\d+", "/n6/in%20n3%20{41,42,43}", r["url"]) for r in regs})
        fontes.append({"fonte": fonte, "orgao": "IBGE", "sistema_ou_tabela": sistema, "arquivo_ou_padrao": prefixo + "*",
                       "endereco": "; ".join(urls[:3]) + (f" (+{len(urls) - 3} consultas)" if len(urls) > 3 else ""),
                       "periodo_baixado": "", "periodo_usado": usado, "variaveis_usadas": var, "ferramenta_leitura": ferramenta,
                       "data_acesso": intervalo([r["baixado_em"] for r in regs]), "registros_manifesto": len(regs)})

    req = f"requests {v.get('requests', '?')} + pandas {v.get('pandas', '?')}"
    ib_fonte("IBGE — estimativas anuais de população", "SIDRA tabela 6579 (variável 9324)", "sidra/6579_estimativas/",
             "população residente estimada por município", "2010–2025 (2022 = Censo; 2023 interpolado)", req)
    ib_fonte("IBGE — Censo Demográfico 2010", "SIDRA tabela 200 (variável 93)", "sidra/200_censo/", "população por município, sexo e grupo de idade",
             "2010 (estrutura etária); 1970–2000 baixados, não usados", req)
    ib_fonte("IBGE — Censo Demográfico 2022", "SIDRA tabela 9514 (variável 93)", "sidra/9514_censo2022/", "população por município, sexo e idade",
             "2022 (contagem e estrutura etária)", req)
    ib_fonte("IBGE — Projeções da População, revisão 2024", "FTP Projecao_da_Populacao_2024, tab. 2 (grupo quinquenal)", "projecao_2024/",
             "população por UF, sexo e grupo quinquenal, até 2070", "2024–2050 (04.04, 04.10)", f"openpyxl {v.get('openpyxl', '?')} + pandas")
    ib_fonte("IBGE — malha municipal", "API de malhas v3, qualidade intermediária (período 2022)", "malhas/",
             "limites municipais de RS, SC, PR e das UF do Brasil", "mapas e vizinhança (04.06, 04.11–04.13)", f"geopandas {v.get('geopandas', '?')}")
    # base territorial (plano 0014): zip no bruto via `src.bruto.base_territorial`; a cópia em uso
    # (comum/data/regioes_saude_sul.csv) foi conferida idêntica município a município
    ter = [r for r in ds if r["caminho"].startswith("territorio/tabelas/")]
    fontes.append({"fonte": "DATASUS — município → região e macrorregião de saúde", "orgao": "Ministério da Saúde / DATASUS",
                   "sistema_ou_tabela": "base territorial (tb_municip.csv, rl_municip_regsaud.csv, tb_regsaud.csv, rl_municip_macsaud.csv, tb_macsaud.csv)",
                   "arquivo_ou_padrao": "territorio/tabelas/<AAAA>/<MM>-base_territorial_<mesaa>.zip → comum/data/regioes_saude_sul.csv",
                   "endereco": "; ".join(r["url"] for r in ter) or "ftp://ftp.datasus.gov.br/territorio/tabelas/",
                   "periodo_baixado": "; ".join(f"{r['caminho'].rsplit('/', 1)[-1]} (FTP {r['data_ftp']}; {r['registros_sul_ativos']} municípios do Sul)" for r in ter),
                   "periodo_usado": "vigente (revisão de junho de 2026)", "variaveis_usadas": "código do município, região de saúde, macrorregião de saúde",
                   "ferramenta_leitura": f"ftplib + pandas {v.get('pandas', '?')} (`comum/regioes_saude.py`, `src.bruto.base_territorial`)",
                   "data_acesso": intervalo([r["baixado_em"] for r in ter]) or "SEM MANIFESTO", "registros_manifesto": len(ter)})
    q = pd.DataFrame(fontes)
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    q.to_csv(SAIDA, sep=";", index=False)
    print(q[["fonte", "data_acesso", "registros_manifesto", "periodo_baixado"]].to_string(index=False))
    sem = q[q.registros_manifesto == 0]
    if len(sem):
        print(f"✗ {len(sem)} fonte(s) sem registro de manifesto: {', '.join(sem.fonte)}")
        return 1
    print("✓ toda fonte tem registro de manifesto")
    return 0


if __name__ == "__main__":
    sys.exit(main())
