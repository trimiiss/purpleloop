"use client";

import { useCallback, useEffect, useState } from "react";
import { get } from "@/lib/api";

interface Loaded<T> {
  path: string;
  data?: T;
  error?: string;
}

/** Loads one API path. `reload` fetches it again and keeps the old data until then. */
export function useApi<T>(path: string) {
  const [loaded, setLoaded] = useState<Loaded<T>>({ path });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let current = true;
    get<T>(path).then(
      (data) => current && setLoaded({ path, data }),
      (error: Error) => current && setLoaded({ path, error: error.message }),
    );
    return () => {
      current = false;
    };
  }, [path, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  const { data, error } = loaded.path === path ? loaded : { data: undefined, error: undefined };
  return { data, error, reload };
}
