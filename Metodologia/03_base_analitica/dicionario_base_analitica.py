"""Dicionário de dados da base analítica e exemplo da tabela de entrada do modelo (plano 0009, tarefa 5).

Gera `catalogo_dados/dicionario_base_analitica.csv` (uma linha por variável usada nas análises: cubo mensal, cubo
municipal, população por faixa, base de pacientes por APAC e tabela de entrada do modelo da 04.12) e
`catalogo_dados/exemplo_tabela_modelo.csv` (cinco linhas reais da tabela de entrada do modelo, de estados
diferentes). **Nenhuma linha de microdado** é gravada: só agregados.

Conferências (podem falhar; sai com código 1):
  1. toda variável do dicionário existe na tabela indicada (lida do arquivo, não suposta);
  2. toda coluna da tabela de entrada do modelo e do cubo mensal está no dicionário;
  3. as cinco linhas do exemplo são idênticas às da tabela de entrada (célula a célula, como texto).
Uso: python -m src.dicionario_base_analitica
"""
from __future__ import annotations

import csv
import sys

import pandas as pd
import pyarrow.parquet as pq

from src.common.config import DATA_PROCESSED_DIR, METODOLOGIA_DIR

CAT = METODOLOGIA_DIR / "03_base_analitica" / "catalogo_dados"
ENTRADA = METODOLOGIA_DIR / "04_analises" / "04.12_insumos_bym2" / "tab_entrada_modelo.csv"
TABELAS = {
    "glaucoma_cubo": DATA_PROCESSED_DIR / "glaucoma_cubo.parquet",
    "glaucoma_cubo_mun": DATA_PROCESSED_DIR / "glaucoma_cubo_mun.parquet",
    "populacao_faixa_mun_ano": DATA_PROCESSED_DIR / "populacao_faixa_mun_ano.parquet",
    "glaucoma_pacientes_mun_faixa_mes": DATA_PROCESSED_DIR / "glaucoma_pacientes_mun_faixa_mes.parquet",
    "tab_entrada_modelo": ENTRADA,
}
CUBO = "glaucoma_cubo; glaucoma_cubo_mun"
# (variável, tabelas, tipo, descrição, origem, valores ou unidade, tratamento, contagem inteira?, repetição da mesma pessoa)
V = [
    ("fonte", CUBO, "texto", "Sistema de informação", "SIH (arquivos RD) / SIA (arquivos PA)", "SIH; SIA", "do nome do arquivo", "", ""),
    ("uf", CUBO, "texto", "UF da competência (do arquivo), não da residência", "nome do arquivo DataSUS (RD/PA + UF)", "RS; SC; PR", "—", "", ""),
    ("macrorregiao", CUBO, "texto", "Macrorregião de saúde de RESIDÊNCIA", "SIH MUNIC_RES; SIA PA_MUNPCN → tabela município → macrorregião do DATASUS",
     "<UF>-<código> (19 valores) ou 'fora do Sul / ignorado'", "residência, 6 dígitos sem DV; fora do Sul ou ignorado ficam fora das taxas", "", ""),
    ("municipio", "glaucoma_cubo_mun", "texto", "Município de RESIDÊNCIA", "SIH MUNIC_RES; SIA PA_MUNPCN", "código IBGE de 6 dígitos (sem DV) ou 'ignorado'", "residência, 6 dígitos sem DV", "", ""),
    ("ano", CUBO, "inteiro", "Ano da competência", "nome do arquivo (AAMM)", "2010–2026 (2026 até agosto)", "—", "", ""),
    ("mes", "glaucoma_cubo", "inteiro", "Mês da competência", "nome do arquivo (AAMM)", "1–12", "—", "", ""),
    ("origem_caso", CUBO, "texto", "Por que o registro é caso (plano 0007)", "derivado de CID e procedimento",
     "cid; ambos; procedimento", "cid = CID de glaucoma; ambos = CID e procedimento da lista; procedimento = procedimento da lista sem CID de glaucoma (BPA-I ou APAC)", "", ""),
    ("cid", CUBO, "texto", "CID-10 de glaucoma do registro", "SIH DIAG_PRINC/DIAG_SECUN; SIA PA_CIDPRI/PA_CIDSEC",
     "H40x, H42x, Q150; 'SEM' quando o caso vem só do procedimento", "CID sem ponto, 4 caracteres; principal tem prioridade sobre o secundário", "", ""),
    ("cid_posicao", CUBO, "texto", "Em que campo estava o CID de glaucoma", "derivado", "principal; secundário; — (sem CID)", "—", "", ""),
    ("tipo", CUBO, "texto", "Tipo de glaucoma pelo CID", "derivado de cid",
     "Suspeito (H400); Ângulo aberto (H401); Ângulo fechado (H402); Secundário (H403–H406); Outros (H408); Não especificado (H409/H40); Glaucoma em outra doença (H42); Congênito (Q150); Sem CID de glaucoma", "—", "", ""),
    ("sexo", CUBO, "texto", "Sexo do paciente", "SIH SEXO; SIA PA_SEXO", "Feminino; Masculino; Ignorado; 'Código I' (código bruto sem tradução)", "traduzido do código", "", ""),
    ("faixa_etaria", CUBO + "; populacao_faixa_mun_ano; glaucoma_pacientes_mun_faixa_mes", "texto", "Faixa etária (8 faixas do estudo)",
     "SIH IDADE + COD_IDADE; SIA PA_IDADE; IBGE (população)", "0-17, 18-29, 30-39, 40-49, 50-59, 60-69, 70-79, 80+ anos",
     "idade em anos; no SIH, registros com COD_IDADE em dias/meses vão a 0 anos e acima de 100 a 100 + IDADE (plano 0009, 607 registros, 39 mudaram de faixa)", "", ""),
    ("raca_cor", CUBO, "texto", "Raça/cor", "SIH RACA_COR; SIA PA_RACACOR", "Branca; Preta; Parda; Amarela; Indígena; Sem informação; 'Código 00'", "traduzido do código", "", ""),
    ("carater", CUBO, "texto", "Caráter do atendimento (só SIH)", "SIH CAR_INT", "eletivo; urgência; outro/ignorado; — (SIA)", "01 = eletivo, 02 = urgência", "", ""),
    ("proc", CUBO, "texto", "Procedimento SIGTAP", "SIH PROC_REA; SIA PA_PROC_ID", "10 dígitos", "nomeado pela tabela SIGTAP mais recente que o contém", "", ""),
    ("registros", CUBO, "real (valor inteiro)", "Número de registros (linhas) na combinação", "contagem de linhas do SIH/SIA",
     "registros", "soma de linhas; não deduplica pacientes", "sim", "sem limite: cada atendimento, internação ou frasco dispensado é uma linha; no SC a dispensação 06.04 gera uma linha por frasco"),
    ("qtd_proc", CUBO, "real", "Quantidade aprovada do procedimento (só SIA)", "SIA PA_QTDPRO", "unidades do procedimento", "soma", "sim", "idem registros"),
    ("valor_rs", CUBO, "real", "Valor aprovado", "SIA PA_VALPRO; SIH VAL_TOT", "R$ nominais", "soma, sem correção monetária", "", ""),
    ("dias_perm", CUBO, "real", "Dias de permanência (só SIH)", "SIH DIAS_PERM", "dias", "soma", "sim", ""),
    ("municipio", "populacao_faixa_mun_ano; glaucoma_pacientes_mun_faixa_mes", "texto", "Município de residência", "IBGE / PA_MUNPCN", "código IBGE de 6 dígitos", "6 dígitos sem DV", "", ""),
    ("uf", "populacao_faixa_mun_ano; glaucoma_pacientes_mun_faixa_mes", "texto", "UF de residência", "tabela de municípios", "RS; SC; PR", "—", "", ""),
    ("macrorregiao", "populacao_faixa_mun_ano; glaucoma_pacientes_mun_faixa_mes", "texto", "Macrorregião de saúde de residência", "tabela município → macrorregião do DATASUS", "<UF>-<código> (19 valores)", "—", "", ""),
    ("ano", "populacao_faixa_mun_ano; glaucoma_pacientes_mun_faixa_mes", "inteiro", "Ano", "—", "população 2010–2025; pacientes 2012–2026", "—", "", ""),
    ("populacao", "populacao_faixa_mun_ano", "real", "Habitantes do município na faixa e no ano", "IBGE: estimativas (SIDRA 6579), Censos 2010 e 2022 (estrutura etária)",
     "habitantes", "estrutura etária dos censos aplicada às estimativas; 2022 = contagem do Censo; 2023 = média de 2022 e 2024 (plano 0007)", "não (estimativa)", ""),
    ("mes", "glaucoma_pacientes_mun_faixa_mes", "inteiro", "Mês da competência", "nome do arquivo PA", "1–12", "—", "", ""),
    ("pacientes", "glaucoma_pacientes_mun_faixa_mes", "inteiro", "Pacientes em tratamento no mês = APAC distintas (PA_AUTORIZ) na competência",
     "SIA PA_AUTORIZ, PA_DOCORIG (P/S), PA_PROC_ID", "pessoas no mês", "regra única para APAC com linhas divergentes no mês: menor idade, depois menor município (162 de 2.121.926 APAC-mês)",
     "sim", "1 vez por mês; até 12 vezes no ano; a mesma pessoa com duas APAC no mês contaria 2 (não verificado)"),
    ("macrorregiao", "tab_entrada_modelo", "texto", "Macrorregião de saúde de residência", "04.11", "<UF>-<código> (19)", "—", "", ""),
    ("ano", "tab_entrada_modelo", "inteiro", "Ano", "—", "2016–2025", "janela do modelo", "", ""),
    ("area", "tab_entrada_modelo", "inteiro", "Índice da área no grafo de vizinhança (1–19) e número da macrorregião no mapa de referência (Figura 1)", "04.12", "1–19", "ordem do código da macrorregião", "", ""),
    ("uf", "tab_entrada_modelo", "texto", "UF da macrorregião", "código", "RS; SC; PR", "—", "", ""),
    ("nome", "tab_entrada_modelo", "texto", "Nome da macrorregião", "tabela do DATASUS", "texto", "—", "", ""),
    ("pacientes_mes", "tab_entrada_modelo", "inteiro", "Soma, nos meses do ano, dos pacientes em tratamento no mês", "04.11", "pacientes-mês",
     "Σ pacientes dos 12 meses", "sim", "até 12 vezes (uma por mês em tratamento): não é contagem de pessoas"),
    ("meses", "tab_entrada_modelo", "inteiro", "Meses do ano com dado", "04.11", "12 em 2016–2025", "—", "sim", ""),
    ("media_mensal", "tab_entrada_modelo", "real", "Média mensal de pacientes em tratamento = pacientes_mes ÷ meses", "04.11", "pessoas num mês típico",
     "—", "não (fração)", "1 vez (≈ pessoas em tratamento num mês)"),
    ("esperado_media_mensal", "tab_entrada_modelo", "real", "Esperado por padronização indireta, escala da média mensal", "04.11",
     "pessoas num mês típico", "taxas do Sul por faixa somadas em 2016–2025 × população da macro na faixa e no ano", "não", ""),
    ("esperado_pacientes_mes", "tab_entrada_modelo", "real", "Esperado na escala de pacientes-mês = esperado_media_mensal × meses", "04.12", "pacientes-mês", "—", "não", ""),
    ("populacao", "tab_entrada_modelo", "real", "Habitantes da macrorregião no ano", "IBGE (etapa 03)", "habitantes", "2023 interpolado", "não (estimativa)", ""),
    ("registros", "tab_entrada_modelo", "real (valor inteiro)", "Registros na definição ampliada, residência (sensibilidade)", "cubo municipal", "registros",
     "—", "sim", "sem limite (cada atendimento ou frasco)"),
    ("esperado_registros", "tab_entrada_modelo", "real", "Esperado dos registros por padronização indireta", "04.12", "registros", "mesma regra de esperado_media_mensal", "não", ""),
]
COLS = ["variavel", "tabelas", "tipo", "descricao", "origem", "valores_ou_unidade", "tratamento", "contagem_inteira", "repeticao_da_mesma_pessoa"]


