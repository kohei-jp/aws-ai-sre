// next/navigation の代わり。URL を 1 つ持ち、変わったら画面を描き直す。
import { useMemo, useSyncExternalStore } from "react";

let current = "/";
const listeners = new Set<() => void>();

export function currentUrl(): string {
  return current;
}

export function navigate(url: string): void {
  current = url;
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

const router = { push: navigate, replace: navigate };

export const useRouter = () => router;

export function useSearchParams(): URLSearchParams {
  const url = useSyncExternalStore(subscribe, currentUrl);
  return useMemo(() => new URL(url, "http://localhost").searchParams, [url]);
}
