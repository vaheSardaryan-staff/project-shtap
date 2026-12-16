import { useEffect, useState, type HTMLAttributes, type ReactNode } from "react";

export type Tone = "neutral" | "brand" | "red" | "orange" | "yellow" | "green" | "blue" | "purple";

/** Each triage level's colour as a tag tone ("at least P2" on a rule). */
export const LEVEL_TONE: Record<number, Tone> = { 1: "red", 2: "orange", 3: "yellow", 4: "green", 5: "blue" };

/** "Dr. L. Sargsyan (Senior on-call)" → "Dr. L. Sargsyan": the role is shown elsewhere. */
export const shortName = (name: string) => name.replace(/ \(.*\)/, "");

/** Smooth scrolling, unless the reader asked the system for reduced motion. */
export function scrollBehavior(): ScrollBehavior {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
}

/** A small static label. Material 3 chips are interactive; this is for read-only status text. */
export function Tag({ tone = "neutral", outline, small, children, className, ...rest }:
  { tone?: Tone; outline?: boolean; small?: boolean; children: ReactNode } & HTMLAttributes<HTMLSpanElement>) {
  return (
    <span data-tone={tone} className={["tag", outline && "s-outline", small && "sm", className].filter(Boolean).join(" ")} {...rest}>
      {children}
    </span>
  );
}

export function PageHead({ title, subtitle, action, id }: { title: ReactNode; subtitle?: ReactNode; action?: ReactNode; id?: string }) {
  return (
    <div className="page-head">
      <div>
        <h1 id={id}>{title}</h1>
        {subtitle && <p className="small muted">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

/** True while the viewport is phone-sized: dialogs then fill the screen. */
export function usePhone(): boolean {
  const query = "(max-width: 599px)";
  const [phone, setPhone] = useState(() => typeof window !== "undefined" && window.matchMedia?.(query).matches);
  useEffect(() => {
    const mq = window.matchMedia?.(query);
    if (!mq) return;
    const update = () => setPhone(mq.matches);
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);
  return Boolean(phone);
}
