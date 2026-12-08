"""Cyfrowy dobrostan: dzienny limit czasu pracy (s/dobę), reset o północy w strefie TIMEZONE."""
from datetime import datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo

from .config import get_settings
from .db import now_epoch
from .models import Uzytkownik, log


def next_midnight_epoch() -> int:
    tz = ZoneInfo(get_settings().timezone)
    now = datetime.now(tz)
    nxt = datetime.combine(now.date() + timedelta(days=1), dtime(0), tzinfo=tz)
    return int(nxt.timestamp())


def ensure_reset(db, u: Uzytkownik) -> None:
    if u.data_resetu_limitu <= now_epoch():
        u.wykorzystany_czas_dzis_sek = 0
        u.data_resetu_limitu = next_midnight_epoch()


def remaining(u: Uzytkownik) -> int:
    return max(0, u.dzienny_limit_sek - u.wykorzystany_czas_dzis_sek)


def add_usage(db, u: Uzytkownik, seconds: int) -> bool:
    """Dolicza czas. Zwraca True, gdy limit został właśnie wyczerpany."""
    ensure_reset(db, u)
    before = remaining(u)
    u.wykorzystany_czas_dzis_sek += max(0, int(seconds))
    if before > 0 and remaining(u) == 0:
        log(db, "limit_24h", f"Wyczerpano dzienny limit {u.dzienny_limit_sek} s", id_uzytkownika=u.id_uzytkownika)
        return True
    return False
