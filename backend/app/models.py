"""Schemat bazy zgodny z rozdziałem 4 dokumentacji (z drobnymi rozszerzeniami opisanymi w docs/ZMIANY.md)."""
from sqlalchemy import JSON, BigInteger, Enum, ForeignKey, Integer, LargeBinary, Numeric, String, Text
from sqlalchemy.dialects.mysql import TINYINT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

Bool = TINYINT(1)


class Uzytkownik(Base):
    __tablename__ = "uzytkownicy"
    id_uzytkownika: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    login: Mapped[str] = mapped_column(String(64), unique=True)
    haslo_hash: Mapped[str] = mapped_column(String(255))
    sekret_2fa: Mapped[str | None] = mapped_column(String(64), nullable=True)
    aktywne_2fa: Mapped[int] = mapped_column(Bool, default=0)
    rola: Mapped[str] = mapped_column(Enum("operator", "administrator"), default="operator")
    dzienny_limit_sek: Mapped[int] = mapped_column(Integer)
    wykorzystany_czas_dzis_sek: Mapped[int] = mapped_column(Integer, default=0)
    data_resetu_limitu: Mapped[int] = mapped_column(BigInteger, default=0)
    aktywny: Mapped[int] = mapped_column(Bool, default=1)


class WzorzecReportera(Base):
    __tablename__ = "wzorce_reporterow"
    id_wzorca: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_uzytkownika: Mapped[int] = mapped_column(ForeignKey("uzytkownicy.id_uzytkownika", ondelete="CASCADE"))
    nazwa_reportera: Mapped[str] = mapped_column(String(100))
    wektor_cech_twarzy: Mapped[list] = mapped_column(JSON)
    sciezka_zdjec_ref: Mapped[str] = mapped_column(String(255))
    liczba_zdjec: Mapped[int] = mapped_column(Integer, default=0)
    utworzono: Mapped[int] = mapped_column(BigInteger)


class Zadanie(Base):
    __tablename__ = "zadania_anonimizacji"
    id_zadania: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_uzytkownika: Mapped[int] = mapped_column(ForeignKey("uzytkownicy.id_uzytkownika", ondelete="CASCADE"))
    id_wzorca_reportera: Mapped[int | None] = mapped_column(
        ForeignKey("wzorce_reporterow.id_wzorca", ondelete="SET NULL"), nullable=True
    )
    typ_zrodla: Mapped[str] = mapped_column(Enum("plik", "rtsp"))
    zrodlo_uri: Mapped[str] = mapped_column(String(512))
    nazwa_pliku: Mapped[str | None] = mapped_column(String(255), nullable=True)
    format_wejsciowy: Mapped[str | None] = mapped_column(Enum("MP4", "MOV", "MP3"), nullable=True)
    rozdzielczosc: Mapped[str | None] = mapped_column(String(16), nullable=True)
    maskuj_twarze: Mapped[int] = mapped_column(Bool, default=0)
    anonimizuj_glos: Mapped[int] = mapped_column(Bool, default=0)
    maskuj_tekst_tablice: Mapped[int] = mapped_column(Bool, default=0)
    retencja_sek: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(
        Enum("oczekuje", "przetwarzanie", "zakonczone", "blad"), default="oczekuje"
    )
    postep: Mapped[int] = mapped_column(Integer, default=0)
    komunikat: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_epoch: Mapped[int] = mapped_column(BigInteger, default=0)
    koniec_epoch: Mapped[int] = mapped_column(BigInteger, default=0)
    utworzono: Mapped[int] = mapped_column(BigInteger, default=0)

    pliki: Mapped[list["PlikWynikowy"]] = relationship(back_populates="zadanie", cascade="all, delete-orphan")
    statystyki: Mapped[list["Statystyka"]] = relationship(back_populates="zadanie", cascade="all, delete-orphan")


class PlikWynikowy(Base):
    __tablename__ = "pliki_wynikowe"
    id_pliku: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_zadania: Mapped[int] = mapped_column(ForeignKey("zadania_anonimizacji.id_zadania", ondelete="CASCADE"))
    sciezka_zanonimizowana: Mapped[str] = mapped_column(String(512))
    sciezka_oryginal_aes256: Mapped[str] = mapped_column(String(512))
    iv_szyfrowania: Mapped[bytes] = mapped_column(LargeBinary(16))
    rozmiar_bajt: Mapped[int] = mapped_column(BigInteger, default=0)
    czas_trwania_sek: Mapped[int] = mapped_column(Integer, default=0)
    wygasa_epoch: Mapped[int] = mapped_column(BigInteger)
    usuniety: Mapped[int] = mapped_column(Bool, default=0)

    zadanie: Mapped[Zadanie] = relationship(back_populates="pliki")


class Statystyka(Base):
    __tablename__ = "statystyki_przetwarzania"
    id_statystyki: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_zadania: Mapped[int] = mapped_column(ForeignKey("zadania_anonimizacji.id_zadania", ondelete="CASCADE"))
    wyciete_slowa: Mapped[int] = mapped_column(Integer, default=0)
    srednia_wydajnosc_fps: Mapped[float] = mapped_column(Numeric(6, 2), default=0)
    przetworzone_dane_gb: Mapped[float] = mapped_column(Numeric(10, 4), default=0)
    zamaskowane_twarze: Mapped[int] = mapped_column(Integer, default=0)
    zamaskowane_teksty: Mapped[int] = mapped_column(Integer, default=0)
    zarejestrowano_epoch: Mapped[int] = mapped_column(BigInteger)

    zadanie: Mapped[Zadanie] = relationship(back_populates="statystyki")


class LogAudytu(Base):
    __tablename__ = "logi_retencji_i_audytu"
    id_logu: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_zadania: Mapped[int | None] = mapped_column(Integer, nullable=True)
    id_uzytkownika: Mapped[int | None] = mapped_column(Integer, nullable=True)
    typ_zdarzenia: Mapped[str] = mapped_column(
        Enum("start", "koniec", "usuniecie_ttl", "limit_24h", "logowanie", "blad")
    )
    szczegoly: Mapped[str] = mapped_column(String(255), default="")
    zdarzenie_epoch: Mapped[int] = mapped_column(BigInteger)


def log(db, typ: str, szczegoly: str = "", id_zadania: int | None = None, id_uzytkownika: int | None = None):
    from .db import now_epoch

    db.add(
        LogAudytu(
            typ_zdarzenia=typ,
            szczegoly=szczegoly[:255],
            id_zadania=id_zadania,
            id_uzytkownika=id_uzytkownika,
            zdarzenie_epoch=now_epoch(),
        )
    )
