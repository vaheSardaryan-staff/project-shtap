import {
  IconAlertCircle, IconArrowLeft, IconCalendarPlus, IconFileText, IconHistory, IconPhone, IconSend, IconUser, IconUserCircle, IconWaveSine,
} from "@tabler/icons-react";
import {
  MPAlert, MPButton, MPDialog, MPDialogClose,
} from "material-plus-ui";
import { useEffect, useRef, useState } from "react";
import { api, failureOf, type Failure } from "../api/client";
import type { BookingResponse, Lang, PatientInfo, TriageRequest, TriageResponse } from "../api/types";
import { Button, ChipButton, Disclosure, Select, TextArea, TextInput } from "../components/form";
import { DemoSection, ForClinics, HeroSteps, UrgencyScale } from "../components/Landing";
import { notRecognised, ResultCard } from "../components/ResultCard";
import { rememberReference, useTrack } from "../components/TrackRequest";
import { usePhone } from "../components/ui";
import { usePageMeta } from "../hooks/usePageMeta";
import { LANDING } from "../i18n/landing";
import { browserLang, CONDITION_LABEL, ERROR_TEXT, EXAMPLES, FORM_TEXT, NOT_UNDERSTOOD, RESULT_TEXT, t } from "../i18n/patient";

const COMORBIDITIES = ["diabetes", "heart_disease", "hypertension", "asthma", "copd", "immunocompromised"];

function newPatientId(): string {
  return `WEB-${crypto.getRandomValues(new Uint32Array(1))[0]!.toString(36).toUpperCase()}`;
}

/** The same check: the text and every patient detail, with the conditions in any order. */
export function sameRequest(a: TriageRequest, b: TriageRequest): boolean {
  const key = (r: TriageRequest) => JSON.stringify({ ...r, patient: { ...r.patient, comorbidities: [...r.patient.comorbidities].sort() } });
  return key(a) === key(b);
}

/** A failed request, in the patient's language (the API client's messages are English). */
const errorText = (f: Failure, lang: Lang) => ERROR_TEXT[f === "notFound" ? "other" : f][lang];

