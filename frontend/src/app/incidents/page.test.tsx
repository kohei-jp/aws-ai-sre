import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { IncidentSummary } from "@/lib/types";
import { stubFetch } from "@/test/fetch";
import { makeSummary } from "@/test/fixtures";
import { currentUrl, navigate } from "@/test/navigation";

import IncidentListPage from "./page";

vi.mock("next/navigation", () => import("@/test/navigation"));

let requests: ReturnType<typeof stubFetch>;

const A = makeSummary({ id: "01JF3Q8Z5N6V7W8X9Y0ZABAAAA", display_id: "INC-20261213-AAAA" });
const B = makeSummary({ id: "01JF3Q8Z5N6V7W8X9Y0ZABBBBB", display_id: "INC-20261213-BBBB" });
const C = makeSummary({ id: "01JF3Q8Z5N6V7W8X9Y0ZABCCCC", display_id: "INC-20261213-CCCC" });

function open(url = "/incidents") {
  navigate(url);
  render(<IncidentListPage />);
}

/** 何番目の取得かを指定して応答する。 */
function request(index: number) {
  const found = requests[index];
  expect(found, `${index + 1} 回目の取得`).toBeDefined();
  return found!;
}

function respond(index: number, items: IncidentSummary[], next_token: string | null = null) {
  return request(index).respond({ items, next_token });
}

const shownIds = () =>
  screen
    .queryAllByRole("link", { name: /INC-/ })
    .map((link) => /INC-\d+-\w+/.exec(link.textContent)?.[0]);
const click = (name: string) => userEvent.click(screen.getByRole("button", { name }));

beforeEach(() => {
  requests = stubFetch();
});

afterEach(() => {
  vi.useRealTimers();
});

// docs/05-ui/incident-list.md
describe("一覧の表示", () => {
  it("API が返した順に表示する", async () => {
    open();
    await respond(0, [B, A, C]);
    expect(shownIds()).toEqual([B, A, C].map((item) => item.display_id));
  });

  it("タブ名に画面の名前を入れる", () => {
    open();
    expect(document.title).toBe("Incident 一覧 | AWS AI SRE");
  });

  it("重大度、状態、番号とタイトル、検知時刻を表示する", async () => {
    open();
    await respond(0, [A]);
    const link = screen.getByRole("link", { name: /INC-/ });
    expect(link).toHaveTextContent(A.title);
    const row = within(screen.getByRole("row", { name: /INC-/ }));
    for (const text of ["緊急", "対応中", "2026-12-13 10:08:00 JST"]) {
      expect(row.getByText(text)).toBeVisible();
    }
  });

  it.each([
    ["/incidents", `/incidents/detail?id=${A.id}`],
    ["/incidents?status=open", `/incidents/detail?id=${A.id}&status=open`],
  ])("%s の行は %s へリンクする", async (url, href) => {
    open(url);
    await respond(0, [A]);
    expect(screen.getByRole("link", { name: /INC-/ })).toHaveAttribute("href", href);
  });

  const none = { conclusion: null, top_cause: null, top_cause_likelihood: null };
  it.each<[string, Partial<IncidentSummary>]>([
    ["分析待ち", { analysis_status: "pending", ...none }],
    ["分析中", { analysis_status: "running", ...none }],
    ["分析失敗", { analysis_status: "failed", ...none }],
    ["有力 環境変数の設定漏れ", {}],
    ["可能性あり 環境変数の設定漏れ", { top_cause_likelihood: "possible" }],
    ["原因不明", { conclusion: "inconclusive" }],
  ])("原因候補の列に「%s」と表示する", async (expected, overrides) => {
    open();
    await respond(0, [makeSummary(overrides)]);
    const headers = screen.getAllByRole("columnheader").map((cell) => cell.textContent);
    const column = headers.indexOf("原因候補 (AI の推定)");
    const cell = within(screen.getByRole("row", { name: /INC-/ })).getAllByRole("cell")[column];
    const texts = [...(cell?.querySelectorAll("span") ?? [])].map((span) => span.textContent);
    expect(texts.join(" ")).toBe(expected);
  });

  it("知らない列挙値はそのまま表示する", async () => {
    open();
    const unknown = { severity: "sev0", status: "archived", analysis_status: "queued" };
    await request(0).respond({ items: [{ ...A, ...unknown }], next_token: null });
    for (const value of Object.values(unknown)) {
      expect(screen.getByText(value)).toBeVisible();
    }
  });

  it("API の文字列に含まれる HTML タグを、文字として表示する", async () => {
    open();
    await respond(0, [makeSummary({ title: "<b>title</b>", top_cause: "<img src=x>" })]);
    expect(screen.getByText("<b>title</b>")).toBeVisible();
    expect(screen.getByText("<img src=x>")).toBeVisible();
  });

  it.each([
    [null, "該当する Incident はありません", "もっと見る"],
    ["token", "もっと見る", "該当する Incident はありません"],
  ])("0 件で next_token が %s なら「%s」を表示する", async (token, shown, hidden) => {
    open();
    await respond(0, [], token);
    expect(screen.getByText(shown)).toBeVisible();
    expect(screen.queryByText(hidden)).not.toBeInTheDocument();
  });
});

