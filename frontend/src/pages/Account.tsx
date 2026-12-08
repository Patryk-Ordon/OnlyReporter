import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { dateTime, duration } from "../format";

export default function Account() {
  const { user } = useAuth();
  const [oldPw, setOldPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [newPw2, setNewPw2] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (newPw.length < 10) return setMsg({ ok: false, text: "Nowe hasło musi mieć co najmniej 10 znaków." });
    if (newPw !== newPw2) return setMsg({ ok: false, text: "Hasła nie są takie same." });
    try {
      await api("/auth/password", { method: "POST", json: { stare_haslo: oldPw, nowe_haslo: newPw } });
      setMsg({ ok: true, text: "Hasło zostało zmienione." });
      setOldPw(""); setNewPw(""); setNewPw2("");
    } catch (err) {
      setMsg({ ok: false, text: (err as Error).message });
    }
  }

  if (!user) return null;
  return (
    <>
      <div className="page-head"><h1>Konto</h1></div>
      <div className="split">
        <section aria-labelledby="h-limit">
          <h2 id="h-limit" style={{ marginTop: 0 }}>Dzienny limit pracy</h2>
          <p className="lead">
            Limit dotyczy łącznego czasu przetwarzania Twoich zadań w ciągu doby. Po jego wyczerpaniu
            nowych zadań nie da się uruchomić, a trwający strumień zostaje zatrzymany. Licznik zeruje się o północy.
          </p>
          <dl className="facts">
            <dt>Limit</dt><dd>{duration(user.dzienny_limit_sek)} na dobę</dd>
            <dt>Wykorzystano dziś</dt><dd>{duration(user.wykorzystany_czas_dzis_sek)}</dd>
            <dt>Zostało</dt><dd>{duration(user.pozostalo_sek)}</dd>
            <dt>Następny reset</dt><dd>{dateTime(user.reset_limitu_epoch)}</dd>
            <dt>Rola</dt><dd>{user.rola}</dd>
          </dl>
          <p className="hint">Limit może zmienić administrator.</p>
        </section>
        <form onSubmit={submit} noValidate aria-labelledby="h-pw">
          <h2 id="h-pw" style={{ marginTop: 0 }}>Zmiana hasła</h2>
          {msg && <div className={`alert ${msg.ok ? "ok" : "error"}`} role={msg.ok ? "status" : "alert"}>{msg.text}</div>}
          <div className="field">
            <label htmlFor="pw-old">Obecne hasło</label>
            <input id="pw-old" type="password" autoComplete="current-password" value={oldPw} onChange={(e) => setOldPw(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="pw-new">Nowe hasło</label>
            <input id="pw-new" type="password" autoComplete="new-password" value={newPw} aria-describedby="pw-hint" onChange={(e) => setNewPw(e.target.value)} />
            <p className="hint" id="pw-hint">Co najmniej 10 znaków.</p>
          </div>
          <div className="field">
            <label htmlFor="pw-new2">Powtórz nowe hasło</label>
            <input id="pw-new2" type="password" autoComplete="new-password" value={newPw2} onChange={(e) => setNewPw2(e.target.value)} />
          </div>
          <button className="btn" type="submit">Zmień hasło</button>
        </form>
      </div>
    </>
  );
}
