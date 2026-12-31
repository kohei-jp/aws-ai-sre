import type { IncidentStatus } from "./types";

export const INCIDENT_STATUSES: readonly IncidentStatus[] = ["open", "mitigated", "resolved"];

/** URL の status を読む。定義外の値は、絞り込みなしとして扱う。 */
export function parseStatus(value: string | null): IncidentStatus | undefined {
  return INCIDENT_STATUSES.find((status) => status === value);
}

export function listHref(status?: IncidentStatus): string {
  return status ? `/incidents?status=${status}` : "/incidents";
}

/** 一覧へ戻ったときに絞り込みを保つため、詳細画面の URL にも status を付ける。 */
export function detailHref(id: string, status?: IncidentStatus): string {
  const query = new URLSearchParams({ id });
  if (status) query.set("status", status);
  return `/incidents/detail?${query}`;
}

export function isUlid(value: string): boolean {
  return /^[0-7][0-9A-HJKMNP-TV-Z]{25}$/.test(value);
}
