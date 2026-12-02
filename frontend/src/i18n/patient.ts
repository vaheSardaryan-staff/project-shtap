import type { Lang } from "../api/types";

const STRINGS = {
  title: { en: "How urgent is it?", ru: "Насколько это срочно?", hy: "Որքա՞ն շտապ է" },
  subtitle: {
    en: "Describe the symptoms in your own words: Armenian, Russian or English.",
    ru: "Опишите симптомы своими словами: на армянском, русском или английском.",
    hy: "Նկարագրեք ախտանիշները ձեր բառերով՝ հայերեն, ռուսերեն կամ անգլերեն։",
  },
  symptoms: { en: "Symptoms", ru: "Симптомы", hy: "Ախտանիշներ" },
  placeholder: {
    en: "e.g. sharp chest pain since this morning, spreading to my left arm",
    ru: "например: с утра давящая боль в груди, отдаёт в левую руку",
    hy: "օր․՝ առավոտից կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս",
  },
  examples: { en: "Try an example", ru: "Примеры", hy: "Օրինակներ" },
  details: { en: "Patient details (optional)", ru: "Данные пациента (необязательно)", hy: "Հիվանդի տվյալներ (ըստ ցանկության)" },
  age: { en: "Age (years)", ru: "Возраст (лет)", hy: "Տարիք (տարի)" },
  ageHelp: { en: "Babies: 0.25 = 3 months", ru: "Младенцы: 0,25 = 3 месяца", hy: "Նորածիններ՝ 0.25 = 3 ամիս" },
  sex: { en: "Sex", ru: "Пол", hy: "Սեռ" },
  notSpecified: { en: "Not specified", ru: "Не указан", hy: "Նշված չէ" },
  female: { en: "Female", ru: "Женский", hy: "Իգական" },
  male: { en: "Male", ru: "Мужской", hy: "Արական" },
  conditions: { en: "Known conditions", ru: "Известные заболевания", hy: "Հայտնի հիվանդություններ" },
  pregnant: { en: "Pregnant", ru: "Беременность", hy: "Հղիություն" },
  postpartum: { en: "Gave birth < 6 weeks ago", ru: "Роды < 6 недель назад", hy: "Ծննդաբերել է < 6 շաբաթ առաջ" },
  check: { en: "Check urgency", ru: "Проверить срочность", hy: "Ստուգել շտապությունը" },
  checkHint: { en: "Nothing is booked", ru: "Без записи на приём", hy: "Հերթագրում չի կատարվում" },
  book: { en: "Request appointment", ru: "Записаться на приём", hy: "Հերթագրվել" },
  bookHint: {
    en: "Urgent cases are routed to staff instead",
    ru: "Срочные случаи передаются врачу",
    hy: "Շտապ դեպքերը փոխանցվում են բժշկին",
  },
  result: { en: "Result", ru: "Результат", hy: "Արդյունք" },
  understood: { en: "What the system understood", ru: "Что распознала система", hy: "Ինչ հասկացավ համակարգը" },
  notPresent: { en: "Mentioned as not present", ru: "Отмечено как отсутствующее", hy: "Նշված է որպես բացակա" },
  pastHistory: { en: "Past history (not current)", ru: "В анамнезе (не сейчас)", hy: "Նախկինում (ոչ հիմա)" },
  nothingRecognised: {
    en: "No symptoms recognised. Try describing what you feel: pain, fever, breathing…",
    ru: "Симптомы не распознаны. Опишите, что вы чувствуете: боль, температура, дыхание…",
    hy: "Ախտանիշներ չեն ճանաչվել։ Նկարագրեք ինչ եք զգում՝ ցավ, ջերմություն, շնչառություն…",
  },
  emergency: { en: "In an emergency call", ru: "В экстренной ситуации звоните", hy: "Շտապ դեպքում զանգահարեք" },
} as const;

export type StringKey = keyof typeof STRINGS;

export function t(key: StringKey, lang: Lang): string {
  return STRINGS[key][lang];
}

export const LANG_NAMES: Record<Lang, string> = { hy: "Հայերեն", ru: "Русский", en: "English" };

