import { renderHook } from "@testing-library/react";
import { usePageMeta } from "./usePageMeta";

describe("usePageMeta", () => {
  it("sets the tab title and the document language, and puts both back when the page closes", () => {
    document.title = "Shtap · Clinical Triage";
    document.documentElement.lang = "en";
    const { rerender, unmount } = renderHook(({ title }) => usePageMeta(title, "hy"), { initialProps: { title: "(1) Page" } });
    expect(document.title).toBe("(1) Page");
    expect(document.documentElement.lang).toBe("hy");
    rerender({ title: "(2) Page" });
    expect(document.title).toBe("(2) Page");
    unmount();
    expect(document.title).toBe("Shtap · Clinical Triage");         // not a made-up "Shtap"
    expect(document.documentElement.lang).toBe("en");
  });
});
