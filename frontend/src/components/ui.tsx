import type { HTMLAttributes, ReactNode } from "react";

export type Tone = "neutral" | "brand" | "red" | "orange" | "yellow" | "green" | "blue" | "purple";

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
