from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import admin_user
from ..limits import next_midnight_epoch
from ..models import LogAudytu, Uzytkownik
from ..schemas import UserCreate, UserUpdate
from ..security import hash_password
from .auth import user_out

router = APIRouter(prefix="/api/admin", tags=["admin"])


def out(u: Uzytkownik) -> dict:
    d = user_out(u)
    d.update(aktywny=bool(u.aktywny), aktywne_2fa=bool(u.aktywne_2fa))
    return d


@router.get("/uzytkownicy")
def list_users(_: Uzytkownik = Depends(admin_user), db: Session = Depends(get_db)):
    return [out(u) for u in db.scalars(select(Uzytkownik).order_by(Uzytkownik.login))]


@router.post("/uzytkownicy")
def create_user(body: UserCreate, _: Uzytkownik = Depends(admin_user), db: Session = Depends(get_db)):
    if db.scalar(select(Uzytkownik).where(Uzytkownik.login == body.login)):
        raise HTTPException(409, "Użytkownik o takim loginie już istnieje.")
    u = Uzytkownik(login=body.login, haslo_hash=hash_password(body.haslo), rola=body.rola,
                   dzienny_limit_sek=body.dzienny_limit_sek, data_resetu_limitu=next_midnight_epoch())
    db.add(u)
    db.commit()
    return out(u)


@router.patch("/uzytkownicy/{uid}")
def update_user(uid: int, body: UserUpdate, me: Uzytkownik = Depends(admin_user), db: Session = Depends(get_db)):
    u = db.get(Uzytkownik, uid)
    if not u:
        raise HTTPException(404, "Nie znaleziono użytkownika.")
    if u.id_uzytkownika == me.id_uzytkownika and (body.aktywny is False or body.rola == "operator"):
        raise HTTPException(400, "Nie możesz odebrać uprawnień ani zablokować własnego konta.")
    if body.rola:
        u.rola = body.rola
    if body.dzienny_limit_sek is not None:
        u.dzienny_limit_sek = body.dzienny_limit_sek
    if body.aktywny is not None:
        u.aktywny = int(body.aktywny)
    if body.haslo:
        u.haslo_hash = hash_password(body.haslo)
    if body.resetuj_2fa:
        u.aktywne_2fa, u.sekret_2fa = 0, None
    if body.resetuj_licznik:
        u.wykorzystany_czas_dzis_sek = 0
    db.commit()
    return out(u)


@router.get("/logi")
def logs(_: Uzytkownik = Depends(admin_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(LogAudytu).order_by(LogAudytu.id_logu.desc()).limit(300))
    return [{"id": r.id_logu, "typ": r.typ_zdarzenia, "szczegoly": r.szczegoly, "id_zadania": r.id_zadania,
             "id_uzytkownika": r.id_uzytkownika, "epoch": r.zdarzenie_epoch} for r in rows]
