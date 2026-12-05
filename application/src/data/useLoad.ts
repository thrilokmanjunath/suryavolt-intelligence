import { useCallback, useEffect, useState } from "react";
import { clearCache } from "./load";

export interface LoadState<T> {
  data: T | null;
  error: Error | null;
  loading: boolean;
  retry: () => void;
}

/** Run an async loader, exposing loading / error / retry for skeleton and error states. */
export function useLoad<T>(loader: () => Promise<T>, deps: unknown[] = []): LoadState<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [loading, setLoading] = useState(true);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(null);
    loader()
      .then((d) => { if (alive) { setData(d); setLoading(false); } })
      .catch((e: unknown) => { if (alive) { setError(e instanceof Error ? e : new Error(String(e))); setLoading(false); } });
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce]);

  const retry = useCallback(() => { clearCache(); setNonce((n) => n + 1); }, []);
  return { data, error, loading, retry };
}
