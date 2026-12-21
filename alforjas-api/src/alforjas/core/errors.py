"""Errores de dominio.

Los servicios lanzan estas excepciones sin saber nada de HTTP; `main.py` las traduce a respuestas
`{"detail": "..."}`. El mensaje es para la persona usuaria: en español y diciendo qué hacer.
"""


class DomainError(Exception):
    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class BadInput(DomainError):
    status_code = 400


class NotFound(DomainError):
    status_code = 404


class NotEligible(DomainError):
    """El viaje no cumple el criterio de importación."""

    status_code = 422


class TooManyAttempts(DomainError):
    status_code = 429


class Unavailable(DomainError):
    """Un servicio de fuera (OpenStreetMap) no responde."""

    status_code = 503
