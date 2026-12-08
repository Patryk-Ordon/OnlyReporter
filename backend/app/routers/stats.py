from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import Statystyka, Uzytkownik, Zadanie

router = APIRouter(prefix="/api/statystyki", tags=["statystyki"])


def aggregate(db: Session, uid: int | None) -> dict:
    q = select(
        func.count(Statystyka.id_statystyki),
        func.coalesce(func.sum(Statystyka.wyciete_slowa), 0),
        func.coalesce(func.avg(Statystyka.srednia_wydajnosc_fps), 0),
        func.coalesce(func.sum(Statystyka.przetworzone_dane_gb), 0),
        func.coalesce(func.sum(Statystyka.zamaskowane_twarze), 0),
        func.coalesce(func.sum(Statystyka.zamaskowane_teksty), 0),
    ).join(Zadanie, Zadanie.id_zadania == Statystyka.id_zadania)
    if uid is not None:
        q = q.where(Zadanie.id_uzytkownika == uid)
    n, words, fps, gb, faces, texts = db.execute(q).one()
    return {
        "liczba_zadan": int(n), "wyciete_slowa": int(words), "srednia_wydajnosc_fps": round(float(fps), 2),
        "przetworzone_dane_gb": round(float(gb), 4), "zamaskowane_twarze": int(faces),
        "zamaskowane_teksty": int(texts),
    }


@router.get("")
def stats(u: Uzytkownik = Depends(current_user), db: Session = Depends(get_db)):
    res = {"moje": aggregate(db, u.id_uzytkownika)}
    if u.rola == "administrator":
        res["globalne"] = aggregate(db, None)
    return res
