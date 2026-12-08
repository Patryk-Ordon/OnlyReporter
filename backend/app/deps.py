from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import Uzytkownik
from .security import read_token

COOKIE = "or_session"


def current_user(request: Request, db: Session = Depends(get_db)) -> Uzytkownik:
    tok = request.cookies.get(COOKIE)
    data = read_token(tok, "session") if tok else None
    if not data:
        raise HTTPException(401, "Sesja wygasła. Zaloguj się ponownie.")
    u = db.get(Uzytkownik, int(data["uid"]))
    if not u or not u.aktywny or (get_settings().require_2fa and not u.aktywne_2fa):
        raise HTTPException(401, "Konto nieaktywne.")
    return u


def admin_user(u: Uzytkownik = Depends(current_user)) -> Uzytkownik:
    if u.rola != "administrator":
        raise HTTPException(403, "Wymagane uprawnienia administratora.")
    return u
