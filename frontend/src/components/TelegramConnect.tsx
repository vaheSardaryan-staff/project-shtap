import { IconExternalLink } from "@tabler/icons-react";
import { MPButton, MPDialog, MPDialogClose } from "material-plus-ui";
import QRCode from "qrcode";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { TelegramLink, TelegramStatus } from "../api/types";
import { TelegramLogo } from "./icons";

/** How often the open dialog asks whether the clinician has pressed Start yet. */
export const CHECK_EVERY_MS = 3000;

/**
 * Connect Telegram: a clinician links their own Telegram for alert pages, with no administrator involved.
 * The button asks the server for a one-time link (valid 10 minutes), shown as a QR code to scan with the
 * phone and as a link; pressing Start in Telegram completes it, and this dialog closes by itself.
 * Hidden when the server has no bot, or for an administrator (not on the on-call roster).
 */
export function TelegramConnect() {
  const [status, setStatus] = useState<TelegramStatus | null>(null);
  const [link, setLink] = useState<TelegramLink | null>(null);
  const [qr, setQr] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    api.telegramStatus().then((s) => { if (live) setStatus(s); }).catch(() => { /* no Telegram control */ });
    return () => { live = false; };
  }, []);

  useEffect(() => {
    if (!open || !link) return;
    const id = window.setInterval(() => {
      api.telegramStatus().then((s) => {
        setStatus(s);
        if (s.linked) { setOpen(false); setLink(null); setQr(null); }
      }).catch(() => { /* try again on the next tick */ });
    }, CHECK_EVERY_MS);
    return () => window.clearInterval(id);
  }, [open, link]);

  if (!status?.enabled || !status.can_link) return null;

  const connect = async () => {
    setBusy(true);
    setError(null);
    try {
      const fresh = await api.telegramLink();
      setLink(fresh);
      setQr(await QRCode.toDataURL(fresh.url, { margin: 1, width: 200, errorCorrectionLevel: "M" }));
      setOpen(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const disconnect = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.telegramUnlink();
      setStatus({ ...status, linked: false, display: null, linked_at: null });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const until = link ? new Date(link.expires_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";

  return (
    <>
      {status.linked ? (
        <span className="tg-linked" data-testid="telegram-linked">
          <TelegramLogo size={18} /> Telegram: <b>{status.display}</b>
          <MPButton size="sm" variant="text" onClick={() => void disconnect()} loading={busy}>Disconnect</MPButton>
        </span>
      ) : (
        <MPButton size="sm" variant="outlined" startIcon={<TelegramLogo size={18} />} onClick={() => void connect()}
          loading={busy} data-testid="telegram-connect">
          Connect Telegram
        </MPButton>
      )}
      {error && <span className="xs text-danger" role="alert">{error}</span>}
      <MPDialog open={open} onOpenChange={setOpen} title="Connect Telegram" showClose
        description="Get alert pages on your phone, even when Shtap is not open."
        actions={<MPDialogClose render={<MPButton variant="text">Cancel</MPButton>} />}>
        {link && (
          <div className="tg-connect" data-testid="telegram-dialog">
            {qr && <img className="tg-qr" src={qr} alt="QR code of your one-time Telegram link" width={200} height={200} />}
            <ol className="tg-steps small">
              <li>Scan the code with your phone's camera, or open the link where Telegram is installed.</li>
              <li>Press <b>Start</b> in Telegram.</li>
              <li>This window closes by itself once you are connected.</li>
            </ol>
            <MPButton variant="filled" startIcon={<IconExternalLink size={16} />} nativeButton={false} role="link"
              render={<a href={link.url} target="_blank" rel="noopener noreferrer" />}>
              Open in Telegram
            </MPButton>
            <p className="xs muted">
              The link works once and expires at {until}. Pages say only the priority, the time left and a link,
              never patient details. Send /stop in Telegram to disconnect at any time.
            </p>
          </div>
        )}
      </MPDialog>
    </>
  );
}
