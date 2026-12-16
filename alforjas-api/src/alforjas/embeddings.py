"""Embeddings en local con un modelo pequeño (ver docs/adr/0005): sin Ollama, sin PyTorch, sin red.

Un embedding es un vector que representa el significado de un texto: textos parecidos dan vectores
cercanos. El resto de la app solo conoce `Embedder`, así que cambiar de modelo se queda aquí
(y en una migración si cambia el número de dimensiones).
"""

from collections.abc import Sequence
from pathlib import Path
from threading import Lock
from typing import Any, Protocol

EMBEDDING_DIM = 384
_MAX_TOKENS = 128  # con lo que se entrenó el modelo: lo que pase de ahí se descarta


class Embedder(Protocol):
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Un vector normalizado de `EMBEDDING_DIM` números por texto. Es CPU: llamar desde un hilo."""
        ...


class OnnxEmbedder:
    """El modelo se carga la primera vez que hace falta (unos 200 MB de RAM)."""

    def __init__(self, model_dir: str) -> None:
        self._dir = Path(model_dir)
        self._lock = Lock()
        self._model: tuple[Any, Any] | None = None

    def _load(self) -> tuple[Any, Any]:
        with self._lock:
            if self._model is None:
                model = self._dir / "model.onnx"
                if not model.is_file():
                    raise FileNotFoundError(f"Falta el modelo en {self._dir}. Ejecuta `make model`.")
                import onnxruntime as ort
                import sentencepiece as spm

                options = ort.SessionOptions()
                options.intra_op_num_threads = 1
                options.enable_cpu_mem_arena = False  # menos memoria retenida: la VPS es pequeña
                self._model = (
                    spm.SentencePieceProcessor(model_file=str(self._dir / "sentencepiece.bpe.model")),
                    ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"]),
                )
            return self._model

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        import numpy as np

        tokenizer, session = self._load()
        wanted = {i.name for i in session.get_inputs()}
        vectors = []
        for text in texts:
            # Numeración de XLM-R: <s>=0, </s>=2, desconocido=3 y el resto, desplazado en uno.
            body = [i + 1 if i else 3 for i in tokenizer.encode(text)][: _MAX_TOKENS - 2]
            ids = np.array([[0, *body, 2]], dtype=np.int64)
            feed = {"input_ids": ids, "attention_mask": np.ones_like(ids), "token_type_ids": ids * 0}
            tokens = session.run(None, {k: v for k, v in feed.items() if k in wanted})[0][0]
            mean = tokens.mean(axis=0)
            vectors.append((mean / np.linalg.norm(mean)).tolist())
        return vectors
