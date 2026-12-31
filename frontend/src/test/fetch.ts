import { act } from "@testing-library/react";
import { vi } from "vitest";

type FakeRequest = {
  url: URL;
  respond: (body: unknown, status?: number) => Promise<void>;
  respondError: (code: string, status: number) => Promise<void>;
  disconnect: () => Promise<void>;
};

/** fetch を差し替え、応答の順番と内容をテストから決められるようにする。 */
export function stubFetch(): FakeRequest[] {
  const requests: FakeRequest[] = [];
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    const { promise, resolve, reject } = Promise.withResolvers<Response>();
    init?.signal?.addEventListener("abort", () => reject(new Error("aborted")));
    const settle = (action: () => void) => act(async () => action());
    const respond = (body: unknown, status = 200) =>
      settle(() => resolve(Response.json(body, { status })));
    requests.push({
      url: new URL(url),
      respond,
      respondError: (code, status) => respond({ error: { code, message: "raw message" } }, status),
      disconnect: () => settle(() => reject(new TypeError("Failed to fetch"))),
    });
    return promise;
  });
  return requests;
}
