import re
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db, now_epoch
from ..deps import current_user
from ..limits import ensure_reset, remaining
from ..media import MediaError, validate_file
from ..models import PlikWynikowy, Uzytkownik, WzorzecReportera, Zadanie, log
from ..queue import enqueue, request_stop
from ..schemas import RtspIn
from ..security import decrypt_stream

router = APIRouter(prefix="/api/zadania", tags=["zadania"])

RETENTION_MIN, RETENTION_MAX = 5, 7 * 24 * 3600


def stats_out(z: Zadanie) -> dict | None:
    if not z.statystyki:
        return None
    s = z.statystyki[-1]
    return {
        "wyciete_slowa": s.wyciete_slowa,
        "srednia_wydajnosc_fps": float(s.srednia_wydajnosc_fps),
        "przetworzone_dane_gb": float(s.przetworzone_dane_gb),
        "zamaskowane_twarze": s.zamaskowane_twarze,
        "zamaskowane_teksty": s.zamaskowane_teksty,
    }


def job_out(z: Zadanie) -> dict:
    f = z.pliki[0] if z.pliki else None
    return {
        "id": z.id_zadania,
        "typ_zrodla": z.typ_zrodla,
        "nazwa": z.nazwa_pliku or z.zrodlo_uri,
        "format": z.format_wejsciowy,
        "rozdzielczosc": z.rozdzielczosc,
        "maskuj_twarze": bool(z.maskuj_twarze),
        "anonimizuj_glos": bool(z.anonimizuj_glos),
        "maskuj_tekst_tablice": bool(z.maskuj_tekst_tablice),
        "id_wzorca_reportera": z.id_wzorca_reportera,
        "retencja_sek": z.retencja_sek,
        "status": z.status,
        "postep": z.postep,
        "komunikat": z.komunikat,
        "utworzono": z.utworzono,
        "start_epoch": z.start_epoch,
        "koniec_epoch": z.koniec_epoch,
        "plik": None if not f else {
            "dostepny": not f.usuniety,
            "wygasa_epoch": f.wygasa_epoch,
            "rozmiar_bajt": f.rozmiar_bajt,
            "czas_trwania_sek": f.czas_trwania_sek,
            "rozszerzenie": Path(f.sciezka_zanonimizowana).suffix.lstrip("."),
        },
        "statystyki": stats_out(z),
    }


def _check_common(db: Session, u: Uzytkownik, retencja: int, flags: tuple[bool, bool, bool], wid: int | None):
    ensure_reset(db, u)
    db.commit()
    if remaining(u) <= 0:
        raise HTTPException(403, "Wykorzystano dzienny limit pracy. Nowe zadania można uruchomić po północy.")
    if not any(flags):
        raise HTTPException(400, "Zaznacz co najmniej jeden zakres anonimizacji.")
    if not RETENTION_MIN <= retencja <= RETENTION_MAX:
        raise HTTPException(400, "Czas przechowywania musi mieścić się w zakresie od 5 sekund do 7 dni.")
    if wid is not None:
        w = db.get(WzorzecReportera, wid)
        if not w or w.id_uzytkownika != u.id_uzytkownika:
            raise HTTPException(400, "Wybrany reporter nie istnieje.")


def _own_job(db: Session, u: Uzytkownik, jid: int) -> Zadanie:
    z = db.get(Zadanie, jid)
    if not z or (z.id_uzytkownika != u.id_uzytkownika and u.rola != "administrator"):
        raise HTTPException(404, "Nie znaleziono zadania.")
    return z


@router.get("")
def list_jobs(u: Uzytkownik = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Zadanie).where(Zadanie.id_uzytkownika == u.id_uzytkownika).order_by(Zadanie.id_zadania.desc()).limit(200)
    return [job_out(z) for z in db.scalars(q)]


@router.get("/{jid}")
def get_job(jid: int, u: Uzytkownik = Depends(current_user), db: Session = Depends(get_db)):
    return job_out(_own_job(db, u, jid))


@router.post("/plik")
async def create_file_job(
    plik: UploadFile = File(...),
    maskuj_twarze: bool = Form(False),
    anonimizuj_glos: bool = Form(False),
    maskuj_tekst_tablice: bool = Form(False),
    retencja_sek: int = Form(...),
    id_wzorca_reportera: int | None = Form(None),
    u: Uzytkownik = Depends(current_user),
    db: Session = Depends(get_db),
):
    s = get_settings()
    _check_common(db, u, retencja_sek, (maskuj_twarze, anonimizuj_glos, maskuj_tekst_tablice), id_wzorca_reportera)
    ext = Path(plik.filename or "").suffix.lower().lstrip(".")
    if ext not in ("mp4", "mov", "mp3"):
        raise HTTPException(400, "Obsługiwane formaty: MP4, MOV, MP3.")
    if ext == "mp3" and not anonimizuj_glos:
        raise HTTPException(400, "Dla pliku MP3 zaznacz anonimizację głosu.")
    dst = s.uploads_dir / f"{uuid.uuid4().hex}.{ext}"
    size, limit = 0, s.max_upload_mb * 1024 * 1024
    with open(dst, "wb") as f:
        while chunk := await plik.read(4 * 1024 * 1024):
            size += len(chunk)
            if size > limit:
                f.close()
                dst.unlink(missing_ok=True)
                raise HTTPException(413, f"Plik jest większy niż {s.max_upload_mb} MB.")
            f.write(chunk)
    try:
        p = validate_file(dst, ext, s.max_duration_sec)
    except MediaError as e:
        dst.unlink(missing_ok=True)
        raise HTTPException(400, str(e))
    name = re.sub(r"[^\w.\- ]", "_", plik.filename or f"nagranie.{ext}")[:255]
    z = Zadanie(
        id_uzytkownika=u.id_uzytkownika, id_wzorca_reportera=id_wzorca_reportera, typ_zrodla="plik",
        zrodlo_uri=str(dst), nazwa_pliku=name, format_wejsciowy=ext.upper(), rozdzielczosc=p.resolution,
        maskuj_twarze=int(maskuj_twarze and p.has_video), anonimizuj_glos=int(anonimizuj_glos and p.has_audio),
        maskuj_tekst_tablice=int(maskuj_tekst_tablice and p.has_video), retencja_sek=retencja_sek,
        utworzono=now_epoch(),
    )
    if not (z.maskuj_twarze or z.anonimizuj_glos or z.maskuj_tekst_tablice):
        dst.unlink(missing_ok=True)
        raise HTTPException(400, "Wybrane opcje nie pasują do zawartości pliku (brak obrazu lub dźwięku).")
    db.add(z)
    db.commit()
    enqueue(z.id_zadania)
    return job_out(z)


