"""Infraestrutura comum das bases brutas: pasta raiz, manifesto só-acréscimo, SHA-256, trava de
processo e gravação atômica com arquivo final só leitura.

Manifesto: `<pasta da fonte>/manifest.jsonl`, uma linha JSON por arquivo baixado e conferido.
O estado atual de um caminho é a última linha com aquele `caminho`. Uma linha nunca é reescrita:
um arquivo republicado pela fonte entra como versão nova (`versao` > 1) em outra subpasta, e o
original continua onde estava.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
import threading
from datetime import datetime
from pathlib import Path

from src.common.config import DATA_ROOT_DIR

BRUTO_DIR = DATA_ROOT_DIR / "bruto"


def agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def sha256(caminho: Path, bloco: int = 8 << 20) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        while d := f.read(bloco):
            h.update(d)
    return h.hexdigest()


def somente_leitura(caminho: Path) -> None:
    os.chmod(caminho, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)


class Manifesto:
    """`manifest.jsonl` de uma fonte. Seguro entre threads do mesmo processo; entre processos, a
    exclusão é garantida pela `Trava`."""

    def __init__(self, pasta: Path):
        self.pasta = pasta
        self.arquivo = pasta / "manifest.jsonl"
        self._lock = threading.Lock()
        self.estado: dict[str, dict] = {}
        if self.arquivo.exists():
            with open(self.arquivo, encoding="utf-8") as f:
                for n, linha in enumerate(f, 1):
                    linha = linha.strip()
                    if not linha:
                        continue
                    try:
                        r = json.loads(linha)
                    except json.JSONDecodeError:
                        # só a última linha pode estar cortada (processo morto no meio da escrita)
                        print(f"⚠️ {self.arquivo}: linha {n} ilegível, ignorada")
                        continue
                    self.estado[r["caminho"]] = r

    def registrar(self, registro: dict) -> None:
        with self._lock:
            self.pasta.mkdir(parents=True, exist_ok=True)
            with open(self.arquivo, "a", encoding="utf-8") as f:
                f.write(json.dumps(registro, ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())
            self.estado[registro["caminho"]] = registro


class Trava:
    """Impede duas execuções simultâneas sobre a mesma fonte."""

    def __init__(self, pasta: Path, forcar: bool = False):
        self.arquivo = pasta / ".trava"
        self.forcar = forcar

    def __enter__(self):
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        if self.forcar and self.arquivo.exists():
            self.arquivo.unlink()
        try:
            fd = os.open(self.arquivo, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise SystemExit(
                f"Outra execução parece ativa ({self.arquivo}: {self.arquivo.read_text(errors='ignore')}). "
                "Se não houver, rode de novo com --forcar-trava."
            ) from None
        os.write(fd, f"pid {os.getpid()} desde {agora()}".encode())
        os.close(fd)
        return self

    def __exit__(self, *exc):
        try:
            self.arquivo.unlink()
        except FileNotFoundError:
            pass
