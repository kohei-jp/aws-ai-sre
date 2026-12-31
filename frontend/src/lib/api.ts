import type { Incident, IncidentPage, IncidentStatus } from "./types";

export class ApiError extends Error {
  constructor(readonly code: string) {
    super(code);
  }
}

export async function listIncidents(params: {
  status?: IncidentStatus;
  nextToken?: string;
}): Promise<IncidentPage> {
  void params;
  return { items: [], next_token: null };
}

export async function getIncident(id: string): Promise<Incident | null> {
  void id;
  return null;
}
