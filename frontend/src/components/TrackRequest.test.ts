import { vi } from "vitest";
import { rememberReference, trackerLang } from "./TrackRequest";

describe("tracker language", () => {
  afterEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("follows the language the request was written in, not the browser's", () => {
    vi.spyOn(navigator, "languages", "get").mockReturnValue(["en-US"]);
    rememberReference("BKG-AAAAAAAAAAAA", "hy");
    expect(trackerLang("BKG-AAAAAAAAAAAA")).toBe("hy");                  // header button: the remembered request
    expect(trackerLang("BKG-AAAAAAAAAAAA", "ru")).toBe("ru");            // "Check status" on a result: its language
    expect(trackerLang("BKG-BBBBBBBBBBBB")).toBe("en");                  // another number: the browser's language
    expect(trackerLang("")).toBe("en");
  });

  it("keeps the request's language when the tracker looks the same reference up again", () => {
    vi.spyOn(navigator, "languages", "get").mockReturnValue(["en-US"]);
    rememberReference("BKG-AAAAAAAAAAAA", "hy");                         // booked in Armenian
    rememberReference("BKG-AAAAAAAAAAAA");                               // a lookup: the language is not known there
    expect(trackerLang("BKG-AAAAAAAAAAAA")).toBe("hy");
    rememberReference("BKG-BBBBBBBBBBBB");                               // another request: its language is unknown
    expect(trackerLang("BKG-BBBBBBBBBBBB")).toBe("en");
    expect(trackerLang("BKG-AAAAAAAAAAAA")).toBe("en");                  // only the last request is remembered
  });
});
