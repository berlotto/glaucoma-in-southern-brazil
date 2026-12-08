"""Captura de dados de glaucoma (CID H40/H42/Q15.0) no DataSUS.

Duas fontes:
  - SIH (Sistema de Informações Hospitalares, grupo RD) — internações,
    considerando CID_PREFIXES tanto em DIAG_PRINC quanto em DIAG_SECUN.
  - SIA (Sistema de Informações Ambulatoriais, grupo PA) — produção
    ambulatorial, considerando CID_PREFIXES no campo de CID principal do
    procedimento.

Escopo de CID ampliado na tarefa 007 (Metodologia/00_planejamento/planos/0001_pipeline.md §6, decisão
da tarefa 006): além de H40 (glaucoma primário), também H42 (glaucoma
secundário a outra doença) e Q15.0 (glaucoma congênito). A coluna `cid_grupo`
registra qual subgrupo bateu (prioriza o prefixo do CID principal sobre o do
secundário quando ambos batem).

Cada registro capturado carrega colunas de proveniência (`fonte_dado`,
`diag_principal_h40`, `diag_secundario_h40`, `cid_grupo`) para que quem for
analisar saiba exatamente de onde e como o caso foi identificado. Os nomes
`diag_principal_h40`/`diag_secundario_h40` são mantidos por compatibilidade
com a saída anterior — hoje significam "bateu em algum prefixo de
CID_PREFIXES", não só H40; `cid_grupo` é que diferencia qual.

Para evitar reprocessar competências (uf+ano+mes) já fechadas a cada execução,
os dados filtrados de cada competência são guardados como "shards" (parquet)
em data/raw/sus/_shards/, indexados por um manifesto. As últimas
REPROCESS_LAST_N_MONTHS competências são sempre reprocessadas, pois o SIH/SIA
têm lag de faturamento (registros chegam atrasados). Os shards já existentes
são só recombinados para gerar os CSVs canônicos finais.

Uso:
    python -m src.extract_sus                          # incremental (usa manifesto)
    python -m src.extract_sus --start-ano 2010 --end-ano 2025
    python -m src.extract_sus --uf RS,SC
    python -m src.extract_sus --force                   # ignora o manifesto e reprocessa tudo
"""
from __future__ import annotations

import argparse
import asyncio
import ftplib
import gc
import re
import shutil
import sys
import tempfile
import time
import traceback
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from src.common.config import SOUTH_BRAZIL_STATES, STUDY_START_DATE, SUS_DIR, ensure_data_dirs, today
from src.common.manifest import entry_is_usable, load_manifest, save_manifest
from src.common.municipios import load_municipios
from src.common.resource_guard import lower_process_priority, wait_for_memory_headroom

CID_PREFIXES: list[str] = ["H40", "H42", "Q150"]

# Proveniência de qual subgrupo clínico bateu (tarefa 006/007, Metodologia/00_planejamento/planos/0001_pipeline.md §6):
# H40 = glaucoma primário/classificação direta; H42 = glaucoma secundário a outra doença
# classificada em outra parte (diabetes, uveíte, etc.); Q150 = glaucoma congênito
# (malformação congênita do olho, fora do capítulo H).
#
# Nota: o DataSUS grava CID-10 SEM pontuação (ex. "H401", não "H40.1") — confirmado
# inspecionando cid_principal real na tarefa 008. Por isso o prefixo é "Q150", não
# "Q15.0" (que nunca bateria) — Q15 sozinho pegaria também outras malformações
# congênitas do olho (Q15.8/Q15.9) que não são glaucoma.
CID_GRUPO_POR_PREFIXO = {
    "H40": "primario",
    "H42": "secundario_outra_doenca",
    "Q150": "congenito",
}
MANIFEST_PATH = SUS_DIR / "manifest.json"
SHARDS_DIR = SUS_DIR / "_shards"

REPROCESS_LAST_N_MONTHS = 2

FONTES = ("SIH", "SIA")

# Candidatos de nome de coluna por campo lógico, em ordem de preferência —
# SIH (grupo RD) e SIA (grupo PA) usam nomenclaturas diferentes no DataSUS.
COLUNAS_CANDIDATAS = {
    "SIH": {
        "municipio": ["MUNIC_RES"],
        "cid_principal": ["DIAG_PRINC"],
        "cid_secundario": ["DIAG_SECUN"],
        "sexo": ["SEXO"],
        "idade": ["IDADE"],
        "raca_cor": ["RACA_COR"],
        "detalhe_extra": ["DIAS_PERM", "PROC_REA", "VAL_TOT", "CAR_INT", "DT_INTER", "DT_SAIDA", "CEP"],
    },
    "SIA": {
        # Só município de residência do paciente. `PA_CODUNI` (fallback até 2026-10-25) é o
        # código CNES do estabelecimento, não um município: seus 6 primeiros dígitos cairiam
        # num município arbitrário. Sem PA_MUNPCN, a competência falha alto (ver abaixo).
        "municipio": ["PA_MUNPCN"],
        "cid_principal": ["PA_CIDPRI", "PA_CID"],
        "cid_secundario": ["PA_CIDSEC"],
        "sexo": ["PA_SEXO"],
        "idade": ["PA_IDADE"],
        "raca_cor": ["PA_RACACOR"],
        "detalhe_extra": ["PA_QTDPRO", "PA_VALPRO", "PA_PROC_ID", "PA_DTATEN", "PA_DTPROC", "PA_CEP_PCN"],
    },
}

