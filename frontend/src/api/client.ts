import type {
  Alert,
  AlertMetrics,
  AlertPolicy,
  AuditEntry,
  BookingProgress,
  BookingResponse,
  BookingRequest,
  Concept,
  Health,
  Outcome,
  RulesResponse,
  StaffMember,
  TelegramLink,
  TelegramStatus,
  TokenResponse,
  TriageRequest,
  TriageResponse,
} from "./types";

export const API_PREFIX = "/api/v1";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly retryAfter?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type TokenProvider = () => string | null;
type UnauthorizedHandler = () => void;

let getToken: TokenProvider = () => null;
let onUnauthorized: UnauthorizedHandler = () => undefined;

export function configureAuth(provider: TokenProvider, handler: UnauthorizedHandler): void {
  getToken = provider;
  onUnauthorized = handler;
}

export function authHeader(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

const FIELD_NAMES: Record<string, string> = {
  text: "Symptom description",
  age_years: "Age",
  comorbidities: "Known conditions",
  patient_id: "Patient ID",
  contact_phone: "Phone number",
};

export async function errorFromResponse(res: Response): Promise<ApiError> {
  let message = `Request failed (${res.status})`;
  try {
    const body = await res.json();
    if (Array.isArray(body.detail) && body.detail.length > 0) {
      const first = body.detail[0];
      const field = Array.isArray(first.loc) ? String(first.loc[first.loc.length - 1]) : "";
      message = `${FIELD_NAMES[field] ?? "Input"}: ${first.msg}`;
    } else if (typeof body.detail === "string") {
      message = body.detail.charAt(0).toUpperCase() + body.detail.slice(1);
    }
  } catch {
    /* non-JSON error body: keep the generic message */
  }
  if (res.status === 429) message = "Too many requests. Please wait a moment and try again.";
  const retry = Number(res.headers.get("Retry-After"));
  return new ApiError(res.status, message, Number.isFinite(retry) && retry > 0 ? retry : undefined);
}

export type Failure = "offline" | "busy" | "invalid" | "notFound" | "other";

/** What went wrong, for the patient pages: they word it in the patient's language, not in the English message. */
export function failureOf(e: unknown): Failure {
  if (!(e instanceof ApiError)) return "other";
  switch (e.status) {
    case 0: return "offline";
    case 404: return "notFound";
    case 422: return "invalid";
    case 429: return "busy";
    default: return "other";
  }
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const url = path === "/health" ? path : API_PREFIX + path;
  let res: Response;
  try {
    res = await fetch(url, {
      ...init,
      headers: { "Content-Type": "application/json", ...authHeader(), ...(init.headers ?? {}) },
    });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Is the backend running?");
  }
  if (res.status === 401 && getToken()) onUnauthorized();
  if (!res.ok) throw await errorFromResponse(res);
  if (res.status === 204) return undefined as T;     // no content (e.g. DELETE)
  return (await res.json()) as T;
}

const post = <T>(path: string, body: unknown) => request<T>(path, { method: "POST", body: JSON.stringify(body) });
const patch = <T>(path: string, body: unknown) => request<T>(path, { method: "PATCH", body: JSON.stringify(body) });

export const api = {
  health: () => request<Health>("/health"),
  triage: (body: TriageRequest) => post<TriageResponse>("/triage", body),
  book: (body: BookingRequest) => post<BookingResponse>("/bookings", body),
  /** POST so the reference stays out of URLs and logs. */
  track: (reference: string) => post<BookingProgress>("/bookings/track", { reference }),
  login: (username: string, password: string) => post<TokenResponse>("/auth/login", { username, password }),
  alerts: () => request<Alert[]>("/alerts"),
  alertPolicy: () => request<AlertPolicy>("/alerts/policy"),
  acknowledge: (alertId: string, note?: string) =>
    post<Alert>(`/alerts/${encodeURIComponent(alertId)}/acknowledge`, note ? { note } : {}),
  /** An unanswered call to the patient (acknowledges an open alert). */
  recordAttempt: (alertId: string, note?: string) =>
    post<Alert>(`/alerts/${encodeURIComponent(alertId)}/attempts`, note ? { note } : {}),
  /** How the request ended: closes the loop. */
  resolve: (alertId: string, outcome: Outcome, note?: string, safetyNet = false) =>
    post<Alert>(`/alerts/${encodeURIComponent(alertId)}/resolve`, { outcome, safety_net: safetyNet, ...(note ? { note } : {}) }),
  alertMetrics: (hours = 24) => request<AlertMetrics>(`/alerts/metrics?hours=${hours}`),
  /** Connect Telegram: the signed-in clinician's own chat for alert pages. */
  telegramStatus: () => request<TelegramStatus>("/telegram"),
  telegramLink: () => post<TelegramLink>("/telegram/link", {}),
  telegramUnlink: () => request<undefined>("/telegram/link", { method: "DELETE" }),
  staff: () => request<StaffMember[]>("/staff"),
  setDuty: (staffId: string, onDuty: boolean) =>
    patch<StaffMember>(`/staff/${encodeURIComponent(staffId)}`, { on_duty: onDuty }),
  concepts: (lang = "en") => request<Concept[]>(`/ontology/concepts?lang=${lang}`),
  rules: () => request<RulesResponse>("/rules"),
  audit: (limit = 200) => request<AuditEntry[]>(`/audit?limit=${limit}`),
};
