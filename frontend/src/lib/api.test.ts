import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getIncident, listIncidents } from "./api";

const fetchMock = vi.fn<typeof fetch>();

function requestedUrl(): URL {
  return new URL(String(fetchMock.mock.calls[0]?.[0] ?? "http://not-called"));
}

/** 中断されるまで応答しない fetch。 */
const neverResponds: typeof fetch = (_url, init) =>
  new Promise((_resolve, reject) => {
    init?.signal?.addEventListener("abort", () => reject(new Error("aborted")));
  });

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.useRealTimers();
});

describe("listIncidents", () => {
  it("条件がなければ、クエリを付けずに取得する", async () => {
    const page = { items: [], next_token: "next" };
    fetchMock.mockResolvedValue(Response.json(page));
    expect(await listIncidents({})).toEqual(page);
    expect(requestedUrl().href).toBe("http://localhost:8000/api/v1/incidents");
  });

  it("status と next_token を渡す", async () => {
    fetchMock.mockResolvedValue(Response.json({ items: [], next_token: null }));
    await listIncidents({ status: "open", nextToken: "a+b=" });
    expect(Object.fromEntries(requestedUrl().searchParams)).toEqual({
      status: "open",
      next_token: "a+b=",
    });
  });
});

describe("getIncident", () => {
  it("id を指定して取得する", async () => {
    fetchMock.mockResolvedValue(Response.json({ id: "X" }));
    expect(await getIncident("X")).toEqual({ id: "X" });
    expect(requestedUrl().pathname).toBe("/api/v1/incidents/X");
  });
});

// docs/04-api.md「エラー」、docs/05-ui.md「データの取得」
describe("取得の失敗", () => {
  it("API の code を返す", async () => {
    fetchMock.mockResolvedValue(
      Response.json(
        { error: { code: "incident_not_found", message: "Incident not found." } },
        { status: 404 },
      ),
    );
    await expect(getIncident("X")).rejects.toMatchObject({ code: "incident_not_found" });
  });

  it.each([
    ["JSON ではない応答", () => Promise.resolve(new Response("Bad Gateway", { status: 502 }))],
    [
      "code のない応答",
      () => Promise.resolve(Response.json({ message: "Too Many Requests" }, { status: 429 })),
    ],
    ["通信の失敗", () => Promise.reject(new TypeError("Failed to fetch"))],
    ["成功なのに JSON ではない応答", () => Promise.resolve(new Response("<html>"))],
  ])("%s は internal_error として扱う", async (_name, respond) => {
    fetchMock.mockImplementation(respond);
    await expect(listIncidents({})).rejects.toMatchObject({ code: "internal_error" });
  });

  it("10 秒待っても応答がなければ失敗にする", async () => {
    vi.useFakeTimers();
    fetchMock.mockImplementation(neverResponds);
    const onError = vi.fn();
    void listIncidents({}).catch(onError);
    await vi.advanceTimersByTimeAsync(9_999);
    expect(onError).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);
    expect(onError).toHaveBeenCalledWith(expect.objectContaining({ code: "internal_error" }));
  });
});
