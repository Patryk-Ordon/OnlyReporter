export function duration(sec: number): string {
  sec = Math.max(0, Math.round(sec));
  if (sec < 60) return `${sec} s`;
  const d = Math.floor(sec / 86400);
  const h = Math.floor((sec % 86400) / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  const parts: string[] = [];
  if (d) parts.push(`${d} d`);
  if (h) parts.push(`${h} h`);
  if (m) parts.push(`${m} min`);
  if (s && !d && !h) parts.push(`${s} s`);
  return parts.join(" ");
}

const dt = new Intl.DateTimeFormat("pl-PL", { dateStyle: "short", timeStyle: "medium" });
export const dateTime = (epoch: number) => (epoch ? dt.format(new Date(epoch * 1000)) : "brak");

export function bytes(n: number): string {
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  if (n < 1024 ** 3) return `${(n / 1024 ** 2).toFixed(1)} MB`;
  return `${(n / 1024 ** 3).toFixed(2)} GB`;
}

export const num = (n: number, digits = 0) =>
  n.toLocaleString("pl-PL", { minimumFractionDigits: digits, maximumFractionDigits: digits });

export const STATUS: Record<string, string> = {
  oczekuje: "W kolejce",
  przetwarzanie: "W toku",
  zakonczone: "Gotowe",
  blad: "Błąd",
};

export function scope(j: { maskuj_twarze: boolean; anonimizuj_glos: boolean; maskuj_tekst_tablice: boolean }) {
  const s: string[] = [];
  if (j.maskuj_twarze) s.push("twarze");
  if (j.anonimizuj_glos) s.push("głos");
  if (j.maskuj_tekst_tablice) s.push("tekst i tablice");
  return s.join(", ");
}

export const RETENTION_PRESETS: { label: string; sec: number }[] = [
  { label: "5 sekund", sec: 5 },
  { label: "1 minuta", sec: 60 },
  { label: "15 minut", sec: 900 },
  { label: "1 godzina", sec: 3600 },
  { label: "6 godzin", sec: 21600 },
  { label: "1 dzień", sec: 86400 },
  { label: "3 dni", sec: 259200 },
  { label: "7 dni", sec: 604800 },
];
