"""Bruto do DataSUS (SIH, SIA, CNES) para RS, SC e PR: cópia byte a byte do FTP.

Espelha os caminhos do FTP sob `$DATA_ROOT_DIR/bruto/datasus/`, por exemplo
`ftp.datasus.gov.br/dissemin/publicos/SIASUS/200801_/Dados/PARS1001.dbc` →
`bruto/datasus/SIASUS/200801_/Dados/PARS1001.dbc`.

O que entra (plano 0004, §3; decisões do usuário em 2026-11-15: "tudo" e todos os anos):
- `Dados/`: todos os tipos de arquivo de SIH, SIA e CNES cujo nome tem UF = RS, SC ou PR;
- `Auxiliar/` e `Doc/`: tudo (tabelas de conversão TabWin e informes técnicos, nacionais, pequenos).

Conferência de cada arquivo, antes de virar só leitura e entrar no manifesto:
1. tamanho local = tamanho na listagem do FTP (pega download truncado);
2. `.dbc`: primeiro byte do cabeçalho DBF válido (0x03/0x83) e nº de registros lido do cabeçalho,
   que vai para o manifesto (`registros_dbf`) — a mesma referência do plano 0003;
3. SHA-256 gravado.

Arquivo já no manifesto com o mesmo tamanho e a mesma data do FTP: pulado. Com tamanho ou data
diferentes (republicado pelo DataSUS): baixado como versão nova em `_republicados/<data>/`, sem
tocar no original.

Uso:
    python -m src.bruto.datasus --listar                 # só lista e estima (não baixa)
    python -m src.bruto.datasus                          # baixa tudo o que falta
    python -m src.bruto.datasus --sistema SIH CNES       # só alguns sistemas
    python -m src.bruto.datasus --conferir               # confere o disco contra o manifesto e o FTP
"""
from __future__ import annotations

import argparse
import ftplib
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from src.bruto.comum import BRUTO_DIR, Manifesto, Trava, agora, sha256, somente_leitura

FTP_HOST = "ftp.datasus.gov.br"
BASE = "/dissemin/publicos"
UFS = ("RS", "SC", "PR")
DESTINO = BRUTO_DIR / "datasus"

# SIGTAP (tabela unificada de procedimentos, uma por competência) fica em outro servidor, com
# listagem no formato Unix. Espelhado em `bruto/datasus/SIGTAP/…` (caminho abaixo de /pub/sistemas/tup/).
SIGTAP_HOST = "ftp2.datasus.gov.br"
SIGTAP_BASE = "/pub/sistemas/tup"
SIGTAP_ALVOS = [("downloads", re.compile(r"^(TabelaUnificada_\d{6}.*\.zip|Mapeamento_TUSS_SIGTAP\.zip)$", re.I)),
                ("downloads/notastecnicas", None)]

# (sistema, diretório relativo a BASE, filtrar por UF?)
ALVOS: list[tuple[str, str, bool]] = [
    ("SIH", "SIHSUS/199201_200712/Dados", True),
    ("SIH", "SIHSUS/199201_200712/Auxiliar", False),
    ("SIH", "SIHSUS/199201_200712/Doc", False),
    ("SIH", "SIHSUS/200801_/Dados", True),
    ("SIH", "SIHSUS/200801_/Auxiliar", False),
    ("SIH", "SIHSUS/200801_/Doc", False),
    ("SIA", "SIASUS/199407_200712/Dados", True),
    ("SIA", "SIASUS/199407_200712/Auxiliar", False),
    ("SIA", "SIASUS/199407_200712/Doc", False),
    ("SIA", "SIASUS/200801_/Dados", True),
    ("SIA", "SIASUS/200801_/Auxiliar", False),
    ("SIA", "SIASUS/200801_/Doc", False),
    ("CNES", "CNES/200508_/Auxiliar", False),
    ("CNES", "CNES/200508_/doc", False),
] + [("CNES", f"CNES/200508_/Dados/{s}", True) for s in "DC EE EF EP EQ GM HB IN LT PF RC SR ST".split()]