export function SymptomCheckerPage() {
  const [lang] = useState<Lang>(browserLang);
  usePageMeta(`${LANDING.cardTitle[lang]} · Shtap`, lang);
  const [text, setText] = useState("");
  const [age, setAge] = useState<number | null>(null);
  const [ageText, setAgeText] = useState("");
  const [sex, setSex] = useState<string | null>(null);
  const [pregnant, setPregnant] = useState(false);
  const [postpartum, setPostpartum] = useState(false);
  const [conditions, setConditions] = useState<string[]>([]);
  const [busy, setBusy] = useState<"triage" | "book" | null>(null);
  // Set at once, before React re-renders: a second Enter or click in the same moment must not send twice.
  const sending = useRef(false);
  const [error, setError] = useState<Failure | null>(null);
  const [result, setResult] = useState<TriageResponse | null>(null);
  const [booking, setBooking] = useState<BookingResponse | null>(null);
  // The exact request that produced `result`: an appointment request books what was checked, not later edits.
  const [checked, setChecked] = useState<TriageRequest | null>(null);
  const [resultOpen, setResultOpen] = useState(false);
  const [step, setStep] = useState<"result" | "contact">("result");
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [contactTried, setContactTried] = useState(false);
  const [bookError, setBookError] = useState<Failure | null>(null);
  const phoneScreen = usePhone();
  const openTracker = useTrack();

  const patient = (): PatientInfo => ({
    comorbidities: conditions,
    ...(age !== null && { age_years: age }),
    ...(sex && { sex: sex as "female" | "male" }),
    ...(pregnant && { pregnant: true }),
    ...(postpartum && { postpartum: true }),
  });

  // No language is sent: the server detects it from the text and answers in it.
  const request = (): TriageRequest => ({ text: text.trim(), patient: patient() });

  const check = async () => {
    if (sending.current) return;
    sending.current = true;
    setBusy("triage");
    setError(null);
    try {
      const body = request();
      setResult(await api.triage(body));
      setBooking(null);
      setChecked(body);
      setStep("result");
      setBookError(null);
      setContactTried(false);
      setResultOpen(true);
    } catch (e) {
      setError(failureOf(e));
    } finally {
      sending.current = false;
      setBusy(null);
    }
  };

  const nameMissing = name.trim() === "";
  const phoneMissing = phone.trim() === "";
  const phoneInvalid = !phoneMissing && !/^\+?[\d\s\-()]{5,32}$/.test(phone.trim());

  /** The checked text and details, plus contact details, go through the booking router (which may intercept). */
  const book = async () => {
    setContactTried(true);
    if (!checked || nameMissing || phoneMissing || phoneInvalid || sending.current) return;
    sending.current = true;
    setBusy("book");
    setBookError(null);
    try {
      const b = await api.book({ ...checked, patient_id: newPatientId(), contact_name: name.trim(), contact_phone: phone.trim() });
      setResult(b.triage);
      setBooking(b);
      rememberReference(b.booking_id, b.triage.language.response_language);
      setStep("result");
    } catch (e) {
      setBookError(failureOf(e));
    } finally {
      sending.current = false;
      setBusy(null);
    }
  };

  // The Send button is gone once the request is recorded: focus goes to the outcome, which a screen reader reads out.
  useEffect(() => {
    if (booking) document.getElementById("result-outcome")?.focus();
  }, [booking]);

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
  const tooShort = text.trim().length < 2;

  /** Age in years; a comma works as the decimal mark (0,25 = 3 months), as Russian and Armenian keyboards type it. */
  const changeAge = (v: string) => {
    setAgeText(v);
    const n = Number(v.trim().replace(",", "."));
    setAge(v.trim() === "" || !Number.isFinite(n) ? null : n);
  };
  /** Out-of-range ages are brought into 0–120 when the field is left, rounded to two decimals. */
  const clampAge = () => {
    if (age === null) { if (ageText.trim() !== "") setAgeText(""); return; }
    const clamped = Math.round(Math.min(120, Math.max(0, age)) * 100) / 100;
    setAge(clamped);
    setAgeText(String(clamped));
  };
  // The result speaks the language the symptoms were written in (detected by the server).
  const detected = result?.language.response_language;
  const resultLang: Lang = detected === "hy" || detected === "ru" || detected === "en" ? detected : lang;
  // Any change to what was checked (the text or a detail) makes the result a previous one: booking needs a new check.
  const stale = result !== null && busy === null && (error !== null || checked === null || !sameRequest(request(), checked));
  // Book only what is on screen: not after a booking, and not from a result for input that has since changed.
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
      {/* The hero: the photograph across the full width, the headline, and the form as a card. */}
      <div className="hero-band">
        <div className="hero-photo" aria-hidden />
      {/* No accessible name of its own: it would repeat "symptoms" next to the Symptoms field. */}
      <div id="check" className="hero">
        <div className="hero-head">
          <h1 id="checker-title" className="hero-title">
            {LANDING.heroA[lang]} <span className="hero-accent">{LANDING.heroB[lang]}</span>
          </h1>
          <p className="hero-sub">{LANDING.howSub[lang]}</p>
          <HeroSteps lang={lang} />
        </div>
      <div className="checker-wrap">
      <span className="checker-deco" aria-hidden />
      <section className="checker-card" aria-labelledby="checker-card-title">
        <div className="checker-head">
          <h2 id="checker-card-title">{LANDING.cardTitle[lang]}</h2>
          <p>{LANDING.cardSub[lang]}</p>
        </div>
        <div className="checker-body">
        {/* noValidate: an out-of-range age is clamped on blur rather than blocking the check with a browser bubble. */}
        <form onSubmit={(e) => { e.preventDefault(); void check(); }} className="f-form" noValidate>
          <TextArea id="symptoms" label={t("symptoms", lang)} placeholder={t("placeholder", lang)} value={text} onChange={setText}
            rows={5} maxLength={4000} aside={`${text.length} / 4000`} help="Ctrl/⌘ + Enter"
            onKeyDown={(e) => {
              if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && canSubmit) { e.preventDefault(); void check(); }
            }} />

          <div className="f-group" role="group" aria-labelledby="examples-label">
            <p id="examples-label" className="f-group-label">{t("examples", lang)}</p>
            <div className="f-chips">
              {EXAMPLES.map((ex, i) => (
                <ChipButton key={ex.text} title={ex.text} tone={i === 1 || i === 4 ? "urgent" : undefined}
                  onClick={() => setText(ex.text)}>{ex.label[lang]}</ChipButton>
              ))}
            </div>
          </div>

          <Disclosure icon={<IconUser size={18} />}
            title={<>{t("details", lang)}{detailCount > 0 && <span className="f-count">{detailCount}</span>}</>}>
            <div className="f-grid-2">
              <TextInput id="age" label={t("age", lang)} help={t("ageHelp", lang)} inputMode="decimal" autoComplete="off"
                value={ageText} onChange={changeAge} onBlur={clampAge} />
              <Select id="sex" label={t("sex", lang)} value={sex ?? ""} onChange={(v) => chooseSex(v === "" ? null : v)}
                options={[{ value: "", label: t("notSpecified", lang) }, { value: "female", label: t("female", lang) }, { value: "male", label: t("male", lang) }]} />
            </div>
            <div className="f-group" role="group" aria-labelledby="conditions-label">
              <p id="conditions-label" className="f-group-label">{t("conditions", lang)}</p>
              <div className="f-chips">
                {sex !== "male" && (
                  <>
                    <ChipButton pressed={pregnant} onClick={choosePregnant}>{t("pregnant", lang)}</ChipButton>
                    <ChipButton pressed={postpartum} onClick={choosePostpartum}>{t("postpartum", lang)}</ChipButton>
                  </>
                )}
                {COMORBIDITIES.map((key) => (
                  <ChipButton key={key} pressed={conditions.includes(key)} onClick={() => toggleCondition(key)}>
                    {CONDITION_LABEL[key]?.[lang] ?? key}
                  </ChipButton>
                ))}
              </div>
              {ageConflict && (
                <p className="small text-warning semibold" role="status" style={{ marginTop: 8 }} data-testid="age-conflict">
                  {FORM_TEXT.ageConflict[lang].replace("{age}", String(age))}
                </p>
              )}
            </div>
          </Disclosure>

          <div className="f-submit">
            {/* Not disabled while it works: it keeps the keyboard focus and says it is busy (aria-busy). */}
            <Button type="submit" block disabled={tooShort} loading={busy === "triage"} icon={<IconWaveSine size={20} aria-hidden />}>
              {t("check", lang)}
            </Button>
            <p className="f-help center">{t("checkHint", lang)}</p>
          </div>
          {error && (
            <MPAlert color="error" variant="tonal" icon={<IconAlertCircle size={18} />} role="alert">{errorText(error, lang)}</MPAlert>
          )}
          {result && !resultOpen && (
            <div className="center">
              <Button type="button" variant="secondary" icon={<IconFileText size={18} aria-hidden />} onClick={openResult}>
                {t("showResult", lang)}
              </Button>
            </div>
          )}
        </form>
        </div>
      </section>
      </div>
      </div>
      </div>

      <DemoSection lang={lang} />
      <UrgencyScale lang={lang} />
      <ForClinics lang={lang} />

      {result && (
        <MPDialog open={resultOpen} onOpenChange={setResultOpen} locale={resultLang}
          title={step === "contact" ? FORM_TEXT.contactTitle[resultLang] : t("result", resultLang)}
          showClose closeLabel={t("close", resultLang)} size="lg" width={760} fullScreen={phoneScreen} dividers
          actions={step === "contact" ? (
            <>
              <MPButton variant="text" startIcon={<IconArrowLeft size={18} />} onClick={() => setStep("result")} disabled={busy === "book"}>
                {FORM_TEXT.back[resultLang]}
              </MPButton>
              <MPButton variant="filled" startIcon={<IconSend size={18} />} loading={busy === "book"} loadingLabel={t("loading", resultLang)}
                onClick={() => void book()}>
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
            <form id="contact-form" className="f-form" lang={resultLang} noValidate onSubmit={(e) => e.preventDefault()}>
              <p className="small">{FORM_TEXT.contactIntro[resultLang]}</p>
              <TextInput id="contact-name" label={FORM_TEXT.name[resultLang]} autoComplete="name" maxLength={100} required
                value={name} onChange={setName} onEnter={() => void book()} icon={<IconUserCircle size={18} />}
                error={contactTried && nameMissing ? FORM_TEXT.nameRequired[resultLang] : undefined} />
              <TextInput id="contact-phone" type="tel" label={FORM_TEXT.phone[resultLang]} placeholder="+374 XX XXXXXX"
                autoComplete="tel" maxLength={32} required value={phone} onChange={setPhone} onEnter={() => void book()}
                icon={<IconPhone size={18} />} help={FORM_TEXT.phoneHelp[resultLang]}
                error={contactTried && phoneMissing ? FORM_TEXT.phoneRequired[resultLang]
                  : phoneInvalid ? FORM_TEXT.phoneInvalid[resultLang] : undefined} />
              {bookError && (
                <MPAlert color="error" variant="tonal" icon={<IconAlertCircle size={18} />} role="alert">{errorText(bookError, resultLang)}</MPAlert>
              )}
            </form>
          ) : (
            <div lang={resultLang}>
              {stale && (
                <MPAlert variant="outlined" icon={<IconHistory size={18} />} title={RESULT_TEXT.previous[resultLang]}
                  data-testid="stale-result" style={{ marginBottom: 16 }}>
                  {error !== null ? RESULT_TEXT.previousFailed[resultLang] : RESULT_TEXT.previousEdited[resultLang]}
                </MPAlert>
              )}
              <div className={stale ? "result-stale" : undefined}><ResultCard result={result} booking={booking} lang={resultLang} onTrack={followRequest} /></div>
            </div>
          )}
        </MPDialog>
      )}
    </div>
  );
}
