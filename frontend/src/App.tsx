import { useEffect, useRef } from "react";
import { NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import { duration } from "./format";
import Login from "./pages/Login";
import Jobs from "./pages/Jobs";
import NewJob from "./pages/NewJob";
import JobDetail from "./pages/JobDetail";
import Reporters from "./pages/Reporters";
import Statistics from "./pages/Statistics";
import Account from "./pages/Account";
import AdminUsers from "./pages/AdminUsers";
import AdminLogs from "./pages/AdminLogs";

const TITLES: [RegExp, string][] = [
  [/^\/$/, "Zadania"],
  [/^\/nowe/, "Nowe zadanie"],
  [/^\/zadania\//, "Szczegóły zadania"],
  [/^\/reporterzy/, "Reporterzy"],
  [/^\/statystyki/, "Statystyki"],
  [/^\/konto/, "Konto"],
  [/^\/admin\/uzytkownicy/, "Użytkownicy"],
  [/^\/admin\/logi/, "Dziennik zdarzeń"],
];

function Shell() {
  const { user, logout } = useAuth();
  const loc = useLocation();
  const mainRef = useRef<HTMLElement>(null);

  // Tytuł karty i fokus po zmianie widoku: czytnik ekranu ogłasza nową stronę.
  useEffect(() => {
    const t = TITLES.find(([re]) => re.test(loc.pathname))?.[1] ?? "OnlyReporter";
    document.title = `${t} · OnlyReporter`;
    mainRef.current?.focus();
  }, [loc.pathname]);

  if (!user) return null;
  const left = user.pozostalo_sek;
  return (
    <>
      <a className="skip" href="#tresc">Przejdź do treści</a>
      <header className="topbar">
        <div className="topbar-inner">
          <NavLink to="/" className="brand">OnlyReporter</NavLink>
          <nav className="nav" aria-label="Główna nawigacja">
            <NavLink to="/" end>Zadania</NavLink>
            <NavLink to="/nowe">Nowe zadanie</NavLink>
            <NavLink to="/reporterzy">Reporterzy</NavLink>
            <NavLink to="/statystyki">Statystyki</NavLink>
            {user.rola === "administrator" && (
              <>
                <NavLink to="/admin/uzytkownicy">Użytkownicy</NavLink>
                <NavLink to="/admin/logi">Dziennik</NavLink>
              </>
            )}
          </nav>
          <div className="session">
            <span className={`meter${left < 900 ? " low" : ""}`} title="Dzienny limit pracy aplikacji">
              Limit na dziś: {left > 0 ? `zostało ${duration(left)}` : "wykorzystany"}
            </span>
            <NavLink to="/konto" style={{ color: "#fff" }}>{user.login}</NavLink>
            <button type="button" onClick={logout}>Wyloguj</button>
          </div>
        </div>
      </header>
      <main id="tresc" ref={mainRef} tabIndex={-1} style={{ outline: "none" }}>
        <Routes>
          <Route path="/" element={<Jobs />} />
          <Route path="/nowe" element={<NewJob />} />
          <Route path="/zadania/:id" element={<JobDetail />} />
          <Route path="/reporterzy" element={<Reporters />} />
          <Route path="/statystyki" element={<Statistics />} />
          <Route path="/konto" element={<Account />} />
          {user.rola === "administrator" && <Route path="/admin/uzytkownicy" element={<AdminUsers />} />}
          {user.rola === "administrator" && <Route path="/admin/logi" element={<AdminLogs />} />}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </>
  );
}

function Gate() {
  const { user, loading } = useAuth();
  if (loading) return <p className="sr-only" role="status">Ładowanie</p>;
  return user ? <Shell /> : <Login />;
}

export default function App() {
  return (
    <AuthProvider>
      <Gate />
    </AuthProvider>
  );
}