# Prefixo de 2 a 4 letras + UF + AAMM (+ parte a/b/c). Não guloso no prefixo para separar "ACF"+"SC".
RX_UF = re.compile(r"^[A-Z]{2,4}?(RS|SC|PR)\d{4}[a-z]?\.dbc$", re.I)
TENTATIVAS = 6


@dataclass(frozen=True)
class Remoto:
    sistema: str
    caminho_ftp: str      # absoluto no FTP
    relativo: str         # relativo a DESTINO (espelha o FTP abaixo de BASE)
    tamanho: int
    data_ftp: str         # data como o servidor lista ("MM-DD-YY HH:MMxM" ou "Mon DD  AAAA|HH:MM")
    host: str = FTP_HOST


def conectar(host: str = FTP_HOST) -> ftplib.FTP:
    f = ftplib.FTP(host, timeout=180)
    f.login()
    f.voidcmd("TYPE I")
    return f


def _parse_linha(l: str) -> tuple[str, int | None, str] | None:
    """(nome, tamanho ou None se pasta, data) de uma linha de LIST, nos formatos IIS e Unix."""
    p = l.split(maxsplit=3)
    if len(p) == 4 and re.match(r"\d\d-\d\d-\d\d$", p[0]):  # IIS: 07-02-24  09:35AM  <DIR>|tam  nome
        return p[3].strip(), None if p[2] == "<DIR>" else int(p[2]), f"{p[0]} {p[1]}"
    p = l.split(maxsplit=8)
    if len(p) == 9:  # Unix: -rwxr-xr-x 1 ftp ftp 806021 Jan 08  2009 nome
        return p[8].strip(), None if p[0].startswith("d") else int(p[4]), f"{p[5]} {p[6]} {p[7]}"
    return None


def _listar_sigtap() -> list[Remoto]:
    out = []
    for sub, rx in SIGTAP_ALVOS:
        d = f"{SIGTAP_BASE}/{sub}"

        def ls():
            linhas: list[str] = []
            f = conectar(SIGTAP_HOST)
            try:
                f.retrlines(f"LIST {d}", linhas.append)
            finally:
                f.close()
            return linhas
        n0 = len(out)
        for l in _retentar(ls, f"LIST {SIGTAP_HOST}{d}"):
            item = _parse_linha(l)
            if not item or item[1] is None or (rx and not rx.match(item[0])):
                continue
            nome, tam, data = item
            out.append(Remoto("SIGTAP", f"{d}/{nome}", f"SIGTAP/{sub}/{nome}", tam, data, SIGTAP_HOST))
        print(f"  SIGTAP/{sub}: {len(out) - n0} arquivos", flush=True)
    return out


def _retentar(func, descricao: str):
    erro = None
    for t in range(TENTATIVAS):
        try:
            return func()
        except (*ftplib.all_errors, OSError) as e:  # noqa: PERF203
            erro = e
            espera = min(15 * 2 ** t, 600)
            print(f"  ⚠️ {descricao}: {str(e)[:90]} — nova tentativa em {espera}s", flush=True)
            time.sleep(espera)
    raise RuntimeError(f"{descricao}: falhou {TENTATIVAS}x ({erro})")


def listar(sistemas: set[str]) -> list[Remoto]:
    """Lista o FTP e devolve os arquivos do escopo. Uma subpasta inesperada dentro de um alvo
    (o FTP tem algumas) é listada e avisada, não baixada em silêncio."""
    out: list[Remoto] = []
    for sistema, rel, por_uf in ALVOS:
        if sistema not in sistemas:
            continue
        d = f"{BASE}/{rel}"

        def ls():
            linhas: list[str] = []
            f = conectar()
            try:
                f.retrlines(f"LIST {d}", linhas.append)
            finally:
                f.close()
            return linhas
        linhas = _retentar(ls, f"LIST {d}")
        n0 = len(out)
        for l in linhas:
            item = _parse_linha(l)
            if not item:
                continue
            nome, tam, data = item
            if tam is None:
                print(f"  ⚠️ subpasta ignorada: {d}/{nome}")
                continue
            if por_uf and not RX_UF.match(nome):
                continue
            out.append(Remoto(sistema, f"{d}/{nome}", f"{rel}/{nome}", tam, data))
        print(f"  {rel}: {len(out) - n0} arquivos", flush=True)
    if "SIGTAP" in sistemas:
        out += _listar_sigtap()
    return out


