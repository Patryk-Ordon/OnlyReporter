from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from .config import get_settings
from .db import SessionLocal, init_db
from .limits import next_midnight_epoch
from .models import Uzytkownik
from .routers import admin, auth, jobs, reporters, stats
from .security import _key_material, hash_password

app = FastAPI(title="OnlyReporter API", docs_url="/api/docs", openapi_url="/api/openapi.json")
for r in (auth, jobs, reporters, stats, admin):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.on_event("startup")
def startup():
    s = get_settings()
    _key_material()  # zatrzymaj start, jeśli brakuje poprawnego klucza
    init_db()
    with SessionLocal() as db:
        if not db.scalar(select(Uzytkownik).limit(1)):
            if not s.admin_password:
                raise RuntimeError("Pusta baza: ustaw ADMIN_PASSWORD, aby utworzyć pierwsze konto administratora.")
            db.add(Uzytkownik(login=s.admin_login, haslo_hash=hash_password(s.admin_password), rola="administrator",
                              dzienny_limit_sek=s.default_daily_limit_sec, data_resetu_limitu=next_midnight_epoch()))
            db.commit()


# Zbudowany frontend (jeśli istnieje) serwowany z tego samego procesu: jeden port, ta sama domena dla ciasteczka.
_dist = Path(__file__).resolve().parent.parent / "static"
if _dist.exists():
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = _dist / path
        if path and f.is_file() and f.resolve().is_relative_to(_dist):
            return FileResponse(f)
        return FileResponse(_dist / "index.html")
