import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";
import { api } from "../api/client";
import type { TelegramStatus } from "../api/types";
import { renderUi as render } from "../test/render";
import { CHECK_EVERY_MS, TelegramConnect } from "./TelegramConnect";

vi.mock("qrcode", () => ({ default: { toDataURL: vi.fn(async () => "data:image/png;base64,QR") } }));

const status = (over: Partial<TelegramStatus> = {}): TelegramStatus =>
  ({ enabled: true, can_link: true, linked: false, display: null, linked_at: null, ...over });
const TEN_MINUTES = 10 * 60_000;
const link = (url = "https://t.me/shtap_test_bot?start=abc") => ({ url, expires_at: new Date(Date.now() + TEN_MINUTES).toISOString() });

describe("Connect Telegram", () => {
  beforeEach(() => vi.restoreAllMocks());
  afterEach(() => vi.useRealTimers());

  it("is hidden when the server has no bot, or for an administrator", async () => {
    const spy = vi.spyOn(api, "telegramStatus").mockResolvedValue(status({ enabled: false, can_link: false }));
    const { unmount } = render(<TelegramConnect />);
    await waitFor(() => expect(spy).toHaveBeenCalled());
    expect(screen.queryByTestId("telegram-connect")).not.toBeInTheDocument();
    unmount();
    spy.mockResolvedValue(status({ can_link: false }));
    render(<TelegramConnect />);
    await waitFor(() => expect(spy).toHaveBeenCalledTimes(2));
    expect(screen.queryByTestId("telegram-connect")).not.toBeInTheDocument();
  });

  it("shows a QR code and a one-time link, then closes by itself once Start is pressed", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });   // the 3-second check runs on this clock
    const statusSpy = vi.spyOn(api, "telegramStatus").mockResolvedValue(status());
    vi.spyOn(api, "telegramLink").mockResolvedValue(link());
    render(<TelegramConnect />);
    fireEvent.click(await screen.findByTestId("telegram-connect"));
    const dialog = await screen.findByTestId("telegram-dialog");
    expect(screen.getByAltText("QR code of your one-time Telegram link")).toHaveAttribute("src", "data:image/png;base64,QR");
    expect(screen.getByRole("link", { name: /Open in Telegram/ })).toHaveAttribute("href", "https://t.me/shtap_test_bot?start=abc");
    expect(dialog).toHaveTextContent("never patient details");

    statusSpy.mockResolvedValue(status({ linked: true, display: "Vahe @vahe" }));
    await act(async () => { await vi.advanceTimersByTimeAsync(CHECK_EVERY_MS); });
    await waitFor(() => expect(screen.getByTestId("telegram-linked")).toHaveTextContent("Telegram: Vahe @vahe"));
    expect(screen.queryByTestId("telegram-dialog")).not.toBeInTheDocument();
  });

  it("stops checking once the link has expired and offers a new one", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const statusSpy = vi.spyOn(api, "telegramStatus").mockResolvedValue(status());
    const linkSpy = vi.spyOn(api, "telegramLink").mockResolvedValue(link());
    render(<TelegramConnect />);
    fireEvent.click(await screen.findByTestId("telegram-connect"));
    await screen.findByTestId("telegram-dialog");
    await act(async () => { await vi.advanceTimersByTimeAsync(TEN_MINUTES); });
    expect(await screen.findByText("This link has expired")).toBeInTheDocument();
    expect(screen.queryByTestId("telegram-dialog")).not.toBeInTheDocument();   // no QR code for a dead link
    const checks = statusSpy.mock.calls.length;
    await act(async () => { await vi.advanceTimersByTimeAsync(CHECK_EVERY_MS * 5); });
    expect(statusSpy).toHaveBeenCalledTimes(checks);                          // polling stopped

    linkSpy.mockResolvedValue(link("https://t.me/shtap_test_bot?start=new"));
    fireEvent.click(screen.getByRole("button", { name: "Get a new link" }));
    expect(await screen.findByRole("link", { name: /Open in Telegram/ })).toHaveAttribute("href", "https://t.me/shtap_test_bot?start=new");
    expect(screen.queryByText("This link has expired")).not.toBeInTheDocument();
  });

  it("disconnects", async () => {
    vi.spyOn(api, "telegramStatus").mockResolvedValue(status({ linked: true, display: "Vahe @vahe" }));
    const unlink = vi.spyOn(api, "telegramUnlink").mockResolvedValue(undefined);
    render(<TelegramConnect />);
    expect(await screen.findByTestId("telegram-linked")).toHaveTextContent("Vahe @vahe");
    fireEvent.click(screen.getByRole("button", { name: "Disconnect" }));
    await waitFor(() => expect(unlink).toHaveBeenCalled());
    expect(await screen.findByTestId("telegram-connect")).toBeInTheDocument();
  });

  it("explains a failure to get a link", async () => {
    vi.spyOn(api, "telegramStatus").mockResolvedValue(status());
    vi.spyOn(api, "telegramLink").mockRejectedValue(new Error("Telegram unreachable (ConnectError)"));
    render(<TelegramConnect />);
    fireEvent.click(await screen.findByTestId("telegram-connect"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Telegram unreachable");
  });
});
