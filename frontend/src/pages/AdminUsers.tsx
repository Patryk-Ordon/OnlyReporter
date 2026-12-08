import { useEffect, useState, type FormEvent } from "react";
import { api, type User } from "../api";
import { useAuth } from "../auth";
import { duration } from "../format";

function LimitEditor({ u, onSave }: { u: User; onSave: (sec: number) => void }) {
  const [h, setH] = useState(String(Math.round((u.dzienny_limit_sek / 3600) * 100) / 100));
  const id = `lim-${u.id}`;
  return (
    <form className="row" onSubmit={(e) => { e.preventDefault(); onSave(Math.round(Number(h) * 3600)); }}>
      <div>
        <label htmlFor={id} className="sr-only">Limit dzienny w godzinach dla {u.login}</label>
        <input id={id} type="number" step="0.25" min="0.02" max="24" value={h} style={{ width: 90 }} onChange={(e) => setH(e.target.value)} />
      </div>
      <span>h</span>
      <button className="btn secondary small" type="submit">Zapisz</button>
    </form>
  );
}

export default function AdminUsers() {
  const { user: me, refresh } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [login, setLogin] = useState("");
  const [haslo, setHaslo] = useState("");
  const [rola, setRola] = useState("operator");
  const [limitH, setLimitH] = useState("8");

  const load = () => api<User[]>("/admin/uzytkownicy").then(setUsers).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  async function patch(u: User, body: Record<string, unknown>, done: string) {
    setError(""); setInfo("");
    try {
      await api(`/admin/uzytkownicy/${u.id}`, { method: "PATCH", json: body });
      setInfo(done);
      load();
      if (u.id === me?.id) refresh();
    } catch (e) { setError((e as Error).message); }
  }

  async function create(e: FormEvent) {
    e.preventDefault();
    setError(""); setInfo("");
    try {
      await api("/admin/uzytkownicy", {
        method: "POST",
        json: { login, haslo, rola, dzienny_limit_sek: Math.round(Number(limitH) * 3600) },
      });
      setInfo(`Utworzono konto ${login}. Przy pierwszym logowaniu użytkownik skonfiguruje 2FA.`);
      setLogin(""); setHaslo("");
      load();
    } catch (err) { setError((err as Error).message); }
  }

  return (
    <>
      <div className="page-head"><h1>Użytkownicy</h1></div>
      {error && <div className="alert error" role="alert">{error}</div>}
      {info && <div className="alert ok" role="status">{info}</div>}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Login</th><th scope="col">Rola</th><th scope="col">2FA</th>
              <th scope="col">Dziś</th><th scope="col">Limit dzienny</th><th scope="col">Akcje</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td>{u.login}{!u.aktywny && <div className="hint">zablokowane</div>}</td>
                <td>{u.rola}</td>
                <td>{u.aktywne_2fa ? "skonfigurowane" : "czeka na pierwsze logowanie"}</td>
                <td>{duration(u.wykorzystany_czas_dzis_sek)}</td>
                <td><LimitEditor u={u} onSave={(s) => patch(u, { dzienny_limit_sek: s }, `Zmieniono limit dla ${u.login}.`)} /></td>
                <td>
                  <div className="btn-row">
                    <button className="btn secondary small" type="button"
                      onClick={() => patch(u, { resetuj_licznik: true }, `Wyzerowano dzisiejszy licznik ${u.login}.`)}>
                      Zeruj licznik
                    </button>
                    <button className="btn secondary small" type="button"
                      onClick={() => window.confirm(`Zresetować 2FA dla ${u.login}?`) && patch(u, { resetuj_2fa: true }, `Zresetowano 2FA dla ${u.login}.`)}>
                      Resetuj 2FA
                    </button>
                    {u.id !== me?.id && (
                      <button className="btn danger small" type="button"
                        onClick={() => patch(u, { aktywny: !u.aktywny }, u.aktywny ? `Zablokowano ${u.login}.` : `Odblokowano ${u.login}.`)}>
                        {u.aktywny ? "Zablokuj" : "Odblokuj"}
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <form onSubmit={create} noValidate className="section" aria-labelledby="h-new">
        <h2 id="h-new">Nowe konto</h2>
        <div className="field">
          <label htmlFor="n-login">Login</label>
          <input id="n-login" type="text" value={login} aria-describedby="n-login-hint" onChange={(e) => setLogin(e.target.value)} />
          <p className="hint" id="n-login-hint">Litery, cyfry, kropka, podkreślenie i myślnik.</p>
        </div>
        <div className="field">
          <label htmlFor="n-pass">Hasło początkowe</label>
          <input id="n-pass" type="password" autoComplete="new-password" value={haslo} aria-describedby="n-pass-hint" onChange={(e) => setHaslo(e.target.value)} />
          <p className="hint" id="n-pass-hint">Co najmniej 10 znaków. Przekaż je użytkownikowi bezpiecznym kanałem.</p>
        </div>
        <div className="row">
          <div className="field">
            <label htmlFor="n-role">Rola</label>
            <select id="n-role" value={rola} onChange={(e) => setRola(e.target.value)} style={{ width: 200 }}>
              <option value="operator">operator</option>
              <option value="administrator">administrator</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="n-limit">Limit dzienny (godziny)</label>
            <input id="n-limit" type="number" min="0.02" max="24" step="0.25" value={limitH} style={{ width: 120 }} onChange={(e) => setLimitH(e.target.value)} />
          </div>
        </div>
        <button className="btn" type="submit">Utwórz konto</button>
      </form>
    </>
  );
}
