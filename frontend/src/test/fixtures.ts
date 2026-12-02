import type { Alert, BookingResponse, Finding, TriageResponse } from "../api/types";

export function finding(over: Partial<Finding> = {}): Finding {
  return {
    sctid: "29857009", key: "chest_pain", fsn: "Chest pain (finding)", term: "Chest pain",
    body_system: "cardiovascular", evidence: "chest pain", span: [0, 10], modifiers: [],
    source: "lexicon", confidence: 0.95, negation_cue: null, temporal_cue: null, ...over,
  };
}

export function triage(over: Partial<TriageResponse> = {}): TriageResponse {
  return {
    assessment_id: "a-1", created_at: "2026-12-02T10:00:00Z",
    language: { detected: "en", confidence: 1, mixed: false, response_language: "en" },
    normalized_text: "chest pain",
    priority: { level: 2, code: "EMERGENT", color: "ORANGE", label: "Emergent", score: 72, max_wait_minutes: 10, raised_by_rule: true },
    findings: [finding()], negated_findings: [], historical_findings: [], fired_rules: [], flags: [],
    score_breakdown: [{ component: "finding", reference: "chest_pain", points: 60, detail: "" }],
    demographics: { age_years: null, sex: null, pregnant: false, postpartum: false, comorbidities: [], sources: {} },
    vitals: { temperature_c: null }, recommendation: "Call now", requires_human_review: false, review_reasons: [],
    confidence: 0.95, processing_ms: 2, versions: { rules: "r2" }, disclaimer: "prototype", ...over,
  };
}

export function alert(over: Partial<Alert> = {}): Alert {
  return {
    alert_id: "ALR-1", priority: "HIGH", status: "DISPATCHED", title: "P2 EMERGENT", summary: "s",
    triage_level: 2, flags: [], details: {}, booking_id: null, patient_id: null, language: "en", assessment_id: "a",
    assigned_to: "D-01", escalation_step: 0, created_at: "2026-12-02T10:00:00Z", ack_deadline: null,
    acknowledged_by: null, history: [], ...over,
  };
}

export function booking(over: Partial<BookingResponse> = {}): BookingResponse {
  return {
    booking_id: "BK-1", patient_id: "WEB-1", status: "CONFIRMED", created_at: "2026-12-02T10:00:00Z",
    routing: { action: "STANDARD_BOOKING", intercepted: false, alert_priority: null, reason: "" },
    appointment: { slot_start: "2026-12-02T13:00:00Z", slot_type: "standard", clinician_role: "general_practitioner" },
    alert_id: null, message: "Appointment request recorded.", triage: triage(), ...over,
  };
}
