import { describe, expect, it } from "vitest";

import { formatCount, formatDateTime, formatPercent } from "./format";

// docs/05-ui.md「表示の形式」
describe("表示の形式", () => {
  it("実行環境のタイムゾーンに関係なく JST で表示する", () => {
    const original = process.env.TZ;
    try {
      for (const timeZone of ["America/New_York", "UTC", "Asia/Tokyo"]) {
        process.env.TZ = timeZone;
        expect(formatDateTime("2026-12-13T01:08:00Z")).toBe("2026-12-13 10:08:00 JST");
        expect(formatDateTime("2026-12-13T15:00:00Z")).toBe("2026-12-14 00:00:00 JST");
      }
    } finally {
      process.env.TZ = original;
    }
  });

  it("エラー率は小数第 1 位まで表示する", () => {
    expect(formatPercent(18.4)).toBe("18.4%");
    expect(formatPercent(6)).toBe("6.0%");
  });

  it("件数は 3 桁ごとに区切る", () => {
    expect(formatCount(3120)).toBe("3,120");
    expect(formatCount(0)).toBe("0");
  });

  it("null は — と表示する", () => {
    expect([formatDateTime(null), formatPercent(null), formatCount(null)]).toEqual(["—", "—", "—"]);
  });
});
