import { useCallback, useEffect, useRef, useState } from "react";
import type { AlertPriority } from "../api/types";

/**
 * Reaching a clinician who is not looking at the dashboard: a sound, and a system notification when the
 * tab is in the background. Both are opt-in per browser (a click is needed anyway before a page may play
 * sound or ask for notification permission) and remembered on this device only.
 *
 * Privacy: a system notification can appear on a locked screen, so it never carries the patient's name,
 * words or findings, only the priority and a prompt to open Shtap (the dashboard needs a sign-in).
 */
export type DesktopPermission = NotificationPermission | "unsupported";

const DESKTOP_KEY = "shtap.alerts.desktop";
const SOUND_KEY = "shtap.alerts.sound";

function remembered(key: string): boolean {
  try {
    return window.localStorage.getItem(key) === "on";
  } catch {
    return false;
  }
}

function remember(key: string, on: boolean): void {
  try {
    window.localStorage.setItem(key, on ? "on" : "off");
  } catch {
    /* private mode or blocked storage: the setting lasts for this visit only */
  }
}

const notificationsSupported = () => typeof window !== "undefined" && "Notification" in window;

/** Beeps: three high ones for a critical alert, two lower ones for a high one. */
export function beep(ctx: AudioContext, priority: AlertPriority): void {
  const tones = priority === "CRITICAL" ? [880, 880, 880] : [660, 660];
  tones.forEach((hz, i) => {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    const start = ctx.currentTime + i * 0.28;
    osc.type = "sine";
    osc.frequency.value = hz;
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.exponentialRampToValueAtTime(0.25, start + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.2);
    osc.connect(gain).connect(ctx.destination);
    osc.start(start);
    osc.stop(start + 0.22);
  });
}

/** The words of a system notification: no patient details, by design. */
export function notificationText(priority: AlertPriority): { title: string; body: string } {
  return priority === "CRITICAL"
    ? { title: "Critical alert in Shtap", body: "A patient may need emergency care. Open Shtap to act now." }
    : { title: "Urgent alert in Shtap", body: "A patient is waiting for a call back. Open Shtap to act." };
}

export function useDesktopAlerts() {
  const supported = notificationsSupported();
  const [permission, setPermission] = useState<DesktopPermission>(supported ? Notification.permission : "unsupported");
  const [desktop, setDesktop] = useState(() => supported && Notification.permission === "granted" && remembered(DESKTOP_KEY));
  const [sound, setSound] = useState(() => remembered(SOUND_KEY));
  // Browsers keep a page silent until the user clicks or types on it, so after a reload a remembered "on" cannot
  // play yet: the page says so instead of pretending.
  const [audible, setAudible] = useState(false);
  const audio = useRef<AudioContext | null>(null);

  const context = useCallback((): AudioContext | null => {
    if (audio.current) return audio.current;
    const Ctx = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    audio.current = Ctx ? new Ctx() : null;
    return audio.current;
  }, []);

  /** Inside a click or key press: the only moment a browser lets a page start its audio. */
  const unlock = useCallback(() => {
    const ctx = context();
    if (!ctx) return;
    void ctx.resume().then(() => setAudible(ctx.state === "running"), () => undefined);
  }, [context]);

  useEffect(() => {
    if (!sound || audible) return;
    window.addEventListener("pointerdown", unlock);
    window.addEventListener("keydown", unlock);
    return () => {
      window.removeEventListener("pointerdown", unlock);
      window.removeEventListener("keydown", unlock);
    };
  }, [sound, audible, unlock]);

  const enableSound = useCallback((on: boolean) => {
    setSound(on);
    remember(SOUND_KEY, on);
    if (on) {
      unlock();
      const ctx = context();
      if (ctx) beep(ctx, "HIGH");
    }
  }, [context, unlock]);

  const enableDesktop = useCallback(async (on: boolean) => {
    if (!supported) return;
    if (on && Notification.permission !== "granted") {
      const answer = await Notification.requestPermission();
      setPermission(answer);
      if (answer !== "granted") { setDesktop(false); remember(DESKTOP_KEY, false); return; }
    }
    setDesktop(on);
    remember(DESKTOP_KEY, on);
  }, [supported]);

  /** Call once per new CRITICAL or HIGH alert. */
  const announce = useCallback((alert: { alert_id: string; priority: AlertPriority }) => {
    if (alert.priority === "NORMAL") return;
    if (sound) {
      const ctx = context();
      if (ctx) beep(ctx, alert.priority);
    }
    if (desktop && supported && document.visibilityState === "hidden") {
      const { title, body } = notificationText(alert.priority);
      try {
        const n = new Notification(title, { body, tag: alert.alert_id, requireInteraction: alert.priority === "CRITICAL" });
        n.onclick = () => { window.focus(); n.close(); };
      } catch {
        /* Android Chrome allows notifications only from a service worker: the toast and the sound still come */
      }
    }
  }, [sound, desktop, supported, context]);

  return { supported, permission, desktop, sound, audible, enableDesktop, enableSound, announce };
}
