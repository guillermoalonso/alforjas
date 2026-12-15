"""Comandos de administración: `uv run alforjas hash-password`."""

import argparse
import getpass
import secrets
import sys

from alforjas.core.security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser(prog="alforjas")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("hash-password", help="Genera ADMIN_PASSWORD_HASH a partir de una contraseña")
    sub.add_parser("secret-key", help="Genera un SECRET_KEY aleatorio")
    args = parser.parse_args()

    if args.cmd == "hash-password":
        pw = getpass.getpass("Contraseña: ")
        if len(pw) < 12:
            sys.exit("Usa al menos 12 caracteres.")
        if pw != getpass.getpass("Repítela: "):
            sys.exit("No coinciden.")
        print(hash_password(pw))
    elif args.cmd == "secret-key":
        print(secrets.token_urlsafe(48))


if __name__ == "__main__":
    main()
