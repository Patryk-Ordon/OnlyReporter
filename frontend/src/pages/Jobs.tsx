import { useCallback } from "react";
import { Link } from "react-router-dom";
import { api, type Job } from "../api";
import { dateTime, scope, STATUS } from "../format";
import { usePoll } from "../usePoll";

const busy = (jobs: Job[] | null) => !!jobs?.some((j) => j.status === "oczekuje" || j.status === "przetwarzanie");

export default function Jobs() {
  const load = useCallback(() => api<Job[]>("/zadania"), []);
  const { data, error } = usePoll(load, 2000, (d) => busy(d) || d === null);

  return (
    <>
      <div className="page-head">
        <h1>Zadania</h1>
        <Link className="btn" to="/nowe">Nowe zadanie</Link>
      </div>
      {error && <div className="alert error" role="alert">{error}</div>}
      <div className="table-wrap">
        <table>
          <caption className="sr-only">Lista zadań anonimizacji, od najnowszego</caption>
          <thead>
            <tr>
              <th scope="col">Źródło</th>
              <th scope="col">Zakres</th>
              <th scope="col">Utworzono</th>
              <th scope="col">Stan</th>
              <th scope="col">Plik wynikowy</th>
            </tr>
          </thead>
          <tbody>
            {data?.map((j) => (
              <tr key={j.id}>
                <td>
                  <Link to={`/zadania/${j.id}`}>{j.nazwa}</Link>
                  <div className="hint">
                    {j.typ_zrodla === "rtsp" ? "Strumień RTSP" : j.format}
                    {j.rozdzielczosc ? `, ${j.rozdzielczosc}` : ""}
                  </div>
                </td>
                <td>{scope(j)}</td>
                <td>{dateTime(j.utworzono)}</td>
                <td>
                  <span className={`status ${j.status}`}>{STATUS[j.status]}</span>
                  {j.status === "przetwarzanie" && j.typ_zrodla === "plik" && (
                    <div className="hint">{j.postep}%</div>
                  )}
                </td>
                <td>
                  {j.plik
                    ? j.plik.dostepny
                      ? <>do {dateTime(j.plik.wygasa_epoch)}</>
                      : "usunięty po czasie przechowywania"
                    : "brak"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {data && data.length === 0 && (
          <p className="empty">Nie ma jeszcze zadań. Utwórz pierwsze, aby zanonimizować nagranie lub strumień.</p>
        )}
      </div>
    </>
  );
}
