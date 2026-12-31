import type { ErrorCode, Incident, IncidentPage, IncidentStatus } from "./types";

const BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const TIMEOUT_MS = 10_000;

/** 通信の失敗、時間切れ、code を読めないエラーも internal_error にそろえる。 */
export class ApiError extends Error {
  // API が後から増やした code も受け取れるように、string も許す。
  constructor(readonly code: ErrorCode | (string & {})) {
    super(code);
  }
}

export function listIncidents(params: {
  status?: IncidentStatus;
  nextToken?: string;
}): Promise<IncidentPage> {
  const query = new URLSearchParams();
  if (params.status) query.set("status", params.status);
  if (params.nextToken) query.set("next_token", params.nextToken);
  return get(`/api/v1/incidents${query.size > 0 ? `?${query}` : ""}`);
}

export function getIncident(id: string): Promise<Incident> {
  return get(`/api/v1/incidents/${encodeURIComponent(id)}`);
}

async function get<T>(path: string): Promise<T> {
  // 本文の受信も時間の制限に含めるため、JSON を読み終えるまで中断できるようにする。
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const response = await fetch(`${BASE_URL}${path}`, { signal: controller.signal });
    const body: unknown = await response.json();
    if (!response.ok) throw new ApiError(readCode(body));
    return body as T;
  } catch (error) {
    throw error instanceof ApiError ? error : new ApiError("internal_error");
  } finally {
    clearTimeout(timer);
  }
}

function readCode(body: unknown): string {
  const code = (body as { error?: { code?: unknown } } | null)?.error?.code;
  return typeof code === "string" ? code : "internal_error";
}
