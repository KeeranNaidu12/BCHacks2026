// Small JSON client for the Flask API. Sends the session cookie and, for anything
// that changes data, the CSRF token Flask expects in the X-CSRFToken header.

export type User = { id: number; name: string; email: string };
export type Group = {
  id: number;
  name: string;
  joinKeyword: string;
  householdCount: number;
  checkInActive: boolean;
  createdAt: string;
  /** "captain" runs the group; a "subcaptain" helps run its check-ins. */
  role?: "captain" | "subcaptain";
};
export type SubCaptain = { userId: number; name: string; email: string; addedAt: string };
export type Household = {
  id: number;
  groupId: number;
  address: string;
  lat: number | null;
  lng: number | null;
  needsMobility: boolean;
  needsNoVehicle: boolean;
  hasPets: boolean;
  needsMedicalEquipment: boolean;
  hasPriorityNeeds: boolean;
  notes: string | null;
  phone: string | null;
  backupPhone: string | null;
  optedOut: boolean;
  createdAt: string;
};
export type FieldErrors = Record<string, string[]>;

type ErrorBody = { error?: string; errors?: FieldErrors };

export class ApiError extends Error {
  constructor(
    public status: number,
    public body: ErrorBody,
  ) {
    super(body.error ?? `Request failed (${status})`);
  }

  get fieldErrors(): FieldErrors {
    return this.body.errors ?? {};
  }
}

let csrfToken: string | null = null;

async function getCsrfToken(): Promise<string> {
  if (!csrfToken) {
    const response = await fetch("/api/csrf", { credentials: "same-origin" });
    csrfToken = ((await response.json()) as { csrfToken: string }).csrfToken;
  }
  return csrfToken;
}

async function send(path: string, method: string, body: unknown): Promise<Response> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (method !== "GET") {
    headers["Content-Type"] = "application/json";
    headers["X-CSRFToken"] = await getCsrfToken();
  }
  return fetch(path, {
    method,
    headers,
    credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  let response = await send(path, method, body);
  if (response.status === 400 && response.headers.get("X-CSRF-Error")) {
    csrfToken = null; // token expired or session changed: fetch a fresh one and try once more
    response = await send(path, method, body);
  }
  if (response.status === 204) return undefined as T;
  const data = (await response.json().catch(() => ({}))) as T & ErrorBody;
  if (!response.ok) throw new ApiError(response.status, data);
  return data;
}

/** Only follow ?next= to a page on this site, never to another domain. */
export function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/";
}