export const EXAMPLES: { label: Record<Lang, string>; text: string }[] = [
  { label: { en: "Chest pain", ru: "Боль в груди", hy: "Կրծքի ցավ" }, text: "Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս, սառը քրտինք է գալիս" },
  { label: { en: "Possible stroke", ru: "Инсульт?", hy: "Ինսուլտ՞" }, text: "У отца внезапно перекосило лицо и нарушена речь" },
  { label: { en: "Common cold", ru: "Простуда", hy: "Մրսածություն" }, text: "Runny nose and a mild sore throat for two days, no fever" },
  { label: { en: "Baby with fever", ru: "Младенец с температурой", hy: "Ջերմող նորածին" }, text: "Իմ 2 ամսական երեխան ունի 38.5 ջերմություն" },
  { label: { en: "Past vs. now", ru: "Было / есть", hy: "Նախկին / հիմա" }, text: "I had chest pain last year, now only a mild cough" },
  { label: { en: "Negations", ru: "Отрицания", hy: "Ժխտումներ" }, text: "Голова не болит, температуры нет, но сильный кашель" },
];

type L3 = Record<Lang, string>;

/** What happened to the request: the first thing a result shows. "CHECK" is the advice-only path. */
export const OUTCOME: Record<"CHECK" | "CONFIRMED" | "FAST_TRACKED" | "PENDING_NURSE_REVIEW" | "INTERCEPTED_CALLBACK" | "INTERCEPTED_EMERGENCY",
  { title: L3; facts: L3 }> = {
  CHECK: {
    title: { en: "Advice only: nothing was booked", ru: "Только совет: запись не создана", hy: "Միայն խորհուրդ․ հերթագրում չի կատարվել" },
    facts: {
      en: "Staff were not notified. To ask for an appointment, use “Request appointment”.",
      ru: "Персонал не уведомлён. Чтобы записаться, нажмите «Записаться на приём».",
      hy: "Անձնակազմը տեղեկացված չէ։ Հերթագրվելու համար սեղմեք «Հերթագրվել»։",
    },
  },
  CONFIRMED: {
    title: { en: "Appointment request recorded", ru: "Заявка на приём зарегистрирована", hy: "Ընդունելության հայտը գրանցված է" },
    facts: {
      en: "The time below is a suggestion from this prototype, not a confirmed calendar booking.",
      ru: "Время ниже — предложение прототипа, а не подтверждённая запись в календаре.",
      hy: "Ստորև նշված ժամը նախատիպի առաջարկն է, ոչ թե հաստատված ամրագրում։",
    },
  },
  FAST_TRACKED: {
    title: { en: "Same-day appointment request recorded", ru: "Заявка на приём сегодня зарегистрирована", hy: "Նույն օրվա ընդունելության հայտը գրանցված է" },
    facts: {
      en: "Staff have been notified. The time below is a suggestion, not a confirmed calendar booking.",
      ru: "Персонал уведомлён. Время ниже — предложение, а не подтверждённая запись.",
      hy: "Անձնակազմը տեղեկացված է։ Ստորև նշված ժամը առաջարկ է, ոչ թե հաստատված ամրագրում։",
    },
  },
  PENDING_NURSE_REVIEW: {
    title: { en: "Your request is on hold for nurse review", ru: "Ваш запрос ожидает проверки медсестрой", hy: "Ձեր հայտը սպասում է բուժքրոջ վերանայմանը" },
    facts: { en: "No appointment has been scheduled.", ru: "Приём не назначен.", hy: "Ընդունելություն չի նշանակվել։" },
  },
  INTERCEPTED_CALLBACK: {
    title: { en: "Booking paused: you need urgent attention", ru: "Запись приостановлена: нужна срочная помощь", hy: "Հերթագրումը կասեցված է․ անհրաժեշտ է շտապ օգնություն" },
    facts: {
      en: "No appointment was made. Clinic staff have been alerted to your request.",
      ru: "Приём не назначен. Персонал клиники уведомлён о вашем запросе.",
      hy: "Ընդունելություն չի նշանակվել։ Կլինիկայի անձնակազմը տեղեկացված է ձեր հայտի մասին։",
    },
  },
  INTERCEPTED_EMERGENCY: {
    title: { en: "Booking stopped: this may be an emergency", ru: "Запись остановлена: возможно, это неотложное состояние", hy: "Հերթագրումը դադարեցված է․ հնարավոր է՝ շտապ վիճակ է" },
    facts: { en: "No appointment was made.", ru: "Приём не назначен.", hy: "Ընդունելություն չի նշանակվել։" },
  },
};