@router.post("/rtsp")
def create_rtsp_job(body: RtspIn, u: Uzytkownik = Depends(current_user), db: Session = Depends(get_db)):
    _check_common(db, u, body.retencja_sek, (body.maskuj_twarze, body.anonimizuj_glos, body.maskuj_tekst_tablice),
                  body.id_wzorca_reportera)
    if not re.match(r"^rtsps?://[^\s]+$", body.zrodlo_uri):
        raise HTTPException(400, "Adres strumienia musi zaczynać się od rtsp:// lub rtsps://.")
    z = Zadanie(
        id_uzytkownika=u.id_uzytkownika, id_wzorca_reportera=body.id_wzorca_reportera, typ_zrodla="rtsp",
        zrodlo_uri=body.zrodlo_uri, maskuj_twarze=int(body.maskuj_twarze), anonimizuj_glos=int(body.anonimizuj_glos),
        maskuj_tekst_tablice=int(body.maskuj_tekst_tablice), retencja_sek=body.retencja_sek, utworzono=now_epoch(),
    )
    db.add(z)
    db.commit()
    enqueue(z.id_zadania)
    return job_out(z)


@router.post("/{jid}/zatrzymaj")
def stop_job(jid: int, u: Uzytkownik = Depends(current_user), db: Session = Depends(get_db)):
    z = _own_job(db, u, jid)
    if z.status in ("oczekuje", "przetwarzanie"):
        request_stop(jid)
    return {"ok": True}


@router.delete("/{jid}")
def delete_job(jid: int, u: Uzytkownik = Depends(current_user), db: Session = Depends(get_db)):
    z = _own_job(db, u, jid)
    if z.status in ("oczekuje", "przetwarzanie"):
        raise HTTPException(409, "Zatrzymaj zadanie przed usunięciem.")
    for f in z.pliki:
        Path(f.sciezka_zanonimizowana).unlink(missing_ok=True)
        Path(f.sciezka_oryginal_aes256).unlink(missing_ok=True)
    shutil.rmtree(get_settings().live_dir / str(jid), ignore_errors=True)
    if z.typ_zrodla == "plik":
        Path(z.zrodlo_uri).unlink(missing_ok=True)
    log(db, "usuniecie_ttl", "Usunięto ręcznie przez operatora", id_zadania=jid, id_uzytkownika=u.id_uzytkownika)
    db.delete(z)
    db.commit()
    return {"ok": True}


def _result(db: Session, u: Uzytkownik, jid: int) -> tuple[Zadanie, PlikWynikowy]:
    z = _own_job(db, u, jid)
    if not z.pliki or z.pliki[0].usuniety or z.pliki[0].wygasa_epoch <= now_epoch():
        raise HTTPException(410, "Plik został usunięty po upływie czasu przechowywania.")
    return z, z.pliki[0]


def _download_name(z: Zadanie, suffix: str, ext: str) -> str:
    stem = Path(z.nazwa_pliku or f"zadanie-{z.id_zadania}").stem
    return f"{stem}-{suffix}.{ext}"


@router.get("/{jid}/wynik")
def download_result(jid: int, u: Uzytkownik = Depends(current_user), db: Session = Depends(get_db)):
    z, f = _result(db, u, jid)
    p = Path(f.sciezka_zanonimizowana)
    return FileResponse(p, filename=_download_name(z, "zanonimizowany", p.suffix.lstrip(".")))


@router.get("/{jid}/oryginal")
def download_original(jid: int, u: Uzytkownik = Depends(current_user), db: Session = Depends(get_db)):
    z, f = _result(db, u, jid)
    ext = (z.format_wejsciowy or "ts").lower()
    gen = decrypt_stream(Path(f.sciezka_oryginal_aes256), bytes(f.iv_szyfrowania))
    try:
        first = next(gen)
    except StopIteration:
        first = b""
    except ValueError as e:
        raise HTTPException(500, str(e))

    def body():
        yield first
        yield from gen

    name = _download_name(z, "oryginal", ext)
    return StreamingResponse(body(), media_type="application/octet-stream",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/{jid}/live/{name}")
def live_file(jid: int, name: str, u: Uzytkownik = Depends(current_user), db: Session = Depends(get_db)):
    _own_job(db, u, jid)
    if not re.fullmatch(r"(index\.m3u8|seg\d{5}\.ts)", name):
        raise HTTPException(404)
    p = get_settings().live_dir / str(jid) / name
    if not p.exists():
        raise HTTPException(404)
    media = "application/vnd.apple.mpegurl" if name.endswith(".m3u8") else "video/mp2t"
    return FileResponse(p, media_type=media, headers={"Cache-Control": "no-store"})