SEXO_MAP = {"1": "Masculino", "3": "Feminino", "0": "Ignorado", "M": "Masculino", "F": "Feminino"}
RACA_COR_MAP = {
    "01": "Branca", "02": "Preta", "03": "Parda", "04": "Amarela", "05": "Indígena", "99": "Sem informação",
    "1": "Branca", "2": "Preta", "3": "Parda", "4": "Amarela", "5": "Indígena",
}


def _colunas_relevantes(fonte: str) -> list[str]:
    """Todas as colunas candidatas de `fonte`, achatadas — usado para ler só
    o necessário do parquet bruto (ver `_fetch_grupo_async`), em vez de
    carregar em memória as ~dezenas de colunas do SIH/SIA que nunca são
    usadas. É a mesma lista de campos que `_fetch_shard` já sabe extrair, só
    aplicada antes da leitura em vez de depois do filtro."""
    colunas = COLUNAS_CANDIDATAS[fonte]
    todas: list[str] = []
    for candidatas in colunas.values():
        todas.extend(candidatas)
    return todas


def _resolve_column(df: pd.DataFrame, candidatas: list[str]) -> str | None:
    for col in candidatas:
        if col in df.columns:
            return col
    return None


def _traduz(codigo, mapa):
    if pd.isna(codigo):
        return "Não informado"
    chave = str(int(codigo)) if isinstance(codigo, float) else str(codigo).strip()
    return mapa.get(chave, f"Código {chave}")


def _cid_grupo(valor) -> str | None:
    if pd.isna(valor):
        return None
    valor = str(valor).upper()
    for prefixo, grupo in CID_GRUPO_POR_PREFIXO.items():
        if valor.startswith(prefixo):
            return grupo
    return None


def _faixa_etaria(idade):
    if pd.isna(idade):
        return "Não informado"
    idade = int(idade)
    limites = [(18, "0-17 anos"), (30, "18-29 anos"), (40, "30-39 anos"), (50, "40-49 anos"),
               (60, "50-59 anos"), (70, "60-69 anos"), (80, "70-79 anos")]
    for limite, rotulo in limites:
        if idade < limite:
            return rotulo
    return "80+ anos"


def _competencias(ano_inicio: int, ano_fim: int):
    hoje = today()
    for ano in range(ano_inicio, ano_fim + 1):
        for mes in range(1, 13):
            if date(ano, mes, 1) > hoje:
                continue
            yield ano, mes


def _competencia_fechada(ano: int, mes: int) -> bool:
    hoje = today()
    meses_desde = (hoje.year - ano) * 12 + (hoje.month - mes)
    return meses_desde > REPROCESS_LAST_N_MONTHS


# ----------------------------------------------------------------------------------------------
# Conferência contra o FTP do DataSUS (plano 0003, Metodologia/00_planejamento/planos/0003_correcao_extrator_sus.md).
#
# Até 2026-11-07, quando o catálogo do pysus não listava o arquivo de uma competência,
# `_fetch_grupo_async` devolvia um DataFrame vazio e o `sync` gravava "0 casos" como competência
# fechada — 644 de 1.194 competências ficaram zeradas assim, várias com milhares de casos. Agora:
#   - a lista de partes esperada (`PARS1203.dbc`, ou `PARS1203a/b/c.dbc`) vem do FTP, a fonte original;
#   - o pysus só é usado se devolver exatamente essas partes; senão, o `.dbc` é baixado do FTP;
#   - arquivo inexistente ou com 0 registros brutos é erro (não grava manifesto), nunca zero;
#   - o manifesto guarda `arquivos`, `linhas_brutas` e `origem`, para auditoria (`Metodologia/02_tratamento/auditar_sus.py`).
# Em 2026-11-08 a auditoria achou parquets do cache do pysus **truncados** (ex. PAPR2110: 646 linhas
# no pysus × 2.457.308 no FTP; vários com exatamente 10.000). A conferência "linhas lidas = num_rows
# do parquet" comparava o pysus com ele mesmo e não pegava isso. Agora a referência é independente:
#   - `registros_ftp()` lê o nº de registros do cabeçalho DBF de cada `.dbc` no FTP (o cabeçalho do
#     DBC não é comprimido; bastam os primeiros 32 bytes);
#   - pysus e plano B só são aceitos se as linhas lidas == esse número; o manifesto guarda
#     `registros_ftp`, e `shard_comprovado` exige `linhas_brutas == registros_ftp`;
#   - `--revalidar-ftp` confere as entradas já gravadas contra o cabeçalho e devolve à fila as que
#     divergem (também pega arquivo republicado pelo DataSUS depois da captura).
# ----------------------------------------------------------------------------------------------
FTP_HOST = "ftp.datasus.gov.br"
FTP_DIRS = {
    ("SIA", True): "/dissemin/publicos/SIASUS/200801_/Dados",
    ("SIA", False): "/dissemin/publicos/SIASUS/199407_200712/Dados",
    ("SIH", True): "/dissemin/publicos/SIHSUS/200801_/Dados",
    ("SIH", False): "/dissemin/publicos/SIHSUS/199201_200712/Dados",
}
FTP_TENTATIVAS = 4
_LISTAGEM_FTP: dict[str, list[tuple[str, int]]] = {}


