import type { Lang } from "../api/types";

/**
 * Ages arrive as decimal years: "2 months" in the text becomes 0.17, "3 weeks" 0.06 (weeks / 52, months / 12,
 * rounded to two decimals by the server). Babies are shown in weeks or months, as clinicians and parents say them.
 */
export type AgeUnit = "years" | "months" | "weeks" | "newborn";

export function ageParts(years: number): { value: number; unit: AgeUnit } {
  if (years >= 1) {
    if (Number.isInteger(years) || years >= 2) return { value: Math.floor(years), unit: "years" };
    return { value: Math.round(years * 12), unit: "months" };          // 1.5 → 18 months
  }
  const months = years * 12;
  const whole = Math.round(months);
  // A whole number of months survives the rounding (0.17 → 2.04); a week count does not (0.12 → 1.44 months = 6 weeks).
  if (whole >= 1 && Math.abs(months - whole) <= 0.1) return { value: whole, unit: "months" };
  if (years >= 0.25) return { value: whole, unit: "months" };
  const weeks = Math.round(years * 52);
  return weeks < 1 ? { value: 0, unit: "newborn" } : { value: weeks, unit: "weeks" };
}

const RU_FORMS: Record<Exclude<AgeUnit, "newborn">, Record<"one" | "few" | "many", string>> = {
  years: { one: "год", few: "года", many: "лет" },
  months: { one: "месяц", few: "месяца", many: "месяцев" },
  weeks: { one: "неделя", few: "недели", many: "недель" },
};
const EN_UNIT = { years: "year", months: "month", weeks: "week" } as const;
const HY_UNIT = { years: "տարի", months: "ամիս", weeks: "շաբաթ" } as const;   // Armenian keeps the singular after a number
const NEWBORN: Record<Lang, string> = { en: "newborn", ru: "новорождённый", hy: "նորածին" };
const ruPlural = new Intl.PluralRules("ru-RU");

function unitText(value: number, unit: Exclude<AgeUnit, "newborn">, lang: Lang): string {
  if (lang === "hy") return `${value} ${HY_UNIT[unit]}`;
  if (lang === "ru") {
    const form = ruPlural.select(value);
    return `${value} ${RU_FORMS[unit][form === "one" || form === "few" ? form : "many"]}`;
  }
  return `${value} ${EN_UNIT[unit]}${value === 1 ? "" : "s"}`;
}

/**
 * "2 months", «3 недели», "45 years". `years`: how whole years are written: "long" ("45 years"),
 * "short" ("45 y", the staff card) or "bare" ("45", after a label that already says "Age").
 */
export function formatAge(years: number, lang: Lang, style: "long" | "short" | "bare" = "long"): string {
  const { value, unit } = ageParts(years);
  if (unit === "newborn") return NEWBORN[lang];
  if (unit === "years" && style === "bare") return String(value);
  if (unit === "years" && style === "short") return `${value} y`;
  return unitText(value, unit, lang);
}
