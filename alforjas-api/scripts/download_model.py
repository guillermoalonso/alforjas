"""Descarga el modelo de embeddings en una carpeta (ver docs/adr/0005). Solo biblioteca estándar.

Lo usan `make model` en local y el Dockerfile al construir la imagen: una única definición de qué
ficheros son. Van fijados por revisión y por SHA-256: si cambian, la descarga falla.
"""

import hashlib
import sys
import urllib.request
from pathlib import Path

_HF = "https://huggingface.co"
FILES = {
    # paraphrase-multilingual-MiniLM-L12-v2 (Apache-2.0), cuantizado a 8 bits
    "model.onnx": (
        f"{_HF}/Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/"
        "2c4055b12046f11709e9df2c122e59ffbdc2f900/onnx/model_int8.onnx",
        "d6ea442ff6a891daefed7c83b2f596fc5dc66bf697e4d006236f64f34bbcf4c8",
    ),
    "sentencepiece.bpe.model": (
        f"{_HF}/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/resolve/"
        "e8f8c211226b894fcb81acc59f3b34ba3efd5f42/sentencepiece.bpe.model",
        "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865",
    ),
}


def _sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for name, (url, digest) in FILES.items():
        path = target / name
        if path.exists() and _sha256(path) == digest:
            print(f"{name}: ya estaba")
            continue
        partial = path.with_suffix(".part")
        print(f"{name}: descargando…")
        urllib.request.urlretrieve(url, partial)  # noqa: S310 (URL fija, https)
        if _sha256(partial) != digest:
            partial.unlink()
            sys.exit(f"{name}: el SHA-256 no coincide. No se usa el fichero.")
        partial.replace(path)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "models"))