def _registros_dbc(caminho: Path) -> int:
    with open(caminho, "rb") as f:
        cab = f.read(32)
    # 0x03/0x83: dBase III (com/sem memo). 0x30/0x31/0x32: Visual FoxPro, usado
    # pelo DataSUS nos arquivos ABO do SIA (achado em 2026-11-15). Bytes 1-3 são a
    # data da última gravação (AA-1900, MM, DD); mês/dia fora da faixa = lixo/HTML.
    if (len(cab) < 32 or cab[0] not in (0x03, 0x83, 0x30, 0x31, 0x32)
            or not (1 <= cab[2] <= 12 and 1 <= cab[3] <= 31)):
        raise RuntimeError(f"cabeçalho DBF inválido em {caminho.name}: {cab[:4].hex()}")
    return int.from_bytes(cab[4:8], "little")


_local = threading.local()


def _ftp_da_thread(host: str) -> ftplib.FTP:
    if getattr(_local, "host", None) != host:
        _descartar_ftp_da_thread()
    f = getattr(_local, "ftp", None)
    if f is None:
        f = _local.ftp = conectar(host)
        _local.host = host
    return f


def _descartar_ftp_da_thread() -> None:
    f = getattr(_local, "ftp", None)
    _local.ftp = None
    _local.host = None
    if f is not None:
        try:
            f.close()
        except Exception:  # noqa: BLE001
            pass


