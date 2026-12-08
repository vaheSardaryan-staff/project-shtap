import {
  IconAlertCircle, IconArrowLeft, IconCalendarPlus, IconFileText, IconHistory, IconPhone, IconSend, IconUser, IconUserCircle, IconWaveSine,
} from "@tabler/icons-react";
import {
  MPAccordion, MPAccordionItem, MPAlert, MPButton, MPCard, MPChip, MPDialog, MPDialogClose, MPNumberField, MPSelect, MPTextField,
} from "material-plus-ui";
import { useState } from "react";
import { api } from "../api/client";
import type { BookingResponse, Lang, PatientInfo, TriageRequest, TriageResponse } from "../api/types";
import { DemoSection, ForClinics, HeroSteps, LandingNote, UrgencyScale } from "../components/Landing";
import { notRecognised, ResultCard } from "../components/ResultCard";
import { rememberReference, useTrack } from "../components/TrackRequest";
import { Tag, usePhone } from "../components/ui";
import { LANDING } from "../i18n/landing";
import { browserLang, CONDITION_LABEL, EXAMPLES, FORM_TEXT, NOT_UNDERSTOOD, RESULT_TEXT, t } from "../i18n/patient";

const COMORBIDITIES = ["diabetes", "heart_disease", "hypertension", "asthma", "copd", "immunocompromised"];

function newPatientId(): string {
  return `WEB-${crypto.getRandomValues(new Uint32Array(1))[0]!.toString(36).toUpperCase()}`;
}

