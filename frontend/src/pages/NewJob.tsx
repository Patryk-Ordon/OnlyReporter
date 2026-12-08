import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, upload, type Job, type Reporter } from "../api";
import { useAuth } from "../auth";
import { duration, RETENTION_PRESETS } from "../format";

type Mode = "plik" | "rtsp";

export default function NewJob() {
  const nav = useNavigate();
  const { user, refresh } = useAuth();
  const [mode, setMode] = useState<Mode>("plik");
  const [file, setFile] = useState<File | null>(null);
  const [uri, setUri] = useState("");
  const [faces, setFaces] = useState(true);
  const [voice, setVoice] = useState(true);
  const [text, setText] = useState(true);
  const [retPreset, setRetPreset] = useState("3600");
  const [retCustom, setRetCustom] = useState("");
  const [retUnit, setRetUnit] = useState("60");
  const [reporter, setReporter] = useState("");
  const [reporters, setReporters] = useState<Reporter[]>([]);
  const [error, setError] = useState("");
  const [sending, setSending] = useState<number | null>(null);

  useEffect(() => {
    api<Reporter[]>("/reporterzy").then(setReporters).catch(() => undefined);
  }, []);

  const isMp3 = mode === "plik" && !!file && /\.mp3$/i.test(file.name);
  const retention = retPreset === "custom" ? Math.round(Number(retCustom) * Number(retUnit)) : Number(retPreset);
  const retValid = Number.isFinite(retention) && retention >= 5 && retention <= 604800;
  const anyScope = isMp3 ? voice : faces || voice || text;
  const limitGone = (user?.pozostalo_sek ?? 1) <= 0;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    if (!anyScope) return setError("Zaznacz co najmniej jeden zakres anonimizacji.");
    if (!retValid) return setError("Czas przechowywania musi mieścić się w zakresie od 5 sekund do 7 dni.");
    try {
      let job: Job;
      if (mode === "plik") {
        if (!file) return setError("Wybierz plik MP4, MOV lub MP3.");
        const fd = new FormData();
        fd.append("plik", file);
        fd.append("maskuj_twarze", String(faces && !isMp3));
        fd.append("anonimizuj_glos", String(voice));
        fd.append("maskuj_tekst_tablice", String(text && !isMp3));
        fd.append("retencja_sek", String(retention));
        if (reporter) fd.append("id_wzorca_reportera", reporter);
        setSending(0);
        job = await upload<Job>("/zadania/plik", fd, setSending);
      } else {
        setSending(1);
        job = await api<Job>("/zadania/rtsp", {
          method: "POST",
          json: {
            zrodlo_uri: uri.trim(), maskuj_twarze: faces, anonimizuj_glos: voice, maskuj_tekst_tablice: text,
            retencja_sek: retention, id_wzorca_reportera: reporter ? Number(reporter) : null,
          },
        });
      }
      refresh();
      nav(`/zadania/${job.id}`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSending(null);
    }
  }

  return (
    <>
      <div className="page-head"><h1>Nowe zadanie</h1></div>
      {limitGone && (
        <div className="alert warn" role="status">
          Dzienny limit pracy jest wykorzystany. Nowe zadania będzie można uruchomić po północy.
        </div>
      )}
      <div className="tabs" role="tablist" aria-label="Rodzaj źródła">
        {(["plik", "rtsp"] as Mode[]).map((m) => (
          <button key={m} type="button" role="tab" id={`tab-${m}`} aria-selected={mode === m}
            aria-controls="panel-zrodlo" onClick={() => setMode(m)}>
            {m === "plik" ? "Plik z dysku" : "Strumień na żywo (RTSP)"}
          </button>
        ))}
      </div>

      <form onSubmit={submit} noValidate id="panel-zrodlo" role="tabpanel" aria-labelledby={`tab-${mode}`}>
        {error && <div className="alert error" role="alert">{error}</div>}
        <div className="split">
          <div>
            {mode === "plik" ? (
              <div className="field">
                <label htmlFor="plik">Plik</label>
                <input id="plik" type="file" accept=".mp4,.mov,.mp3,video/mp4,video/quicktime,audio/mpeg"
                  aria-describedby="plik-hint" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
                <p className="hint" id="plik-hint">
                  MP4, MOV (H.264 lub H.265, od 720p do 4K) albo MP3. Najwyżej 30 minut.
                </p>
              </div>
            ) : (
              <div className="field">
                <label htmlFor="uri">Adres strumienia</label>
                <input id="uri" type="url" placeholder="rtsp://192.168.1.50:554/live" value={uri}
                  aria-describedby="uri-hint" onChange={(e) => setUri(e.target.value)} />
                <p className="hint" id="uri-hint">
                  Obraz zanonimizowany pojawi się w podglądzie z opóźnieniem kilku sekund.
                  Oryginał zapisuje się w postaci zaszyfrowanej.
                </p>
              </div>
            )}

            <fieldset>
              <legend>Co anonimizować</legend>
              <label className="check">
                <input type="checkbox" checked={faces && !isMp3} disabled={isMp3} onChange={(e) => setFaces(e.target.checked)} />
                <span>Twarze<small>Wykrywanie i śledzenie twarzy, zamazanie mozaiką.</small></span>
              </label>
              <label className="check">
                <input type="checkbox" checked={voice} onChange={(e) => setVoice(e.target.checked)} />
                <span>Głos<small>Zmiana barwy głosu i wycięcie wypowiedzianych danych (PESEL, telefon, imię i nazwisko po przedstawieniu się, e-mail).</small></span>
              </label>
              <label className="check">
                <input type="checkbox" checked={text && !isMp3} disabled={isMp3} onChange={(e) => setText(e.target.checked)} />
                <span>Tekst i tablice rejestracyjne<small>Napisy w kadrze i tablice zakrywane mozaiką.</small></span>
              </label>
              {isMp3 && <p className="hint">Dla plików MP3 dostępna jest tylko anonimizacja głosu.</p>}
            </fieldset>
          </div>

          <div>
            <div className="field">
              <label htmlFor="reporter">Reporter, którego twarz zostaje widoczna</label>
              <select id="reporter" value={reporter} onChange={(e) => setReporter(e.target.value)}
                disabled={!faces || isMp3} aria-describedby="reporter-hint">
                <option value="">Nikt, maskuj wszystkie twarze</option>
                {reporters.map((r) => <option key={r.id} value={r.id}>{r.nazwa}</option>)}
              </select>
              <p className="hint" id="reporter-hint">
                Wzorce dodasz w zakładce <Link to="/reporterzy">Reporterzy</Link>.
              </p>
            </div>

            <div className="field">
              <label htmlFor="ret">Jak długo przechowywać wynik i oryginał</label>
              <select id="ret" value={retPreset} onChange={(e) => setRetPreset(e.target.value)} aria-describedby="ret-hint">
                {RETENTION_PRESETS.map((p) => <option key={p.sec} value={p.sec}>{p.label}</option>)}
                <option value="custom">Inny czas</option>
              </select>
              {retPreset === "custom" && (
                <div className="row" style={{ marginTop: 8 }}>
                  <div>
                    <label htmlFor="ret-val" className="sr-only">Wartość</label>
                    <input id="ret-val" type="number" min={1} value={retCustom} style={{ width: 120 }}
                      aria-invalid={retCustom !== "" && !retValid} onChange={(e) => setRetCustom(e.target.value)} />
                  </div>
                  <div>
                    <label htmlFor="ret-unit" className="sr-only">Jednostka</label>
                    <select id="ret-unit" value={retUnit} onChange={(e) => setRetUnit(e.target.value)} style={{ width: 140 }}>
                      <option value="1">sekund</option>
                      <option value="60">minut</option>
                      <option value="3600">godzin</option>
                      <option value="86400">dni</option>
                    </select>
                  </div>
                </div>
              )}
              <p className="hint" id="ret-hint">
                {retValid ? `Pliki zostaną trwale usunięte ${duration(retention)} po zakończeniu.` : "Dozwolony zakres: od 5 sekund do 7 dni."}
                {retValid && retention < 60 && " Przy tak krótkim czasie pobieranie ruszy samo, gdy wynik będzie gotowy, o ile zostaniesz na stronie zadania."}
              </p>
            </div>
          </div>
        </div>

        <div className="btn-row">
          <button className="btn" type="submit" disabled={sending !== null || limitGone}>
            {sending !== null ? (mode === "plik" ? `Wysyłanie ${Math.round(sending * 100)}%` : "Łączenie") : "Uruchom anonimizację"}
          </button>
          {sending !== null && mode === "plik" && (
            <progress value={sending} max={1} aria-label="Postęp wysyłania pliku" />
          )}
        </div>
      </form>
    </>
  );
}
