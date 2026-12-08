"""Literatura de referência no bruto (plano 0011, tarefa 6): cópia byte a byte de um PDF fornecido pelo pesquisador.

Grava `bruto/literatura/<id>/<nome do arquivo>` só leitura e acrescenta uma linha a `bruto/literatura/manifest.jsonl`
(SHA-256, tamanho, origem, data, referência). Não baixa nada: o PDF vem de um caminho local. Se o caminho de destino já
está no manifesto com o mesmo SHA-256, não faz nada; com SHA-256 diferente, para (uma versão nova vai em outra pasta).

Uso:
  python -m src.bruto.literatura --arquivo <pdf> --id sakata_2007_iovs --origem "<de onde veio>" \
      --referencia "<referência>" [--sha256-prefixo b8a0e9d792a7595f]
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from src.bruto.comum import BRUTO_DIR, Manifesto, Trava, agora, sha256, somente_leitura

PASTA = BRUTO_DIR / "literatura"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arquivo", required=True, type=Path)
    ap.add_argument("--id", required=True)
    ap.add_argument("--origem", required=True)
    ap.add_argument("--referencia", required=True)
    ap.add_argument("--sha256-prefixo", default="")
    a = ap.parse_args()

    h = sha256(a.arquivo)
    if a.sha256_prefixo and not h.startswith(a.sha256_prefixo.lower()):
        print(f"✗ SHA-256 {h} não começa com {a.sha256_prefixo}: não é o arquivo esperado.")
        return 1
    caminho = f"{a.id}/{a.arquivo.name}"
    destino = PASTA / caminho
    with Trava(PASTA):
        man = Manifesto(PASTA)
        if caminho in man.estado:
            if man.estado[caminho]["sha256"] == h:
                print(f"✓ já no bruto: {destino} (SHA-256 {h})")
                return 0
            print(f"✗ {caminho} já está no manifesto com outro SHA-256; uma versão nova vai em outra pasta (--id).")
            return 1
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_suffix(destino.suffix + ".parcial")
        shutil.copyfile(a.arquivo, tmp)
        if sha256(tmp) != h:
            tmp.unlink()
            print("✗ a cópia não tem o mesmo SHA-256 da origem.")
            return 1
        tmp.replace(destino)
        somente_leitura(destino)
        man.registrar({"caminho": caminho, "arquivo": caminho, "origem": a.origem, "tipo": "pdf",
                       "tamanho": destino.stat().st_size, "sha256": h, "copiado_em": agora(), "versao": 1,
                       "referencia": a.referencia})
    print(f"✓ {destino} ({destino.stat().st_size:,} bytes; SHA-256 {h})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
