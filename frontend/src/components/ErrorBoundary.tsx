import { IconAlertTriangle, IconRefresh } from "@tabler/icons-react";
import { MPCard } from "material-plus-ui";
import { Component, type ReactNode } from "react";
import type { Lang } from "../api/types";
import { LANDING } from "../i18n/landing";
import { Button } from "./form";
import { withPhoneLinks } from "./Landing";

interface Props {
  lang: Lang;
  /** A new value (e.g. the next page's path) clears the error, so navigating away leaves the fallback behind. */
  resetKey?: string;
  children: ReactNode;
}

/**
 * A crash in one component shows a short explanation, the emergency numbers and a reload button instead of an
 * empty page. A patient who came here in an emergency must never be left with nothing on screen. (React itself
 * logs the error to the console.)
 */
export class ErrorBoundary extends Component<Props, { failed: boolean; key?: string }> {
  state: { failed: boolean; key?: string } = { failed: false, key: this.props.resetKey };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  static getDerivedStateFromProps(props: Props, state: { failed: boolean; key?: string }) {
    return props.resetKey === state.key ? null : { failed: false, key: props.resetKey };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    const { lang } = this.props;
    return (
      <MPCard className="message-card crash-card" render={<section role="alert" lang={lang} data-testid="crash" />}>
        <IconAlertTriangle size={32} aria-hidden className="crash-icon" />
        <h1>{LANDING.crashTitle[lang]}</h1>
        <p className="muted">{LANDING.crashText[lang]}</p>
        <p className="semibold">{withPhoneLinks(LANDING.emergencyShort[lang])}</p>
        <Button type="button" icon={<IconRefresh size={20} aria-hidden />} onClick={() => window.location.reload()}>
          {LANDING.reload[lang]}
        </Button>
      </MPCard>
    );
  }
}
