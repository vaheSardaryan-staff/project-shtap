// Mirrors app/api/schemas.py.

export type Lang = "hy" | "ru" | "en";
export type Level = 1 | 2 | 3 | 4 | 5;
export type AlertPriority = "CRITICAL" | "HIGH" | "NORMAL";
export type AlertStatus = "QUEUED" | "DISPATCHED" | "ESCALATED" | "ACKNOWLEDGED" | "UNASSIGNED" | "RESOLVED";
/** How a clinician closed the loop on a call-back or review (POST /alerts/{id}/resolve). */
export type Outcome = "EMERGENCY_CARE" | "SEEN_TODAY" | "APPOINTMENT_BOOKED" | "ADVICE_GIVEN" | "NOT_REACHED" | "OTHER";
export type Role = "nurse" | "physician" | "admin";

export interface PatientInfo {
  age_years?: number;
  sex?: "female" | "male";
  pregnant?: boolean;
  postpartum?: boolean;
  comorbidities: string[];
}

export interface TriageRequest {
  text: string;
  language?: Lang;
  patient: PatientInfo;
}

export interface BookingRequest extends TriageRequest {
  patient_id: string;
  contact_phone?: string;
  contact_name?: string;
}

/** Words of the patient's text a finding was read from. Offsets count Unicode code points, not UTF-16 units. */
export interface Highlight {
  start: number;
  end: number;
  status: "present" | "negated" | "historical";
  key: string;
  term: string;
  approximate: boolean;
}

export interface Finding {
  sctid: string;
  key: string;
  fsn: string;
  term: string;
  body_system: string;
  evidence: string;
  span: [number, number];
  modifiers: string[];
  source: "lexicon" | "semantic" | "vital";
  confidence: number;
  negation_cue: string | null;
  temporal_cue: string | null;
}

export interface FiredRule {
  id: string;
  title: string;
  category: string;
  add: number;
  floor: number | null;
  flags: string[];
  rationale: string;
  /** Patient details the rule needed: "age", "sex", "pregnant", "postpartum", "temperature" or a condition key. */
  patient_factors?: string[];
}

export interface ScoreComponent {
  component: "finding" | "modifier" | "burden" | "rule";
  reference: string;
  points: number;
  detail: string;
}

export interface TriageResponse {
  assessment_id: string;
  created_at: string;
  /** `romanized`: Armenian or Russian typed in Latin letters, read after transliteration (normalized_text). */
  language: { detected: string; confidence: number; mixed: boolean; response_language: Lang; romanized?: boolean };
  normalized_text: string;
  priority: {
    level: Level;
    code: string;
    color: string;
    label: string;
    score: number;
    max_wait_minutes: number;
    raised_by_rule: boolean;
  };
  findings: Finding[];
  negated_findings: Finding[];
  historical_findings: Finding[];
  fired_rules: FiredRule[];
  flags: string[];
  score_breakdown: ScoreComponent[];
  demographics: {
    age_years: number | null;
    sex: string | null;
    pregnant: boolean;
    postpartum: boolean;
    comorbidities: string[];
    sources: Record<string, string>;
    /** Details that cannot all be true (form and text combined); the request is then held for a nurse. */
    conflicts?: string[];
  };
  vitals: { temperature_c: number | null };
  recommendation: string;
  requires_human_review: boolean;
  review_reasons: string[];
  confidence: number;
  processing_ms: number;
  versions: Record<string, string>;
  disclaimer: string;
  /** The text as the server received it; `highlights` index into it. */
  source_text?: string;
  highlights?: Highlight[];
}

export type BookingStatus =
  | "CONFIRMED"
  | "FAST_TRACKED"
  | "INTERCEPTED_EMERGENCY"
  | "INTERCEPTED_CALLBACK"
  | "PENDING_NURSE_REVIEW";

export interface BookingResponse {
  booking_id: string;
  patient_id: string;
  status: BookingStatus;
  created_at: string;
  routing: { action: string; intercepted: boolean; alert_priority: AlertPriority | null; reason: string };
  appointment: { slot_start: string; slot_type: string; clinician_role: string } | null;
  alert_id: string | null;
  message: string;
  triage: TriageResponse;
}

export type ProgressStepKey = "received" | "appointment" | "notified" | "escalated" | "handling" | "resolved";

/** A request as the patient may see it by its reference: the stage only, nothing personal. */
export interface BookingProgress {
  reference: string;
  status: BookingStatus;
  action: string;
  triage_level: Level;
  created_at: string;
  /** The first step still to happen, or "complete". */
  stage: ProgressStepKey | "complete";
  steps: { key: ProgressStepKey; done: boolean; at: string | null }[];
  appointment: { slot_start: string; slot_type: string; clinician_role: string } | null;
  /** Role of the clinician handling it (triage_nurse, physician, senior_physician), never a name. */
  handled_by: string | null;
}

