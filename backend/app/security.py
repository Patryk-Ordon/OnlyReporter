import base64
import hashlib
import hmac
import io
import os
import time
from pathlib import Path

import jwt
import pyotp
import qrcode
import qrcode.image.svg
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .config import get_settings

_ph = PasswordHasher()


def hash_password(p: str) -> str:
    return _ph.hash(p)


def verify_password(h: str, p: str) -> bool:
    try:
        return _ph.verify(h, p)
    except (VerifyMismatchError, Exception):
        return False


def _key_material() -> bytes:
    s = get_settings()
    if not s.master_key:
        raise RuntimeError("Brak MASTER_KEY w konfiguracji (32 bajty w base64).")
    k = base64.b64decode(s.master_key)
    if len(k) != 32:
        raise RuntimeError("MASTER_KEY musi mieć dokładnie 32 bajty (AES-256).")
    return k


def _derive(label: bytes) -> bytes:
    return hmac.new(_key_material(), label, hashlib.sha256).digest()


def jwt_secret() -> str:
    s = get_settings()
    return s.jwt_secret or base64.b64encode(_derive(b"jwt")).decode()


def make_token(payload: dict, minutes: int) -> str:
    data = dict(payload)
    data["exp"] = int(time.time()) + minutes * 60
    return jwt.encode(data, jwt_secret(), algorithm="HS256")


def read_token(token: str, purpose: str) -> dict | None:
    try:
        data = jwt.decode(token, jwt_secret(), algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    return data if data.get("p") == purpose else None


def new_totp_secret() -> str:
    return pyotp.random_base32()


def totp_ok(secret: str, code: str) -> bool:
    code = (code or "").replace(" ", "")
    return bool(secret) and pyotp.TOTP(secret).verify(code, valid_window=1)


def totp_qr_svg(secret: str, login: str) -> str:
    uri = pyotp.TOTP(secret).provisioning_uri(name=login, issuer_name="OnlyReporter")
    img = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=8)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode()


# ---- AES-256 dla oryginałów ----
# AES-256-CTR + HMAC-SHA256 (encrypt-then-MAC), przetwarzane strumieniowo, bo
# oryginały 4K potrafią mieć kilka GB. Format pliku: zaszyfrowane dane || tag (32 B).
CHUNK = 4 * 1024 * 1024


def _file_keys() -> tuple[bytes, bytes]:
    return _derive(b"aes-enc"), _derive(b"aes-mac")


class StreamEncryptor:
    def __init__(self, dst: Path, iv: bytes | None = None):
        self.iv = iv or os.urandom(16)
        enc_key, mac_key = _file_keys()
        self._enc = Cipher(algorithms.AES(enc_key), modes.CTR(self.iv)).encryptor()
        self._mac = hmac.new(mac_key, self.iv, hashlib.sha256)
        self._f = open(dst, "wb")

    def write(self, data: bytes) -> None:
        ct = self._enc.update(data)
        self._mac.update(ct)
        self._f.write(ct)

    def close(self) -> None:
        ct = self._enc.finalize()
        if ct:
            self._mac.update(ct)
            self._f.write(ct)
        self._f.write(self._mac.digest())
        self._f.close()


def encrypt_file(src: Path, dst: Path) -> bytes:
    enc = StreamEncryptor(dst)
    with open(src, "rb") as f:
        while chunk := f.read(CHUNK):
            enc.write(chunk)
    enc.close()
    return enc.iv


def decrypt_stream(src: Path, iv: bytes):
    """Generator odszyfrowanych bloków. Najpierw weryfikuje HMAC całego pliku."""
    enc_key, mac_key = _file_keys()
    size = src.stat().st_size - 32
    mac = hmac.new(mac_key, iv, hashlib.sha256)
    with open(src, "rb") as f:
        left = size
        while left > 0:
            chunk = f.read(min(CHUNK, left))
            mac.update(chunk)
            left -= len(chunk)
        tag = f.read(32)
    if not hmac.compare_digest(tag, mac.digest()):
        raise ValueError("Plik zaszyfrowany został zmodyfikowany (niepoprawny HMAC).")
    dec = Cipher(algorithms.AES(enc_key), modes.CTR(iv)).decryptor()
    with open(src, "rb") as f:
        left = size
        while left > 0:
            chunk = f.read(min(CHUNK, left))
            left -= len(chunk)
            yield dec.update(chunk)
    tail = dec.finalize()
    if tail:
        yield tail
