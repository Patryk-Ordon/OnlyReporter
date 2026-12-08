import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, type User } from "../api";
import { useAuth } from "../auth";

type Step =
  | { etap: "haslo" }
  | { etap: "zalogowano"; uzytkownik: User }
  | { etap: "kod_2fa"; token: string }
  | { etap: "konfiguracja_2fa"; token: string; qr_svg: string; sekret: string };

export default function Login() {
  const { setUser } = useAuth();
  const [step, setStep] = useState<Step>({ etap: "haslo" });
  const [login, setLogin] = useState("");
  const [haslo, setHaslo] = useState("");
  const [kod, setKod] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const codeRef = useRef<HTMLInputElement>(null);
  const headRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    document.title = "Logowanie · OnlyReporter";
    if (step.etap !== "haslo") {
      headRef.current?.focus();
      codeRef.current?.focus();
    }
  }, [step.etap]);

  async function submitPassword(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await api<Step>("/auth/login", { method: "POST", json: { login, haslo } });
      setHaslo("");
      if (r.etap === "zalogowano") setUser(r.uzytkownik);
      else setStep(r);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function submitCode(e: FormEvent) {
    e.preventDefault();
    if (step.etap === "haslo" || step.etap === "zalogowano") return;
    setBusy(true);
    setError("");
    try {
      setUser(await api<User>("/auth/2fa", { method: "POST", json: { token: step.token, kod } }));
    } catch (err) {
      setError((err as Error).message);
      setKod("");
      if ((err as { status?: number }).status === 401 && /wygasła/.test((err as Error).message)) {
        setStep({ etap: "haslo" });
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth" id="tresc">
      {step.etap === "haslo" || step.etap === "zalogowano" ? (
        <form onSubmit={submitPassword} noValidate>
          <h1>Logowanie do OnlyReporter</h1>
          <p className="lead">Narzędzie do pseudoanonimizacji materiałów reporterskich.</p>
          {error && <div className="alert error" role="alert">{error}</div>}
          <div className="field">
            <label htmlFor="login">Login</label>
            <input id="login" type="text" autoComplete="username" value={login} required
              onChange={(e) => setLogin(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="haslo">Hasło</label>
            <input id="haslo" type="password" autoComplete="current-password" value={haslo} required
              onChange={(e) => setHaslo(e.target.value)} />
          </div>
          <button className="btn" type="submit" disabled={busy || !login || !haslo}>
            {busy ? "Sprawdzanie" : "Dalej"}
          </button>
        </form>
      ) : (
        <form onSubmit={submitCode} noValidate>
          <h1 ref={headRef} tabIndex={-1}>
            {step.etap === "konfiguracja_2fa" ? "Skonfiguruj weryfikację dwuetapową" : "Kod weryfikacyjny"}
          </h1>
          {step.etap === "konfiguracja_2fa" ? (
            <>
              <p>
                To pierwsze logowanie na tym koncie. Zeskanuj kod QR aplikacją uwierzytelniającą
                (np. Google Authenticator, Microsoft Authenticator, Aegis), a potem wpisz 6 cyfr, które pokaże.
              </p>
              <div className="qr" role="img" aria-label="Kod QR do aplikacji uwierzytelniającej"
                dangerouslySetInnerHTML={{ __html: step.qr_svg }} />
              <p className="hint">Nie możesz zeskanować? Wpisz ręcznie klucz:</p>
              <p className="secret">{step.sekret}</p>
            </>
          ) : (
            <p>Wpisz 6 cyfr z aplikacji uwierzytelniającej.</p>
          )}
          {error && <div className="alert error" role="alert">{error}</div>}
          <div className="field">
            <label htmlFor="kod">Kod z aplikacji</label>
            <input ref={codeRef} id="kod" type="text" inputMode="numeric" autoComplete="one-time-code"
              pattern="[0-9]*" maxLength={6} value={kod}
              onChange={(e) => setKod(e.target.value.replace(/\D/g, ""))} />
          </div>
          <div className="btn-row">
            <button className="btn" type="submit" disabled={busy || kod.length !== 6}>
              {busy ? "Weryfikacja" : "Zaloguj"}
            </button>
            <button className="btn secondary" type="button" onClick={() => { setStep({ etap: "haslo" }); setError(""); }}>
              Wróć
            </button>
          </div>
        </form>
      )}
    </main>
  );
}
