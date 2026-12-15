"""Almacenamiento de ficheros detrás de una interfaz.

Hoy es una carpeta local (en el VPS o un disco de la Raspberry). Si un día quieres un almacén
de objetos gratuito y autoalojado (MinIO, Garage), se añade otra clase con los mismos métodos y
ningún servicio cambia.
"""

from pathlib import Path
from typing import Protocol


class Storage(Protocol):
    def save(self, key: str, data: bytes) -> None: ...
    def path(self, key: str) -> Path: ...
    def delete(self, key: str) -> None: ...
    def exists(self, key: str) -> bool: ...


class LocalStorage:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if not p.is_relative_to(self.root):  # nada de "../" fuera de la carpeta
            raise ValueError("Clave de almacenamiento no válida")
        return p

    def save(self, key: str, data: bytes) -> None:
        p = self._resolve(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(p)  # escritura atómica: nunca queda un fichero a medias

    def path(self, key: str) -> Path:
        return self._resolve(key)

    def delete(self, key: str) -> None:
        self._resolve(key).unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self._resolve(key).exists()
