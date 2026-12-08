"""Controles de uso de memória/CPU para capturas de dados longas e pesadas.

O reprocessamento completo do SUS (SIH+SIA, 2010-presente, RS/SC/PR) é o caso
mais extremo do projeto — já causou tanto kills externos do processo quanto
(suspeita, não confirmada) instabilidade do sistema operacional, ver
Metodologia/00_planejamento/planos/0002/001_confirmar_reprocessamento_glaucoma.md. Duas medidas, ambas
best-effort (nunca derrubam a captura se `psutil` não estiver disponível ou a
chamada de sistema falhar — captura de dados de pesquisa não deve travar por
causa de telemetria de recursos):

  - `lower_process_priority()`: reduz a prioridade do processo para que o SO
    prefira outros processos quando a máquina estiver sob pressão, em vez de
    o processo de captura competir de igual para igual por CPU.
  - `wait_for_memory_headroom()`: pausa antes de operações que sabidamente
    picam memória (ex. baixar uma competência SIA inteira antes do filtro de
    CID — pode passar de 2 milhões de linhas cruas) se a memória livre do
    sistema estiver abaixo de um piso configurável, dando tempo pro SO/outros
    processos liberarem memória em vez de empurrar o sistema para
    paginação/instabilidade.
"""
from __future__ import annotations

import os
import sys
import time

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None

MIN_FREE_MEMORY_GB = float(os.environ.get("MIN_FREE_MEMORY_GB", "4"))
MEMORY_CHECK_INTERVAL_S = 5
MEMORY_MAX_WAIT_S = 300


def lower_process_priority() -> None:
    """Reduz a prioridade do processo atual (best-effort) para não competir
    com o resto do sistema por CPU durante capturas longas."""
    if psutil is None:
        return
    try:
        proc = psutil.Process()
        if sys.platform == "win32":
            proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        else:
            proc.nice(10)
    except Exception:
        pass


def wait_for_memory_headroom(context: str = "") -> None:
    """Pausa (até MEMORY_MAX_WAIT_S segundos) se a memória livre do sistema
    estiver abaixo de MIN_FREE_MEMORY_GB, antes de uma operação que
    sabidamente pica memória. Desiste após o tempo máximo e segue em frente
    (com aviso) em vez de travar a captura indefinidamente."""
    if psutil is None:
        return
    esperado = 0.0
    rotulo = f" ({context})" if context else ""
    while esperado < MEMORY_MAX_WAIT_S:
        livre_gb = psutil.virtual_memory().available / (1024**3)
        if livre_gb >= MIN_FREE_MEMORY_GB:
            return
        print(
            f"    ⏸ memória livre baixa ({livre_gb:.1f}GB < {MIN_FREE_MEMORY_GB:.1f}GB){rotulo}"
            f" — pausando {MEMORY_CHECK_INTERVAL_S}s...",
            flush=True,
        )
        time.sleep(MEMORY_CHECK_INTERVAL_S)
        esperado += MEMORY_CHECK_INTERVAL_S
    print(f"    ⚠ memória ainda baixa após {MEMORY_MAX_WAIT_S}s de espera{rotulo} — seguindo mesmo assim.", flush=True)
