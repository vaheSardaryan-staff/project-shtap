import type { Lang } from "../api/types";

type L3 = Record<Lang, string>;

/**
 * "Check my request": looking a request up by its reference. Like the result, it makes no timed promise:
 * Shtap records that a clinician picked the request up, not whether or when they made contact.
 */
export const TRACK = {
  button: { en: "Check my request", ru: "Проверить заявку", hy: "Ստուգել հայտը" },
  title: { en: "Check your request", ru: "Статус заявки", hy: "Հայտի կարգավիճակը" },
  intro: {
    en: "Enter the reference number you got when you sent your request.",
    ru: "Введите номер заявки, который вы получили при отправке.",
    hy: "Մուտքագրեք հայտի համարը, որը ստացել եք այն ուղարկելիս։",
  },
  label: { en: "Reference number", ru: "Номер заявки", hy: "Հայտի համար" },
  check: { en: "Check status", ru: "Проверить статус", hy: "Ստուգել կարգավիճակը" },
  another: { en: "Check another", ru: "Другая заявка", hy: "Այլ հայտ" },
  refresh: { en: "Refresh", ru: "Обновить", hy: "Թարմացնել" },
  updated: { en: "Updated", ru: "Обновлено", hy: "Թարմացվել է" },
  sent: { en: "sent", ru: "отправлена", hy: "ուղարկվել է" },
  steps: { en: "Progress", ru: "Ход заявки", hy: "Հայտի ընթացքը" },
  now: { en: "Now", ru: "Сейчас", hy: "Հիմա" },

  format: {
    en: "This doesn't look like a reference number. It looks like BKG-1A2B3C4D5E6F.",
    ru: "Это не похоже на номер заявки. Он выглядит так: BKG-1A2B3C4D5E6F.",
    hy: "Սա հայտի համար չի թվում։ Այն այսպիսին է՝ BKG-1A2B3C4D5E6F։",
  },
  notFound: {
    en: "We couldn't find a request with this number. Check it and try again.",
    ru: "Заявка с таким номером не найдена. Проверьте номер и попробуйте ещё раз.",
    hy: "Այս համարով հայտ չի գտնվել։ Ստուգեք համարը և կրկին փորձեք։",
  },
  busy: {
    en: "Too many checks. Please wait a minute and try again.",
    ru: "Слишком много проверок. Подождите минуту и попробуйте снова.",
    hy: "Չափազանց շատ ստուգումներ։ Սպասեք մեկ րոպե և կրկին փորձեք։",
  },
  offline: {
    en: "Can't reach Shtap right now. Check your connection and try again.",
    ru: "Не удаётся связаться с Shtap. Проверьте подключение и попробуйте снова.",
    hy: "Shtap-ին հնարավոր չէ միանալ։ Ստուգեք կապը և կրկին փորձեք։",
  },
  other: {
    en: "Something went wrong. Please try again.",
    ru: "Что-то пошло не так. Попробуйте ещё раз.",
    hy: "Ինչ-որ բան այն չէ։ Կրկին փորձեք։",
  },

  emergency: {
    en: "If you haven't already, call 103 / 112 now. Don't wait for the clinic.",
    ru: "Если вы ещё не позвонили, звоните 103 / 112 сейчас. Не ждите клинику.",
    hy: "Եթե դեռ չեք զանգել, զանգահարեք 103 / 112 հիմա։ Մի սպասեք կլինիկային։",
  },

  // After booking: the reference, and where to use it.
  keep: {
    en: "Keep this number. With “Check my request” at the top of the page you can see where your request is.",
    ru: "Сохраните этот номер. Кнопка «Проверить заявку» вверху страницы покажет, на каком этапе ваша заявка.",
    hy: "Պահեք այս համարը։ Էջի վերևի «Ստուգել հայտը» կոճակով կտեսնեք, թե որ փուլում է ձեր հայտը։",
  },
  copy: { en: "Copy reference", ru: "Скопировать номер", hy: "Պատճենել համարը" },
  copied: { en: "Copied", ru: "Скопировано", hy: "Պատճենված է" },
  follow: { en: "Check status", ru: "Проверить статус", hy: "Ստուգել կարգավիճակը" },
} satisfies Record<string, L3>;

/** Step titles, in the order they happen. */
export const STEP_TITLE: Record<"received" | "appointment" | "notified" | "escalated" | "handling" | "resolved", L3> = {
  received: { en: "Request received", ru: "Заявка получена", hy: "Հայտը ստացվել է" },
  appointment: { en: "Appointment request recorded", ru: "Заявка на приём зарегистрирована", hy: "Ընդունելության հայտը գրանցված է" },
  notified: { en: "Sent to the clinic team", ru: "Передана медицинской команде", hy: "Փոխանցվել է բժշկական թիմին" },
  escalated: { en: "Passed to a more senior clinician", ru: "Передана старшему специалисту", hy: "Փոխանցվել է ավագ մասնագետին" },
  handling: { en: "Picked up by a clinician", ru: "Взята в работу", hy: "Վերցվել է աշխատանքի" },
  resolved: { en: "Dealt with by the clinic", ru: "Заявка обработана клиникой", hy: "Հայտը մշակվել է կլինիկայի կողմից" },
};

