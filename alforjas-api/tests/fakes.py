"""Dobles de prueba. El modelo real no entra en los tests: es grande y su calidad se mide en `evals/`."""

import hashlib
from collections.abc import Sequence

from alforjas.embeddings import EMBEDDING_DIM

# Cada grupo es un «significado»: los textos que comparten grupo quedan cerca, aunque no compartan palabras.
_CONCEPTS = [
    ("albergue", "alojamiento", "pasar la noche"),
    ("taller", "cambio trasero", "avería"),
    ("lluvia", "mal tiempo"),
]


class FakeEmbedder:
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(t.lower()) for t in texts]

    def _vector(self, text: str) -> list[float]:
        v = [0.0] * EMBEDDING_DIM
        for i, words in enumerate(_CONCEPTS):
            v[i] = float(any(w in text for w in words))
        if not any(v):  # sin concepto conocido: un eje propio, lejos de todo lo demás
            digest = hashlib.sha256(text.encode()).digest()
            v[len(_CONCEPTS) + int.from_bytes(digest[:4]) % (EMBEDDING_DIM - len(_CONCEPTS))] = 1.0
        return v


class BrokenEmbedder:
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise FileNotFoundError("no hay modelo")