class ArquivoDataSUSAusente(RuntimeError):
    """Competência sem arquivo no FTP, ou arquivo que não pôde ser lido por completo."""


def _ftp_conectar() -> ftplib.FTP:
    f = ftplib.FTP(FTP_HOST, timeout=180)
    f.login()
    return f


def _com_retentativa(func, descricao: str):
    erro = None
    for tentativa in range(FTP_TENTATIVAS):
        try:
            return func()
        except (ftplib.all_errors) as e:  # noqa: PERF203
            erro = e
            espera = 10 * 2 ** tentativa
            print(f"\n    ⚠️ FTP ({descricao}): {str(e)[:80]} — nova tentativa em {espera}s", flush=True)
            time.sleep(espera)
    raise ArquivoDataSUSAusente(f"FTP falhou {FTP_TENTATIVAS}x ({descricao}): {erro}")


def _listagem_ftp(diretorio: str) -> list[tuple[str, int]]:
    """(nome, tamanho) de todos os arquivos do diretório, uma listagem por execução."""
    if diretorio not in _LISTAGEM_FTP:
        def listar():
            linhas: list[str] = []
            f = _ftp_conectar()
            try:
                f.retrlines(f"LIST {diretorio}", linhas.append)
            finally:
                f.close()
            return linhas
        linhas = _com_retentativa(listar, f"LIST {diretorio}")
        itens = []
        for l in linhas:
            p = l.split()
            if len(p) >= 4 and p[-2].isdigit():
                itens.append((p[-1], int(p[-2])))
        if not itens:
            raise ArquivoDataSUSAusente(f"listagem vazia de {diretorio}")
        _LISTAGEM_FTP[diretorio] = itens
    return _LISTAGEM_FTP[diretorio]


def partes_esperadas_ftp(fonte: str, uf: str, ano: int, mes: int) -> list[tuple[str, int]]:
    """Partes `.dbc` da competência no FTP (ex. [('PARS1203a.dbc', ...), ('PARS1203b.dbc', ...)])."""
    grupo = "RD" if fonte == "SIH" else "PA"
    diretorio = FTP_DIRS[(fonte, ano >= 2008)]
    padrao = re.compile(rf"^{grupo}{uf}{ano % 100:02d}{mes:02d}[a-z]?\.dbc$", re.I)
    return sorted((n, t) for n, t in _listagem_ftp(diretorio) if padrao.match(n))


def _stem(nome: str) -> str:
    return Path(str(nome)).name.split(".")[0].upper()


def _registros_cabecalho(f: ftplib.FTP, caminho: str) -> int:
    """Nº de registros declarado no cabeçalho DBF de um `.dbc` (bytes 4–7), baixando só o início.
    O formato DBC guarda o cabeçalho do DBF sem compressão, antes do bloco comprimido."""
    f.voidcmd("TYPE I")
    conn = f.transfercmd(f"RETR {caminho}")
    buf = bytearray()
    try:
        while len(buf) < 32:
            d = conn.recv(32 - len(buf))
            if not d:
                break
            buf += d
    finally:
        conn.close()
    try:  # a transferência foi abortada de propósito: o servidor responde 426/450/550
        f.voidresp()
    except ftplib.all_errors:
        pass
    if len(buf) < 32 or buf[0] not in (0x03, 0x83):
        raise ArquivoDataSUSAusente(f"cabeçalho DBF inválido em {caminho}: {bytes(buf[:4]).hex()}")
    return int.from_bytes(buf[4:8], "little")


def registros_ftp(fonte: str, uf: str, ano: int, mes: int, ftp: ftplib.FTP | None = None) -> dict[str, int]:
    """{parte: nº de registros} de cada `.dbc` da competência, lido do cabeçalho no FTP — a referência
    independente contra a qual pysus e plano B são conferidos. Vazio se não há arquivo no FTP."""
    diretorio = FTP_DIRS[(fonte, ano >= 2008)]
    partes = partes_esperadas_ftp(fonte, uf, ano, mes)

    def ler():
        f = ftp or _ftp_conectar()
        try:
            return {_stem(n): _registros_cabecalho(f, f"{diretorio}/{n}") for n, _ in partes}
        finally:
            if ftp is None:
                f.close()
    return _com_retentativa(ler, f"cabeçalho {fonte} {uf} {ano}-{mes:02d}") if partes else {}


