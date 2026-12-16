import { IconAlertCircle, IconCheck, IconHash, IconListSearch, IconPhoneCall, IconRefresh, IconSearch } from "@tabler/icons-react";
import { MPAlert, MPButton, MPDialog, MPDialogClose } from "material-plus-ui";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, failureOf } from "../api/client";
import type { BookingProgress, Lang } from "../api/types";
import { browserLang, LOCALE, RESULT_TEXT, t } from "../i18n/patient";
import { ESCALATED_TEXT, HEADLINE, ROLE, STEP_NOW, STEP_TITLE, TRACK } from "../i18n/track";
import { TextInput } from "./form";
import { LevelBadge } from "./Priority";
import { usePhone } from "./ui";

const STORAGE_KEY = "shtap.lastReference";
const LANG_KEY = "shtap.lastReferenceLang";
/** While a request is still moving, the open dialog re-checks it this often (the public rate limit is 30/min). */
const REFRESH_MS = 20_000;

/**
 * Remembered on this device only, so "Check my request" can open straight on the last one, in the language
 * the patient wrote it in.
 */
export function rememberReference(reference: string, lang?: Lang): void {
  try {
    const same = localStorage.getItem(STORAGE_KEY) === reference;
    localStorage.setItem(STORAGE_KEY, reference);
    if (lang) localStorage.setItem(LANG_KEY, lang);
    // A lookup does not know the language: keep the one stored with this reference, forget it for another.
    else if (!same) localStorage.removeItem(LANG_KEY);
  } catch {
    /* storage blocked (private mode): the patient types the number instead */
  }
}

/** The language a request was written in, if it is the remembered one. */
function rememberedLang(reference: string): Lang | null {
  try {
    const stored = localStorage.getItem(LANG_KEY);
    return reference && localStorage.getItem(STORAGE_KEY) === reference && (stored === "hy" || stored === "ru" || stored === "en")
      ? stored : null;
  } catch {
    return null;
  }
}

/** The tracker speaks the request's language: given, remembered with the reference, or the browser's. */
export function trackerLang(reference: string, lang?: Lang): Lang {
  return lang ?? rememberedLang(reference) ?? browserLang();
}

function lastReference(): string {
  try {
    return localStorage.getItem(STORAGE_KEY) ?? "";
  } catch {
    return "";
  }
}

type OpenTracker = (reference?: string, lang?: Lang) => void;
const TrackContext = createContext<OpenTracker>(() => undefined);

/** Opens the "Check my request" dialog, optionally on a given reference and in the request's language. */
export const useTrack = (): OpenTracker => useContext(TrackContext);

/** Owns the one tracking dialog, so the header button and the booking result can both open it. */
export function TrackProvider({ children }: { children: ReactNode }) {
  // A new `session` per opening gives the dialog fresh state (no stale result from last time).
  const [state, setState] = useState<{ open: boolean; reference: string; lang: Lang; session: number }>(
    { open: false, reference: "", lang: "en", session: 0 });
  const open = useCallback<OpenTracker>((reference, lang) => setState((s) => {
    const ref = reference ?? lastReference();
    return { open: true, reference: ref, lang: trackerLang(ref, lang), session: s.session + 1 };
  }), []);
  const onOpenChange = useCallback((o: boolean) => setState((s) => ({ ...s, open: o })), []);
  return (
    <TrackContext.Provider value={open}>
      {children}
      <TrackDialog key={state.session} open={state.open} initial={state.reference} lang={state.lang} onOpenChange={onOpenChange} />
    </TrackContext.Provider>
  );
}

export function TrackButton() {
  const open = useTrack();
  const [lang] = useState<Lang>(browserLang);
  return (
    <button type="button" className="pill-link track-btn" onClick={() => open()} aria-label={TRACK.button[lang]}>
      <IconListSearch size={18} aria-hidden />
      <span className="hide-xs">{TRACK.button[lang]}</span>
    </button>
  );
}

type Failure = "format" | "notFound" | "busy" | "offline" | "other";

