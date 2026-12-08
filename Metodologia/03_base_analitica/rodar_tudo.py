"""Orquestrador: valida a extração sem baixar nada, reconstrói a base a partir do que já foi extraído e roda as
análises 04.02 a 04.19 em ordem de dependência (plano 0012, tarefa 4).

Etapas (ids para `--de`/`--ate`; `--seco` só lista):
  V  validação, sem rede:
     V1 bruto: para cada arquivo do escopo no manifesto do bruto (SIH RD e SIA PA de 2010-01 até FIM_JANELA_ANALITICA,
        SIA AM, CNES PF/HB de dez/2016 a dez/2025; RS/SC/PR), o arquivo existe, o tamanho é o do manifesto e o nº de
        registros no cabeçalho do DBC = `registros_dbf`. `--sha256` também recalcula o SHA-256 (lento, ~100 GB).
     V2 filtrado: toda competência da janela tem shard com prova de leitura (`extract_sus.shard_comprovado`).
     V3 só com `--revalidar-ftp` (desligado por padrão): revalidação contra o FTP do plano 0010 (acessa a rede, não
        extrai competência nova).
  B  base, a partir do que já foi extraído (nenhuma competência nova; janela de `comum/config.py`):
     filtrado (CSV canônico dos shards, `extract_sus --so-shards`), extração por procedimento e laudos AM a partir do
     bruto, lista de procedimentos, correção da idade do SIH, população por faixa, cubo.
  A  análises 04.02 a 04.19 (a 04.17 chama o `bym2.R` via Rscript) e o catálogo de dados.

Para na primeira etapa que sair com código ≠ 0 (as conferências dos scripts saem com 1). Grava em
`DATA_ROOT_DIR/_logs/rodar_tudo/<data-hora>/`: `log.txt` (saída de cada etapa), `rodada.json` (data, commit, versões de
Python, pacotes, R e INLA, tempo e código de cada etapa) e `sha256_saidas.csv` (SHA-256 de cada saída de 04_analises,
do catálogo e das bases de `processed/`).

`--comparar` (sem rodar nada, ou depois da rodada): compara cada CSV versionado de 04_analises e do catálogo com a
versão do último commit, valor a valor (texto da célula, isto é, igualdade exata depois do arredondamento gravado);
figuras só por existência e data. Grava `comparacao_commit.csv` na pasta da rodada.

Uso:
  python -m src.rodar_tudo --seco
  python -m src.rodar_tudo                       # tudo
  python -m src.rodar_tudo --de A02c --ate A08   # um trecho
  python -m src.rodar_tudo --comparar            # só a comparação com o commit
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime
from importlib import metadata
from pathlib import Path

from src.common.config import DATA_PROCESSED_DIR, DATA_ROOT_DIR, FIM_JANELA_ANALITICA, METODOLOGIA_DIR, na_janela_analitica

RAIZ = METODOLOGIA_DIR.parent
A = METODOLOGIA_DIR / "04_analises"
BRUTO = DATA_ROOT_DIR / "bruto" / "datasus"
RSCRIPT = os.environ.get("RSCRIPT", r"C:\Program Files\R\R-4.5.3\bin\Rscript.exe")
UFS = ("RS", "SC", "PR")
FIM_A, FIM_M = FIM_JANELA_ANALITICA


def _py(mod, *args):
    return [sys.executable, "-m", mod, *args]


# (id, descrição, comando ou função interna)
ETAPAS = [
    ("V1", "bruto: existência, tamanho e registros do cabeçalho DBC = manifesto", "validar_bruto"),
    ("V2", "filtrado: prova de leitura de todas as competências da janela", "validar_filtrado"),
    ("V3", "revalidação contra o FTP (só com --revalidar-ftp)", "revalidar_ftp"),
    ("B1", "filtrado: CSV canônico a partir dos shards (sem rede)", _py("src.extract_sus", "--so-shards", "--start-ano", "2010", "--end-ano", str(FIM_A))),
    ("B2", "extração por procedimento a partir do bruto PA", _py("src.extract_sia_procedimento")),
    ("B3", "lista de procedimentos (descritiva; preserva a decisão)", _py("src.lista_procedimentos_glaucoma")),
    ("B4", "laudos APAC (AM) do bruto", _py("src.apac_glaucoma_laudos")),
    ("B5", "correção da idade do SIH (tabela)", _py("src.conferir_idade_sih")),
    ("B6", "população por faixa etária e sexo", _py("src.build_populacao_idade")),
    ("B7", "cubo de glaucoma", _py("src.build_glaucoma_cubo")),
    ("A02a", "04.02 varredura do CID no PA do bruto (~2 h)", _py("src.analises.cobertura_cid_sia")),
    ("A02b", "04.02 cobertura por instrumento", _py("src.analises.cobertura_por_instrumento")),
    ("A02c", "04.02 qualidade do registro", _py("src.analises.qualidade_registro")),
    ("A03", "04.03 série crua", _py("src.analises.serie_crua")),
    ("A04a", "04.04 taxas por idade", _py("src.analises.taxas_idade")),
    ("A04b", "04.04 projeção IBGE 60+", _py("src.analises.projecao_ibge_60mais")),
    ("A05", "04.05 validade", _py("src.analises.validade")),
    ("A06", "04.06 desigualdade territorial", _py("src.analises.desigualdade_territorial")),
    ("A07", "04.07 choque de 2020", _py("src.analises.choque_2020")),
    ("A09a", "04.09 conferência da Tabela 3 de Sakata (só confere)", _py("src.analises.conferir_sakata")),
    ("A09b", "04.09 atendimentos e pacientes × esperado", _py("src.analises.atendimentos_esperados")),
    ("A10a", "04.10 projeção", _py("src.analises.projecao_demanda")),
    ("A10b", "04.10 validação fora da amostra", _py("src.analises.validacao_projecao")),
    ("A11a", "04.11 pacientes por macrorregião", _py("src.analises.pacientes_macrorregiao")),
    ("A11b", "04.11 investigação dos laudos de SC", _py("src.analises.investigacao_sc_laudos")),
    ("A12", "04.12 insumos do BYM2", _py("src.analises.insumos_bym2")),
    ("A13", "04.13 área de estudo", _py("src.analises.area_estudo")),
    ("A06b", "04.06 tabela consolidada (depende de 04.06, 04.09, 04.11, 04.13)", _py("src.analises.tabela_macrorregioes_consolidada")),
    ("A14", "04.14 fluxograma de seleção", _py("src.analises.fluxo_selecao")),
    ("A08", "04.08 definições de caso (confere contra a 04.14)", _py("src.analises.comparacao_definicoes")),
    ("A15", "04.15 validação da contagem de pacientes", _py("src.analises.validacao_pacientes")),
    ("A16", "04.16 deslocamento (relê o RD do bruto)", _py("src.analises.deslocamento", "--reler")),
    ("A17", "04.17 modelo espacial (Rscript bym2.R)", _py("src.analises.modelo_espacial")),
    ("A18", "04.18 teste da hipótese secundária", _py("src.analises.teste_sexo_codigo")),
    ("A19", "04.19 oferta no CNES (relê PF/HB do bruto)", _py("src.analises.oferta_cnes", "--reler")),
    ("C1", "catálogo: quadro de fontes", _py("src.quadro_fontes")),
    ("C2", "catálogo: dicionário e exemplo da tabela do modelo", _py("src.dicionario_base_analitica")),
]


# Falhas de conferência conhecidas e documentadas (não são limiares afrouxados: a conferência continua falhando e é
# reportada). A rodada só segue se a etapa sair com código 1 e a ÚNICA linha "✗" da saída contiver exatamente este texto;
# qualquer outra falha, ou esta com outros valores, para a rodada.
FALHAS_CONHECIDAS = {
    "A11a": ("SC-4215 2017: 315 > 311; SC-4218 2015: 4 > 1; SC-4218 2017: 6 > 6",
             "04.11, conferência 3 (laudo AM de SC): reportada desde o plano 0008; causa investigada no plano 0009 "
             "(APAC sem laudo AM); mantida como falha por decisão de não afrouxar o limiar"),
}
# C1 (quadro de fontes sem manifesto da base territorial) saiu em 2026-12-05: fechada no plano 0014
# (`src.bruto.base_territorial`, zip no bruto e conferido idêntico à cópia em uso).


# ------------------------------------------------------------------ validações internas
def _manifesto(pasta: Path) -> dict:
    est = {}
    with open(pasta / "manifest.jsonl", encoding="utf-8") as f:
        for l in f:
            if l.strip():
                r = json.loads(l)
                est[r["caminho"]] = r
    return est


def _no_escopo(caminho: str) -> bool:
    """SIH RD e SIA PA/AM (formato de 2008 em diante) de RS/SC/PR de 2010-01 até o fim da janela; CNES PF/HB de dez/2016 a dez/2025."""
    import re
    m = re.fullmatch(r"(RD|PA|AM|PF|HB)(RS|SC|PR)(\d{2})(\d{2})[a-z]?\.dbc", Path(caminho).name, flags=re.I)
    if not m:
        return False
    tipo, ano, mes = m.group(1).upper(), 2000 + int(m.group(3)), int(m.group(4))
    pasta = caminho.split("/")
    if tipo in ("PF", "HB"):
        return pasta[0] == "CNES" and mes == 12 and 2016 <= ano <= 2025
    if pasta[0] not in ("SIHSUS", "SIASUS") or pasta[1] != "200801_":
        return False
    return ano >= 2010 and bool(na_janela_analitica(ano, mes))


def validar_bruto(args, log) -> int:
    man = _manifesto(BRUTO)
    itens = [r for c, r in man.items() if _no_escopo(c)]
    erros = []
    for r in itens:
        f = BRUTO / r["arquivo"]  # versão vigente (republicado: _republicados/<data>/)
        if not f.exists():
            erros.append(f"{r['caminho']}: ausente")
            continue
        if f.stat().st_size != r.get("tamanho"):
            erros.append(f"{r['caminho']}: tamanho {f.stat().st_size} × manifesto {r.get('tamanho')}")
            continue
        with open(f, "rb") as h:
            n = int.from_bytes(h.read(8)[4:8], "little")
        if n != r.get("registros_dbf") or n <= 0:
            erros.append(f"{r['caminho']}: {n} registros no cabeçalho × manifesto {r.get('registros_dbf')}")
        if args.sha256:
            dig = hashlib.sha256()
            with open(f, "rb") as h:
                for bloco in iter(lambda: h.read(8 << 20), b""):
                    dig.update(bloco)
            if dig.hexdigest() != r["sha256"]:
                erros.append(f"{r['caminho']}: SHA-256 diferente")
    por = {}
    for r in itens:
        k = r["caminho"].split("/")[0] + ":" + Path(r["caminho"]).name[:2]
        por[k] = por.get(k, 0) + 1
    log(f"  {len(itens)} arquivos no escopo {por}; SHA-256 {'conferido' if args.sha256 else 'não recalculado (use --sha256)'}")
    for e in erros[:30]:
        log("  ✗ " + e)
    if not itens:
        log("  ✗ nenhum arquivo no escopo: vazio é erro")
        return 1
    return 1 if erros else 0


def validar_filtrado(args, log) -> int:
    from src.extract_sus import FONTES, _competencias, _ler_manifesto, shard_comprovado
    man = _ler_manifesto()
    falta = [f"{f}:{uf}:{a}:{m:02d}" for f in FONTES for uf in UFS for a, m in _competencias(2010, FIM_A)
             if na_janela_analitica(a, m) and not shard_comprovado(man.get(f"{f}:{uf}:{a}:{m:02d}"))]
    n = sum(1 for f in FONTES for uf in UFS for a, m in _competencias(2010, FIM_A) if na_janela_analitica(a, m))
    log(f"  {n - len(falta)} de {n} competências com prova de leitura")
    for x in falta[:20]:
        log("  ✗ sem prova: " + x)
    return 1 if falta else 0


def revalidar_ftp(args, log) -> int:
    if not args.revalidar_ftp:
        log("  pulada (sem --revalidar-ftp)")
        return 0
    from src.extract_sus import revalidar_ftp as rv
    pend = rv(list(UFS), 2010, FIM_A)
    log(f"  competências reabertas pela revalidação: {pend}")
    return 1 if pend else 0


# ------------------------------------------------------------------ registro da rodada
def versoes() -> dict:
    v = {"python": sys.version.split()[0], "plataforma": platform.platform()}
    for p in ("pandas", "numpy", "scipy", "statsmodels", "geopandas", "shapely", "pyproj", "matplotlib", "pyarrow",
              "pyreaddbc", "pysus", "python-docx", "dbfread"):
        try:
            v[p] = metadata.version(p)
        except metadata.PackageNotFoundError:
            v[p] = "ausente"
    try:
        r = subprocess.run([RSCRIPT, "-e", "cat(R.version.string, '|', as.character(packageVersion('INLA')), '|', as.character(packageVersion('sn')))"],
                           capture_output=True, text=True, timeout=120)
        rv, inla, sn = (r.stdout.strip().split("|") + ["", "", ""])[:3]
        v.update(R=rv.strip(), INLA=inla.strip(), sn=sn.strip())
    except Exception as e:  # noqa: BLE001
        v["R"] = f"indisponível ({type(e).__name__})"
    return v


def git(*a) -> str:
    return subprocess.run(["git", *a], cwd=RAIZ, capture_output=True, text=True, encoding="utf-8").stdout.strip()


def saidas() -> list[Path]:
    out = []
    for p in sorted(A.rglob("*")):
        rel = p.relative_to(A).parts
        if p.is_file() and not any(x.startswith("_") for x in rel[:-1]) and p.suffix.lower() in (".csv", ".png", ".json", ".md", ".txt"):
            out.append(p)
    out += sorted((METODOLOGIA_DIR / "03_base_analitica" / "catalogo_dados").glob("*.csv"))
    out += sorted(DATA_PROCESSED_DIR.glob("*.parquet"))
    return out


def sha256_saidas(pasta: Path) -> None:
    with open(pasta / "sha256_saidas.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["arquivo", "bytes", "modificado", "sha256"])
        for p in saidas():
            d = hashlib.sha256(p.read_bytes()).hexdigest()
            w.writerow([str(p), p.stat().st_size, datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds"), d])


# ------------------------------------------------------------------ comparação com o commit
def comparar(pasta: Path, inicio: float | None, log) -> int:
    versionados = [l for l in git("ls-files", "Metodologia/04_analises", "Metodologia/03_base_analitica/catalogo_dados",
                                  "Metodologia/00_planejamento/planos/0007/lista_procedimentos_glaucoma.csv").splitlines()
                   if not any(x.startswith("_") for x in Path(l).parts[2:-1])]
    linhas = []
    for rel in versionados:
        p = RAIZ / rel
        ext = p.suffix.lower()
        if ext == ".png":
            linhas.append({"arquivo": rel, "tipo": "figura", "situacao": "existe" if p.exists() else "AUSENTE",
                           "detalhe": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds") if p.exists() else "",
                           "refeita_nesta_rodada": bool(p.exists() and inicio and p.stat().st_mtime >= inicio)})
            continue
        if ext != ".csv":
            continue
        antigo = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=RAIZ, capture_output=True).stdout.decode("utf-8-sig", "replace")
        if not p.exists():
            linhas.append({"arquivo": rel, "tipo": "csv", "situacao": "AUSENTE", "detalhe": ""})
            continue
        novo = p.read_bytes().decode("utf-8-sig", "replace")
        a = [l for l in antigo.replace("\r\n", "\n").split("\n")]
        b = [l for l in novo.replace("\r\n", "\n").split("\n")]
        if a == b:
            linhas.append({"arquivo": rel, "tipo": "csv", "situacao": "igual", "detalhe": f"{len(a)} linhas",
                           "refeita_nesta_rodada": bool(inicio and p.stat().st_mtime >= inicio)})
            continue
        sep = ";" if ";" in (a[0] if a else "") else ","
        ca, cb = list(csv.reader(io.StringIO("\n".join(a)), delimiter=sep)), list(csv.reader(io.StringIO("\n".join(b)), delimiter=sep))
        dif, ex = 0, ""
        for i in range(max(len(ca), len(cb))):
            ra = ca[i] if i < len(ca) else []
            rb = cb[i] if i < len(cb) else []
            for j in range(max(len(ra), len(rb))):
                x = ra[j] if j < len(ra) else "∅"
                y = rb[j] if j < len(rb) else "∅"
                if x != y:
                    dif += 1
                    if not ex:
                        ex = f"linha {i + 1}, coluna {j + 1} ({ca[0][j] if ca and j < len(ca[0]) else '?'}): {x} → {y}"
        linhas.append({"arquivo": rel, "tipo": "csv", "situacao": "DIFERENTE" if dif else "igual (só fim de linha)",
                       "detalhe": f"{dif} células; {ex}" if dif else "", "refeita_nesta_rodada": bool(inicio and p.stat().st_mtime >= inicio)})
    campos = ["arquivo", "tipo", "situacao", "detalhe", "refeita_nesta_rodada"]
    with open(pasta / "comparacao_commit.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos, delimiter=";")
        w.writeheader()
        w.writerows(linhas)
    cont = {}
    for l in linhas:
        cont[l["situacao"]] = cont.get(l["situacao"], 0) + 1
    log(f"comparação com {git('rev-parse', '--short', 'HEAD')}: {cont}")
    for l in linhas:
        if l["situacao"] in ("DIFERENTE", "AUSENTE"):
            log(f"  ✗ {l['situacao']}: {l['arquivo']} — {l['detalhe']}")
    return 1 if any(l["situacao"] in ("DIFERENTE", "AUSENTE") for l in linhas) else 0


# ------------------------------------------------------------------ principal
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--de")
    ap.add_argument("--ate")
    ap.add_argument("--seco", action="store_true", help="só lista a sequência")
    ap.add_argument("--sha256", action="store_true", help="V1 também recalcula o SHA-256 do bruto (lento)")
    ap.add_argument("--revalidar-ftp", action="store_true", help="V3: revalidação contra o FTP (acessa a rede)")
    ap.add_argument("--comparar", action="store_true", help="só compara as saídas com o último commit")
    a = ap.parse_args(argv)
    ids = [e[0] for e in ETAPAS]
    for x in (a.de, a.ate):
        if x and x not in ids:
            raise SystemExit(f"etapa desconhecida: {x} (ids: {', '.join(ids)})")
    i0 = ids.index(a.de) if a.de else 0
    i1 = ids.index(a.ate) if a.ate else len(ids) - 1
    trecho = ETAPAS[i0:i1 + 1]
    if a.seco:
        for e in trecho:
            cmd = e[2] if isinstance(e[2], str) else " ".join(e[2][2:])
            print(f"{e[0]:<5} {e[1]:<70} {cmd}")
        return 0

    pasta = DATA_ROOT_DIR / "_logs" / "rodar_tudo" / datetime.now().strftime("%Y%m%d_%H%M%S")
    pasta.mkdir(parents=True, exist_ok=True)
    logf = open(pasta / "log.txt", "w", encoding="utf-8")

    def log(msg):
        print(msg, flush=True)
        logf.write(msg + "\n")
        logf.flush()

    if a.comparar:
        return comparar(pasta, None, log)

    inicio = time.time()
    rodada = {"inicio": datetime.now().isoformat(timespec="seconds"), "commit": git("rev-parse", "HEAD"),
              "arvore_limpa": git("status", "--porcelain", "--", "Metodologia") == "", "fim_janela_analitica": f"{FIM_A}-{FIM_M:02d}",
              "argumentos": vars(a), "versoes": versoes(), "etapas": []}
    log(f"rodada em {pasta}\ncommit {rodada['commit']} (árvore limpa: {rodada['arvore_limpa']})\n{rodada['versoes']}")
    codigo = 0
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    for eid, desc, cmd in trecho:
        t0 = time.time()
        log(f"\n=== {eid} — {desc}")
        if isinstance(cmd, str):
            rc = globals()[cmd](a, log)
        else:
            falhas = []
            with subprocess.Popen(cmd, cwd=RAIZ, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                  encoding="utf-8", errors="replace") as p:
                for linha in p.stdout:
                    logf.write(linha)
                    if linha.lstrip().startswith("✗"):
                        falhas.append(linha.strip())
                rc = p.wait()
            logf.flush()
            if rc == 1 and eid in FALHAS_CONHECIDAS:
                assinatura, motivo = FALHAS_CONHECIDAS[eid]
                if len(falhas) == 1 and assinatura in falhas[0]:
                    log(f"  ⚠ falha conhecida e documentada, a rodada segue: {falhas[0][:200]} ({motivo})")
                    rodada.setdefault("falhas_conhecidas", []).append({"id": eid, "linha": falhas[0], "motivo": motivo})
                    rc = 0
                else:
                    log(f"  ✗ a falha não é a conhecida ({len(falhas)} linha(s) ✗): {falhas[:3]}")
        dt = time.time() - t0
        rodada["etapas"].append({"id": eid, "descricao": desc, "codigo": rc, "segundos": round(dt, 1)})
        log(f"--- {eid}: código {rc} em {dt / 60:.1f} min")
        if rc != 0:
            log(f"✗ parada na etapa {eid} (código {rc}); veja o log")
            codigo = rc
            break
    rodada["fim"] = datetime.now().isoformat(timespec="seconds")
    rodada["minutos_total"] = round((time.time() - inicio) / 60, 1)
    rodada["codigo"] = codigo
    sha256_saidas(pasta)
    (pasta / "rodada.json").write_text(json.dumps(rodada, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"\n{'✓ rodada completa' if codigo == 0 else '✗ rodada interrompida'} em {rodada['minutos_total']} min; registro em {pasta}")
    if codigo == 0 and not a.de and not a.ate:
        comparar(pasta, inicio, log)
    return codigo


if __name__ == "__main__":
    sys.exit(main())