describe("絞り込み", () => {
  it("状態を選ぶと URL が変わり、その状態で取得し直す", async () => {
    open();
    await respond(0, [A]);
    expect(request(0).url.searchParams.get("status")).toBeNull();
    await click("影響収束");
    expect(currentUrl()).toBe("/incidents?status=mitigated");
    expect(request(1).url.searchParams.get("status")).toBe("mitigated");
    expect(screen.getByRole("button", { name: "影響収束" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await click("すべて");
    expect(currentUrl()).toBe("/incidents");
    expect(request(2).url.searchParams.get("status")).toBeNull();
  });

  it("変えた直後に、前の一覧を残さない", async () => {
    open();
    await respond(0, [A]);
    expect(shownIds()).toHaveLength(1);
    await click("対応中");
    expect(shownIds()).toHaveLength(0);
    expect(screen.getByText("読み込み中")).toBeVisible();
  });

  it("URL の status が定義外なら、すべてを取得する", () => {
    open("/incidents?status=unknown");
    expect(request(0).url.search).toBe("");
    expect(screen.getByRole("button", { name: "すべて" })).toHaveAttribute("aria-pressed", "true");
  });

  it("変える前に始めた取得の応答が後から届いても、表示しない", async () => {
    open();
    await click("対応中");
    await respond(1, [B]);
    await respond(0, [A]);
    expect(shownIds()).toEqual([B.display_id]);
  });
});

describe("続きの読み込み", () => {
  it("同じ status と next_token で取得し、末尾に足す", async () => {
    open("/incidents?status=open");
    await respond(0, [A], "token-1");
    await click("もっと見る");
    expect(Object.fromEntries(request(1).url.searchParams)).toEqual({
      status: "open",
      next_token: "token-1",
    });
    expect(screen.getByRole("button", { name: "もっと見る" })).toBeDisabled();
    await respond(1, [B], "token-2");
    await click("もっと見る");
    expect(request(2).url.searchParams.get("next_token")).toBe("token-2");
    await respond(2, [C]);
    expect(shownIds()).toEqual([A, B, C].map((item) => item.display_id));
    expect(screen.queryByRole("button", { name: "もっと見る" })).not.toBeInTheDocument();
  });

  it("失敗しても一覧を残し、再試行で続きを取得する", async () => {
    open();
    await respond(0, [A], "token-1");
    await click("もっと見る");
    await request(1).disconnect();
    expect(shownIds()).toEqual([A.display_id]);
    expect(screen.getByText("データを取得できませんでした")).toBeVisible();
    await click("再試行");
    expect(request(2).url.searchParams.get("next_token")).toBe("token-1");
    await respond(2, [B]);
    expect(shownIds()).toEqual([A.display_id, B.display_id]);
    expect(screen.queryByText("データを取得できませんでした")).not.toBeInTheDocument();
  });

  it("invalid_request なら、再試行で先頭から取得し直す", async () => {
    open();
    await respond(0, [A], "token-1");
    await click("もっと見る");
    await request(1).respondError("invalid_request", 422);
    await click("再試行");
    expect(request(2).url.search).toBe("");
    await respond(2, [C]);
    expect(shownIds()).toEqual([C.display_id]);
  });

  it("「更新」より前に始めた続きの応答は、先に届いても後に届いても表示しない", async () => {
    open();
    await respond(0, [A], "token-1");
    await click("もっと見る");
    await click("更新");
    await respond(1, [B]);
    expect(shownIds()).toEqual([A.display_id]);
    await respond(2, [C], "token-1");
    await click("もっと見る");
    await click("更新");
    await respond(4, [A], "token-1");
    await respond(3, [B]);
    expect(shownIds()).toEqual([A.display_id]);
  });
});

// docs/05-ui.md「データの取得」「読み込み中とエラー」
describe("取得の状態", () => {
  it("最初の読み込み中を表示する", () => {
    open();
    expect(screen.getByText("読み込み中")).toBeVisible();
  });

  it.each<[string, () => Promise<void>]>([
    ["通信の失敗", () => request(0).disconnect()],
    ["internal_error", () => request(0).respondError("internal_error", 500)],
    ["code を読めないエラー", () => request(0).respond({ message: "raw message" }, 503)],
  ])("%s で再試行を表示し、押すと取得し直す", async (_name, fail) => {
    open();
    await fail();
    expect(screen.getByText("データを取得できませんでした")).toBeVisible();
    expect(screen.queryByText(/raw message/)).not.toBeInTheDocument();
    await click("再試行");
    await respond(1, [A]);
    expect(shownIds()).toEqual([A.display_id]);
  });

  it("10 秒の時間切れで再試行を表示する", async () => {
    vi.useFakeTimers();
    open();
    await act(() => vi.advanceTimersByTimeAsync(10_000));
    expect(screen.getByRole("button", { name: "再試行" })).toBeVisible();
  });

  it("「更新」で取得し直し、取得時刻が変わる", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-12-14T00:45:00Z") });
    open();
    await respond(0, [A]);
    expect(screen.getByText("取得: 2026-12-14 09:45:00 JST")).toBeVisible();
    vi.setSystemTime(new Date("2026-12-14T00:46:00Z"));
    await click("更新");
    await respond(1, [B, A]);
    expect(screen.getByText("取得: 2026-12-14 09:46:00 JST")).toBeVisible();
    expect(shownIds()).toEqual([B.display_id, A.display_id]);
  });

  it("「更新」の取得中は「更新中」と表示し、押せないようにする", async () => {
    open();
    await respond(0, [A]);
    await click("更新");
    expect(screen.getByRole("button", { name: "更新中" })).toBeDisabled();
    await respond(1, [A]);
    expect(screen.getByRole("button", { name: "更新" })).toBeEnabled();
  });

  it("「更新」に失敗しても、表示中の一覧を残す", async () => {
    open();
    await respond(0, [A]);
    await click("更新");
    await request(1).respondError("internal_error", 500);
    expect(shownIds()).toEqual([A.display_id]);
    expect(screen.getByText("データを取得できませんでした")).toBeVisible();
  });

  it("操作のボタンは、絞り込みと更新だけにする", async () => {
    open();
    await respond(0, [A]);
    const names = screen.getAllByRole("button").map((button) => button.textContent);
    expect(names.sort()).toEqual(["すべて", "対応中", "影響収束", "解決済み", "更新"].sort());
  });
});
