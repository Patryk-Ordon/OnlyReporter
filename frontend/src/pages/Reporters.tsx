import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, upload, type Reporter } from "../api";
import { dateTime } from "../format";

export default function Reporters() {
  const [list, setList] = useState<Reporter[]>([]);
  const [name, setName] = useState("");
  const [files, setFiles] = useState<FileList | null>(null);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const load = () => api<Reporter[]>("/reporterzy").then(setList).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setInfo("");
    if (!name.trim()) return setError("Podaj nazwę reportera.");
    if (!files?.length) return setError("Dodaj co najmniej jedno zdjęcie.");
    const fd = new FormData();
    fd.append("nazwa", name.trim());
    Array.from(files).forEach((f) => fd.append("zdjecia", f));
    setBusy(true);
    try {
      const r = await upload<Reporter & { odrzucone_zdjecia: number }>("/reporterzy", fd, () => undefined);
      setInfo(
        `Dodano wzorzec „${r.nazwa}” z ${r.liczba_zdjec} zdjęć.` +
          (r.odrzucone_zdjecia ? ` Pominięto ${r.odrzucone_zdjecia}, bo nie znaleziono na nich twarzy.` : ""),
      );
      setName("");
      setFiles(null);
      if (fileRef.current) fileRef.current.value = "";
      load();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function remove(r: Reporter) {
    if (!window.confirm(`Usunąć wzorzec „${r.nazwa}” razem ze zdjęciami?`)) return;
    try { await api(`/reporterzy/${r.id}`, { method: "DELETE" }); load(); }
    catch (e) { setError((e as Error).message); }
  }

  return (
    <>
      <div className="page-head"><h1>Reporterzy</h1></div>
      <p className="lead">
        Twarz reportera z wzorca nie jest maskowana. Z kilku zdjęć powstaje uśredniony wektor cech twarzy,
        z którym porównywana jest każda twarz w nagraniu. Najlepiej działają 3 do 6 wyraźnych zdjęć
        z różnych ujęć.
      </p>
      <div className="split">
        <form onSubmit={submit} noValidate aria-labelledby="h-add">
          <h2 id="h-add">Dodaj wzorzec</h2>
          {error && <div className="alert error" role="alert">{error}</div>}
          {info && <div className="alert ok" role="status">{info}</div>}
          <div className="field">
            <label htmlFor="r-name">Imię i nazwisko lub pseudonim</label>
            <input id="r-name" type="text" maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="r-files">Zdjęcia</label>
            <input ref={fileRef} id="r-files" type="file" accept="image/jpeg,image/png,image/webp" multiple
              aria-describedby="r-files-hint" onChange={(e) => setFiles(e.target.files)} />
            <p className="hint" id="r-files-hint">JPG, PNG lub WEBP, do 20 zdjęć.</p>
          </div>
          <button className="btn" type="submit" disabled={busy}>{busy ? "Analiza zdjęć" : "Zapisz wzorzec"}</button>
        </form>
        <section aria-labelledby="h-list">
          <h2 id="h-list">Zapisane wzorce</h2>
          {list.length === 0 ? (
            <p className="hint">Brak wzorców.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead><tr><th scope="col">Reporter</th><th scope="col" className="num">Zdjęcia</th><th scope="col">Dodano</th><th scope="col"><span className="sr-only">Akcje</span></th></tr></thead>
                <tbody>
                  {list.map((r) => (
                    <tr key={r.id}>
                      <td>{r.nazwa}</td>
                      <td className="num">{r.liczba_zdjec}</td>
                      <td>{dateTime(r.utworzono)}</td>
                      <td><button className="btn danger small" type="button" onClick={() => remove(r)} aria-label={`Usuń wzorzec ${r.nazwa}`}>Usuń</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </>
  );
}
