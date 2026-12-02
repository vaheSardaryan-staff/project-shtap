import { useCallback, useEffect, useState } from "react";

export type Scheme = "light" | "dark";
const KEY = "shtap.scheme";

function stored(): Scheme | null {
  try {
    const v = localStorage.getItem(KEY);
    return v === "light" || v === "dark" ? v : null;
  } catch {
    return null;
  }
}

function system(): Scheme {
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

/** Material Plus follows the OS; an explicit choice is the `data-mp-scheme` attribute on <html>. */
export function applyStoredScheme(): void {
  const s = stored();
  if (s) document.documentElement.dataset.mpScheme = s;
}

export function useScheme(): [Scheme, () => void] {
  const [scheme, setScheme] = useState<Scheme>(() => stored() ?? system());
  useEffect(() => {
    if (stored()) return;
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    const onChange = () => setScheme(system());
    mq?.addEventListener("change", onChange);
    return () => mq?.removeEventListener("change", onChange);
  }, []);
  const toggle = useCallback(() => {
    setScheme((cur) => {
      const next: Scheme = cur === "dark" ? "light" : "dark";
      document.documentElement.dataset.mpScheme = next;
      try { localStorage.setItem(KEY, next); } catch { /* private mode: choice lasts this page only */ }
      return next;
    });
  }, []);
  return [scheme, toggle];
}
