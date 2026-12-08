import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type Job } from "../api";
import { num } from "../format";

type Agg = {
  liczba_zadan: number; wyciete_slowa: number; srednia_wydajnosc_fps: number; przetworzone_dane_gb: number;
  zamaskowane_twarze: number; zamaskowane_teksty: number;
};

const ROWS: [keyof Agg, string, number, string][] = [
  ["liczba_zadan", "Zakończone zadania", 0, ""],
  ["wyciete_slowa", "Wycięte słowa", 0, ""],
  ["srednia_wydajnosc_fps", "Średnia wydajność", 2, " kl./s"],
  ["przetworzone_dane_gb", "Przetworzone dane", 4, " GB"],
  ["zamaskowane_twarze", "Śledzone twarze", 0, ""],
  ["zamaskowane_teksty", "Śledzone napisy i tablice", 0, ""],
];

export default function Statistics() {
  const [agg, setAgg] = useState<{ moje: Agg; globalne?: Agg } | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ moje: Agg; globalne?: Agg }>("/statystyki").then(setAgg).catch((e) => setError(e.message));
    api<Job[]>("/zadania").then((j) => setJobs(j.filter((x) => x.statystyki))).catch(() => undefined);
  }, []);

  return (
    <>
      <div className="page-head"><h1>Statystyki</h1></div>
      {error && <div className="alert error" role="alert">{error}</div>}
      {agg && (
        <section aria-labelledby="h-sum">
          <h2 id="h-sum" style={{ marginTop: 0 }}>Podsumowanie</h2>
          <div className="table-wrap" style={{ maxWidth: 640 }}>
            <table>
              <thead>
                <tr>
                  <th scope="col">Miara</th>
                  <th scope="col" className="num">Moje zadania</th>
                  {agg.globalne && <th scope="col" className="num">Wszyscy użytkownicy</th>}
                </tr>
              </thead>
              <tbody>
                {ROWS.map(([k, label, d, unit]) => (
                  <tr key={k}>
                    <th scope="row" style={{ background: "none", fontWeight: 400, color: "inherit" }}>{label}</th>
                    <td className="num">{num(agg.moje[k], d)}{unit}</td>
                    {agg.globalne && <td className="num">{num(agg.globalne[k], d)}{unit}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      <section aria-labelledby="h-per" className="section">
        <h2 id="h-per">Według zadania</h2>
        {jobs.length === 0 ? (
          <p className="hint">Statystyki pojawią się po zakończeniu pierwszego zadania.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Zadanie</th>
                  <th scope="col" className="num">Wycięte słowa</th>
                  <th scope="col" className="num">Kl./s</th>
                  <th scope="col" className="num">GB</th>
                  <th scope="col" className="num">Twarze</th>
                  <th scope="col" className="num">Napisy i tablice</th>
                </tr>
              </thead>
              <tbody>
                {jobs.map((j) => (
                  <tr key={j.id}>
                    <td><Link to={`/zadania/${j.id}`}>{j.nazwa}</Link></td>
                    <td className="num">{num(j.statystyki!.wyciete_slowa)}</td>
                    <td className="num">{num(j.statystyki!.srednia_wydajnosc_fps, 2)}</td>
                    <td className="num">{num(j.statystyki!.przetworzone_dane_gb, 4)}</td>
                    <td className="num">{num(j.statystyki!.zamaskowane_twarze)}</td>
                    <td className="num">{num(j.statystyki!.zamaskowane_teksty)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
