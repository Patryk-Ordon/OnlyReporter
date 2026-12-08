from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    login: str = Field(min_length=1, max_length=64)
    haslo: str = Field(min_length=1, max_length=256)


class CodeIn(BaseModel):
    token: str
    kod: str = Field(min_length=6, max_length=8)


class RtspIn(BaseModel):
    zrodlo_uri: str = Field(max_length=512)
    maskuj_twarze: bool = False
    anonimizuj_glos: bool = False
    maskuj_tekst_tablice: bool = False
    retencja_sek: int
    id_wzorca_reportera: int | None = None


class UserCreate(BaseModel):
    login: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    haslo: str = Field(min_length=10, max_length=256)
    rola: str = Field(pattern="^(operator|administrator)$")
    dzienny_limit_sek: int = Field(ge=60, le=86400)


class UserUpdate(BaseModel):
    rola: str | None = Field(default=None, pattern="^(operator|administrator)$")
    dzienny_limit_sek: int | None = Field(default=None, ge=60, le=86400)
    aktywny: bool | None = None
    haslo: str | None = Field(default=None, min_length=10, max_length=256)
    resetuj_2fa: bool = False
    resetuj_licznik: bool = False


class PasswordChange(BaseModel):
    stare_haslo: str
    nowe_haslo: str = Field(min_length=10, max_length=256)
