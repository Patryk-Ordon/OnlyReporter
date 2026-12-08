"""Główny potok anonimizacji pliku: audio (ASR + wycięcia + zmiana głosu), wideo (twarze, tekst, tablice)
i złożenie wyniku. Ten sam potok obsługuje fragmenty strumienia RTSP."""
import queue
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from app.media import probe

from .audio import process_audio
from .faces import FaceEngine
from .text import TextEngine
from .tracker import Tracker

FACE_EVERY = 2   # detekcja twarzy co 2 klatki, pomiędzy nimi tracker
TEXT_EVERY = 5   # detekcja tekstu i tablic co 5 klatek
FACE_MAX_AGE = 12
TEXT_MAX_AGE = 15
DELAY = max(FACE_EVERY, TEXT_EVERY)  # tyle klatek czeka w buforze, by nowo wykryty obiekt zamaskować wstecz


class Stopped(Exception):
    pass


@dataclass
class Options:
    faces: bool
    voice: bool
    text: bool
    reporter: np.ndarray | None = None


@dataclass
class Result:
    output: Path
    duration: float
    frames: int = 0
    video_seconds: float = 0.0
    faces: int = 0
    texts: int = 0
    words_cut: int = 0
    extra: dict = field(default_factory=dict)

    @property
    def fps(self) -> float:
        return self.frames / self.video_seconds if self.video_seconds > 0 else 0.0


def pixelate(frame: np.ndarray, box, grow: float, blocks: int = 7) -> None:
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = box
    bw, bh = x2 - x1, y2 - y1
    x1, x2 = int(max(0, x1 - bw * grow)), int(min(w, x2 + bw * grow))
    y1, y2 = int(max(0, y1 - bh * grow)), int(min(h, y2 + bh * grow))
    if x2 - x1 < 2 or y2 - y1 < 2:
        return
    roi = frame[y1:y2, x1:x2]
    nx = max(1, min(blocks, x2 - x1))
    ny = max(1, round(nx * (y2 - y1) / (x2 - x1)))
    small = cv2.resize(roi, (nx, ny), interpolation=cv2.INTER_AREA)
    frame[y1:y2, x1:x2] = cv2.resize(small, (x2 - x1, y2 - y1), interpolation=cv2.INTER_NEAREST)


def _ff(*args: str) -> list[str]:
    return ["ffmpeg", "-nostdin", "-v", "error", "-y", *args]


def process_video(src: Path, dst: Path, w: int, h: int, fps: float, total: int, opt: Options,
                  progress, should_stop) -> tuple[int, float, int, int]:
    faces_eng = FaceEngine.get() if opt.faces else None
    text_eng = TextEngine.get() if opt.text else None
    ft, tt = Tracker(FACE_MAX_AGE), Tracker(TEXT_MAX_AGE)

    dec = subprocess.Popen(_ff("-i", str(src), "-map", "0:v:0", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"),
                           stdout=subprocess.PIPE, bufsize=w * h * 3 * 2)
    enc = subprocess.Popen(_ff("-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", f"{fps:.5f}",
                               "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                               "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dst)),
                           stdin=subprocess.PIPE)
    out_q: queue.Queue = queue.Queue(maxsize=8)
    writer_err: list[BaseException] = []

    def writer():
        try:
            while (item := out_q.get()) is not None:
                enc.stdin.write(item)
        except BaseException as e:  # noqa: BLE001
            writer_err.append(e)
            while out_q.get() is not None:
                pass

    wt = threading.Thread(target=writer, daemon=True)
    wt.start()

    buf: deque = deque()  # [klatka, lista_prostokątów]

    def flush_one():
        frame, boxes = buf.popleft()
        for kind, b in boxes:
            pixelate(frame, b, 0.2 if kind == "f" else 0.08)
        out_q.put(frame.tobytes())

    size = w * h * 3
    idx, t0, last_report = 0, time.time(), 0.0
    try:
        while True:
            raw = dec.stdout.read(size)
            if len(raw) < size:
                break
            frame = np.frombuffer(raw, np.uint8).reshape(h, w, 3).copy()
            if faces_eng and idx % FACE_EVERY == 0:
                dets = faces_eng.detect(frame)
                boxes = [(f[0], f[1], f[0] + f[2], f[1] + f[3]) for f in dets]
                born, matched = ft.update(idx, boxes)
                if opt.reporter is not None:
                    for t, di in matched:
                        if len(t.sims) < 3 or t.hits % 10 == 0:
                            t.sims.append(float(np.dot(faces_eng.embed(frame, dets[di]), opt.reporter)))
                for t in born:
                    if not t.is_reporter:
                        for _, bl in buf:
                            bl.append(("f", t.box.copy()))
            if text_eng and idx % TEXT_EVERY == 0:
                dets = text_eng.detect_text(frame) + text_eng.detect_plates(frame)
                born, _ = tt.update(idx, dets)
                for t in born:
                    for _, bl in buf:
                        bl.append(("t", t.box.copy()))
            boxes = [("f", b) for b in ft.boxes(idx, skip_reporter=True)] + [("t", b) for b in tt.boxes(idx)]
            buf.append((frame, boxes))
            if len(buf) > DELAY:
                flush_one()
            idx += 1
            if writer_err:
                raise RuntimeError("Błąd kodera wideo") from writer_err[0]
            now = time.time()
            if now - last_report > 1.0:
                last_report = now
                if should_stop():
                    raise Stopped()
                if total:
                    progress(min(0.999, idx / total))
        while buf:
            flush_one()
    finally:
        out_q.put(None)
        wt.join()
        try:
            enc.stdin.close()
        except BrokenPipeError:
            pass
        dec.stdout.close()
        dec.kill()
        dec.wait()
        enc.wait()
    elapsed = time.time() - t0
    if enc.returncode != 0 or writer_err:
        raise RuntimeError("Kodowanie wideo nie powiodło się.")
    if idx == 0:
        raise RuntimeError("Nie udało się zdekodować żadnej klatki wideo.")
    return idx, elapsed, ft.total, tt.total


