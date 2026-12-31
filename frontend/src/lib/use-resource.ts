import { useCallback, useEffect, useRef, useState } from "react";

import type { ApiError } from "./api";

type State<T> = {
  data: T | null;
  failed: ApiError | null;
  loading: boolean;
  fetchedAt: string | null;
};

/**
 * 画面を開いたときにデータを取得する。
 *
 * - reload に失敗しても、表示中の data を残す。
 * - 古い取得の応答は、後から届いても使わない。
 * - load が変わっても data は消えない。別のデータに切り替えるときは、key で部品を作り直す。
 */
export function useResource<T>(load: () => Promise<T>) {
  const [state, setState] = useState<State<T>>({
    data: null,
    failed: null,
    loading: true,
    fetchedAt: null,
  });
  const latest = useRef(0);

  const start = useCallback(() => {
    const ticket = ++latest.current;
    load().then(
      (data) => {
        if (ticket !== latest.current) return;
        setState({ data, failed: null, loading: false, fetchedAt: new Date().toISOString() });
      },
      (error: ApiError) => {
        if (ticket !== latest.current) return;
        setState((previous) => ({ ...previous, failed: error, loading: false }));
      },
    );
  }, [load]);

  useEffect(start, [start]);

  const reload = useCallback(() => {
    setState((previous) => ({ ...previous, failed: null, loading: true }));
    start();
  }, [start]);

  return { ...state, reload };
}
