import type { Lang } from "../api/types";

const STRINGS = {
  title: {
    en: "Describe the symptoms in your own words",
    ru: "Опишите симптомы своими словами",
    hy: "Նկարագրեք ախտանիշները ձեր բառերով",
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
  checkHint: {
    en: "Nothing is booked. You can request an appointment from the result.",
    ru: "Запись не создаётся. Записаться на приём можно из результата.",
    hy: "Հերթագրում չի կատարվում։ Արդյունքից կարող եք հերթագրվել։",
  },
  book: { en: "Request appointment", ru: "Записаться на приём", hy: "Հերթագրվել" },
  result: { en: "Result", ru: "Результат", hy: "Արդյունք" },
  close: { en: "Close", ru: "Закрыть", hy: "Փակել" },
  showResult: { en: "Show last result", ru: "Показать последний результат", hy: "Ցույց տալ վերջին արդյունքը" },
  understood: { en: "What the system understood", ru: "Что распознала система", hy: "Ինչ հասկացավ համակարգը" },
  yourMessage: { en: "Your message", ru: "Ваше сообщение", hy: "Ձեր հաղորդագրությունը" },
  hlPresent: { en: "recognised", ru: "распознано", hy: "ճանաչված" },
  hlNegated: { en: "not present", ru: "отсутствует", hy: "բացակա" },
  hlHistorical: { en: "in the past", ru: "в прошлом", hy: "անցյալում" },
  hlApprox: { en: "approximate match", ru: "приблизительно", hy: "մոտավոր" },
  notPresent: { en: "Mentioned as not present", ru: "Отмечено как отсутствующее", hy: "Նշված է որպես բացակա" },
  pastHistory: { en: "Past history (not current)", ru: "В анамнезе (не сейчас)", hy: "Նախկինում (ոչ հիմա)" },
  nothingRecognised: {
    en: "No symptoms recognised. Try describing what you feel: pain, fever, breathing…",
    ru: "Симптомы не распознаны. Опишите, что вы чувствуете: боль, температура, дыхание…",
    hy: "Ախտանիշներ չեն ճանաչվել։ Նկարագրեք ինչ եք զգում՝ ցավ, ջերմություն, շնչառություն…",
  },
  /** The spinner's name on a busy button. */
  loading: { en: "Loading", ru: "Загрузка", hy: "Բեռնվում է" },
} as const;

export type StringKey = keyof typeof STRINGS;

export function t(key: StringKey, lang: Lang): string {
  return STRINGS[key][lang];
}

/** Interface language for the form: the browser's preferred language if it is one of ours. Results use the text's language. */
export function browserLang(): Lang {
  const prefs = typeof navigator === "undefined" ? [] : navigator.languages ?? [navigator.language];
  for (const tag of prefs) {
    const base = tag.toLowerCase().split("-")[0];
    if (base === "hy" || base === "ru" || base === "en") return base;
  }
  return "en";
}

/** Dates and times in each language's own format. */
export const LOCALE: Record<Lang, string> = { en: "en-GB", ru: "ru-RU", hy: "hy-AM" };

export const EXAMPLES: { label: Record<Lang, string>; text: string }[] = [
  { label: { en: "Chest pain", ru: "Боль в груди", hy: "Կրծքի ցավ" }, text: "Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս, սառը քրտինք է գալիս" },
  { label: { en: "Possible stroke", ru: "Инсульт?", hy: "Ինսուլտ՞" }, text: "У отца внезапно перекосило лицо и нарушена речь" },
  {
    label: { en: "Armenian in Latin letters", ru: "Армянский латиницей", hy: "Հայերեն լատինատառ" },
    text: "Kurcqs uzhex cavum a, talis a dzax dzerqis, sary qrtinq a galis",
  },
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
      en: "Staff have not been notified. What happens next is explained below.",
      ru: "Персонал не уведомлён. Что будет дальше, написано ниже.",
      hy: "Անձնակազմը տեղեկացված չէ։ Ինչ կլինի հետո՝ գրված է ստորև։",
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

/** Known conditions, as the form's chips name them. */
export const CONDITION_LABEL: Record<string, L3> = {
  diabetes: { en: "Diabetes", ru: "Диабет", hy: "Շաքարային դիաբետ" },
  heart_disease: { en: "Heart disease", ru: "Болезнь сердца", hy: "Սրտի հիվանդություն" },
  hypertension: { en: "High blood pressure", ru: "Высокое давление", hy: "Բարձր ճնշում" },
  asthma: { en: "Asthma", ru: "Астма", hy: "Ասթմա" },
  copd: { en: "COPD", ru: "ХОБЛ", hy: "ԹՔՕՀ" },
  immunocompromised: { en: "Weakened immunity", ru: "Ослабленный иммунитет", hy: "Թուլացած իմունիտետ" },
};

/** A patient detail inside a sentence ("Affected the result: pregnancy, diabetes"). */
export const DETAIL_TEXT: Record<string, L3> = {
  age: { en: "age", ru: "возраст", hy: "տարիքը" },
  sex: { en: "sex", ru: "пол", hy: "սեռը" },
  pregnant: { en: "pregnancy", ru: "беременность", hy: "հղիությունը" },
  postpartum: { en: "recent childbirth", ru: "недавние роды", hy: "վերջերս ծննդաբերելը" },
  temperature: { en: "temperature", ru: "температура", hy: "ջերմաստիճանը" },
  diabetes: { en: "diabetes", ru: "диабет", hy: "շաքարային դիաբետը" },
  heart_disease: { en: "heart disease", ru: "болезнь сердца", hy: "սրտի հիվանդությունը" },
  hypertension: { en: "high blood pressure", ru: "высокое давление", hy: "բարձր ճնշումը" },
  asthma: { en: "asthma", ru: "астма", hy: "ասթման" },
  copd: { en: "COPD", ru: "ХОБЛ", hy: "ԹՔՕՀ-ն" },
  immunocompromised: { en: "weakened immunity", ru: "ослабленный иммунитет", hy: "թուլացած իմունիտետը" },
};

/** Patient details that cannot all be true. {age} is filled in. */
export const CONFLICT_TEXT: Record<string, L3> = {
  male_pregnant: {
    en: "Sex is male, but a pregnancy is given.",
    ru: "Указан мужской пол, но указана беременность.",
    hy: "Նշված է արական սեռ, բայց նշված է հղիություն։",
  },
  male_postpartum: {
    en: "Sex is male, but a recent birth is given.",
    ru: "Указан мужской пол, но указаны недавние роды.",
    hy: "Նշված է արական սեռ, բայց նշված է վերջերս ծննդաբերություն։",
  },
  pregnant_and_postpartum: {
    en: "Both a current pregnancy and a birth in the last 6 weeks are given.",
    ru: "Указаны и беременность, и роды в последние 6 недель.",
    hy: "Նշված են և՛ հղիություն, և՛ ծննդաբերություն վերջին 6 շաբաթում։",
  },
  age_pregnancy: {
    en: "A pregnancy or a recent birth is given at age {age}.",
    ru: "Беременность или недавние роды указаны в возрасте {age}.",
    hy: "Հղիություն կամ վերջերս ծննդաբերություն է նշված {age} տարեկանում։",
  },
};

export const RESULT_TEXT = {
  urgency: { en: "Urgency", ru: "Срочность", hy: "Շտապություն" },
  detailsTitle: { en: "Patient details", ru: "Данные пациента", hy: "Պացիենտի տվյալներ" },
  detailsUsed: { en: "Affected the result:", ru: "Повлияли на результат:", hy: "Ազդել են արդյունքի վրա․" },
  detailsUnused: {
    en: "For these symptoms they don't change the result.",
    ru: "Для этих симптомов они не меняют результат.",
    hy: "Այս ախտանիշների դեպքում դրանք չեն փոխում արդյունքը։",
  },
  ageValue: { en: "Age", ru: "Возраст", hy: "Տարիք" },
  conflictTitle: { en: "Some details don't fit together", ru: "Некоторые данные противоречат друг другу", hy: "Որոշ տվյալներ իրար չեն համապատասխանում" },
  conflictNote: {
    en: "The result keeps the more urgent reading, and a nurse will check the details if you request an appointment.",
    ru: "Результат учитывает более срочный вариант, а при записи на приём данные проверит медсестра.",
    hy: "Արդյունքը հաշվի է առնում ավելի շտապ տարբերակը, իսկ հերթագրվելիս տվյալները կստուգի բուժքույրը։",
  },
  temperatureValue: { en: "Temperature", ru: "Температура", hy: "Ջերմաստիճան" },
  target: { en: "Usually seen", ru: "Обычно осмотр", hy: "Սովորաբար զննում" },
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
    en: "The description or patient details have changed since this result. Check urgency again to update it.",
    ru: "После этой оценки описание или данные пациента изменились. Проверьте срочность ещё раз, чтобы обновить её.",
    hy: "Այս գնահատումից հետո նկարագրությունը կամ հիվանդի տվյալները փոխվել են։ Թարմացնելու համար կրկին ստուգեք շտապությունը։",
  },
  previousFailed: {
    en: "The last request failed, so this result is from an earlier request.",
    ru: "Последний запрос не удался, поэтому показан результат предыдущего запроса.",
    hy: "Վերջին հարցումը ձախողվեց, ուստի ցուցադրվում է նախորդ հարցման արդյունքը։",
  },
} satisfies Record<string, L3>;

/**
 * Finding modifiers (lexicon.yaml → modifiers). Russian uses adverbs and verbs, which need no agreement
 * with the symptom's gender ("Боль в груди · отдаёт · сильно").
 */
export const MODIFIER_TEXT: Record<string, L3> = {
  severe: { en: "severe", ru: "сильно", hy: "ուժեղ" },
  mild: { en: "mild", ru: "слабо", hy: "թեթև" },
  sudden: { en: "sudden", ru: "внезапно", hy: "հանկարծակի" },
  worsening: { en: "worsening", ru: "усиливается", hy: "վատանում է" },
  chronic: { en: "long-standing", ru: "давно", hy: "վաղուց" },
  ongoing: { en: "ongoing", ru: "продолжается", hy: "շարունակվում է" },
  radiating: { en: "radiating", ru: "отдаёт", hy: "տարածվում է" },
  penetrating: { en: "penetrating", ru: "проникающее", hy: "թափանցող" },
  high_energy: { en: "high-energy", ru: "высокоэнергетическая", hy: "բարձր էներգիայի" },
  vte_risk: { en: "after hospital, surgery or immobility", ru: "после больницы, операции или неподвижности", hy: "հիվանդանոցից, վիրահատությունից կամ անշարժությունից հետո" },
  malaria_risk: { en: "possible malaria exposure", ru: "возможный контакт с малярией", hy: "մալարիայի հնարավոր վտանգ" },
  // Lexicon 2.6.
  worst_ever: { en: "worst ever", ru: "сильнейшая в жизни", hy: "կյանքում ամենաուժեղ" },
  uncontrolled: { en: "won't stop", ru: "не останавливается", hy: "չի դադարում" },
  allergen_exposure: { en: "after a sting or allergen", ru: "после укуса или аллергена", hy: "խայթոցից կամ ալերգենից հետո" },
  // Lexicon 2.7.
  tearing: { en: "tearing", ru: "как будто рвётся", hy: "պատռող" },
  bilious: { en: "green (bile)", ru: "зелёного цвета", hy: "կանաչ գույնի" },
  airway_compromise: { en: "drooling or muffled voice", ru: "слюнотечение или изменённый голос", hy: "թքահոսություն կամ խլացած ձայն" },
  deformity: { en: "looks deformed", ru: "деформация", hy: "ձևափոխված տեսք" },
};

export const FINDING_TEXT = {
  approx: { en: "approx.", ru: "приблизительно", hy: "մոտավոր" },
  negatedBy: { en: "Negated by", ru: "Отрицание:", hy: "Ժխտում՝" },
  pastHistory: { en: "Past history:", ru: "В прошлом:", hy: "Անցյալում՝" },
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
  conflicting_patient_details: {
    en: "the patient details contradict each other", ru: "данные пациента противоречат друг другу",
    hy: "պացիենտի տվյալները հակասում են միմյանց",
  },
};

/** Check-only results at P1/P2 lead with the instruction itself; no prompt to book. */
/**
 * "What happens next" on a check-only result: what to do now and what "Request appointment" really does at this
 * level (booking.py: P1 stopped + CRITICAL alert, P2 paused + call-back; urgent levels lead with getting help, not booking; P3 same-day slot in ~30 min + staff
 * notice, P4 GP slot ~3 h ahead, P5 routine or video visit from tomorrow). {103} and {112} become call links.
 */
export const NEXT_STEPS: { title: L3; steps: Record<1 | 2 | 3 | 4 | 5, Record<Lang, string[]>> } = {
  title: { en: "What happens next", ru: "Что будет дальше", hy: "Ինչ կլինի հետո" },
  steps: {
    1: {
      en: ["Call {103} or {112} now. Don't wait for the clinic.",
        "If you send a request anyway, the booking is stopped and the doctor on duty is alerted at once."],
      ru: ["Позвоните {103} или {112} прямо сейчас. Не ждите клинику.",
        "Если вы всё же отправите запрос, запись будет остановлена, а дежурный врач сразу получит сигнал."],
      hy: ["Զանգահարեք {103} կամ {112} հենց հիմա։ Մի սպասեք կլինիկային։",
        "Եթե այնուամենայնիվ հայտ ուղարկեք, հերթագրումը կդադարեցվի, և հերթապահ բժիշկն անմիջապես ահազանգ կստանա։"],
    },
    2: {
      en: ["Get medical help now: call {103} or {112}, or go to the nearest emergency department.",
        "If you send a request here, no time slot is booked: the clinic is alerted and a clinician calls you back, usually within 10 minutes. Keep your phone nearby."],
      ru: ["Обратитесь за помощью сейчас: позвоните {103} или {112} или поезжайте в ближайшее приёмное отделение.",
        "Если вы отправите запрос здесь, время не назначается: клиника получает сигнал, и медик перезвонит вам, обычно в течение 10 минут. Держите телефон рядом."],
      hy: ["Դիմեք օգնության հիմա․ զանգահարեք {103} կամ {112} կամ գնացեք մոտակա հիվանդանոցի ընդունարան։",
        "Եթե այստեղ հայտ ուղարկեք, ժամ չի նշանակվում․ կլինիկան ահազանգ է ստանում, և բուժաշխատողը հետ է զանգում, սովորաբար 10 րոպեի ընթացքում։ Հեռախոսը մոտ պահեք։"],
    },
    3: {
      en: ["Press “Request appointment” and leave your phone number.",
        "You get a same-day slot with a doctor, about 30 minutes from now, and the clinic staff are told you are coming.",
        "If it gets worse while you wait, call {103} or {112}."],
      ru: ["Нажмите «Записаться на приём» и оставьте номер телефона.",
        "Вы получите приём у врача сегодня, примерно через 30 минут, а персонал клиники будет предупреждён.",
        "Если, пока вы ждёте, станет хуже, звоните {103} или {112}."],
      hy: ["Սեղմեք «Հերթագրվել» և թողեք ձեր հեռախոսահամարը։",
        "Կստանաք նույն օրվա ընդունելություն բժշկի մոտ՝ մոտ 30 րոպեից, և կլինիկայի անձնակազմը կտեղեկացվի։",
        "Եթե սպասելիս վատանա, զանգահարեք {103} կամ {112}։"],
    },
    4: {
      en: ["Press “Request appointment” and leave your phone number.",
        "You get a regular appointment with a GP, suggested for a few hours from now, and a reference number to check your request. No one is alerted.",
        "If it gets worse, check again or call {103} or {112}."],
      ru: ["Нажмите «Записаться на приём» и оставьте номер телефона.",
        "Вы получите обычный приём у терапевта, примерно через несколько часов, и номер заявки, чтобы проверить её статус. Персонал не оповещается.",
        "Если станет хуже, проверьте симптомы ещё раз или звоните {103} или {112}."],
      hy: ["Սեղմեք «Հերթագրվել» և թողեք ձեր հեռախոսահամարը։",
        "Կստանաք սովորական ընդունելություն թերապևտի մոտ՝ մոտ մի քանի ժամից, և հայտի համար՝ կարգավիճակը ստուգելու համար։ Անձնակազմը չի ահազանգվում։",
        "Եթե վատանա, կրկին ստուգեք կամ զանգահարեք {103} կամ {112}։"],
    },
    5: {
      en: ["You can look after this at home for now.",
        "If you want to be seen, press “Request appointment”: a routine visit or a video consultation, from tomorrow.",
        "If something new appears or it gets worse, check again."],
      ru: ["Пока можно справляться дома.",
        "Если хотите показаться врачу, нажмите «Записаться на приём»: плановый приём или видеоконсультация, начиная с завтра.",
        "Если появится что-то новое или станет хуже, проверьте ещё раз."],
      hy: ["Առայժմ կարող եք ձեզ խնամել տանը։",
        "Եթե ցանկանում եք զննվել, սեղմեք «Հերթագրվել»․ պլանային այց կամ տեսախորհրդատվություն՝ վաղվանից։",
        "Եթե նոր բան ի հայտ գա կամ վատանա, կրկին ստուգեք։"],
    },
  },
};

export const URGENT_CHECK: Record<1 | 2, { title: L3 }> = {
  1: { title: { en: "Call an ambulance now", ru: "Немедленно вызовите скорую помощь", hy: "Անմիջապես զանգահարեք շտապ օգնություն" } },
  2: { title: { en: "Get urgent medical help now", ru: "Срочно обратитесь за медицинской помощью", hy: "Անմիջապես դիմեք բժշկական օգնության" } },
};

/** The "Request appointment" step inside the result dialog. */
export const FORM_TEXT = {
  ageConflict: {
    en: "A pregnancy or a recent birth at age {age} is unusual: please check the age.",
    ru: "Беременность или роды в возрасте {age} маловероятны: проверьте возраст.",
    hy: "{age} տարեկանում հղիությունը կամ ծննդաբերությունը քիչ հավանական է․ ստուգեք տարիքը։",
  },
  contactTitle: { en: "Request appointment", ru: "Запись на приём", hy: "Հերթագրում" },
  contactIntro: {
    en: "Leave your details so the clinic can contact you. Urgent cases are passed to on-duty staff straight away instead of being booked.",
    ru: "Оставьте свои данные, чтобы клиника могла с вами связаться. Срочные случаи сразу передаются дежурному персоналу вместо записи.",
    hy: "Թողեք ձեր տվյալները, որպեսզի կլինիկան կապվի ձեզ հետ։ Շտապ դեպքերը հերթագրման փոխարեն անմիջապես փոխանցվում են հերթապահ անձնակազմին։",
  },
  name: { en: "Your name", ru: "Ваше имя", hy: "Ձեր անունը" },
  nameRequired: { en: "Enter your name.", ru: "Укажите имя.", hy: "Նշեք ձեր անունը։" },
  phone: { en: "Phone number", ru: "Номер телефона", hy: "Հեռախոսահամար" },
  phoneHelp: {
    en: "Staff use it to call you about this request.",
    ru: "Персонал позвонит по этому номеру насчёт вашей заявки.",
    hy: "Անձնակազմը կզանգահարի այս համարով՝ ձեր հայտի վերաբերյալ։",
  },
  phoneRequired: { en: "Enter a phone number.", ru: "Укажите номер телефона.", hy: "Նշեք հեռախոսահամարը։" },
  send: { en: "Send request", ru: "Отправить заявку", hy: "Ուղարկել հայտը" },
  back: { en: "Back", ru: "Назад", hy: "Հետ" },
  phoneInvalid: {
    en: "Use digits, spaces and + - ( ) only (5–32 characters).",
    ru: "Только цифры, пробелы и + - ( ) (5–32 символа).",
    hy: "Միայն թվեր, բացատներ և + - ( ) (5–32 նիշ)։",
  },
} satisfies Record<string, L3>;

export const CHECK_URGENT_FACTS: L3 = {
  en: "Nothing was booked and staff were not notified.",
  ru: "Запись не создана, персонал не уведомлён.",
  hy: "Հերթագրում չի կատարվել, անձնակազմը տեղեկացված չէ։",
};

export const UNDETERMINED: { title: L3; text: L3; retry: L3 } = {
  title: { en: "Urgency could not be determined", ru: "Срочность не удалось определить", hy: "Շտապությունը հնարավոր չեղավ որոշել" },
  text: { en: "A nurse will assess your request.", ru: "Медсестра оценит ваш запрос.", hy: "Բուժքույրը կգնահատի ձեր հայտը։" },
  retry: {
    en: "Add a sentence about what you feel and check again.",
    ru: "Добавьте предложение о том, что вы чувствуете, и проверьте ещё раз.",
    hy: "Ավելացրեք մեկ նախադասություն ձեր զգացողության մասին և ստուգեք կրկին։",
  },
};

/** A check in which no current symptom was recognised (gibberish, or a message with nothing clinical in it). */
export const NOT_UNDERSTOOD: { title: L3; edit: L3 } = {
  title: { en: "We couldn't recognise any symptoms", ru: "Не удалось распознать симптомы", hy: "Ախտանիշներ չհաջողվեց ճանաչել" },
  edit: { en: "Edit description", ru: "Изменить описание", hy: "Խմբագրել նկարագրությունը" },
};

/** A failed request on the patient pages, by kind (the API client's own messages are English, for staff). */
export const ERROR_TEXT = {
  offline: {
    en: "Can't reach Shtap right now. Check your connection and try again.",
    ru: "Не удаётся связаться с Shtap. Проверьте подключение и попробуйте снова.",
    hy: "Shtap-ին հնարավոր չէ միանալ։ Ստուգեք կապը և կրկին փորձեք։",
  },
  busy: {
    en: "Too many requests. Please wait a minute and try again.",
    ru: "Слишком много запросов. Подождите минуту и попробуйте снова.",
    hy: "Չափազանց շատ հարցումներ։ Սպասեք մեկ րոպե և կրկին փորձեք։",
  },
  invalid: {
    en: "Some of the details were not accepted. Check them and try again.",
    ru: "Некоторые данные не приняты. Проверьте их и попробуйте ещё раз.",
    hy: "Որոշ տվյալներ չեն ընդունվել։ Ստուգեք դրանք և կրկին փորձեք։",
  },
  other: {
    en: "Something went wrong. Please try again.",
    ru: "Что-то пошло не так. Попробуйте ещё раз.",
    hy: "Ինչ-որ բան այն չէ։ Կրկին փորձեք։",
  },
} satisfies Record<string, L3>;
