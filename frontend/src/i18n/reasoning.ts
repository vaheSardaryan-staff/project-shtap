import type { Lang } from "../api/types";

type L3 = Record<Lang, string>;

/** "How this was decided": the pipeline, the SNOMED CT codes, the rules and the score, in the result's language. */
export const REASONING = {
  pipeline: { en: "Processing pipeline", ru: "Этапы обработки", hy: "Մշակման փուլերը" },
  language: { en: "Language", ru: "Язык", hy: "Լեզու" },
  rulesFired: { en: "Rules fired", ru: "Правила", hy: "Կանոններ" },
  priority: { en: "Priority", ru: "Приоритет", hy: "Առաջնահերթություն" },
  routing: { en: "Routing", ru: "Маршрут", hy: "Ուղղորդում" },
  notBooked: { en: "Not booked", ru: "Без записи", hy: "Չի գրանցվել" },

  codes: { en: "SNOMED CT codes", ru: "Коды SNOMED CT", hy: "SNOMED CT կոդեր" },
  concept: { en: "Concept", ru: "Понятие", hy: "Հասկացություն" },
  words: { en: "Patient’s words", ru: "Слова пациента", hy: "Պացիենտի բառերը" },
  source: { en: "Source", ru: "Источник", hy: "Աղբյուր" },
  none: { en: "none", ru: "нет", hy: "չկա" },

  rules: { en: "Rules that fired", ru: "Сработавшие правила", hy: "Գործարկված կանոններ" },
  noRules: {
    en: "None: the level comes from the score alone.",
    ru: "Нет: уровень определён только по баллам.",
    hy: "Չկան․ մակարդակը որոշվել է միայն միավորներով։",
  },
  atLeast: { en: "at least P{n}", ru: "не ниже P{n}", hy: "առնվազն P{n}" },
  englishNote: {
    en: "",
    ru: "Названия правил и пояснения к баллам взяты из базы знаний и приведены на английском.",
    hy: "Կանոնների անվանումներն ու միավորների բացատրությունները գիտելիքների բազայից են և անգլերեն են։",
  },

  score: { en: "Score breakdown", ru: "Из чего сложились баллы", hy: "Միավորների բաշխումը" },
  finalScore: { en: "Final score", ru: "Итоговый балл", hy: "Վերջնական միավոր" },
  raised: { en: " (raised by a safety rule)", ru: " (повышен правилом безопасности)", hy: " (բարձրացվել է անվտանգության կանոնով)" },
  clamped: { en: "clamped to 0–100", ru: "в пределах 0–100", hy: "0–100 սահմաններում" },
  kb: { en: "Knowledge base", ru: "База знаний", hy: "Գիտելիքների բազա" },

  provisionalScore: { en: "Provisional score", ru: "Предварительный балл", hy: "Նախնական միավոր" },
  notConfirmed: {
    en: " (not confirmed: held for nurse review)",
    ru: " (не подтверждён: ждёт проверки медсестрой)",
    hy: " (հաստատված չէ․ սպասում է բուժքրոջ ստուգմանը)",
  },
  notAssessed: { en: "not assessed", ru: "не оценено", hy: "չի գնահատվել" },
  noSymptoms: { en: "(no symptoms recognised)", ru: "(симптомы не распознаны)", hy: "(ախտանիշներ չեն ճանաչվել)" },
  processed: { en: "Processed in {ms} ms", ru: "Обработано за {ms} мс", hy: "Մշակվել է {ms} ms-ում" },
} satisfies Record<string, L3>;

/** Score components (finding, modifier, burden, rule). */
export const COMPONENT_TEXT: Record<string, L3> = {
  finding: { en: "finding", ru: "признак", hy: "նշան" },
  modifier: { en: "modifier", ru: "уточнение", hy: "ճշգրտում" },
  burden: { en: "burden", ru: "бремя симптомов", hy: "ախտանիշների բեռ" },
  rule: { en: "rule", ru: "правило", hy: "կանոն" },
};

/** Where a finding came from: the lexicon, the approximate (semantic) matcher, or a vital sign. */
export const SOURCE_TEXT: Record<string, L3> = {
  lexicon: { en: "lexicon", ru: "словарь", hy: "բառարան" },
  semantic: { en: "semantic", ru: "по смыслу", hy: "իմաստային" },
  vital: { en: "vital sign", ru: "показатель", hy: "ցուցանիշ" },
};

export const ROUTE_TEXT: Record<string, L3> = {
  EMERGENCY_INTERCEPT: { en: "Intercepted", ru: "Остановлена", hy: "Կասեցված" },
  CLINICIAN_CALLBACK: { en: "Call-back", ru: "Обратный звонок", hy: "Հետզանգ" },
  NURSE_REVIEW: { en: "Nurse review", ru: "Проверка медсестрой", hy: "Բուժքրոջ ստուգում" },
  FAST_TRACK: { en: "Fast-track", ru: "Ускоренно", hy: "Արագացված" },
  STANDARD_BOOKING: { en: "Booked", ru: "Записан", hy: "Գրանցված" },
  ROUTINE_BOOKING: { en: "Booked", ru: "Записан", hy: "Գրանցված" },
};

export const LANGUAGE_NAME: Record<string, L3> = {
  hy: { en: "Armenian", ru: "Армянский", hy: "Հայերեն" },
  ru: { en: "Russian", ru: "Русский", hy: "Ռուսերեն" },
  en: { en: "English", ru: "Английский", hy: "Անգլերեն" },
  unknown: { en: "Unknown", ru: "Не определён", hy: "Անհայտ" },
};

export const LATIN_LETTERS: L3 = { en: "Latin letters", ru: "латиницей", hy: "լատինատառ" };
export const MIXED: L3 = { en: "mixed", ru: "смешанный", hy: "խառը" };

/** "1 finding", "3 признака", "2 նշան". */
export function findingCount(n: number, lang: Lang): string {
  if (lang === "hy") return `${n} նշան`;
  if (lang === "ru") {
    const form = new Intl.PluralRules("ru-RU").select(n);
    return `${n} ${form === "one" ? "признак" : form === "few" ? "признака" : "признаков"}`;
  }
  return `${n} finding${n === 1 ? "" : "s"}`;
}
