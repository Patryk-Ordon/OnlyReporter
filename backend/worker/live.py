"""Strumień RTSP na żywo. ffmpeg tnie wejście na fragmenty po LIVE_CHUNK_SEC sekund, każdy fragment
przechodzi przez ten sam potok co plik (ASR widzi całą wypowiedź z fragmentu), a wynik trafia do
playlisty HLS odtwarzanej w przeglądarce. Opóźnienie = długość fragmentu + czas przetwarzania."""
import logging
import shutil
import subprocess
import time
from pathlib import Path

from app.config import get_settings
from app.db import SessionLocal, now_epoch
from app.media import MediaError, probe, validate_resolution
from app.models import PlikWynikowy, Statystyka, Zadanie, log
from app.queue import stop_requested
from app.security import StreamEncryptor

from .pipeline import process_media
from .runner import fail, options_for

L = logging.getLogger("live")
HLS_WINDOW = 12


def _write_playlist(d: Path, segs: list[tuple[str, float]], first_seq: int, ended: bool) -> None:
    window = segs[-HLS_WINDOW:]
    seq = first_seq + len(segs) - len(window)
    target = int(max([x for _, x in window] or [5]) + 1)
    lines = ["#EXTM3U", "#EXT-X-VERSION:3", f"#EXT-X-TARGETDURATION:{target}", f"#EXT-X-MEDIA-SEQUENCE:{seq}"]
    for name, dur in window:
        lines += [f"#EXTINF:{dur:.3f},", name]
    if ended:
        lines.append("#EXT-X-ENDLIST")
    tmp = d / "index.m3u8.tmp"
    tmp.write_text("\n".join(lines) + "\n")
    tmp.replace(d / "index.m3u8")


def run_live_job(jid: int, charge) -> None:
    s = get_settings()
    with SessionLocal() as db:
        z = db.get(Zadanie, jid)
        opt = options_for(db, z)
        uri, uid, retention = z.zrodlo_uri, z.id_uzytkownika, z.retencja_sek
        z.status, z.start_epoch = "przetwarzanie", now_epoch()
        log(db, "start", "Strumień RTSP", id_zadania=jid, id_uzytkownika=uid)
        db.commit()

    try:
        p = probe(uri, timeout=20)
        if p.has_video:
            validate_resolution(p)
    except MediaError as e:
        return fail(jid, f"Nie można odczytać strumienia: {e}")

    live = s.live_dir / str(jid)
    raw = live / "raw"
    work = live / "work"
    shutil.rmtree(live, ignore_errors=True)
    raw.mkdir(parents=True)
    work.mkdir()
    with SessionLocal() as db:
        z = db.get(Zadanie, jid)
        z.rozdzielczosc = p.resolution
        db.commit()

    cap = subprocess.Popen(
        ["ffmpeg", "-nostdin", "-v", "error", "-rtsp_transport", "tcp", "-i", uri, "-map", "0:v:0?", "-map", "0:a:0?",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18",
         "-force_key_frames", f"expr:gte(t,n_forced*{s.live_chunk_sec})", "-c:a", "aac", "-f", "segment", "-segment_time", str(s.live_chunk_sec),
         "-reset_timestamps", "1", str(raw / "c%05d.ts")])

    enc_path = s.originals_dir / f"zadanie-{jid}.aes"
    enc = StreamEncryptor(enc_path)
    final_list = work / "concat.txt"
    segs: list[tuple[str, float]] = []
    offset = 0.0
    totals = dict(frames=0, vsec=0.0, faces=0, texts=0, words=0, bytes=0)
    i = 0
    reason = "Strumień zakończony."
    t_start = time.time()
    try:
        while True:
            chunk, nxt = raw / f"c{i:05d}.ts", raw / f"c{i + 1:05d}.ts"
            ended = cap.poll() is not None
            if stop_requested(jid):
                reason = "Zatrzymano przez operatora."
                break
            if not (nxt.exists() or (ended and chunk.exists())):
                if ended:
                    break
                time.sleep(0.2)
                continue
            t0 = time.time()
            res = process_media(chunk, work, f"p{i:05d}", opt, container="ts")
            seg_name = f"seg{i:05d}.ts"
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(res.output), "-c", "copy",
                            "-output_ts_offset", f"{offset:.3f}", "-f", "mpegts", str(live / seg_name)], check=True)
            offset += res.duration
            segs.append((seg_name, res.duration))
            _write_playlist(live, segs, 0, False)
            with open(chunk, "rb") as f:
                while b := f.read(4 << 20):
                    enc.write(b)
            totals["bytes"] += chunk.stat().st_size
            for k, v in (("frames", res.frames), ("vsec", res.video_seconds), ("faces", res.faces),
                         ("texts", res.texts), ("words", res.words_cut)):
                totals[k] += v
            with open(final_list, "a") as f:
                f.write(f"file '{res.output.name}'\n")
            chunk.unlink(missing_ok=True)
            if charge(uid, time.time() - t0):
                reason = "Zatrzymano: wykorzystano dzienny limit pracy."
                with SessionLocal() as db:
                    log(db, "limit_24h", "Przerwano strumień po wyczerpaniu limitu", id_zadania=jid,
                        id_uzytkownika=uid)
                    db.commit()
                break
            lag = time.time() - t_start - offset
            with SessionLocal() as db:
                z = db.get(Zadanie, jid)
                z.komunikat = f"Na żywo. Opóźnienie około {max(float(s.live_chunk_sec), lag):.0f} s."
                db.commit()
            i += 1
    except Exception as e:  # noqa: BLE001
        reason = f"Błąd strumienia: {e}"
        L.exception("live %s", jid)
    finally:
        cap.terminate()
        try:
            cap.wait(5)
        except subprocess.TimeoutExpired:
            cap.kill()
        enc.close()
        _write_playlist(live, segs, 0, True)

    if not segs:
        enc_path.unlink(missing_ok=True)
        shutil.rmtree(live, ignore_errors=True)
        return fail(jid, reason if "Błąd" in reason else "Nie odebrano żadnego fragmentu strumienia.")

    out = s.outputs_dir / f"zadanie-{jid}.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(final_list),
                    "-c", "copy", "-bsf:a", "aac_adtstoasc", "-movflags", "+faststart", str(out)], check=False)
    if not out.exists():
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i",
                        str(final_list), "-c", "copy", "-movflags", "+faststart", str(out)], check=True)
    shutil.rmtree(work, ignore_errors=True)
    shutil.rmtree(raw, ignore_errors=True)
    end = now_epoch()
    with SessionLocal() as db:
        z = db.get(Zadanie, jid)
        db.add(PlikWynikowy(id_zadania=jid, sciezka_zanonimizowana=str(out), sciezka_oryginal_aes256=str(enc_path),
                            iv_szyfrowania=enc.iv, rozmiar_bajt=out.stat().st_size, czas_trwania_sek=int(offset),
                            wygasa_epoch=end + retention))
        fps = totals["frames"] / totals["vsec"] if totals["vsec"] else 0
        db.add(Statystyka(id_zadania=jid, wyciete_slowa=totals["words"], srednia_wydajnosc_fps=round(fps, 2),
                          przetworzone_dane_gb=round(totals["bytes"] / 1024 ** 3, 4),
                          zamaskowane_twarze=totals["faces"], zamaskowane_teksty=totals["texts"],
                          zarejestrowano_epoch=end))
        z.status, z.postep, z.koniec_epoch, z.komunikat = "zakonczone", 100, end, reason
        z.format_wejsciowy = "MP4"
        log(db, "koniec", reason, id_zadania=jid, id_uzytkownika=uid)
        db.commit()
