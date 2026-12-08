import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

ALLOWED_CONTAINERS = {"mp4": "MP4", "mov": "MOV", "mp3": "MP3"}
ALLOWED_VCODECS = {"h264", "hevc"}


@dataclass
class Probe:
    duration: float
    width: int = 0
    height: int = 0
    fps: float = 0.0
    vcodec: str | None = None
    has_audio: bool = False
    frames: int = 0

    @property
    def has_video(self) -> bool:
        return self.vcodec is not None

    @property
    def resolution(self) -> str | None:
        return f"{self.width}x{self.height}" if self.has_video else None


class MediaError(ValueError):
    pass


def probe(path: str | Path, timeout: int = 30) -> Probe:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", *(["-rtsp_transport", "tcp"] if str(path).startswith("rtsp") else []),
             "-print_format", "json", "-show_streams", "-show_format", str(path)],
            capture_output=True, text=True, timeout=timeout, check=True,
        ).stdout
    except subprocess.CalledProcessError as e:
        raise MediaError("Nie udało się odczytać pliku multimedialnego.") from e
    except subprocess.TimeoutExpired as e:
        raise MediaError("Źródło nie odpowiada.") from e
    data = json.loads(out)
    p = Probe(duration=float(data.get("format", {}).get("duration") or 0))
    for s in data.get("streams", []):
        if s.get("codec_type") == "video" and p.vcodec is None and s.get("disposition", {}).get("attached_pic") != 1:
            p.vcodec = s.get("codec_name")
            p.width, p.height = int(s.get("width", 0)), int(s.get("height", 0))
            rot = s.get("tags", {}).get("rotate") or next(
                (d.get("rotation") for d in s.get("side_data_list", []) if "rotation" in d), 0)
            if abs(int(float(rot or 0))) in (90, 270):  # ffmpeg obraca klatki automatycznie przy dekodowaniu
                p.width, p.height = p.height, p.width
            num, _, den = (s.get("avg_frame_rate") or s.get("r_frame_rate") or "0/1").partition("/")
            p.fps = float(num) / float(den or 1) if float(den or 1) else 0.0
            p.frames = int(s.get("nb_frames") or 0)
        elif s.get("codec_type") == "audio":
            p.has_audio = True
    if p.has_video and not p.frames and p.fps:
        p.frames = int(p.fps * p.duration)
    return p


def validate_resolution(p: Probe) -> None:
    short, long = sorted((p.width, p.height))
    if short < 720 or long > 3840 or short > 2160:
        raise MediaError(
            f"Rozdzielczość {p.width}x{p.height} jest poza obsługiwanym zakresem 720p do 4K (3840x2160)."
        )


def validate_file(path: Path, ext: str, max_duration: int) -> Probe:
    p = probe(path)
    fmt = ALLOWED_CONTAINERS.get(ext)
    if not fmt:
        raise MediaError("Obsługiwane formaty: MP4, MOV, MP3.")
    if p.duration <= 0:
        raise MediaError("Nie udało się ustalić czasu trwania nagrania.")
    if p.duration > max_duration:
        raise MediaError(f"Nagranie trwa {int(p.duration)} s. Maksimum to {max_duration // 60} minut.")
    if fmt == "MP3":
        if not p.has_audio:
            raise MediaError("Plik MP3 nie zawiera ścieżki audio.")
    else:
        if not p.has_video:
            raise MediaError("Plik nie zawiera ścieżki wideo.")
        if p.vcodec not in ALLOWED_VCODECS:
            raise MediaError(f"Kodek {p.vcodec} nie jest obsługiwany. Dozwolone: H.264, H.265.")
        validate_resolution(p)
    return p