def _ler_dbf_colunas(dbf: Path, colunas: list[str] | None) -> tuple[pd.DataFrame, int]:
    """Lê do DBF só as `colunas` pedidas, como texto sem espaços (mesmo formato dos parquets do
    pysus), via memmap. Devolve (df dos registros não apagados, nº de registros do cabeçalho).
    Confere que a soma das larguras dos campos bate com o tamanho do registro e que o arquivo
    tem todos os registros que o cabeçalho declara."""
    raw = np.memmap(dbf, dtype=np.uint8, mode="r")
    n = int.from_bytes(raw[4:8].tobytes(), "little")
    tam_cab = int.from_bytes(raw[8:10].tobytes(), "little")
    tam_reg = int.from_bytes(raw[10:12].tobytes(), "little")
    pos, desloc, campos = 32, 1, {}
    while raw[pos] != 0x0D:
        nome = raw[pos:pos + 11].tobytes().split(b"\x00")[0].decode("latin-1").upper()
        campos[nome] = (desloc, int(raw[pos + 16]))
        desloc += int(raw[pos + 16])
        pos += 32
    if desloc != tam_reg:
        raise ArquivoDataSUSAusente(f"{dbf.name}: soma das larguras {desloc} != registro {tam_reg}")
    if raw.size < tam_cab + n * tam_reg:
        raise ArquivoDataSUSAusente(f"{dbf.name}: arquivo truncado ({raw.size} bytes para {n} registros)")
    regs = raw[tam_cab:tam_cab + n * tam_reg].reshape(n, tam_reg)
    vivos = np.asarray(regs[:, 0]) != ord("*")
    todos_vivos = bool(vivos.all())  # caso normal: evita a cópia por índice booleano
    dados = {}
    for c in [c for c in campos if colunas is None or c in colunas]:
        d, w = campos[c]
        bloco = regs[:, d:d + w] if todos_vivos else regs[vivos, d:d + w]
        bruto = np.ascontiguousarray(bloco).view(f"S{w}").ravel()
        dados[c] = pd.Series(bruto).str.decode("latin-1").str.strip()
    del regs, raw
    return pd.DataFrame(dados), n


def _ler_dbc_ftp(fonte: str, ano: int, nome: str, colunas: list[str] | None) -> tuple[pd.DataFrame, int]:
    """Baixa um `.dbc` do FTP e lê as colunas pedidas. Devolve (df, registros do cabeçalho)."""
    from pyreaddbc import dbc2dbf

    diretorio = FTP_DIRS[(fonte, ano >= 2008)]
    tmp = Path(tempfile.mkdtemp(prefix="sus_ftp_", dir=str(SUS_DIR)))
    try:
        dbc, dbf = tmp / nome, tmp / (Path(nome).stem + ".dbf")

        def baixar():
            f = _ftp_conectar()
            try:
                with open(dbc, "wb") as fh:
                    f.retrbinary(f"RETR {diretorio}/{nome}", fh.write)
            finally:
                f.close()
        _com_retentativa(baixar, f"RETR {nome}")
        dbc2dbf(str(dbc), str(dbf))
        df, n = _ler_dbf_colunas(dbf, colunas)
        gc.collect()
        return df, n
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ----------------------------------------------------------------------------------------------
# Manifesto compartilhado entre processos (plano 0003): permite rodar uma UF por processo em
# paralelo. Cada gravação relê o manifesto do disco, mescla só a própria entrada e grava, sob uma
# trava de arquivo — antes, cada processo regravava o dicionário inteiro que carregou no início e
# apagaria o progresso dos outros.
# ----------------------------------------------------------------------------------------------
TRAVA_MANIFESTO = MANIFEST_PATH.with_suffix(".lock")
TRAVA_VELHA_S = 600