/** A 422 here can only be the reference itself. */
function trackFailure(e: unknown): Failure {
  const f = failureOf(e);
  return f === "invalid" ? "format" : f;
}

function TrackDialog({ open, initial, lang, onOpenChange }: {
  open: boolean; initial: string; lang: Lang; onOpenChange: (o: boolean) => void;
}) {
  const phone = usePhone();
  const [reference, setReference] = useState(initial);
  const [progress, setProgress] = useState<BookingProgress | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [busy, setBusy] = useState(false);
  const [checkedAt, setCheckedAt] = useState<Date | null>(null);
  const latest = useRef(0);      // only the newest lookup may update the screen

  /** `quiet`: a background refresh; if it fails, the last status stays on screen. */
  const lookup = useCallback(async (ref: string, quiet = false) => {
    const id = ++latest.current;
    if (!quiet) {
      setBusy(true);
      setFailure(null);
    }
    try {
      const p = await api.track(ref.trim());
      if (id !== latest.current) return;
      setProgress(p);
      setReference(p.reference);
      setCheckedAt(new Date());
      rememberReference(p.reference);
    } catch (e) {
      if (id !== latest.current || quiet) return;
      setProgress(null);
      setFailure(trackFailure(e));
    } finally {
      if (id === latest.current) setBusy(false);
    }
  }, []);

  // Opened with a reference (the last one, or "Check status" after booking): show it straight away.
  useEffect(() => {
    if (open && initial) void lookup(initial);
  }, [open, initial, lookup]);

  // The Check status button is gone once the status is shown: take focus to its headline, which is then read out.
  const shown = progress !== null;
  useEffect(() => {
    if (shown) document.getElementById("track-title")?.focus();
  }, [shown]);

  const moving = progress && progress.stage !== "complete" ? progress.reference : null;
  useEffect(() => {
    if (!open || !moving) return;
    const timer = window.setInterval(() => void lookup(moving, true), REFRESH_MS);
    return () => window.clearInterval(timer);
  }, [open, moving, lookup]);

  const startOver = () => {
    latest.current++;
    setProgress(null);
    setFailure(null);
    setReference("");
    window.setTimeout(() => document.getElementById("track-reference")?.focus(), 50);
  };
  const submit = () => {
    if (reference.trim()) void lookup(reference);
  };

  return (
    <MPDialog open={open} onOpenChange={onOpenChange} locale={lang} title={TRACK.title[lang]} showClose closeLabel={t("close", lang)}
      size="md" width={600} fullScreen={phone} dividers
      actions={progress ? (
        <>
          <MPButton variant="text" onClick={startOver}>{TRACK.another[lang]}</MPButton>
          <MPDialogClose render={<MPButton variant="filled">{t("close", lang)}</MPButton>} />
        </>
      ) : (
        <>
          <MPDialogClose render={<MPButton variant="text">{t("close", lang)}</MPButton>} />
          <MPButton variant="filled" startIcon={<IconSearch size={18} />} loading={busy} loadingLabel={t("loading", lang)}
            disabled={!reference.trim()} onClick={submit}>
            {TRACK.check[lang]}
          </MPButton>
        </>
      )}>
      {progress ? (
        <TrackResult progress={progress} lang={lang} checkedAt={checkedAt} busy={busy}
          onRefresh={() => void lookup(progress.reference)} />
      ) : (
        <form className="f-form" lang={lang} noValidate onSubmit={(e) => { e.preventDefault(); submit(); }}>
          <p className="small">{TRACK.intro[lang]}</p>
          <TextInput id="track-reference" label={TRACK.label[lang]} placeholder="BKG-1A2B3C4D5E6F" value={reference}
            onChange={setReference} onEnter={submit} icon={<IconHash size={18} />} maxLength={40} autoComplete="off"
            autoCapitalize="characters" spellCheck={false} error={failure === "format" ? TRACK.format[lang] : undefined} />
          {failure && failure !== "format" && (
            <MPAlert color="error" variant="tonal" icon={<IconAlertCircle size={18} />} role="alert">{TRACK[failure][lang]}</MPAlert>
          )}
        </form>
      )}
    </MPDialog>
  );
}

