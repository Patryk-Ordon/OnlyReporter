"""Worker: pobiera zadania z kolejki Redis i uruchamia potok anonimizacji."""
import logging
import os
import shutil
import time
import traceback
from pathlib import Path

import numpy as np

from app.config import get_settings
from app.db import SessionLocal, init_db, now_epoch
from app.limits import add_usage, ensure_reset, remaining
from app.media import MediaError
from app.models import PlikWynikowy, Statystyka, Uzytkownik, WzorzecReportera, Zadanie, log
from app.queue import QUEUE, r as redis_conn, stop_requested
from app.security import encrypt_file

from .pipeline import Options, Stopped, process_media

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
L = logging.getLogger("worker")


def options_for(db, z: Zadanie) -> Options:
    ref = None
    if z.id_wzorca_reportera:
        w = db.get(WzorzecReportera, z.id_wzorca_reportera)
        if w and w.wektor_cech_twarzy:
            ref = np.asarray(w.wektor_cech_twarzy, dtype=np.float32)
    return Options(faces=bool(z.maskuj_twarze), voice=bool(z.anonimizuj_glos), text=bool(z.maskuj_tekst_tablice),
                   reporter=ref)


def set_progress(jid: int, frac: float) -> None:
    with SessionLocal() as db:
        z = db.get(Zadanie, jid)
        if z:
            z.postep = int(frac * 100)
            db.commit()


def fail(jid: int, msg: str, status: str = "blad") -> None:
    with SessionLocal() as db:
        z = db.get(Zadanie, jid)
        if not z:
            return
        z.status, z.komunikat, z.koniec_epoch = status, msg[:2000], now_epoch()
        log(db, "blad" if status == "blad" else "koniec", msg[:255], id_zadania=jid, id_uzytkownika=z.id_uzytkownika)
        db.commit()


def run_file_job(jid: int) -> None:
    s = get_settings()
    with SessionLocal() as db:
        z = db.get(Zadanie, jid)
        u = db.get(Uzytkownik, z.id_uzytkownika)
        ensure_reset(db, u)
        if remaining(u) <= 0:
            db.commit()
            return fail(jid, "Zadanie odrzucone: wykorzystano dzienny limit pracy.")
        opt = options_for(db, z)
        z.status, z.start_epoch, z.postep = "przetwarzanie", now_epoch(), 0
        log(db, "start", f"Plik {z.nazwa_pliku}", id_zadania=jid, id_uzytkownika=u.id_uzytkownika)
        db.commit()
        src, uid, retention = Path(z.zrodlo_uri), u.id_uzytkownika, z.retencja_sek

    stem = f"zadanie-{jid}"
    t0 = time.time()
    last = [0.0]

    def progress(frac: float):
        if time.time() - last[0] > 1.5 or frac >= 1:
            last[0] = time.time()
            set_progress(jid, frac)

    try:
        res = process_media(src, s.outputs_dir, stem, opt, progress, lambda: stop_requested(jid))
        enc_path = s.originals_dir / f"{stem}.aes"
        iv = encrypt_file(src, enc_path)
    except Stopped:
        _charge(uid, time.time() - t0)
        src.unlink(missing_ok=True)
        return fail(jid, "Zatrzymano na żądanie operatora.")
    except (MediaError, Exception) as e:  # noqa: BLE001
        L.error("zadanie %s: %s", jid, traceback.format_exc())
        _charge(uid, time.time() - t0)
        src.unlink(missing_ok=True)
        return fail(jid, f"Przetwarzanie nie powiodło się: {e}")
    size_in = src.stat().st_size
    src.unlink(missing_ok=True)  # jawny oryginał znika, zostaje tylko wersja AES-256
    elapsed = time.time() - t0
    with SessionLocal() as db:
        z = db.get(Zadanie, jid)
        end = now_epoch()
        db.add(PlikWynikowy(id_zadania=jid, sciezka_zanonimizowana=str(res.output),
                            sciezka_oryginal_aes256=str(enc_path), iv_szyfrowania=iv,
                            rozmiar_bajt=res.output.stat().st_size, czas_trwania_sek=int(round(res.duration)),
                            wygasa_epoch=end + retention))
        db.add(Statystyka(id_zadania=jid, wyciete_slowa=res.words_cut, srednia_wydajnosc_fps=round(res.fps, 2),
                          przetworzone_dane_gb=round(size_in / 1024 ** 3, 4), zamaskowane_twarze=res.faces,
                          zamaskowane_teksty=res.texts, zarejestrowano_epoch=end))
        z.status, z.postep, z.koniec_epoch = "zakonczone", 100, end
        z.komunikat = None
        log(db, "koniec", f"Zakończono w {elapsed:.0f} s", id_zadania=jid, id_uzytkownika=uid)
        db.commit()
    _charge(uid, elapsed)
    L.info("zadanie %s gotowe w %.1f s (%.1f kl/s)", jid, elapsed, res.fps)


def _charge(uid: int, seconds: float) -> bool:
    with SessionLocal() as db:
        u = db.get(Uzytkownik, uid)
        hit = add_usage(db, u, int(round(seconds)))
        db.commit()
        return hit or remaining(u) <= 0


def handle(jid: int) -> None:
    with SessionLocal() as db:
        z = db.get(Zadanie, jid)
        if not z or z.status != "oczekuje":
            return
        kind = z.typ_zrodla
    if stop_requested(jid):
        return fail(jid, "Zatrzymano przed rozpoczęciem.")
    if kind == "plik":
        run_file_job(jid)
    else:
        from .live import run_live_job

        run_live_job(jid, _charge)


def requeue_orphans() -> None:
    """Po restarcie workera zadania 'przetwarzanie' nie mają już procesu: oznacz je jako błąd."""
    with SessionLocal() as db:
        for z in db.query(Zadanie).filter(Zadanie.status == "przetwarzanie"):
            z.status, z.komunikat, z.koniec_epoch = "blad", "Przerwano: restart serwera przetwarzania.", now_epoch()
        waiting = [z.id_zadania for z in db.query(Zadanie).filter(Zadanie.status == "oczekuje")]
        db.commit()
    rc = redis_conn()
    queued = set(rc.lrange(QUEUE, 0, -1))
    for jid in waiting:
        if str(jid) not in queued:
            rc.lpush(QUEUE, str(jid))


def main() -> None:
    init_db()
    from .faces import FaceEngine
    from .text import TextEngine

    FaceEngine.get()
    TextEngine.get()
    if os.environ.get("WORKER_PRELOAD_WHISPER", "1") == "1":
        from .audio import load_whisper

        load_whisper()
    requeue_orphans()
    rc = redis_conn()
    L.info("worker gotowy")
    while True:
        item = rc.brpop(QUEUE, timeout=5)
        if not item:
            continue
        try:
            handle(int(item[1]))
        except Exception:  # noqa: BLE001
            L.error(traceback.format_exc())
            fail(int(item[1]), "Nieoczekiwany błąd workera.")


if __name__ == "__main__":
    main()
