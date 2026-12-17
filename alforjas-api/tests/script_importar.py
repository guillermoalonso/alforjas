"""Carga `scripts/importar_carpeta.py` como módulo: no forma parte del paquete."""

import importlib.util
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType

from tests.factories import make_gpx

START = datetime(2025, 6, 1, 7, tzinfo=UTC)


def _load() -> ModuleType:
    path = Path(__file__).parents[1] / "scripts" / "importar_carpeta.py"
    spec = importlib.util.spec_from_file_location("importar_carpeta", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclass lo necesita
    spec.loader.exec_module(module)
    return module


tool = _load()


def ride(name: str, day: int, km: float = 60, lat0: float = 42.0, hours: float = 5):
    return tool.read_ride(name, make_gpx(START + timedelta(days=day), hours, km, lat0=lat0))
