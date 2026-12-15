from datetime import UTC, datetime

import pytest

from alforjas.core.errors import BadInput, TooManyAttempts
from alforjas.core.security import LoginRateLimiter, SessionSigner, hash_password, verify_password
from alforjas.domain.photos import process_photo
from tests.factories import make_jpeg

# ── Fotos ────────────────────────────────────────────────────────────────


def test_reads_gps_from_exif() -> None:
    p = process_photo(make_jpeg(gps=(42.5701, -0.5502)), "a.jpg", "Europe/Madrid")
    assert p.lat == pytest.approx(42.5701, abs=1e-3)
    assert p.lon == pytest.approx(-0.5502, abs=1e-3)


def test_time_with_offset_is_converted_to_utc() -> None:
    p = process_photo(make_jpeg(datetime(2025, 7, 1, 12, 0), offset="+02:00"), "a.jpg", "Europe/Madrid")
    assert p.taken_at == datetime(2025, 7, 1, 10, 0, tzinfo=UTC)


def test_time_without_offset_uses_given_timezone() -> None:
    p = process_photo(make_jpeg(datetime(2025, 1, 10, 12, 0), offset=None), "a.jpg", "Europe/Lisbon")
    assert p.taken_at == datetime(2025, 1, 10, 12, 0, tzinfo=UTC)  # Lisboa en invierno = UTC


def test_derived_versions_drop_exif_and_are_resized() -> None:
    from io import BytesIO

    from PIL import Image

    p = process_photo(make_jpeg(gps=(42.5, -0.5), size=(4000, 3000)), "big.jpg", "Europe/Madrid")
    web = Image.open(BytesIO(p.web_jpeg))
    assert max(web.size) == 2048
    assert 0x8825 not in web.getexif()  # sin GPS en la versión que se sirve


@pytest.mark.parametrize(("data", "name"), [(b"no soy una imagen", "x.jpg"), (make_jpeg(), "x.exe")])
def test_rejects_invalid_files(data: bytes, name: str) -> None:
    with pytest.raises(BadInput):
        process_photo(data, name, "Europe/Madrid")


# ── Seguridad ────────────────────────────────────────────────────────────


def test_password_hash_roundtrip() -> None:
    h = hash_password("correcta-y-larga", iterations=1_000)
    assert "$" not in h  # compatible con ficheros .env de Docker Compose
    assert verify_password("correcta-y-larga", h)
    assert not verify_password("incorrecta", h)
    assert not verify_password("x", "basura")


def test_session_signer_rejects_tampering() -> None:
    s = SessionSigner("secreto-0123456789-0123456789", 3600)
    token = s.issue()
    assert s.verify(token)
    assert not s.verify(token[:-2] + "xx")
    assert not SessionSigner("otro-secreto-0123456789-01234", 3600).verify(token)


def test_rate_limiter_blocks_after_five_failures() -> None:
    rl = LoginRateLimiter(max_fails=5)
    for _ in range(5):
        rl.check("1.2.3.4")
        rl.fail("1.2.3.4")
    with pytest.raises(TooManyAttempts):
        rl.check("1.2.3.4")
    rl.check("5.6.7.8")  # otras IP no se ven afectadas