def colunas(nome: str) -> set[str]:
    p = TABELAS[nome]
    if p.suffix == ".csv":
        return set(pd.read_csv(p, sep=";", nrows=0).columns)
    return set(pq.read_schema(p).names)


def main() -> int:
    erros = []
    for v in V:
        for tab in [t.strip() for t in v[1].split(";")]:
            if v[0] not in colunas(tab):
                erros.append(f"{v[0]} não existe em {tab}")
    doc = {(v[0], t.strip()) for v in V for t in v[1].split(";")}
    for tab in ("tab_entrada_modelo", "glaucoma_cubo"):
        for c in colunas(tab) - {"__index_level_0__"}:
            if (c, tab) not in doc:
                erros.append(f"coluna {c} de {tab} sem entrada no dicionário")
    # exemplo: 5 linhas reais, estados diferentes (2 RS, 2 SC, 1 PR), ano 2024
    ent = pd.read_csv(ENTRADA, sep=";", dtype=str)
    escolha = [("RS-4313", "2024"), ("RS-4309", "2024"), ("SC-4210", "2024"), ("SC-4218", "2024"), ("PR-4106", "2024")]
    ex = pd.concat([ent[(ent.macrorregiao == m) & (ent.ano == a)] for m, a in escolha])
    with open(ENTRADA, encoding="utf-8") as f:
        brutas = {(r[0], r[1]): r for r in list(csv.reader(f, delimiter=";"))[1:]}
    for _, r in ex.iterrows():
        if list(r.values) != brutas[(r.macrorregiao, r.ano)]:
            erros.append(f"linha do exemplo {r.macrorregiao} {r.ano} difere da tabela de entrada")
    if len(ex) != 5 or ex.uf.nunique() != 3:
        erros.append("exemplo não tem 5 linhas de 3 estados")
    for e in erros:
        print("✗", e)
    if erros:
        return 1
    CAT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(V, columns=COLS).to_csv(CAT / "dicionario_base_analitica.csv", sep=";", index=False)
    ex.to_csv(CAT / "exemplo_tabela_modelo.csv", sep=";", index=False)
    print(f"✓ {len(V)} variáveis conferidas contra os arquivos; exemplo com 5 linhas idênticas às da tabela de entrada")
    print(ex.to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
