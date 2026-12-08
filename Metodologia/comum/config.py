"""Configuração central da pipeline de captura de dados (ozônio, clima, DataSUS)."""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
# Estrutura da metodologia (plano 0006). Código e documentação ficam nas etapas numeradas.
METODOLOGIA_DIR = REPO_ROOT / "Metodologia"
DOUTORADO_DIR = REPO_ROOT / "doutorado" / "Metodologia"
COMUM_DATA_DIR = METODOLOGIA_DIR / "comum" / "data"            # tabelas vendorizadas do mestrado
DOUTORADO_COMUM_DATA_DIR = DOUTORADO_DIR / "comum" / "data"     # estações INMET, pesos de pixel
GEOJSONS_DIR = METODOLOGIA_DIR / "comum" / "geojsons"
CHANGELOG_PATH = METODOLOGIA_DIR / "CHANGELOG.md"
PLANOS_DIR = METODOLOGIA_DIR / "00_planejamento" / "planos"

# Carrega credenciais/config uma única vez, a partir de um .env na raiz do repo.
load_dotenv(REPO_ROOT / ".env")

# Raiz de TODA a saída de dados baixados — configurável via DATA_ROOT_DIR no
# .env para tirar do disco C: (ver Metodologia/00_planejamento/planos/0002/001_confirmar_reprocessamento_glaucoma.md:
# reprocessamentos completos do SUS geram dezenas de GB em data/raw/sus/_shards/
# e no cache bruto do pysus, e disputar I/O com o disco do sistema é um
# suspeito real dos kills/instabilidade observados). Sem a variável, mantém o
# comportamento anterior (<raiz do repo>/data).
DATA_ROOT_DIR = Path(os.environ.get("DATA_ROOT_DIR", str(REPO_ROOT / "data"))).expanduser()

DATA_RAW_DIR = DATA_ROOT_DIR / "raw"
DATA_PROCESSED_DIR = DATA_ROOT_DIR / "processed"
NASA_OZONE_DIR = DATA_RAW_DIR / "nasa_ozone"
NASA_POWER_DIR = DATA_RAW_DIR / "nasa_power"
SUS_DIR = DATA_RAW_DIR / "sus"
INMET_DIR = DATA_RAW_DIR / "inmet"
IBGE_POPULACAO_DIR = DATA_RAW_DIR / "ibge_populacao"

# O pysus baixa e cacheia os parquets brutos do DataSUS (antes do filtro de
# glaucoma) fora do controle deste repo — por padrão em ~/pysus, sempre no
# disco do usuário (normalmente C:). Redireciona para dentro de DATA_ROOT_DIR
# também, a menos que o usuário já tenha definido PYSUS_CACHEPATH explicitamente
# no ambiente/.env. Precisa ser setado antes de qualquer `import pysus` — como
# `pysus` só é importado tardiamente (dentro de src.extract_sus, depois deste
# módulo já ter sido importado), isso funciona mesmo com o import lazy.
os.environ.setdefault("PYSUS_CACHEPATH", str(DATA_ROOT_DIR / "_pysus_cache"))

# Teto de threads que o pyarrow usa para ler/escrever parquet. Sem isso, o
# pyarrow por padrão usa todos os núcleos lógicos disponíveis para
# compressão/decompressão — em capturas longas (reprocessamento completo do
# SUS) isso pode saturar a CPU inteira. Configurável via MAX_CPU_THREADS no
# .env; padrão é metade dos núcleos lógicos da máquina (mínimo 1).
MAX_CPU_THREADS = int(os.environ.get("MAX_CPU_THREADS", max(1, (os.cpu_count() or 2) // 2)))
try:
    import pyarrow

    pyarrow.set_cpu_count(MAX_CPU_THREADS)
    pyarrow.set_io_thread_count(MAX_CPU_THREADS)
except Exception:
    pass

# Estados do escopo do estudo (Região Sul do Brasil).
SOUTH_BRAZIL_STATES = ["RS", "SC", "PR"]

# west, south, east, north — mesma bbox já usada em legacy/ozone-layer/web-viewer/export_to_web.py
# e legacy/ozone-layer/test_nasa_south_brazil.py.
SOUTH_BRAZIL_BBOX = (-58.0, -34.0, -48.0, -22.5)

# Início do período de estudo (Metodologia/00_planejamento/PLANO_GERAL.md): 2010-2025.
STUDY_START_DATE = date(2010, 1, 1)

# Fim da janela analítica (plano 0011, tarefa 1): última competência (ano, mês) que entra nas análises.
# A base e o cubo guardam o que o extrator trouxe depois disso (ex.: SIH de 2026-09), mas fora das análises.
FIM_JANELA_ANALITICA = (2026, 8)


def na_janela_analitica(ano, mes):
    """True onde a competência (ano, mês) está até FIM_JANELA_ANALITICA. Aceita escalares, arrays ou Series."""
    a, m = FIM_JANELA_ANALITICA
    return (ano * 100 + mes) <= (a * 100 + m)

EARTHDATA_USERNAME = os.environ.get("EARTHDATA_USERNAME") or None
EARTHDATA_PASSWORD = os.environ.get("EARTHDATA_PASSWORD") or None


def ensure_data_dirs() -> None:
    """Garante que as pastas data/raw/<fonte> existem."""
    for d in (NASA_OZONE_DIR, NASA_POWER_DIR, SUS_DIR, INMET_DIR, IBGE_POPULACAO_DIR):
        d.mkdir(parents=True, exist_ok=True)


def today() -> date:
    return date.today()