export function SymptomCheckerPage() {
  const [lang] = useState<Lang>(browserLang);
  const [text, setText] = useState("");
  const [age, setAge] = useState<number | null>(null);
  const [sex, setSex] = useState<string | null>(null);
  const [pregnant, setPregnant] = useState(false);
  const [postpartum, setPostpartum] = useState(false);
  const [conditions, setConditions] = useState<string[]>([]);
  const [busy, setBusy] = useState<"triage" | "book" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<TriageResponse | null>(null);
  const [booking, setBooking] = useState<BookingResponse | null>(null);
  // The exact request that produced `result`: an appointment request books what was checked, not later edits.
  const [checked, setChecked] = useState<TriageRequest | null>(null);
  const [resultOpen, setResultOpen] = useState(false);
  const [step, setStep] = useState<"result" | "contact">("result");
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [contactTried, setContactTried] = useState(false);
  const [bookError, setBookError] = useState<string | null>(null);
  const phoneScreen = usePhone();
  const openTracker = useTrack();

  const patient = (): PatientInfo => ({
    comorbidities: conditions,
    ...(age !== null && { age_years: age }),
    ...(sex && { sex: sex as "female" | "male" }),
    ...(pregnant && { pregnant: true }),
    ...(postpartum && { postpartum: true }),
  });

  const check = async () => {
    setBusy("triage");
    setError(null);
    try {
      // No language is sent: the server detects it from the text and answers in it.
      const body: TriageRequest = { text: text.trim(), patient: patient() };
      setResult(await api.triage(body));
      setBooking(null);
      setChecked(body);
      setStep("result");
      setBookError(null);
      setContactTried(false);
      setResultOpen(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const nameMissing = name.trim() === "";
  const phoneMissing = phone.trim() === "";
  const phoneInvalid = !phoneMissing && !/^\+?[\d\s\-()]{5,32}$/.test(phone.trim());

  /** The checked text and details, plus contact details, go through the booking router (which may intercept). */
  const book = async () => {
    setContactTried(true);
    if (!checked || nameMissing || phoneMissing || phoneInvalid) return;
    setBusy("book");
    setBookError(null);
    try {
      const b = await api.book({ ...checked, patient_id: newPatientId(), contact_name: name.trim(), contact_phone: phone.trim() });
      setResult(b.triage);
      setBooking(b);
      rememberReference(b.booking_id, b.triage.language.response_language);
      setStep("result");
    } catch (e) {
      setBookError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  /** From the booked result to its live status: one dialog at a time. */
  const followRequest = (reference: string) => {
    setResultOpen(false);
    openTracker(reference, resultLang);
  };

  /** Back to the text box, with the cursor at the end, once the dialog has handed focus back. */
  const editDescription = () => {
    setResultOpen(false);
    window.setTimeout(() => {
      const box = document.getElementById("symptoms") as HTMLTextAreaElement | null;
      box?.focus();
      box?.setSelectionRange(box.value.length, box.value.length);
    }, 300);
  };

  const canSubmit = text.trim().length >= 2 && busy === null;
  // The result speaks the language the symptoms were written in (detected by the server).
  const detected = result?.language.response_language;
  const resultLang: Lang = detected === "hy" || detected === "ru" || detected === "en" ? detected : lang;
  const stale = result !== null && busy === null && (error !== null || text.trim() !== checked?.text);
  // Book only what is on screen: not after a booking, and not from a result for text that has since changed.
  const canBook = result !== null && booking === null && !stale;
  const urgent = result !== null && result.priority.level <= 2 && !notRecognised(result);
  const openResult = () => { setStep("result"); setResultOpen(true); };
  const detailCount = [age !== null, sex, pregnant, postpartum].filter(Boolean).length + conditions.length;
  const toggleCondition = (key: string) =>
    setConditions((cur) => (cur.includes(key) ? cur.filter((c) => c !== key) : [...cur, key]));
  // Same range as the server's PREGNANCY_AGE: outside it a pregnancy or birth is flagged for a nurse to check.
  const ageConflict = age !== null && (pregnant || postpartum) && (age < 10 || age > 60);
  // Pregnant now and gave birth in the last six weeks exclude each other; neither applies to a male patient.
  const choosePregnant = () => { setPregnant(!pregnant); if (!pregnant) setPostpartum(false); };
  const choosePostpartum = () => { setPostpartum(!postpartum); if (!postpartum) setPregnant(false); };
  const chooseSex = (value: string | null) => {
    setSex(value);
    if (value === "male") { setPregnant(false); setPostpartum(false); }
  };

  return (
    <div className="landing">
      {/* The hero is the form itself: the page's one job, front and centre. */}
      {/* No accessible name of its own: it would repeat "symptoms" next to the Symptoms field. */}
      <div id="check" className="hero">
        <div className="hero-head">
          <h1 id="checker-title" className="hero-title">
            {LANDING.heroA[lang]} <span className="hero-accent">{LANDING.heroB[lang]}</span>
          </h1>
          <HeroSteps lang={lang} />
        </div>
      <MPCard className="checker-card" render={<section aria-label="Symptom checker" />}>

        <form onSubmit={(e) => { e.preventDefault(); void check(); }} className="stack" style={{ ["--gap" as string]: "16px" }}>
          <div>
            <MPTextField id="symptoms" label={t("symptoms", lang)} placeholder={t("placeholder", lang)} value={text} onChange={setText}
              rows={5} maxLength={4000} fullWidth
              onKeyDown={(e) => {
                if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && canSubmit) { e.preventDefault(); void check(); }
              }} />
            <p className="xs muted" style={{ marginTop: 4 }}>{text.length} / 4000 · Ctrl/⌘ + Enter</p>
          </div>

          <div>
            <p className="xs muted" style={{ marginBottom: 6 }}>{t("examples", lang)}</p>
            <div className="row" style={{ ["--gap" as string]: "6px" }}>
              {EXAMPLES.map((ex) => (
                <MPChip key={ex.text} size="sm" className="example-chip" title={ex.text} onClick={() => setText(ex.text)}>{ex.label[lang]}</MPChip>
              ))}
            </div>
          </div>

          <MPAccordion variant="outlined" headingLevel={2}>
            <MPAccordionItem value="details" startIcon={<IconUser size={18} />}
              title={<span className="row" style={{ ["--gap" as string]: "8px" }}>{t("details", lang)}{detailCount > 0 && <Tag tone="brand">{detailCount}</Tag>}</span>}>
              <div className="stack">
                <div className="grid-2">
                  <MPNumberField id="age" label={t("age", lang)} description={t("ageHelp", lang)} min={0} max={120}
                    format={{ maximumFractionDigits: 2 }} value={age} onValueChange={setAge} fullWidth />
                  <MPSelect label={t("sex", lang)} placeholder={t("notSpecified", lang)} value={sex} fullWidth
                    onValueChange={(v) => chooseSex(v === null || v === "" ? null : String(v))}
                    items={[{ value: "", label: t("notSpecified", lang) }, { value: "female", label: t("female", lang) }, { value: "male", label: t("male", lang) }]} />
                </div>
                <div>
                  <p className="small semibold" style={{ marginBottom: 6 }}>{t("conditions", lang)}</p>
                  <div className="row" style={{ ["--gap" as string]: "6px" }}>
                    {sex !== "male" && (
                      <>
                        <MPChip size="sm" selected={pregnant} onClick={choosePregnant} aria-pressed={pregnant}>{t("pregnant", lang)}</MPChip>
                        <MPChip size="sm" selected={postpartum} onClick={choosePostpartum} aria-pressed={postpartum}>{t("postpartum", lang)}</MPChip>
                      </>
                    )}
                    {COMORBIDITIES.map((key) => (
                      <MPChip key={key} size="sm" selected={conditions.includes(key)} aria-pressed={conditions.includes(key)}
                        onClick={() => toggleCondition(key)}>{CONDITION_LABEL[key]?.[lang] ?? key}</MPChip>
                    ))}
                  </div>
                  {ageConflict && (
                    <p className="small text-warning semibold" role="status" style={{ marginTop: 8 }} data-testid="age-conflict">
                      {FORM_TEXT.ageConflict[lang].replace("{age}", String(age))}
                    </p>
                  )}
                </div>
              </div>
            </MPAccordionItem>
          </MPAccordion>

          <div className="stack" style={{ ["--gap" as string]: "4px" }}>
            <MPButton type="submit" size="lg" fullWidth disabled={!canSubmit} loading={busy === "triage"}
              startIcon={<IconWaveSine size={20} />}>
              {t("check", lang)}
            </MPButton>
            <p className="xs muted center">{t("checkHint", lang)}</p>
          </div>
          {error && <MPAlert color="error" variant="tonal" icon={<IconAlertCircle size={18} />} role="alert">{error}</MPAlert>}
          {result && !resultOpen && (
            <div className="center">
              <MPButton type="button" variant="text" startIcon={<IconFileText size={18} />} onClick={openResult}>
                {t("showResult", lang)}
              </MPButton>
            </div>
          )}
        </form>
      </MPCard>
      </div>

      <DemoSection lang={lang} />
      <UrgencyScale lang={lang} />
      <ForClinics lang={lang} />
      <LandingNote lang={lang} />

      {result && (
        <MPDialog open={resultOpen} onOpenChange={setResultOpen} locale={resultLang}
          title={step === "contact" ? FORM_TEXT.contactTitle[resultLang] : t("result", resultLang)}
          showClose size="lg" width={760} fullScreen={phoneScreen} dividers
          actions={step === "contact" ? (
            <>
              <MPButton variant="text" startIcon={<IconArrowLeft size={18} />} onClick={() => setStep("result")} disabled={busy === "book"}>
                {FORM_TEXT.back[resultLang]}
              </MPButton>
              <MPButton variant="filled" startIcon={<IconSend size={18} />} loading={busy === "book"} onClick={() => void book()}>
                {FORM_TEXT.send[resultLang]}
              </MPButton>
            </>
          ) : canBook && notRecognised(result) ? (
            <>
              <MPButton variant="text" onClick={() => setStep("contact")}>{t("book", resultLang)}</MPButton>
              <MPButton variant="filled" onClick={editDescription}>{NOT_UNDERSTOOD.edit[resultLang]}</MPButton>
            </>
          ) : canBook ? (
            <>
              <MPDialogClose render={<MPButton variant="text">{t("close", resultLang)}</MPButton>} />
              {/* Urgent results lead with "call now"; booking stays possible, and is what the router intercepts. */}
              <MPButton variant={urgent ? "outlined" : "filled"} startIcon={<IconCalendarPlus size={18} />}
                onClick={() => setStep("contact")}>
                {t("book", resultLang)}
              </MPButton>
            </>
          ) : <MPDialogClose render={<MPButton variant="filled">{t("close", resultLang)}</MPButton>} />}>
          {step === "contact" ? (
            <form id="contact-form" className="stack" style={{ ["--gap" as string]: "16px" }} noValidate
              onSubmit={(e) => e.preventDefault()}>
              <p className="small">{FORM_TEXT.contactIntro[resultLang]}</p>
              <MPTextField id="contact-name" label={FORM_TEXT.name[resultLang]} autoComplete="name" maxLength={100} required
                value={name} onChange={setName} onSubmit={() => void book()} startIcon={<IconUserCircle size={16} />} fullWidth
                errorMessage={contactTried && nameMissing ? FORM_TEXT.nameRequired[resultLang] : undefined} />
              <MPTextField id="contact-phone" label={FORM_TEXT.phone[resultLang]} placeholder="+374 XX XXXXXX"
                autoComplete="tel" maxLength={32} required value={phone} onChange={setPhone} onSubmit={() => void book()}
                startIcon={<IconPhone size={16} />} fullWidth
                errorMessage={contactTried && phoneMissing ? FORM_TEXT.phoneRequired[resultLang]
                  : phoneInvalid ? FORM_TEXT.phoneInvalid[resultLang] : undefined} />
              <p className="xs muted" style={{ marginTop: -10 }}>{FORM_TEXT.phoneHelp[resultLang]}</p>
              {bookError && <MPAlert color="error" variant="tonal" icon={<IconAlertCircle size={18} />} role="alert">{bookError}</MPAlert>}
            </form>
          ) : (
            <>
              {stale && (
                <MPAlert variant="outlined" icon={<IconHistory size={18} />} title={RESULT_TEXT.previous[lang]}
                  data-testid="stale-result" style={{ marginBottom: 16 }}>
                  {error !== null ? RESULT_TEXT.previousFailed[lang] : RESULT_TEXT.previousEdited[lang]}
                </MPAlert>
              )}
              <div className={stale ? "result-stale" : undefined}><ResultCard result={result} booking={booking} lang={resultLang} onTrack={followRequest} /></div>
            </>
          )}
        </MPDialog>
      )}
    </div>
  );
}
