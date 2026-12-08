import time
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import COOKIE, current_user
from ..limits import ensure_reset, remaining
from ..models import Uzytkownik, log
from ..schemas import CodeIn, LoginIn, PasswordChange
from ..security import (hash_password, make_token, new_totp_secret, read_token, totp_ok, totp_qr_svg,
                        verify_password)

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Proste ograniczenie prób logowania w pamięci procesu (na adres IP).
_fails: dict[str, list[float]] = defaultdict(list)


def _throttle(ip: str) -> None:
    now = time.time()
    _fails[ip] = [t for t in _fails[ip] if now - t < 300]
    if len(_fails[ip]) >= 10:
        raise HTTPException(429, "Zbyt wiele nieudanych prób. Spróbuj za kilka minut.")


def user_out(u: Uzytkownik) -> dict:
    return {
        "id": u.id_uzytkownika,
        "login": u.login,
        "rola": u.rola,
        "dzienny_limit_sek": u.dzienny_limit_sek,
        "wykorzystany_czas_dzis_sek": u.wykorzystany_czas_dzis_sek,
        "pozostalo_sek": remaining(u),
        "reset_limitu_epoch": u.data_resetu_limitu,
    }


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "?"
    _throttle(ip)
    u = db.scalar(select(Uzytkownik).where(Uzytkownik.login == body.login))
    if not u or not u.aktywny or not verify_password(u.haslo_hash, body.haslo):
        _fails[ip].append(time.time())
        raise HTTPException(401, "Nieprawidłowy login lub hasło.")
    if not get_settings().require_2fa:
        return {"etap": "zalogowano", "uzytkownik": _finish(u, response, db, request)}
    if not u.aktywne_2fa:
        if not u.sekret_2fa:
            u.sekret_2fa = new_totp_secret()
            db.commit()
        tok = make_token({"uid": u.id_uzytkownika, "p": "setup"}, 10)
        return {"etap": "konfiguracja_2fa", "token": tok, "qr_svg": totp_qr_svg(u.sekret_2fa, u.login),
                "sekret": u.sekret_2fa}
    tok = make_token({"uid": u.id_uzytkownika, "p": "2fa"}, 5)
    return {"etap": "kod_2fa", "token": tok}


def _finish(u: Uzytkownik, response: Response, db: Session, request: Request):
    s = get_settings()
    response.set_cookie(
        COOKIE, make_token({"uid": u.id_uzytkownika, "p": "session"}, s.session_hours * 60),
        httponly=True, samesite="strict", secure=s.cookie_secure, max_age=s.session_hours * 3600, path="/",
    )
    ensure_reset(db, u)
    log(db, "logowanie", f"Zalogowano z {request.client.host if request.client else '?'}",
        id_uzytkownika=u.id_uzytkownika)
    db.commit()
    return user_out(u)


@router.post("/2fa")
def verify_2fa(body: CodeIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "?"
    _throttle(ip)
    data = read_token(body.token, "2fa") or read_token(body.token, "setup")
    if not data:
        raise HTTPException(401, "Sesja logowania wygasła. Zacznij od nowa.")
    u = db.get(Uzytkownik, int(data["uid"]))
    if not u or not totp_ok(u.sekret_2fa, body.kod):
        _fails[ip].append(time.time())
        raise HTTPException(401, "Nieprawidłowy kod weryfikacyjny.")
    if data["p"] == "setup":
        u.aktywne_2fa = 1
    return _finish(u, response, db, request)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(u: Uzytkownik = Depends(current_user), db: Session = Depends(get_db)):
    ensure_reset(db, u)
    db.commit()
    return user_out(u)


@router.post("/password")
def change_password(body: PasswordChange, u: Uzytkownik = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(u.haslo_hash, body.stare_haslo):
        raise HTTPException(400, "Obecne hasło jest nieprawidłowe.")
    u.haslo_hash = hash_password(body.nowe_haslo)
    db.commit()
    return {"ok": True}
