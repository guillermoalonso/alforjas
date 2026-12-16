from fastapi import APIRouter, Query

from alforjas.api.deps import EmbedderDep, Owner, SessionDep
from alforjas.schemas import SearchHit
from alforjas.services import search

router = APIRouter(prefix="/api/search", tags=["búsqueda"], dependencies=[Owner])


@router.get("")
async def run(
    session: SessionDep,
    embedder: EmbedderDep,
    q: str = Query(min_length=1, max_length=200, description="Qué buscas, con tus palabras"),
    limit: int = Query(10, ge=1, le=30),
) -> list[SearchHit]:
    return await search.search(session, embedder, q, limit)
