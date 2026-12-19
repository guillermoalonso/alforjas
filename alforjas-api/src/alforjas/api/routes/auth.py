import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from alforjas.api.deps import Owner, SettingsDep, client_ip, get_limiter, get_signer
from alforjas.core import telemetry
from alforjas.core.security import COOKIE_NAME, LoginRateLimiter, SessionSigner, verify_password
from alforjas.schemas import LoginIn, Ok

router = APIRouter(prefix="/api/auth", tags=["sesión"])


@router.post("/login")
async def login(
    body: LoginIn,
    request: Request,
    response: Response,
    settings: SettingsDep,
    signer: Annotated[SessionSigner, Depends(get_signer)],
    limiter: Annotated[LoginRateLimiter, Depends(get_limiter)],
) -> Ok:
    ip = client_ip(request)
    limiter.check(ip)
    if not verify_password(body.password, settings.admin_password_hash.get_secret_value()):
        limiter.fail(ip)
        telemetry.LOGIN_FAILURES.inc()
        await asyncio.sleep(1)  # frena la fuerza bruta sin bloquear el servidor
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Contraseña incorrecta.")
    limiter.reset(ip)
    response.set_cookie(
        COOKIE_NAME,
        signer.issue(),
        max_age=settings.session_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        domain=settings.cookie_domain,
        path="/",
    )
    return Ok()


@router.post("/logout")
def logout(response: Response, settings: SettingsDep) -> Ok:
    response.delete_cookie(COOKIE_NAME, path="/", domain=settings.cookie_domain)
    return Ok()


@router.get("/me", dependencies=[Owner])
def me() -> dict[str, str]:
    return {"user": "owner"}
