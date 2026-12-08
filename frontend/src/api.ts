export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function messageFrom(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d) && d.length) return "Sprawdź poprawność pól formularza.";
  }
  if (status === 413) return "Plik jest za duży.";
  if (status >= 500) return "Błąd serwera. Spróbuj ponownie za chwilę.";
  return `Żądanie nie powiodło się (${status}).`;
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, ...rest } = init;
  const res = await fetch(`/api${path}`, {
    credentials: "same-origin",
    ...rest,
    headers: json !== undefined ? { "Content-Type": "application/json", ...(rest.headers || {}) } : rest.headers,
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  const body = res.headers.get("content-type")?.includes("json") ? await res.json() : null;
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/auth/")) window.dispatchEvent(new Event("or:unauthorized"));
    throw new ApiError(res.status, messageFrom(body, res.status));
  }
  return body as T;
}

/** Wysyłka pliku z postępem (fetch nie raportuje postępu uploadu). */
export function upload<T>(path: string, form: FormData, onProgress: (frac: number) => void): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api${path}`);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onload = () => {
      let body: unknown = null;
      try { body = JSON.parse(xhr.responseText); } catch { /* brak JSON */ }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as T);
      else reject(new ApiError(xhr.status, messageFrom(body, xhr.status)));
    };
    xhr.onerror = () => reject(new ApiError(0, "Brak połączenia z serwerem."));
    xhr.send(form);
  });
}

export type User = {
  id: number;
  login: string;
  rola: "operator" | "administrator";
  dzienny_limit_sek: number;
  wykorzystany_czas_dzis_sek: number;
  pozostalo_sek: number;
  reset_limitu_epoch: number;
  aktywny?: boolean;
  aktywne_2fa?: boolean;
};

export type Stats = {
  wyciete_slowa: number;
  srednia_wydajnosc_fps: number;
  przetworzone_dane_gb: number;
  zamaskowane_twarze: number;
  zamaskowane_teksty: number;
};

export type Job = {
  id: number;
  typ_zrodla: "plik" | "rtsp";
  nazwa: string;
  format: string | null;
  rozdzielczosc: string | null;
  maskuj_twarze: boolean;
  anonimizuj_glos: boolean;
  maskuj_tekst_tablice: boolean;
  id_wzorca_reportera: number | null;
  retencja_sek: number;
  status: "oczekuje" | "przetwarzanie" | "zakonczone" | "blad";
  postep: number;
  komunikat: string | null;
  utworzono: number;
  start_epoch: number;
  koniec_epoch: number;
  plik: null | {
    dostepny: boolean;
    wygasa_epoch: number;
    rozmiar_bajt: number;
    czas_trwania_sek: number;
    rozszerzenie: string;
  };
  statystyki: Stats | null;
};

export type Reporter = { id: number; nazwa: string; liczba_zdjec: number; utworzono: number };
