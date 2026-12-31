const EMPTY = "—";

// sv-SE は「2026-12-13 10:08:00」の形になる。
const jstFormat = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Asia/Tokyo",
  dateStyle: "short",
  timeStyle: "medium",
});

const countFormat = new Intl.NumberFormat("en-US");

export function formatDateTime(value: string | null): string {
  return value === null ? EMPTY : `${jstFormat.format(new Date(value))} JST`;
}

export function formatPercent(value: number | null): string {
  return value === null ? EMPTY : `${value.toFixed(1)}%`;
}

export function formatCount(value: number | null): string {
  return value === null ? EMPTY : countFormat.format(value);
}
