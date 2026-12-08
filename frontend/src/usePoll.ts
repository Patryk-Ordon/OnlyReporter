import { useCallback, useEffect, useState } from "react";

/** Pobiera dane i odświeża je co `ms`, dopóki `active` zwraca true. */
export function usePoll<T>(load: () => Promise<T>, ms: number, active: (d: T | null) => boolean = () => true) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");

  const reload = useCallback(async () => {
    try {
      setData(await load());
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
  }, [load]);

  useEffect(() => {
    reload();
  }, [reload]);

  useEffect(() => {
    if (!active(data)) return;
    const t = window.setTimeout(reload, ms);
    return () => window.clearTimeout(t);
  }, [data, ms, reload, active]);

  return { data, error, reload };
}
