import { act, renderHook } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import { useScheme } from "./scheme";

describe("useScheme", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
    delete document.documentElement.dataset.mpScheme;
  });

  it("follows the OS until a choice is made; after it, the label stays with the page", () => {
    let dark = false;
    let onChange: () => void = () => undefined;
    vi.spyOn(window, "matchMedia").mockImplementation((media) => ({
      matches: dark, media, onchange: null, addListener: () => undefined, removeListener: () => undefined,
      addEventListener: (_: string, listener: () => void) => { onChange = listener; }, removeEventListener: () => undefined,
      dispatchEvent: () => false,
    }) as unknown as MediaQueryList);
    const { result } = renderHook(() => useScheme());
    expect(result.current[0]).toBe("light");
    dark = true;
    act(() => onChange());
    expect(result.current[0]).toBe("dark");                                   // no choice yet: the OS decides

    act(() => result.current[1]());                                            // the toggle: light
    expect(document.documentElement.dataset.mpScheme).toBe("light");
    dark = false;
    act(() => onChange());
    dark = true;
    act(() => onChange());
    expect(result.current[0]).toBe("light");                                  // the page is light, so is the label
  });
});