/** What the step in progress is doing right now. */
export const STEP_NOW: Record<"notified" | "handling", L3> = {
  notified: {
    en: "Being passed to the clinicians on duty.",
    ru: "Передаётся дежурным медработникам.",
    hy: "Փոխանցվում է հերթապահ բուժաշխատողներին։",
  },
  handling: {
    en: "Waiting for a clinician to pick it up.",
    ru: "Ожидает, когда медработник возьмёт её в работу.",
    hy: "Սպասում է, որ բուժաշխատողը վերցնի այն։",
  },
};

export const ESCALATED_TEXT: L3 = {
  en: "Nobody answered in time, so it moved up the on-call chain.",
  ru: "Никто не ответил вовремя, поэтому заявка передана выше по цепочке дежурных.",
  hy: "Ոչ ոք ժամանակին չպատասխանեց, ուստի հայտը բարձրացավ հերթապահների շղթայով։",
};

export const ROLE: Record<string, L3> = {
  triage_nurse: { en: "a nurse", ru: "медсестра", hy: "բուժքույր" },
  physician: { en: "a doctor", ru: "врач", hy: "բժիշկ" },
  senior_physician: { en: "a senior doctor", ru: "старший врач", hy: "ավագ բժիշկ" },
};

/** The summary at the top: where the request is, in one line and one sentence. */
export const HEADLINE: Record<"booked" | "sending" | "waiting" | "handled" | "closed", { title: L3; text: L3 }> = {
  booked: {
    title: { en: "Your appointment request is recorded", ru: "Ваша заявка на приём зарегистрирована", hy: "Ձեր ընդունելության հայտը գրանցված է" },
    text: {
      en: "Nothing else is needed from you. The suggested time is not yet a confirmed calendar booking.",
      ru: "От вас больше ничего не требуется. Предложенное время — ещё не подтверждённая запись в календаре.",
      hy: "Ձեզնից այլ բան չի պահանջվում։ Առաջարկվող ժամը դեռ հաստատված ամրագրում չէ։",
    },
  },
  sending: {
    title: { en: "Your request has been received", ru: "Ваша заявка получена", hy: "Ձեր հայտը ստացվել է" },
    text: {
      en: "It is being passed to the clinicians on duty.",
      ru: "Она передаётся дежурным медработникам.",
      hy: "Այն փոխանցվում է հերթապահ բուժաշխատողներին։",
    },
  },
  waiting: {
    title: { en: "With the clinic team", ru: "У медицинской команды", hy: "Բժշկական թիմի մոտ է" },
    text: {
      en: "The clinicians on duty have your request. It is waiting for one of them to pick it up.",
      ru: "Заявка у дежурных медработников и ждёт, когда один из них возьмёт её в работу.",
      hy: "Հայտը հերթապահ բուժաշխատողների մոտ է և սպասում է, որ նրանցից մեկը վերցնի այն։",
    },
  },
  handled: {
    title: { en: "A clinician has picked up your request", ru: "Медработник взял вашу заявку в работу", hy: "Բուժաշխատողը վերցրել է ձեր հայտը" },
    text: {
      en: "Keep your phone nearby. Shtap does not show what happens next.",
      ru: "Держите телефон рядом. Дальнейшие шаги Shtap не показывает.",
      hy: "Հեռախոսը պահեք մոտ։ Հաջորդ քայլերը Shtap-ը չի ցուցադրում։",
    },
  },
  /** The clinician recorded the outcome. The patient never sees the outcome itself, only safety-net advice. */
  closed: {
    title: { en: "Your request has been dealt with", ru: "Ваша заявка обработана", hy: "Ձեր հայտը մշակվել է" },
    text: {
      en: "A clinician has recorded what was done. If you still feel unwell or anything gets worse, contact the clinic again, or call 103 / 112 in an emergency.",
      ru: "Медработник отметил, что было сделано. Если вам всё ещё плохо или стало хуже, снова свяжитесь с клиникой, а в экстренной ситуации звоните 103 / 112.",
      hy: "Բուժաշխատողը նշել է կատարվածը։ Եթե դեռ վատ եք զգում կամ վիճակը վատանում է, կրկին կապվեք կլինիկայի հետ, իսկ շտապ դեպքում զանգահարեք 103 / 112։",
    },
  },
};
