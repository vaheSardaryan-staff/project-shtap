/**
 * Shtap's own form controls for the public pages: native elements with a visible label above each field,
 * a plain border and a blue focus ring, styled in brand.css (`.f-*`). Native elements keep the platform's
 * behaviour for free: the phone keyboard, autofill, the system picker for a select, and screen readers.
 */
import { IconChevronDown, IconLoader2 } from "@tabler/icons-react";
import type {
  ButtonHTMLAttributes, InputHTMLAttributes, KeyboardEvent, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes,
} from "react";

type FieldProps = {
  id: string;
  label: ReactNode;
  /** Short help under the field, read with it by screen readers. */
  help?: ReactNode;
  /** Shown in red under the field; marks it invalid. */
  error?: string | undefined;
  /** Text at the right end of the label row, e.g. a character count. */
  aside?: ReactNode;
};

function described(id: string, help: ReactNode, error: string | undefined): string | undefined {
  const ids = [error && `${id}-error`, help && `${id}-help`].filter(Boolean);
  return ids.length ? ids.join(" ") : undefined;
}

function Frame({ id, label, help, error, aside, children }: FieldProps & { children: ReactNode }) {
  return (
    <div className="f-field" data-invalid={error ? "true" : undefined}>
      <div className="f-label-row">
        <label htmlFor={id} className="f-label">{label}</label>
        {aside && <span className="f-aside">{aside}</span>}
      </div>
      {children}
      {error && <p id={`${id}-error`} className="f-error">{error}</p>}
      {help && <p id={`${id}-help`} className="f-help">{help}</p>}
    </div>
  );
}

type InputProps = FieldProps & Omit<InputHTMLAttributes<HTMLInputElement>, "id" | "onChange" | "value"> & {
  value: string;
  onChange: (value: string) => void;
  /** Called on Enter: a dialog form has no submit button of its own. */
  onEnter?: () => void;
  icon?: ReactNode;
};

export function TextInput({ id, label, help, error, aside, value, onChange, onEnter, icon, onKeyDown, ...rest }: InputProps) {
  const keyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (onEnter && e.key === "Enter") { e.preventDefault(); onEnter(); }
    onKeyDown?.(e);
  };
  return (
    <Frame id={id} label={label} help={help} error={error} aside={aside}>
      <div className="f-control" data-icon={icon ? "true" : undefined}>
        {icon && <span className="f-icon" aria-hidden>{icon}</span>}
        <input id={id} className="f-input" value={value} onChange={(e) => onChange(e.target.value)} onKeyDown={keyDown}
          aria-invalid={error ? true : undefined} aria-describedby={described(id, help, error)} {...rest} />
      </div>
    </Frame>
  );
}

type AreaProps = FieldProps & Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "id" | "onChange" | "value"> & {
  value: string;
  onChange: (value: string) => void;
};

export function TextArea({ id, label, help, error, aside, value, onChange, ...rest }: AreaProps) {
  return (
    <Frame id={id} label={label} help={help} error={error} aside={aside}>
      <textarea id={id} className="f-input f-textarea" value={value} onChange={(e) => onChange(e.target.value)}
        aria-invalid={error ? true : undefined} aria-describedby={described(id, help, error)} {...rest} />
    </Frame>
  );
}

type SelectProps = FieldProps & Omit<SelectHTMLAttributes<HTMLSelectElement>, "id" | "onChange" | "value"> & {
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
};

export function Select({ id, label, help, error, aside, value, onChange, options, ...rest }: SelectProps) {
  return (
    <Frame id={id} label={label} help={help} error={error} aside={aside}>
      <div className="f-control f-select-wrap">
        <select id={id} className="f-input f-select" value={value} onChange={(e) => onChange(e.target.value)}
          aria-describedby={described(id, help, error)} {...rest}>
          {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <IconChevronDown size={18} className="f-select-chevron" aria-hidden />
      </div>
    </Frame>
  );
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary";
  icon?: ReactNode;
  loading?: boolean;
  block?: boolean;
};

/** A solid blue button (or a quiet outlined one). While loading it stays focusable and says so. */
export function Button({ variant = "primary", icon, loading = false, block = false, children, disabled, className, onClick, ...rest }: ButtonProps) {
  return (
    <button className={["f-btn", className].filter(Boolean).join(" ")} data-variant={variant} data-block={block || undefined}
      disabled={disabled} aria-busy={loading || undefined} aria-disabled={loading || undefined}
      onClick={loading ? (e) => e.preventDefault() : onClick} {...rest}>
      {loading ? <IconLoader2 size={20} className="f-spin" aria-hidden /> : icon}
      <span>{children}</span>
    </button>
  );
}

/** A small on/off option (pregnancy, known conditions) or a one-shot suggestion (examples). */
export function ChipButton({ pressed, tone, children, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & {
  pressed?: boolean; tone?: "urgent";
}) {
  return (
    <button type="button" className="f-chip" data-tone={tone} aria-pressed={pressed} {...rest}>{children}</button>
  );
}

/** A collapsible group of optional fields (native details/summary: keyboard and screen reader support built in). */
export function Disclosure({ icon, title, children }: { icon?: ReactNode; title: ReactNode; children: ReactNode }) {
  return (
    <details className="f-disclosure">
      <summary>
        {icon && <span className="f-icon-inline" aria-hidden>{icon}</span>}
        <span className="f-disclosure-title">{title}</span>
        <IconChevronDown size={18} className="f-disclosure-chevron" aria-hidden />
      </summary>
      <div className="f-disclosure-body">{children}</div>
    </details>
  );
}
