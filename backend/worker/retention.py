"""Demon retencji: co sekundę usuwa pliki, którym minął czas przechowywania (5 s do 7 dni),
i zapisuje potwierdzenie w logu audytu."""
import logging
import os
import shutil
import time
from pathlib import Path

from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal, init_db, now_epoch
from app.models import PlikWynikowy, Zadanie, log

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
L = logging.getLogger("retention")


def shred(p: Path) -> bool:
    """Nadpisuje plik zerami (dla plików do 256 MB) i usuwa. Oryginały są i tak zaszyfrowane AES-256."""
    if not p.exists():
        return False
    try:
        size = p.stat().st_size
        if size <= 256 * 1024 * 1024:
            with open(p, "r+b") as f:
                f.write(b"\0" * size)
                f.flush()
                os.fsync(f.fileno())
    finally:
        p.unlink(missing_ok=True)
    return True


def sweep() -> int:
    s = get_settings()
    n = 0
    with SessionLocal() as db:
        rows = db.scalars(select(PlikWynikowy).where(PlikWynikowy.usuniety == 0,
                                                     PlikWynikowy.wygasa_epoch <= now_epoch())).all()
        for f in rows:
            a = shred(Path(f.sciezka_zanonimizowana))
            b = shred(Path(f.sciezka_oryginal_aes256))
            shutil.rmtree(s.live_dir / str(f.id_zadania), ignore_errors=True)
            f.usuniety = 1
            z = db.get(Zadanie, f.id_zadania)
            log(db, "usuniecie_ttl", f"Usunięto wynik ({'tak' if a else 'brak'}) i oryginał AES ({'tak' if b else 'brak'})",
                id_zadania=f.id_zadania, id_uzytkownika=z.id_uzytkownika if z else None)
            n += 1
        db.commit()
    return n


def main() -> None:
    init_db()
    L.info("demon retencji działa (interwał 1 s)")
    while True:
        try:
            if n := sweep():
                L.info("usunięto %d plików", n)
        except Exception:  # noqa: BLE001
            L.exception("sweep")
        time.sleep(1)


if __name__ == "__main__":
    main()