def process_media(src: Path, workdir: Path, stem: str, opt: Options, progress=lambda p: None,
                  should_stop=lambda: False, container: str | None = None) -> Result:
    workdir.mkdir(parents=True, exist_ok=True)
    p = probe(src)
    video_work = p.has_video and (opt.faces or opt.text)
    voice_work = opt.voice and p.has_audio

    if not p.has_video:
        out = workdir / f"{stem}.mp3"
        info = process_audio(src, out, True, ["-c:a", "libmp3lame", "-q:a", "2"]) if voice_work else {}
        if not voice_work:
            subprocess.run(_ff("-i", str(src), "-vn", "-c:a", "copy", str(out)), check=True)
        progress(1.0)
        return Result(out, p.duration, words_cut=info.get("wyciete_slowa", 0), extra=info)

    res = Result(workdir / f"{stem}.{container or 'mp4'}", p.duration)
    tmp_a = workdir / f"{stem}.a.m4a"
    tmp_v = workdir / f"{stem}.v.mp4"
    try:
        # Audio (ASR) i wideo liczą się równolegle: ffmpeg, ONNX i CTranslate2 zwalniają GIL.
        audio_box: dict = {}

        def audio_job():
            try:
                audio_box["info"] = process_audio(src, tmp_a, True, ["-c:a", "aac", "-b:a", "160k"])
            except BaseException as e:  # noqa: BLE001
                audio_box["err"] = e

        at = threading.Thread(target=audio_job, daemon=True)
        if voice_work:
            at.start()
        if video_work:
            frames, secs, nf, nt = process_video(
                src, tmp_v, p.width, p.height, p.fps or 25.0, p.frames, opt,
                lambda x: progress(0.97 * x), should_stop)
            res.frames, res.video_seconds, res.faces, res.texts = frames, secs, nf, nt
        if voice_work:
            at.join()
            if "err" in audio_box:
                raise audio_box["err"]
            res.words_cut, res.extra = audio_box["info"]["wyciete_slowa"], audio_box["info"]
        if should_stop():
            raise Stopped()
        v_in = tmp_v if video_work else src
        cmd = ["-i", str(v_in)]
        if voice_work:
            cmd += ["-i", str(tmp_a), "-map", "0:v:0", "-map", "1:a:0", "-c", "copy"]
        else:
            cmd += ["-i", str(src), "-map", "0:v:0", "-map", "1:a:0?", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]
        if container != "ts":
            cmd += ["-movflags", "+faststart"]
        subprocess.run(_ff(*cmd, str(res.output)), check=True)
    finally:
        tmp_a.unlink(missing_ok=True)
        tmp_v.unlink(missing_ok=True)
    progress(1.0)
    return res