class _TravaManifesto:
    def __enter__(self):
        import os
        inicio = time.time()
        while True:
            try:
                self.fd = os.open(str(TRAVA_MANIFESTO), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                return self
            except (FileExistsError, PermissionError):  # Windows: PermissionError enquanto a trava é apagada
                try:
                    if time.time() - TRAVA_MANIFESTO.stat().st_mtime > TRAVA_VELHA_S:
                        TRAVA_MANIFESTO.unlink(missing_ok=True)  # trava abandonada por processo morto
                        continue
                except (FileNotFoundError, PermissionError):
                    time.sleep(0.05)
                    continue
                if time.time() - inicio > 300:
                    raise RuntimeError(f"trava do manifesto presa há 5 min: {TRAVA_MANIFESTO}")
                time.sleep(0.2)

    def __exit__(self, *exc):
        import os
        os.close(self.fd)
        TRAVA_MANIFESTO.unlink(missing_ok=True)
        return False


def _ler_manifesto() -> dict:
    with _TravaManifesto():
        return load_manifest(MANIFEST_PATH)


def _gravar_entrada(chave: str, entrada: dict) -> None:
    with _TravaManifesto():
        atual = load_manifest(MANIFEST_PATH)
        atual[chave] = entrada
        for _ in range(20):  # Windows: um leitor com o arquivo aberto bloqueia o replace
            try:
                save_manifest(MANIFEST_PATH, atual)
                return
            except PermissionError:
                time.sleep(0.25)
        save_manifest(MANIFEST_PATH, atual)


def shard_comprovado(entry: dict | None) -> bool:
    """Competência fechada **com prova de leitura**: arquivo do shard existe, e o manifesto registra
    as partes lidas e um total bruto > 0 **igual ao nº de registros do cabeçalho no FTP**
    (`registros_ftp`). Entradas sem essa conferência não contam (ver `revalidar_ftp`)."""
    if not (entry_is_usable(entry) and entry.get("arquivos")):
        return False
    brutas = entry.get("linhas_brutas") or 0
    return brutas > 0 and brutas == entry.get("registros_ftp")


async def _fetch_grupo_async(dataset: str, grupo: str, uf: str, ano: int, mes: int, colunas: list[str] | None = None) -> tuple[pd.DataFrame, dict]:
    """Consulta o catálogo pysus 2.x (cliente assíncrono `PySUS`) e baixa só os
    arquivos do grupo desejado (ex. "RD" para SIH, "PA" para SIA).

    Não dá pra usar o parâmetro `group=` das funções de alto nível
    (`pysus.sih()`/`pysus.sia()`) nem do `PySUS().query(group=...)`: no
    catálogo DuckLake desta versão os arquivos de SIH/SIA vindos do FTP têm
    `file.group is None` (a relação com a tabela `Group` não é populada pra
    essa origem), então qualquer filtro por `group=` devolve sempre vazio.
    O filtro precisa ser feito no nome do arquivo (convenção DataSUS: prefixo
    de 2 letras + UF + AAMM, ex. `RDRS2406.parquet`, `PARS2406.parquet`) — ver
    Metodologia/00_planejamento/planos/0001/001_pysus_levantar_api_2x.md para o levantamento completo.

    `colunas`, se passado, restringe a leitura do parquet bruto às colunas
    candidatas de `fonte` (ver `_colunas_relevantes`) em vez de carregar todas
    as ~dezenas de colunas do arquivo cru do SIH/SIA — o filtro de CID só
    precisa de um punhado delas. Essa é a principal fonte de pico de memória
    por competência (SIA sem filtro pode passar de 2 milhões de linhas), ver
    Metodologia/00_planejamento/planos/0002/001_confirmar_reprocessamento_glaucoma.md.
    """
    from pysus.api.client import PySUS
    import pyarrow.parquet as pq

    fonte = dataset.upper()
    esperadas = partes_esperadas_ftp(fonte, uf, ano, mes)
    if not esperadas:
        raise ArquivoDataSUSAusente(f"{fonte} {uf} {ano}-{mes:02d}: nenhum arquivo {grupo}{uf}{ano % 100:02d}{mes:02d}*.dbc no FTP")
    nomes_esperados = sorted(_stem(n) for n, _ in esperadas)
    oficial = sum(registros_ftp(fonte, uf, ano, mes).values())

    alvo = []
    try:
        async with PySUS() as p:
            arquivos = await p.query(dataset=dataset, state=uf, year=ano, month=mes)
            alvo = [f for f in arquivos if Path(str(f.path)).name.upper().startswith(grupo)]
            if sorted(_stem(f.path) for f in alvo) == nomes_esperados:
                dfs, brutas = [], 0
                for f in alvo:
                    local = await p.download(f)
                    arq = pq.ParquetFile(local.path)
                    brutas += arq.metadata.num_rows
                    usar = None
                    if colunas:
                        usar = [c for c in colunas if c in set(arq.schema.names)] or None
                    dfs.append(pd.read_parquet(local.path, columns=usar))
                df = pd.concat(dfs, ignore_index=True) if len(dfs) > 1 else dfs[0]
                if len(df) == brutas == oficial:
                    return df, {"arquivos": nomes_esperados, "linhas_brutas": int(brutas),
                                "registros_ftp": int(oficial), "origem": "pysus"}
                # parquet do cache truncado, ou arquivo republicado no FTP depois da conversão
                print(f"\n    ⚠️ pysus com {len(df)}/{brutas} linhas × {oficial} registros no FTP — lendo do FTP", end=" ", flush=True)
                df = dfs = None
                gc.collect()
    except ArquivoDataSUSAusente:
        raise
    except Exception as e:  # catálogo/download do pysus falhou: cai para o FTP abaixo
        print(f"\n    ⚠️ pysus falhou ({str(e)[:80]}) — lendo do FTP", end=" ", flush=True)

    # Plano B: o catálogo do pysus não tem exatamente as partes do FTP (ou falhou) → lê o .dbc do FTP.
    achadas = sorted(_stem(f.path) for f in alvo)
    print(f"[FTP: pysus tinha {achadas or 'nada'}, FTP tem {nomes_esperados}]", end=" ", flush=True)
    dfs, brutas = [], 0
    for nome, _ in esperadas:
        df_parte, n = _ler_dbc_ftp(fonte, ano, nome, colunas)
        dfs.append(df_parte)
        brutas += n
    df = pd.concat(dfs, ignore_index=True) if len(dfs) > 1 else dfs[0]
    if not (len(df) == brutas == oficial):
        raise ArquivoDataSUSAusente(f"{fonte} {uf} {ano}-{mes:02d}: FTP lido com {len(df)}/{brutas} linhas × {oficial} no cabeçalho")
    return df, {"arquivos": nomes_esperados, "linhas_brutas": int(brutas),
                "registros_ftp": int(oficial), "origem": "ftp"}


def _fetch_shard(fonte: str, uf: str, ano: int, mes: int) -> tuple[pd.DataFrame, dict]:
    """Baixa uma competência (pysus conferido contra o FTP, ou o FTP direto) e retorna só os
    casos de glaucoma, já com colunas de proveniência, mais as informações de auditoria
    (`arquivos`, `linhas_brutas`, `origem`). Arquivo ausente, vazio ou sem coluna de CID levanta
    `ArquivoDataSUSAusente` — nunca devolve "0 casos" sem ter lido registros."""
    grupo = "RD" if fonte == "SIH" else "PA"
    dataset = fonte.lower()

    df, info = asyncio.run(_fetch_grupo_async(dataset, grupo, uf, ano, mes, colunas=_colunas_relevantes(fonte)))
    if df is None or df.empty or info["linhas_brutas"] <= 0:
        raise ArquivoDataSUSAusente(f"{fonte} {uf} {ano}-{mes:02d}: arquivo sem registros ({info})")

    cols = COLUNAS_CANDIDATAS[fonte]
    col_cid_princ = _resolve_column(df, cols["cid_principal"])
    col_cid_sec = _resolve_column(df, cols["cid_secundario"])

    if col_cid_princ is None and col_cid_sec is None:
        raise ArquivoDataSUSAusente(f"{fonte} {uf} {ano}-{mes:02d}: nenhuma coluna de CID reconhecida "
                                    f"({cols['cid_principal'] + cols['cid_secundario']})")

    mask_princ = (
        df[col_cid_princ].astype(str).str.upper().str.startswith(tuple(CID_PREFIXES), na=False)
        if col_cid_princ else pd.Series(False, index=df.index)
    )
    mask_sec = (
        df[col_cid_sec].astype(str).str.upper().str.startswith(tuple(CID_PREFIXES), na=False)
        if col_cid_sec else pd.Series(False, index=df.index)
    )
    df_h40 = df[mask_princ | mask_sec].copy()
    if df_h40.empty:
        return df_h40, info  # zero casos de verdade: o arquivo foi lido e tem registros

    # cid_grupo: prioriza o prefixo batido em cid_principal sobre o de cid_secundario
    # quando um registro bate em ambos (CID principal é o critério mais estabelecido).
    grupo_princ = df_h40[col_cid_princ].apply(_cid_grupo) if col_cid_princ else pd.Series(None, index=df_h40.index)
    grupo_sec = df_h40[col_cid_sec].apply(_cid_grupo) if col_cid_sec else pd.Series(None, index=df_h40.index)
    df_h40["cid_grupo"] = grupo_princ.fillna(grupo_sec)

    df_h40["fonte_dado"] = fonte
    df_h40["uf"] = uf
    df_h40["ano"] = ano
    df_h40["mes"] = mes
    df_h40["diag_principal_h40"] = mask_princ.loc[df_h40.index]
    df_h40["diag_secundario_h40"] = mask_sec.loc[df_h40.index]

    col_municipio = _resolve_column(df_h40, cols["municipio"])
    if col_municipio is None:
        raise KeyError(f"{fonte} {uf} {ano}-{mes:02d}: nenhuma coluna de município de residência ({cols['municipio']}) no arquivo")
    df_h40["codigo_municipio_6"] = df_h40[col_municipio].astype(str).str[:6]

    for campo, candidatas in (("sexo", cols["sexo"]), ("idade", cols["idade"]), ("raca_cor", cols["raca_cor"])):
        col = _resolve_column(df_h40, candidatas)
        df_h40[campo] = df_h40[col] if col else pd.NA

    rename_extra = {
        c: c.lower() for c in cols["detalhe_extra"]
        if c in df_h40.columns and c not in (col_cid_princ, col_cid_sec)
    }
    df_h40 = df_h40.rename(columns=rename_extra)

    if col_cid_princ:
        df_h40["cid_principal"] = df_h40[col_cid_princ]
    if col_cid_sec:
        df_h40["cid_secundario"] = df_h40[col_cid_sec]

    colunas_manter = [
        "fonte_dado", "uf", "ano", "mes", "codigo_municipio_6",
        "diag_principal_h40", "diag_secundario_h40", "cid_principal", "cid_secundario", "cid_grupo",
        "sexo", "idade", "raca_cor",
    ] + [c.lower() for c in cols["detalhe_extra"]]
    colunas_manter = [c for c in colunas_manter if c in df_h40.columns]
    return df_h40[colunas_manter].reset_index(drop=True), info


def sync(estados: list[str], ano_inicio: int, ano_fim: int, force: bool = False, fontes: tuple[str, ...] = FONTES) -> pd.DataFrame:
    """Garante que todos os shards necessários existem (baixando/reprocessando
    o que faltar ou estiver "aberto"), depois lê e concatena todos os shards do
    escopo pedido.

    As duas fases são deliberadamente sequenciais, não intercaladas (bug real
    encontrado em 2026-07-16 no reprocessamento completo 2010-2026 RS/SC/PR:
    a versão anterior lia e acumulava em memória todo shard já existente
    dentro do mesmo loop que ainda estava baixando dados crus novos — SIA sem
    filtro de CID pode ter mais de 2 milhões de linhas por competência antes
    do filtro. Com as duas coisas crescendo juntas (histórico já acumulado +
    download cru em andamento), o processo estourava memória de forma
    reproduzível a partir de SIA:RS:2020, com `MemoryError` de tamanho
    crescente a cada competência — sinal de fragmentação/acúmulo, não de um
    único pico isolado). Separar em duas fases garante que o pico de memória
    da fase de download (transiente, por competência) não coexiste com o pico
    da fase de leitura final (soma de todos os shards já filtrados, bem menor
    que os dados crus). `gc.collect()` explícito após cada fetch mitiga
    fragmentação do alocador em runs longos (milhares de competências).

    Duas proteções adicionais de recurso (Metodologia/00_planejamento/planos/0002/001_confirmar_reprocessamento_glaucoma.md
    — dois reprocessamentos completos já foram encerrados externamente sem
    causa identificada): prioridade do processo reduzida (não compete de
    igual pra igual por CPU com o resto do sistema) e uma pausa antes de cada
    competência se a memória livre do sistema estiver abaixo do piso
    configurado, em vez de arriscar empurrar a máquina para paginação."""
    lower_process_priority()
    ensure_data_dirs()
    SHARDS_DIR.mkdir(parents=True, exist_ok=True)
    manifest = _ler_manifesto()
    falhas: list[str] = []

    # Fase 1: garante que todo shard do escopo pedido existe em disco — não
    # acumula nenhum DataFrame em memória além do shard sendo baixado agora.
    for fonte in fontes:
        for uf in estados:
            for ano, mes in _competencias(ano_inicio, ano_fim):
                chave = f"{fonte}:{uf}:{ano}:{mes:02d}"
                shard_path = SHARDS_DIR / f"{fonte}_{uf}_{ano}_{mes:02d}.parquet"
                entry = manifest.get(chave)
                precisa_buscar = force or not shard_comprovado(entry) or not _competencia_fechada(ano, mes)

                if not precisa_buscar:
                    continue

                wait_for_memory_headroom(context=chave)
                print(f"  → {chave} ...", end=" ", flush=True)
                try:
                    df_shard, info = _fetch_shard(fonte, uf, ano, mes)
                    shard_path.parent.mkdir(parents=True, exist_ok=True)
                    if df_shard.empty:
                        df_shard.to_parquet(shard_path)
                    else:
                        df_shard.to_parquet(shard_path, index=False)
                    manifest[chave] = {
                        "filepath": str(shard_path),
                        "linhas": len(df_shard),
                        "linhas_brutas": info["linhas_brutas"],
                        "registros_ftp": info["registros_ftp"],
                        "arquivos": info["arquivos"],
                        "origem": info["origem"],
                        "capturado_em": date.today().isoformat(),
                    }
                    _gravar_entrada(chave, manifest[chave])
                    print(f"✓ {len(df_shard)} casos de {info['linhas_brutas']} registros ({info['origem']}: {'+'.join(info['arquivos'])})")
                except Exception as e:
                    # Não grava manifesto: a competência continua pendente e é tentada de novo.
                    falhas.append(chave)
                    print(f"✗ erro (competência fica pendente): {str(e)[:160]}")
                    continue
                finally:
                    df_shard = None
                    gc.collect()

    if falhas:
        print(f"⚠️ {len(falhas)} competência(s) falharam e continuam pendentes: {', '.join(falhas[:20])}"
              + (" …" if len(falhas) > 20 else ""))

    # Fase 2: só agora lê e concatena todos os shards do escopo pedido — cada
    # um já filtrado (pequeno), a fase de download (dados crus, muito maiores)
    # já terminou por completo antes desta fase começar.
    return ler_shards(estados, ano_inicio, ano_fim)


def ler_shards(estados: list[str], ano_inicio: int, ano_fim: int) -> pd.DataFrame:
    """Fase 2 do `sync`: lê e concatena os shards existentes do escopo (sem rede). Usada também por `--so-shards`."""
    todos_shards = []
    for fonte in FONTES:
        for uf in estados:
            for ano, mes in _competencias(ano_inicio, ano_fim):
                shard_path = SHARDS_DIR / f"{fonte}_{uf}_{ano}_{mes:02d}.parquet"
                if shard_path.exists():
                    df_shard = pd.read_parquet(shard_path)
                    if not df_shard.empty:
                        todos_shards.append(df_shard)

    if not todos_shards:
        return pd.DataFrame()
    return pd.concat(todos_shards, ignore_index=True)


def _enriquecer_com_municipios(df: pd.DataFrame) -> pd.DataFrame:
    municipios = load_municipios()
    municipios = municipios.copy()
    municipios["codigo_municipio_6"] = municipios["codigo_municipio"].astype(str).str[:6]
    df = df.merge(
        municipios[["codigo_municipio_6", "nome_municipio", "uf", "latitude", "longitude"]],
        on="codigo_municipio_6", how="left", suffixes=("", "_ref"),
    )
    df["nome_municipio"] = df["nome_municipio"].fillna("Município " + df["codigo_municipio_6"].astype(str))
    return df


def build_outputs(df: pd.DataFrame) -> None:
    """Gera os CSVs canônicos (sem timestamp no nome) a partir do conjunto completo de shards."""
    if df.empty:
        print("⚠️ Nenhum caso de glaucoma encontrado — CSVs de saída não foram gerados.")
        return

    df = _enriquecer_com_municipios(df)
    df["sexo_desc"] = df["sexo"].apply(lambda c: _traduz(c, SEXO_MAP)) if "sexo" in df.columns else pd.NA
    df["raca_cor_desc"] = df["raca_cor"].apply(lambda c: _traduz(c, RACA_COR_MAP)) if "raca_cor" in df.columns else pd.NA
    df["faixa_etaria"] = df["idade"].apply(_faixa_etaria) if "idade" in df.columns else pd.NA

    detalhado_path = SUS_DIR / "sih_sia_glaucoma_detalhado.csv"
    df_detalhado = df.sort_values(["fonte_dado", "uf", "ano", "mes", "nome_municipio"])
    df_detalhado.to_csv(detalhado_path, index=False, encoding="utf-8-sig", sep=";")
    print(f"✓ Detalhado: {len(df_detalhado)} linhas em {detalhado_path}")

    df_agregado = (
        df.groupby(["fonte_dado", "uf", "codigo_municipio_6", "nome_municipio", "latitude", "longitude", "ano", "mes"])
        .size().reset_index(name="quantidade")
        .sort_values(["fonte_dado", "uf", "ano", "mes", "nome_municipio"])
    )
    agregado_path = SUS_DIR / "sih_sia_glaucoma_agregado.csv"
    df_agregado.to_csv(agregado_path, index=False, encoding="utf-8-sig", sep=";")
    print(f"✓ Agregado: {len(df_agregado)} linhas em {agregado_path}")


def revalidar_ftp(estados: list[str], ano_inicio: int, ano_fim: int, fontes: tuple[str, ...] = FONTES) -> list[str]:
    """Confere cada entrada do manifesto contra o nº de registros do cabeçalho no FTP (só baixa os
    primeiros bytes de cada `.dbc`). Bateu → grava `registros_ftp`. Divergiu → tira `registros_ftp`
    da entrada, e `shard_comprovado` passa a recusá-la: o próximo `sync` a busca de novo. Não apaga
    shard nenhum. Devolve as chaves divergentes."""
    divergentes: list[str] = []
    f = _ftp_conectar()
    try:
        for fonte in fontes:
            for uf in estados:
                for ano, mes in _competencias(ano_inicio, ano_fim):
                    chave = f"{fonte}:{uf}:{ano}:{mes:02d}"
                    entry = _ler_manifesto().get(chave)
                    if not entry or not entry.get("linhas_brutas"):
                        continue
                    try:
                        regs = registros_ftp(fonte, uf, ano, mes, ftp=f)
                    except ArquivoDataSUSAusente:
                        try:
                            f.close()
                        except Exception:
                            pass
                        f = _ftp_conectar()
                        regs = registros_ftp(fonte, uf, ano, mes, ftp=f)
                    oficial = sum(regs.values())
                    nova = dict(entry)
                    nova["registros_ftp_conferido_em"] = date.today().isoformat()
                    if regs and sorted(regs) == sorted(entry.get("arquivos") or []) and oficial == entry["linhas_brutas"]:
                        nova["registros_ftp"] = oficial
                        nova.pop("registros_ftp_divergente", None)
                    else:
                        nova.pop("registros_ftp", None)
                        nova["registros_ftp_divergente"] = oficial
                        divergentes.append(chave)
                        print(f"  ✗ {chave}: manifesto {entry['linhas_brutas']} ({'+'.join(entry.get('arquivos') or [])})"
                              f" × FTP {oficial} ({'+'.join(sorted(regs))}) — volta para a fila", flush=True)
                    _gravar_entrada(chave, nova)
    finally:
        try:
            f.close()
        except Exception:
            pass
    print(f"Revalidação contra o FTP: {len(divergentes)} divergente(s)", flush=True)
    return divergentes


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--uf", default=",".join(SOUTH_BRAZIL_STATES), help="UFs separadas por vírgula")
    parser.add_argument("--start-ano", type=int, default=STUDY_START_DATE.year)
    parser.add_argument("--end-ano", type=int, default=today().year)
    parser.add_argument("--force", action="store_true", help="Ignora o manifesto e reprocessa todas as competências")
    parser.add_argument("--revalidar-ftp", action="store_true",
                        help="Antes de buscar, confere o manifesto contra o nº de registros do cabeçalho de cada .dbc no FTP e devolve à fila o que diverge")
    parser.add_argument("--so-shards", action="store_true",
                        help="não acessa a rede: confere a prova de leitura dos shards até FIM_JANELA_ANALITICA e só regera os CSVs "
                             "canônicos a partir dos shards já baixados (plano 0012; usado por src.rodar_tudo)")
    parser.add_argument("--fonte", choices=FONTES, help="Baixa só um subsistema (SIH ou SIA). Os CSVs canônicos continuam saindo dos shards dos dois")
    args = parser.parse_args(argv)

    estados = [uf.strip().upper() for uf in args.uf.split(",") if uf.strip()]

    print("=" * 70)
    print("CAPTURA DE DADOS DE GLAUCOMA (SIH + SIA) - DATASUS")
    print(f"Estados: {', '.join(estados)} | Período: {args.start_ano}-{args.end_ano}")
    print("=" * 70)

    if args.so_shards:
        from src.common.config import na_janela_analitica
        man = _ler_manifesto()
        falta = [f"{f}:{uf}:{a}:{m:02d}" for f in FONTES for uf in estados for a, m in _competencias(args.start_ano, args.end_ano)
                 if na_janela_analitica(a, m) and not shard_comprovado(man.get(f"{f}:{uf}:{a}:{m:02d}"))]
        if falta:
            print(f"✗ {len(falta)} competência(s) da janela sem prova de leitura: {falta[:10]}. Nada foi regravado.")
            return 1
        print("✓ todas as competências da janela têm shard com prova de leitura; regerando os CSVs sem acessar a rede")
        build_outputs(ler_shards(estados, args.start_ano, args.end_ano))
        return 0

    try:
        if args.revalidar_ftp:
            revalidar_ftp(estados, args.start_ano, args.end_ano,
                          fontes=(args.fonte,) if args.fonte else FONTES)
        df = sync(estados, args.start_ano, args.end_ano, force=args.force,
                  fontes=(args.fonte,) if args.fonte else FONTES)
        build_outputs(df)
    except Exception:
        traceback.print_exc()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
