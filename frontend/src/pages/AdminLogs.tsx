import { useEffect, useState } from "react";
import { api } from "../api";
import { dateTime } from "../format";

type Log = { id: number; typ: string; szczegoly: string; id_zadania: number | null; id_uzytkownika: number | null; epoch: number };

const TYP: Record<string, string> = {
  start: "Start zadania",
  koniec: "Koniec zadania",
  usuniecie_ttl: "Usunięcie plików",
  limit_24h: "Limit dzienny",
  logowanie: "Logowanie",
  blad: "Błąd",
};

export default function AdminLogs() {
  const [logs, setLogs] = useState<Log[]>([]);
  const [error, setError] = useState("");
  useEffect(() => { api<Log[]>("/admin/logi").then(setLogs).catch((e) => setError(e.message)); }, []);

  return (
    <>
      <div className="page-head"><h1>Dziennik zdarzeń</h1></div>
      <p className="lead">Ostatnie 300 zdarzeń bezpieczeństwa, retencji i limitów.</p>
      {error && <div className="alert error" role="alert">{error}</div>}
      <div className="table-wrap">
        <table>
          <thead>
            <tr><th scope="col">Czas</th><th scope="col">Zdarzenie</th><th scope="col">Szczegóły</th><th scope="col" className="num">Zadanie</th><th scope="col" className="num">Użytkownik</th></tr>
          </thead>
          <tbody>
            {logs.map((l) => (
              <tr key={l.id}>
                <td style={{ whiteSpace: "nowrap" }}>{dateTime(l.epoch)}</td>
                <td>{TYP[l.typ] ?? l.typ}</td>
                <td>{l.szczegoly}</td>
                <td className="num">{l.id_zadania ?? ""}</td>
                <td className="num">{l.id_uzytkownika ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