/** GET /alerts/policy: the server's escalation timing (shorter in a demo). */
export interface AlertPolicy {
  ack_timeouts: Partial<Record<AlertPriority, number>>;
  max_reminders: number;
  /** Unanswered calls required before a request may be closed as "not reached". */
  min_contact_attempts?: number;
}

/** GET /telegram: the signed-in clinician's Telegram connection (only the name, never the chat ID). */
export interface TelegramStatus {
  enabled: boolean;
  can_link: boolean;
  linked: boolean;
  display: string | null;
  linked_at: string | null;
}

/** POST /telegram/link: a one-time deep link, valid for 10 minutes. */
export interface TelegramLink {
  url: string;
  expires_at: string;
}

export interface AlertOutcome {
  code: Outcome;
  /** Staff ID of the clinician who recorded it. */
  by: string;
  at: string;
  note: string | null;
  /** The patient was told to call again, or 103 / 112, if things get worse. */
  safety_net?: boolean;
}

export interface TimeSummary {
  /** Seconds. */
  median: number | null;
  p90: number | null;
}

export interface PriorityMetrics {
  raised: number;
  waiting: number;
  in_progress: number;
  resolved: number;
  escalated: number;
  overdue: number;
  target_seconds: number;
  acknowledged_within_target: number;
  time_to_acknowledge: TimeSummary;
  time_to_first_contact: TimeSummary;
  time_to_resolve: TimeSummary;
}

/** GET /alerts/metrics: response times measured from the moment each alert was raised. */
export interface AlertMetrics {
  hours: number;
  since: string;
  priorities: Record<AlertPriority, PriorityMetrics>;
  outcomes: Record<Outcome, number>;
}

export interface AlertEvent {
  at: string;
  event: string;
  detail: string;
}

export interface AlertDetails {
  findings?: { sctid: string; term: string; modifiers: string[] }[];
  conflicts?: string[];
  age_years?: number | null;
  pregnant?: boolean;
  postpartum?: boolean;
  contact_phone?: string | null;
  contact_name?: string | null;
  patient_text?: string;
  language?: string;
  romanized?: boolean;
  read_as?: string;
  score?: number;
  rules?: string[];
  booking_status?: BookingStatus;
}

export interface Alert {
  alert_id: string;
  priority: AlertPriority;
  status: AlertStatus;
  title: string;
  summary: string;
  triage_level: Level;
  flags: string[];
  details: AlertDetails;
  booking_id: string | null;
  patient_id: string | null;
  language: string | null;
  assessment_id: string;
  assigned_to: string | null;
  escalation_step: number;
  created_at: string;
  ack_deadline: string | null;
  acknowledged_by: string | null;
  /** Unanswered calls to the patient so far. */
  contact_attempts?: number;
  /** Set once the request is resolved. */
  outcome?: AlertOutcome | null;
  history: AlertEvent[];
}

export interface StaffMember {
  staff_id: string;
  name: string;
  role: string;
  languages: string[];
  on_duty: boolean;
  escalation_rank: number;
}

export interface User {
  username: string;
  display_name: string;
  role: Role;
  staff_id: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: User;
}

export interface Concept {
  sctid: string;
  key: string;
  fsn: string;
  semantic_tag: string;
  body_system: string;
  term: string;
  terms: Record<Lang, string>;
  acuity_weight: number;
  /** Direct SNOMED CT IS-A parents in the International Edition (snomed_ct_hierarchy.yaml). */
  is_a: { sctid: string; term: string }[];
}

export interface RuleInfo {
  id: string;
  title: string;
  category: string;
  add: number;
  floor: number | null;
  flags: string[];
  concepts: string[];
  /** SNOMED CT expression constraints such as "<< 131148009 |Bleeding|", expanded into `concepts`. */
  snomed_constraints: string[];
  rationale: string;
}

export interface RulesResponse {
  version: string;
  levels: { level: Level; code: string; color: string; min_score: number; max_wait_minutes: number }[];
  modifier_adjustments: Record<string, number>;
  rules: RuleInfo[];
}

export interface AuditEntry {
  id: number | null;
  at: string;
  actor: string;
  action: string;
  entity_type: string;
  entity_id: string;
  detail: string;
}

export interface Health {
  status: string;
  version: string;
  versions: Record<string, string>;
  concepts: number;
  rules: number;
  database: string;
}
