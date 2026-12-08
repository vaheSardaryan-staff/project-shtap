import { ageParts, formatAge } from "./age";

describe("infant ages", () => {
  it("turns the server's decimal years back into the weeks or months the patient wrote", () => {
    // Values as the server stores them: weeks / 52 and months / 12, rounded to two decimals.
    expect(ageParts(0.06)).toEqual({ value: 3, unit: "weeks" });      // "3 weeks"
    expect(ageParts(0.12)).toEqual({ value: 6, unit: "weeks" });      // "6 weeks"
    expect(ageParts(0.15)).toEqual({ value: 8, unit: "weeks" });      // "8 weeks"
    expect(ageParts(0.08)).toEqual({ value: 1, unit: "months" });     // "1 month"
    expect(ageParts(0.17)).toEqual({ value: 2, unit: "months" });     // "2 months"
    expect(ageParts(0.25)).toEqual({ value: 3, unit: "months" });     // "3 months", or 0.25 typed in the form
    expect(ageParts(0.92)).toEqual({ value: 11, unit: "months" });
    expect(ageParts(1.5)).toEqual({ value: 18, unit: "months" });
    expect(ageParts(0)).toEqual({ value: 0, unit: "newborn" });
    expect(ageParts(1)).toEqual({ value: 1, unit: "years" });
    expect(ageParts(45)).toEqual({ value: 45, unit: "years" });
  });

  it("writes them in all three languages, with Russian plural forms", () => {
    expect(formatAge(0.17, "en")).toBe("2 months");
    expect(formatAge(0.08, "en")).toBe("1 month");
    expect(formatAge(0.06, "en")).toBe("3 weeks");
    expect(formatAge(0.25, "ru")).toBe("3 месяца");
    expect(formatAge(0.08, "ru")).toBe("1 месяц");
    expect(formatAge(0.42, "ru")).toBe("5 месяцев");
    expect(formatAge(0.06, "ru")).toBe("3 недели");
    expect(formatAge(0.12, "ru")).toBe("6 недель");
    expect(formatAge(21, "ru")).toBe("21 год");
    expect(formatAge(0.25, "hy")).toBe("3 ամիս");
    expect(formatAge(0.06, "hy")).toBe("3 շաբաթ");
    expect(formatAge(0, "hy")).toBe("նորածին");
  });

  it("keeps whole years as they were shown before", () => {
    expect(formatAge(60, "en", "bare")).toBe("60");
    expect(formatAge(60, "en", "short")).toBe("60 y");
    expect(formatAge(0.17, "en", "short")).toBe("2 months");
    expect(formatAge(0.17, "ru", "bare")).toBe("2 месяца");
  });
});
