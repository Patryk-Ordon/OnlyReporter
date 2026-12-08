import shutil
import uuid

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db, now_epoch
from ..deps import current_user
from ..models import Uzytkownik, WzorzecReportera

router = APIRouter(prefix="/api/reporterzy", tags=["reporterzy"])


def out(w: WzorzecReportera) -> dict:
    return {"id": w.id_wzorca, "nazwa": w.nazwa_reportera, "liczba_zdjec": w.liczba_zdjec, "utworzono": w.utworzono}


@router.get("")
def list_reporters(u: Uzytkownik = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(WzorzecReportera).where(WzorzecReportera.id_uzytkownika == u.id_uzytkownika)
                      .order_by(WzorzecReportera.nazwa_reportera))
    return [out(w) for w in rows]


@router.post("")
async def create_reporter(
    nazwa: str = Form(min_length=1, max_length=100),
    zdjecia: list[UploadFile] = File(...),
    u: Uzytkownik = Depends(current_user),
    db: Session = Depends(get_db),
):
    from worker.faces import reference_embedding

    if not 1 <= len(zdjecia) <= 20:
        raise HTTPException(400, "Dodaj od 1 do 20 zdjęć.")
    folder = get_settings().reporters_dir / uuid.uuid4().hex
    folder.mkdir(parents=True)
    images = []
    try:
        for i, f in enumerate(zdjecia):
            raw = await f.read()
            if len(raw) > 20 * 1024 * 1024:
                raise HTTPException(400, f"Zdjęcie {f.filename} jest większe niż 20 MB.")
            img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                raise HTTPException(400, f"Plik {f.filename} nie jest obsługiwanym obrazem (JPG, PNG, WEBP).")
            cv2.imwrite(str(folder / f"{i}.jpg"), img)
            images.append(img)
        vec, used = reference_embedding(images)
        if not used:
            raise HTTPException(400, "Na żadnym zdjęciu nie znaleziono twarzy. Użyj wyraźnych zdjęć portretowych.")
    except HTTPException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    w = WzorzecReportera(id_uzytkownika=u.id_uzytkownika, nazwa_reportera=nazwa.strip(), wektor_cech_twarzy=vec,
                         sciezka_zdjec_ref=str(folder), liczba_zdjec=used, utworzono=now_epoch())
    db.add(w)
    db.commit()
    res = out(w)
    res["odrzucone_zdjecia"] = len(images) - used
    return res


@router.delete("/{wid}")
def delete_reporter(wid: int, u: Uzytkownik = Depends(current_user), db: Session = Depends(get_db)):
    w = db.get(WzorzecReportera, wid)
    if not w or w.id_uzytkownika != u.id_uzytkownika:
        raise HTTPException(404, "Nie znaleziono wzorca.")
    shutil.rmtree(w.sciezka_zdjec_ref, ignore_errors=True)
    db.delete(w)
    db.commit()
    return {"ok": True}
