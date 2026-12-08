import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import Hls from "hls.js";
import { api, type Job } from "../api";
import { useAuth } from "../auth";
import { bytes, dateTime, duration, num, scope, STATUS } from "../format";
import { usePoll } from "../usePoll";

const active = (j: Job | null) => !j || j.status === "oczekuje" || j.status === "przetwarzanie";

function LivePlayer({ id }: { id: number }) {
  const ref = useRef<HTMLVideoElement>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const video = ref.current!;
    const src = `/api/zadania/${id}/live/index.m3u8`;
    let hls: Hls | null = null;
    let retry: number | undefined;
    const start = () => {
      if (Hls.isSupported()) {
        hls = new Hls({ liveSyncDurationCount: 2, xhrSetup: (x) => { x.withCredentials = true; } });
        hls.on(Hls.Events.MANIFEST_PARSED, () => { setReady(true); video.play().catch(() => undefined); });
        hls.on(Hls.Events.ERROR, (_, d) => {
          if (d.fatal) { hls?.destroy(); retry = window.setTimeout(start, 2000); }
        });
        hls.loadSource(src);
        hls.attachMedia(video);
      } else if (video.canPlayType("application/vnd.apple.mpegurl")) {
        video.src = src;
        setReady(true);
      }
    };
    start();
    return () => { window.clearTimeout(retry); hls?.destroy(); };
  }, [id]);

  return (
    <>
      <video ref={ref} controls muted playsInline aria-label="Podgląd zanonimizowanego strumienia" />
      {!ready && <p className="hint" role="status">Czekam na pierwszy przetworzony fragment strumienia.</p>}
    </>
  );
}

