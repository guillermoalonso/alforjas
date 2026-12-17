"""Comandos de administración: `uv run alforjas hash-password`."""

import argparse
import asyncio
import getpass
import secrets
import sys

from alforjas.core.security import hash_password


async def _reindex() -> None:
    # Importado aquí: `hash-password` y `secret-key` deben funcionar sin configuración ni base de datos.
    from sqlalchemy.ext.asyncio import AsyncSession

    from alforjas.core.config import get_settings
    from alforjas.db.session import dispose_engine, get_engine
    from alforjas.embeddings import OnnxEmbedder
    from alforjas.services.search import reindex_all

    embedder = OnnxEmbedder(get_settings().embedding_model_dir)
    try:
        embedder.embed(["prueba"])  # que falle ya, y claro, si no está el modelo
    except FileNotFoundError as exc:
        sys.exit(str(exc))
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        print(f"Viajes reindexados: {await reindex_all(session, embedder)}")
    await dispose_engine()


async def _recompute() -> None:
    from sqlalchemy.ext.asyncio import AsyncSession

    from alforjas.db.session import dispose_engine, get_engine
    from alforjas.services.trips import recompute_all

    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        print(f"Viajes recalculados: {await recompute_all(session)}")
    await dispose_engine()


def main() -> None:
    parser = argparse.ArgumentParser(prog="alforjas")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("hash-password", help="Genera ADMIN_PASSWORD_HASH a partir de una contraseña")
    sub.add_parser("secret-key", help="Genera un SECRET_KEY aleatorio")
    sub.add_parser("reindex", help="Rehace el índice de búsqueda de todos los viajes")
    sub.add_parser("recompute", help="Recalcula tiempos, velocidad y perfil de todos los viajes")
    args = parser.parse_args()

    if args.cmd == "hash-password":
        pw = getpass.getpass("Contraseña: ")
        if len(pw) < 12:
            sys.exit("Usa al menos 12 caracteres.")
        if pw != getpass.getpass("Repítela: "):
            sys.exit("No coinciden.")
        print(hash_password(pw))
    elif args.cmd == "reindex":
        asyncio.run(_reindex())
    elif args.cmd == "recompute":
        asyncio.run(_recompute())
    elif args.cmd == "secret-key":
        print(secrets.token_urlsafe(48))


if __name__ == "__main__":
    main()