export const LEVEL_TEXT: Record<1 | 2 | 3 | 4 | 5, { title: L3; target: L3 }> = {
  1: { title: { en: "Emergency", ru: "Неотложно", hy: "Շտապ վիճակ" }, target: { en: "immediately", ru: "немедленно", hy: "անհապաղ" } },
  2: { title: { en: "Very urgent", ru: "Очень срочно", hy: "Շատ շտապ" }, target: { en: "within 10 minutes", ru: "в течение 10 минут", hy: "10 րոպեի ընթացքում" } },
  3: { title: { en: "Urgent", ru: "Срочно", hy: "Հրատապ" }, target: { en: "within about an hour", ru: "примерно в течение часа", hy: "մոտ մեկ ժամվա ընթացքում" } },
  4: { title: { en: "Standard", ru: "Стандартно", hy: "Ստանդարտ" }, target: { en: "within a few hours", ru: "в течение нескольких часов", hy: "մի քանի ժամվա ընթացքում" } },
  5: { title: { en: "Non-urgent", ru: "Не срочно", hy: "Ոչ շտապ" }, target: { en: "routinely", ru: "в плановом порядке", hy: "պլանային կարգով" } },
};

export const RESULT_TEXT = {
  urgency: { en: "Urgency", ru: "Срочность", hy: "Շտապություն" },
  target: { en: "Clinical target: seen", ru: "Клиническая цель: осмотр", hy: "Կլինիկական նպատակ․ զննում" },
  provisional: {
    en: "Provisional: not yet assessed by a nurse",
    ru: "Предварительно: ещё не оценено медсестрой",
    hy: "Նախնական․ դեռ չի գնահատվել բուժքրոջ կողմից",
  },
  suggestedTime: { en: "Suggested time", ru: "Предлагаемое время", hy: "Առաջարկվող ժամ" },
  reference: { en: "Reference", ru: "Номер заявки", hy: "Հայտի համար" },
  howDecided: { en: "How this was decided", ru: "Как принято решение", hy: "Ինչպես է որոշվել" },
  score: { en: "Score", ru: "Баллы", hy: "Միավոր" },
  humanCheck: { en: "Needs a human check:", ru: "Нужна проверка специалистом:", hy: "Անհրաժեշտ է մասնագետի ստուգում․" },
  previous: { en: "Previous assessment", ru: "Предыдущая оценка", hy: "Նախորդ գնահատում" },
  previousEdited: {
    en: "This result is for earlier text. Submit again to update it.",
    ru: "Этот результат относится к прежнему тексту. Отправьте ещё раз, чтобы обновить.",
    hy: "Այս արդյունքը նախորդ տեքստի համար է։ Թարմացնելու համար ուղարկեք կրկին։",
  },
  previousFailed: {
    en: "The last request failed, so this result is from an earlier request.",
    ru: "Последний запрос не удался, поэтому показан результат предыдущего запроса.",
    hy: "Վերջին հարցումը ձախողվեց, ուստի ցուցադրվում է նախորդ հարցման արդյունքը։",
  },
} satisfies Record<string, L3>;

export const REVIEW_REASON: Record<string, L3> = {
  no_recognised_symptoms: { en: "no symptoms were recognised", ru: "симптомы не распознаны", hy: "ախտանիշներ չեն ճանաչվել" },
  low_extraction_confidence: {
    en: "some symptoms were only matched approximately", ru: "некоторые симптомы распознаны лишь приблизительно",
    hy: "որոշ ախտանիշներ ճանաչվել են միայն մոտավորապես",
  },
  high_acuity_driven_by_fuzzy_match: {
    en: "an urgent result depends on an approximate (typo-tolerant) match", ru: "срочный результат основан на приблизительном совпадении",
    hy: "շտապ արդյունքը հիմնված է մոտավոր համընկնման վրա",
  },
  language_not_identified: { en: "the language could not be identified", ru: "язык не удалось определить", hy: "լեզուն չհաջողվեց որոշել" },
};