export default function JobDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const { refresh } = useAuth();
  const load = useCallback(() => api<Job>(`/zadania/${id}`), [id]);
  const { data: job, error, reload } = usePoll(load, 1500, active);
  const [actionError, setActionError] = useState("");
  const prevStatus = useRef<string | null>(null);
  const [now, setNow] = useState(() => Date.now() / 1000);

  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => window.clearInterval(t);
  }, []);

  // Krótka retencja: pobierz od razu po zakończeniu, zanim demon usunie plik.
  useEffect(() => {
    if (!job) return;
    if (prevStatus.current && prevStatus.current !== "zakonczone" && job.status === "zakonczone") {
      refresh();
      if (job.retencja_sek < 60 && job.plik?.dostepny) window.location.assign(`/api/zadania/${job.id}/wynik`);
    }
    prevStatus.current = job.status;
  }, [job, refresh]);

  if (error && !job) return <div className="alert error" role="alert">{error}</div>;
  if (!job) return <p role="status">Ładowanie zadania</p>;

  const available = !!job.plik?.dostepny && job.plik.wygasa_epoch > now;
  const isAudio = job.plik?.rozszerzenie === "mp3";

  async function stop() {
    setActionError("");
    try { await api(`/zadania/${job!.id}/zatrzymaj`, { method: "POST" }); reload(); }
    catch (e) { setActionError((e as Error).message); }
  }

  async function remove() {
    if (!window.confirm("Usunąć zadanie razem z plikiem wynikowym i zaszyfrowanym oryginałem?")) return;
    setActionError("");
    try { await api(`/zadania/${job!.id}`, { method: "DELETE" }); nav("/"); }
    catch (e) { setActionError((e as Error).message); }
  }

  return (
    <>
      <p><Link to="/">Wszystkie zadania</Link></p>
      <div className="page-head">
        <h1 style={{ wordBreak: "break-all" }}>{job.nazwa}</h1>
        <div className="btn-row">
          {active(job) && <button className="btn secondary" type="button" onClick={stop}>Zatrzymaj</button>}
          {!active(job) && <button className="btn danger" type="button" onClick={remove}>Usuń zadanie</button>}
        </div>
      </div>
      {actionError && <div className="alert error" role="alert">{actionError}</div>}

      <div role="status" aria-live="polite">
        <p>
          <span className={`status ${job.status}`}>{STATUS[job.status]}</span>
          {job.status === "przetwarzanie" && job.typ_zrodla === "plik" && <> {job.postep}%</>}
          {job.komunikat && <span style={{ marginLeft: 12 }}>{job.komunikat}</span>}
        </p>
        {job.status === "przetwarzanie" && job.typ_zrodla === "plik" && (
          <progress value={job.postep} max={100} aria-label="Postęp przetwarzania" />
        )}
        {job.status === "oczekuje" && <p className="hint">Zadanie czeka w kolejce na wolny serwer przetwarzania.</p>}
      </div>

      {job.typ_zrodla === "rtsp" && job.status === "przetwarzanie" && (
        <section className="section" aria-labelledby="h-live">
          <h2 id="h-live">Podgląd na żywo</h2>
          <LivePlayer id={job.id} />
        </section>
      )}

      {job.plik && (
        <section className="section" aria-labelledby="h-wynik">
          <h2 id="h-wynik">Wynik</h2>
          {available ? (
            <>
              {isAudio
                ? <audio controls src={`/api/zadania/${job.id}/wynik`} aria-label="Zanonimizowane nagranie" />
                : <video controls preload="metadata" src={`/api/zadania/${job.id}/wynik`} aria-label="Zanonimizowane nagranie" />}
              <div className="btn-row" style={{ marginTop: 16 }}>
                <a className="btn" href={`/api/zadania/${job.id}/wynik`} download>Pobierz zanonimizowany plik</a>
                <a className="btn secondary" href={`/api/zadania/${job.id}/oryginal`} download>Pobierz oryginał</a>
              </div>
              <p className="hint" style={{ marginTop: 8 }}>
                {bytes(job.plik.rozmiar_bajt)}, {duration(job.plik.czas_trwania_sek)}.
                Oryginał jest przechowywany w postaci zaszyfrowanej (AES-256) i odszyfrowywany tylko przy pobraniu.
                Oba pliki zostaną usunięte {dateTime(job.plik.wygasa_epoch)}, czyli za {duration(job.plik.wygasa_epoch - now)}.
              </p>
            </>
          ) : (
            <p>Pliki zostały trwale usunięte po upływie czasu przechowywania.</p>
          )}
        </section>
      )}

      <div className="split">
        <section className="section" aria-labelledby="h-param">
          <h2 id="h-param">Parametry</h2>
          <dl className="facts">
            <dt>Źródło</dt><dd>{job.typ_zrodla === "rtsp" ? "Strumień RTSP" : `Plik ${job.format}`}</dd>
            {job.rozdzielczosc && <><dt>Rozdzielczość</dt><dd>{job.rozdzielczosc}</dd></>}
            <dt>Zakres</dt><dd>{scope(job)}</dd>
            <dt>Wykluczony reporter</dt><dd>{job.id_wzorca_reportera ? "tak" : "nie"}</dd>
            <dt>Przechowywanie</dt><dd>{duration(job.retencja_sek)}</dd>
            <dt>Utworzono</dt><dd>{dateTime(job.utworzono)}</dd>
            {job.start_epoch > 0 && <><dt>Start</dt><dd>{dateTime(job.start_epoch)}</dd></>}
            {job.koniec_epoch > 0 && <><dt>Koniec</dt><dd>{dateTime(job.koniec_epoch)}</dd></>}
          </dl>
        </section>
        {job.statystyki && (
          <section className="section" aria-labelledby="h-stat">
            <h2 id="h-stat">Statystyki</h2>
            <dl className="facts">
              <dt>Wycięte słowa</dt><dd>{num(job.statystyki.wyciete_slowa)}</dd>
              <dt>Wydajność</dt><dd>{num(job.statystyki.srednia_wydajnosc_fps, 2)} kl./s</dd>
              <dt>Przetworzone dane</dt><dd>{num(job.statystyki.przetworzone_dane_gb, 4)} GB</dd>
              <dt>Śledzone twarze</dt><dd>{num(job.statystyki.zamaskowane_twarze)}</dd>
              <dt>Śledzone napisy i tablice</dt><dd>{num(job.statystyki.zamaskowane_teksty)}</dd>
            </dl>
          </section>
        )}
      </div>
    </>
  );
}
