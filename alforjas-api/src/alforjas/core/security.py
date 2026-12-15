"""Autenticación de una sola persona.

- Contraseña: hash PBKDF2-SHA256 con 600 000 iteraciones (recomendación OWASP), solo biblioteca estándar.
- Sesión: cookie firmada (itsdangerous) con caducidad; no hay tabla de sesiones que mantener.
- Fuerza bruta: 5 intentos fallidos por IP cada 15 minutos.
"""

import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from .errors import TooManyAttempts

COOKIE_NAME = "alforjas_session"
_MAX_FAILS = 5
_WINDOW_S = 15 * 60


def hash_password(password: str, iterations: int = 600_000) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    # Separador ":" y no "$": Docker Compose interpreta "$" como variable en los ficheros .env
    return f"pbkdf2_sha256:{iterations}:{salt.hex()}:{dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt_hex, hash_hex = stored.strip().split(":")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(dk.hex(), hash_hex)


class SessionSigner:
    def __init__(self, secret: str, max_age_s: int) -> None:
        self._s = URLSafeTimedSerializer(secret, salt="alforjas-session")
        self._max_age = max_age_s

    def issue(self) -> str:
        return self._s.dumps({"u": "owner"})

    def verify(self, token: str) -> bool:
        try:
            self._s.loads(token, max_age=self._max_age)
        except (BadSignature, SignatureExpired):
            return False
        return True


class LoginRateLimiter:
    """En memoria: vale para un único proceso. Con varias réplicas habría que moverlo a Redis."""

    def __init__(self, max_fails: int = _MAX_FAILS, window_s: int = _WINDOW_S) -> None:
        self._fails: dict[str, deque[float]] = defaultdict(deque)
        self._max = max_fails
        self._window = window_s

    def check(self, key: str) -> None:
        q = self._fails[key]
        now = time.monotonic()
        while q and now - q[0] > self._window:
            q.popleft()
        if len(q) >= self._max:
            raise TooManyAttempts("Demasiados intentos fallidos. Espera 15 minutos y vuelve a probar.")

    def fail(self, key: str) -> None:
        self._fails[key].append(time.monotonic())

    def reset(self, key: str) -> None:
        self._fails.pop(key, None)
