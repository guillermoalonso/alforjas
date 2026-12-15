"""Sondas para Docker y Kubernetes.

- `/api/health`: el proceso está vivo (liveness). No toca la BD: si la BD cae, no queremos que
  Kubernetes reinicie la API en bucle.
- `/api/health/ready`: puede atender peticiones (readiness): comprueba la BD.
"""

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from alforjas.api.deps import SessionDep

router = APIRouter(prefix="/api/health", tags=["salud"])


@router.get("")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def ready(session: SessionDep) -> JSONResponse:
    try:
        await session.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "db_unavailable"}, status_code=503)
    return JSONResponse({"status": "ok"})