function when(iso: string, lang: Lang): string {
  return new Date(iso).toLocaleString(LOCALE[lang], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

const capitalise = (s: string) => s.charAt(0).toLocaleUpperCase() + s.slice(1);

function headline(p: BookingProgress): keyof typeof HEADLINE {
  if (p.stage === "complete") {
    if (p.steps.some((s) => s.key === "resolved")) return "closed";
    return p.steps.some((s) => s.key === "handling") ? "handled" : "booked";
  }
  return p.stage === "notified" ? "sending" : "waiting";
}

export function TrackResult({ progress: p, lang, checkedAt, busy, onRefresh }: {
  progress: BookingProgress; lang: Lang; checkedAt: Date | null; busy: boolean; onRefresh: () => void;
}) {
  const head = HEADLINE[headline(p)];
  const detail = (key: BookingProgress["steps"][number]["key"], done: boolean, at: string | null): string | null => {
    if (key === "appointment" && p.appointment) return `${RESULT_TEXT.suggestedTime[lang]}: ${when(p.appointment.slot_start, lang)}`;
    if (key === "escalated") return `${ESCALATED_TEXT[lang]}${at ? ` · ${when(at, lang)}` : ""}`;
    if (!done) return key === "notified" || key === "handling" ? (p.stage === key ? STEP_NOW[key][lang] : null) : null;
    const who = key === "handling" && p.handled_by ? ROLE[p.handled_by]?.[lang] : undefined;
    return [who && capitalise(who), at && when(at, lang)].filter(Boolean).join(" · ") || null;
  };

  return (
    <div className="stack" style={{ ["--gap" as string]: "18px" }} lang={lang} data-testid="track-result" data-stage={p.stage}>
      <div className="track-head" data-level={p.triage_level}>
        <LevelBadge level={p.triage_level} size={40} lang={lang} />
        <div className="stack" style={{ ["--gap" as string]: "4px", minWidth: 0 }}>
          <h3 id="track-title" className="track-title" tabIndex={-1}>{head.title[lang]}</h3>
          <p className="small">{head.text[lang]}</p>
        </div>
      </div>

      {p.action === "EMERGENCY_INTERCEPT" && (
        <MPAlert color="error" variant="tonal" icon={<IconPhoneCall size={18} />} data-testid="track-emergency">
          <b>{TRACK.emergency[lang]}</b>
        </MPAlert>
      )}

      <ol className="track-steps" aria-label={TRACK.steps[lang]}>
        {p.steps.map((s) => {
          const state = s.done ? "done" : s.key === p.stage ? "current" : "upcoming";
          const line = detail(s.key, s.done, s.at);
          return (
            <li key={s.key} className="track-step" data-state={state} aria-current={state === "current" ? "step" : undefined}>
              <span className="track-dot" aria-hidden>{s.done && <IconCheck size={14} stroke={3} />}</span>
              <div className="track-body">
                <p className="track-step-title">
                  {STEP_TITLE[s.key][lang]}
                  {state === "current" && <span className="track-now">{TRACK.now[lang]}</span>}
                </p>
                {line && <p className="xs muted">{line}</p>}
              </div>
            </li>
          );
        })}
      </ol>

      <div className="track-meta">
        <span className="xs muted">
          {RESULT_TEXT.reference[lang]} <code>{p.reference}</code> · {TRACK.sent[lang]} {when(p.created_at, lang)}
        </span>
        <span className="row nowrap xs muted" style={{ ["--gap" as string]: "8px" }}>
          {checkedAt && (
            <span>{TRACK.updated[lang]} {checkedAt.toLocaleTimeString(LOCALE[lang], { hour: "2-digit", minute: "2-digit" })}</span>
          )}
          {/* aria-disabled, not disabled: a disabled button drops the keyboard focus while it refreshes. */}
          <button type="button" className="link-btn track-refresh" onClick={busy ? undefined : onRefresh} aria-disabled={busy || undefined}>
            <IconRefresh size={14} aria-hidden />{TRACK.refresh[lang]}
          </button>
        </span>
      </div>
    </div>
  );
}
