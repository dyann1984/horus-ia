"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    if (!path) return;
    const stop = new AbortController();
    api<T>(path, undefined, stop.signal)
      .then((d) => { setData(d); setError(""); })
      .catch((e: Error) => { if (!stop.signal.aborted) setError(e.message); });
    return () => stop.abort();
  }, [path, turn]);
  return { data, error, reload: useCallback(() => setTurn((t) => t + 1), []) };
}
