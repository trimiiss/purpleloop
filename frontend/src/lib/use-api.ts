"use client";

import { useCallback, useEffect, useState } from "react";
import { connect, get } from "@/lib/api";
import type { Demo } from "@/lib/demo";

interface Loaded<T> {
  path: string;
  data?: T;
  error?: string;
}

/** The built-in demo when it replaces the API, null when the API is live, undefined until known. */
export function useDemo() {
  const [demo, setDemo] = useState<Demo | null>();
  useEffect(() => {
    void connect().then(setDemo);
  }, []);
  return demo;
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