def baixar(r: Remoto, destino: Path) -> None:
    """RETR retomável para `<destino>.part`; só renomeia se o tamanho bater com a listagem."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    part = destino.with_name(destino.name + ".part")

    def tentar():
        try:
            f = _ftp_da_thread(r.host)
            inicio = part.stat().st_size if part.exists() else 0
            if inicio > r.tamanho:
                part.unlink()
                inicio = 0
            with open(part, "ab" if inicio else "wb") as out:
                f.retrbinary(f"RETR {r.caminho_ftp}", out.write, blocksize=1 << 20, rest=inicio or None)
        except BaseException:
            _descartar_ftp_da_thread()
            raise
        tam = part.stat().st_size
        if tam != r.tamanho:
            raise OSError(f"tamanho {tam} != {r.tamanho} na listagem")
    _retentar(tentar, f"RETR {r.relativo}")
    part.replace(destino)


def mesmo_arquivo(reg: dict | None, r: Remoto) -> bool:
    """Já baixado e sem republicação? No servidor Unix (SIGTAP) a data listada muda de formato com
    a idade do arquivo ("Nov 05 16:30" → "Nov 05 2026"), então lá só o tamanho é comparado."""
    if not reg or reg["tamanho"] != r.tamanho:
        return False
    return r.host != FTP_HOST or reg["data_ftp"] == r.data_ftp


def processar(r: Remoto, man: Manifesto) -> str:
    atual = man.estado.get(r.relativo)
    if mesmo_arquivo(atual, r):
        return "ja"
    versao = 1
    relativo = r.relativo
    if atual:  # republicado: guarda ao lado, nunca por cima
        versao = atual.get("versao", 1) + 1
        relativo = f"_republicados/{date.today().isoformat()}/{r.relativo}"
    destino = DESTINO / relativo
    if destino.exists() and destino.stat().st_size == r.tamanho and not atual:
        pass  # baixado numa execução que morreu antes de registrar: só confere e registra
    else:
        baixar(r, destino)
    reg = {
        "caminho": r.relativo, "arquivo": relativo, "sistema": r.sistema,
        "url": f"ftp://{r.host}{r.caminho_ftp}", "tamanho": r.tamanho, "data_ftp": r.data_ftp,
        "sha256": sha256(destino), "baixado_em": agora(), "versao": versao,
    }
    if destino.suffix.lower() == ".dbc":
        reg["registros_dbf"] = _registros_dbc(destino)
    somente_leitura(destino)
    man.registrar(reg)
    return "novo" if versao == 1 else "republicado"


def conferir(remotos: list[Remoto], man: Manifesto) -> int:
    """Confere cada arquivo do escopo: presente no manifesto, no disco, mesmo tamanho do FTP e
    mesmo SHA-256 do manifesto. Devolve o nº de problemas."""
    problemas = 0
    for i, r in enumerate(remotos, 1):
        reg = man.estado.get(r.relativo)
        if reg is None:
            print(f"  FALTA      {r.relativo}")
            problemas += 1
            continue
        p = DESTINO / reg["arquivo"]
        if not p.exists():
            print(f"  SUMIU      {reg['arquivo']}")
            problemas += 1
        elif not mesmo_arquivo(reg, r):
            print(f"  MUDOU NO FTP {r.relativo} ({reg['tamanho']} → {r.tamanho}, {reg['data_ftp']} → {r.data_ftp})")
            problemas += 1
        elif p.stat().st_size != reg["tamanho"] or sha256(p) != reg["sha256"]:
            print(f"  CORROMPIDO {reg['arquivo']}")
            problemas += 1
        if i % 1000 == 0:
            print(f"  … {i}/{len(remotos)} conferidos", flush=True)
    extras = set(man.estado) - {r.relativo for r in remotos}
    for c in sorted(extras):
        print(f"  NO MANIFESTO, FORA DO FTP ATUAL: {c}")
    return problemas


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sistema", nargs="+", choices=["SIH", "SIA", "CNES", "SIGTAP"],
                    default=["SIH", "SIA", "CNES", "SIGTAP"])
    ap.add_argument("--listar", action="store_true", help="só lista o escopo e o que falta; não baixa")
    ap.add_argument("--conferir", action="store_true", help="confere disco × manifesto × FTP; não baixa")
    ap.add_argument("--conexoes", type=int, default=3, help="downloads simultâneos (padrão 3)")
    ap.add_argument("--forcar-trava", action="store_true")
    a = ap.parse_args(argv)

    with Trava(DESTINO, a.forcar_trava):
        man = Manifesto(DESTINO)
        print(f"Listando FTP ({', '.join(a.sistema)})…", flush=True)
        remotos = listar(set(a.sistema))
        total = sum(r.tamanho for r in remotos)
        pend = [r for r in remotos if not mesmo_arquivo(man.estado.get(r.relativo), r)]
        falta = sum(r.tamanho for r in pend)
        print(f"Escopo: {len(remotos)} arquivos, {total / 1e9:.1f} GB. "
              f"Faltam {len(pend)} arquivos, {falta / 1e9:.1f} GB.", flush=True)
        if a.conferir:
            n = conferir(remotos, man)
            print(f"Conferência: {n} problema(s).")
            return 1 if n else 0
        if a.listar or not pend:
            return 0

        # maiores primeiro não ajuda na retomada; ordem do FTP mantém o progresso legível
        feitos = baixados = 0
        erros: list[str] = []
        t0 = time.time()
        with ThreadPoolExecutor(max_workers=a.conexoes) as ex:
            futs = {ex.submit(processar, r, man): r for r in pend}
            for fut in as_completed(futs):
                r = futs[fut]
                feitos += 1
                try:
                    st = fut.result()
                    if st != "ja":
                        baixados += r.tamanho
                    if st == "republicado":
                        print(f"  ↻ republicado: {r.relativo}", flush=True)
                except Exception as e:  # noqa: BLE001
                    erros.append(f"{r.relativo}: {e}")
                    print(f"  ✗ {r.relativo}: {str(e)[:120]}", flush=True)
                if feitos % 50 == 0 or feitos == len(pend):
                    dt = time.time() - t0
                    vel = baixados / dt / 1e6 if dt else 0
                    print(f"[{agora()}] {feitos}/{len(pend)} arquivos, {baixados / 1e9:.2f}/{falta / 1e9:.1f} GB, "
                          f"{vel:.1f} MB/s, {len(erros)} erro(s)", flush=True)
        if erros:
            print(f"\n{len(erros)} arquivo(s) com erro ficaram pendentes; rode de novo para retomar:")
            for e in erros[:30]:
                print("  ", e)
            return 1
        print("Concluído sem erros.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
