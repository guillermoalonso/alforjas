"""Trocea textos largos para indexarlos: cada fragmento tiene su propio vector.

Un diario entero en un solo vector mezclaría todos los temas (y el modelo solo lee 128 tokens).
"""

import re
import textwrap

# Unos 100 tokens en español: deja sitio para el título dentro de los 128 del modelo.
MAX_CHARS = 350

_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+|\n+")


def split_text(text: str, max_chars: int = MAX_CHARS) -> list[str]:
    """Agrupa frases enteras hasta `max_chars`. Una frase más larga se corta entre palabras."""
    chunks: list[str] = []
    current = ""
    for sentence in _SENTENCE_END.split(text):
        for piece in textwrap.wrap(sentence, max_chars):
            if current and len(current) + 1 + len(piece) > max_chars:
                chunks.append(current)
                current = piece
            else:
                current = f"{current} {piece}".strip()
    if current:
        chunks.append(current)
    return chunks
