import type { Lang } from "../api/types";

type L3 = Record<Lang, string>;

/** Landing-page copy. The page follows the browser language, like the symptom form. */
export const LANDING = {
  /** The hero headline in two parts; the second is set in the accent colour. Together they read as the form's title. */
  heroA: { en: "Describe the symptoms", ru: "Опишите симптомы", hy: "Նկարագրեք ախտանիշները" },
  heroB: { en: "in your own words", ru: "своими словами", hy: "ձեր բառերով" },
  demoTitle: {
    en: "It reads the way people really write",
    ru: "Понимает, как люди пишут на самом деле",
    hy: "Հասկանում է, թե ինչպես են մարդիկ իրականում գրում",
  },
  demoSub: {
    en: "Armenian, Russian or English, even Armenian in Latin letters. Recognised words are highlighted and negations are crossed out.",
    ru: "По-армянски, по-русски или по-английски, даже армянский латиницей. Распознанные слова выделены, отрицания зачёркнуты.",
    hy: "Հայերեն, ռուսերեն կամ անգլերեն, նույնիսկ հայերեն լատինատառ։ Ճանաչված բառերը նշվում են, ժխտումները՝ ջնջվում։",
  },
  demoHy: { en: "Armenian", ru: "Армянский", hy: "Հայերեն" },
  demoLatin: { en: "Armenian in Latin letters", ru: "Армянский латиницей", hy: "Հայերեն լատինատառ" },
  demoRu: { en: "Russian", ru: "Русский", hy: "Ռուսերեն" },

  howTitle: { en: "How it works", ru: "Как это работает", hy: "Ինչպես է աշխատում" },
  howSub: {
    en: "Three steps, and nothing is booked until you ask.",
    ru: "Три шага, и ничего не бронируется, пока вы не попросите.",
    hy: "Երեք քայլ, և ոչինչ չի ամրագրվում, մինչև չխնդրեք։",
  },
  step1: { en: "Describe it", ru: "Опишите", hy: "Նկարագրեք" },
  step1Text: {
    en: "Type what you feel, the way you would tell a friend. Armenian, Russian or English, even Armenian in Latin letters.",
    ru: "Напишите, что чувствуете, как рассказали бы другу. По-армянски, по-русски или по-английски, даже армянский латиницей.",
    hy: "Գրեք ինչ եք զգում, ինչպես կպատմեիք ընկերոջը։ Հայերեն, ռուսերեն կամ անգլերեն, նույնիսկ հայերեն լատինատառ։",
  },
  step2: { en: "See what we understood", ru: "Посмотрите, что мы поняли", hy: "Տեսեք՝ ինչ հասկացանք" },
  step2Text: {
    en: "The words we recognised are highlighted in your own message, and you get one of five urgency levels with the reasons.",
    ru: "Распознанные слова выделены прямо в вашем тексте, а срочность — один из пяти уровней с объяснением.",
    hy: "Ճանաչված բառերը նշվում են հենց ձեր տեքստում, իսկ շտապությունը հինգ մակարդակներից մեկն է՝ բացատրությամբ։",
  },
  step3: { en: "Get the right help", ru: "Получите нужную помощь", hy: "Ստացեք ճիշտ օգնություն" },
  step3Text: {
    en: "Request an appointment in one step. If it looks urgent, the booking is stopped and the clinicians on duty are alerted at once.",
    ru: "Запишитесь на приём в один шаг. Если ситуация выглядит срочной, запись останавливается и дежурные врачи сразу получают сигнал.",
    hy: "Հերթագրվեք մեկ քայլով։ Եթե վիճակը շտապ է թվում, հերթագրումը կանգնեցվում է, և հերթապահ բժիշկներն անմիջապես ահազանգ են ստանում։",
  },

  scaleTitle: { en: "Five levels of urgency", ru: "Пять уровней срочности", hy: "Շտապության հինգ մակարդակ" },
  scaleSub: {
    en: "Every result says what happens next.",
    ru: "Каждый результат объясняет, что будет дальше.",
    hy: "Յուրաքանչյուր արդյունք ասում է՝ ինչ է լինելու հետո։",
  },

  clinicsEyebrow: { en: "For clinics", ru: "Для клиник", hy: "Կլինիկաների համար" },
  clinicsTitle: {
    en: "Urgent cases never wait in a booking queue.",
    ru: "Срочные случаи не ждут в очереди на запись.",
    hy: "Շտապ դեպքերը չեն սպասում հերթագրման հերթում։",
  },
  f1: { en: "Live alerts", ru: "Сигналы в реальном времени", hy: "Ահազանգեր իրական ժամանակում" },
  f1Text: {
    en: "Urgent requests reach the on-duty dashboard within a second.",
    ru: "Срочные заявки появляются на панели дежурных за секунду.",
    hy: "Շտապ հայտերը մեկ վայրկյանում հայտնվում են հերթապահների վահանակում։",
  },
  f2: { en: "Escalation chain", ru: "Цепочка эскалации", hy: "Էսկալացիայի շղթա" },
  f2Text: {
    en: "Nurse, physician, senior on-call: if nobody answers in time, the alert moves up.",
    ru: "Медсестра, врач, старший дежурный: если никто не ответил вовремя, сигнал идёт выше.",
    hy: "Բուժքույր, բժիշկ, ավագ հերթապահ․ եթե ոչ ոք ժամանակին չի պատասխանում, ահազանգը բարձրանում է։",
  },
  f3: { en: "Coded and explainable", ru: "Кодировано и объяснимо", hy: "Կոդավորված և բացատրելի" },
  f3Text: {
    en: "Findings are coded in SNOMED CT, and every score shows the rules behind it.",
    ru: "Симптомы кодируются в SNOMED CT, и у каждой оценки видны правила.",
    hy: "Ախտանիշները կոդավորվում են SNOMED CT-ով, և յուրաքանչյուր գնահատականի կանոնները տեսանելի են։",
  },
  f4: { en: "Full audit trail", ru: "Полный журнал", hy: "Ամբողջական մատյան" },
  f4Text: {
    en: "Every booking, alert, escalation and acknowledgement is recorded.",
    ru: "Каждая заявка, сигнал, эскалация и подтверждение записываются.",
    hy: "Յուրաքանչյուր հայտ, ահազանգ, էսկալացիա և հաստատում գրանցվում է։",
  },
  staffCta: { en: "Staff sign in", ru: "Вход для персонала", hy: "Մուտք անձնակազմի համար" },
  /** The same link on a phone header, where the full phrase does not fit. Each is a word of the full phrase. */
  staffShort: { en: "Sign in", ru: "Вход", hy: "Մուտք" },

  /** Header links to the landing page's sections, and the form card's title strip. */
  navLevels: { en: "Urgency levels", ru: "Уровни срочности", hy: "Շտապության մակարդակներ" },
  /** Shorter section names for the header, where Armenian and Russian would not fit on a laptop screen;
      the menu and the footer keep the full names. */
  navShortCheck: { en: "Symptom check", ru: "Проверка", hy: "Ստուգում" },
  navShortHow: { en: "How it works", ru: "Как это работает", hy: "Ինչպես է աշխատում" },
  navShortLevels: { en: "Urgency levels", ru: "Уровни", hy: "Մակարդակներ" },
  navShortClinics: { en: "For clinics", ru: "Клиникам", hy: "Կլինիկաներին" },
  cardTitle: { en: "Symptom check", ru: "Проверка симптомов", hy: "Ախտանիշների ստուգում" },
  cardSub: {
    en: "Write in Armenian, Russian or English.",
    ru: "Пишите по-армянски, по-русски или по-английски.",
    hy: "Գրեք հայերեն, ռուսերեն կամ անգլերեն։",
  },

  /** Footer. */
  footerAbout: {
    en: "Shtap reads symptoms in Armenian, Russian and English and moves urgent requests out of the booking queue.",
    ru: "Shtap читает симптомы на армянском, русском и английском и выводит срочные заявки из очереди на запись.",
    hy: "Shtap-ը կարդում է ախտանիշները հայերեն, ռուսերեն և անգլերեն և շտապ հայտերը հանում է հերթագրման հերթից։",
  },
  footerPatients: { en: "For patients", ru: "Пациентам", hy: "Հիվանդների համար" },
  footerEmergency: { en: "Emergency", ru: "Экстренная помощь", hy: "Շտապ օգնություն" },

  /** The red bar on every public page: a lead-in, then the two numbers as call buttons. */
  emergencyLead: {
    en: "Emergency? Don't wait for this check, call now",
    ru: "Экстренная ситуация? Не ждите проверки, звоните сейчас",
    hy: "Շտապ դե՞պք է։ Մի սպասեք ստուգմանը, զանգահարեք հիմա",
  },
  emergencyLeadShort: { en: "Emergency? Call now", ru: "Экстренно? Звоните", hy: "Շտապ դե՞պք է։ Զանգեք" },
  ambulance: { en: "Ambulance", ru: "Скорая помощь", hy: "Շտապօգնություն" },
  rescue: { en: "Emergency services", ru: "Экстренные службы", hy: "Փրկարար ծառայություն" },
  emergencyFree: { en: "Free · 24/7", ru: "Бесплатно · круглосуточно", hy: "Անվճար · շուրջօրյա" },
  /** Accessible name of a call button: {n} is the number, {label} the service. */
  callNumber: { en: "Call {n}, {label}", ru: "Позвонить {n}, {label}", hy: "Զանգահարել {n}, {label}" },
  /** One line for the error page, where the numbers become tap-to-call links. */
  emergencyShort: {
    en: "Emergency? Call {103} or {112}",
    ru: "Экстренно? Звоните {103} или {112}",
    hy: "Շտապ դե՞պք է։ Զանգեք {103} կամ {112}",
  },
  /** Header, menu and footer for visitors (signed-in staff see English). */
  skip: { en: "Skip to main content", ru: "Перейти к основному содержанию", hy: "Անցնել հիմնական բովանդակությանը" },
  home: { en: "Shtap home", ru: "Shtap: на главную", hy: "Shtap․ գլխավոր էջ" },
  sections: { en: "Sections", ru: "Разделы", hy: "Բաժիններ" },
  menu: { en: "Menu", ru: "Меню", hy: "Ընտրացանկ" },
  openMenu: { en: "Open menu", ru: "Открыть меню", hy: "Բացել ընտրացանկը" },
  lightMode: { en: "Light mode", ru: "Светлая тема", hy: "Բաց թեմա" },
  darkMode: { en: "Dark mode", ru: "Тёмная тема", hy: "Մուգ թեմա" },

  /** An address that matches no page. */
  notFound: { en: "Page not found", ru: "Страница не найдена", hy: "Էջը չի գտնվել" },
  notFoundText: { en: "This address does not exist.", ru: "Такого адреса не существует.", hy: "Այս հասցեն գոյություն չունի։" },
  notFoundBack: { en: "Back to the symptom checker", ru: "Вернуться к проверке симптомов", hy: "Վերադառնալ ախտանիշների ստուգմանը" },

  /** A page that crashed (the error boundary). */
  crashTitle: { en: "Something went wrong", ru: "Что-то пошло не так", hy: "Ինչ-որ բան այն չէ" },
  crashText: {
    en: "This page stopped working. Reloading it usually helps.",
    ru: "Страница перестала работать. Обычно помогает перезагрузка.",
    hy: "Էջը դադարեց աշխատել։ Սովորաբար օգնում է վերաբեռնումը։",
  },
  reload: { en: "Reload the page", ru: "Перезагрузить страницу", hy: "Վերաբեռնել էջը" },

  disclaimer: {
    en: "Shtap is a clinical decision-support prototype, not a diagnosis and not a medical device.",
    ru: "Shtap — прототип системы поддержки клинических решений, а не диагноз и не медицинское изделие.",
    hy: "Shtap-ը կլինիկական որոշումների աջակցման նախատիպ է, ոչ թե ախտորոշում կամ բժշկական սարք։",
  },
} satisfies Record<string, L3>;

/** What happens at each urgency level, in the landing page's scale. Titles come from LEVEL_TEXT. */
export const LEVEL_OUTCOME: Record<1 | 2 | 3 | 4 | 5, L3> = {
  1: {
    en: "Call an ambulance now. The booking is stopped and a doctor is alerted.",
    ru: "Немедленно вызовите скорую. Запись остановлена, врач получает сигнал.",
    hy: "Անմիջապես զանգահարեք շտապ օգնություն։ Հերթագրումը կանգնեցվում է, բժիշկը ահազանգ է ստանում։",
  },
  2: {
    en: "The booking is paused and clinic staff are alerted to contact you.",
    ru: "Запись приостановлена, персонал клиники получает сигнал связаться с вами.",
    hy: "Հերթագրումը կասեցվում է, անձնակազմը ահազանգ է ստանում՝ կապվելու ձեզ հետ։",
  },
  3: {
    en: "A same-day request is recorded and staff are notified.",
    ru: "Создаётся заявка на сегодня, персонал уведомлён.",
    hy: "Գրանցվում է նույն օրվա հայտ, անձնակազմը տեղեկացվում է։",
  },
  4: { en: "A standard appointment request.", ru: "Обычная заявка на приём.", hy: "Սովորական հերթագրման հայտ։" },
  5: { en: "Self-care or a routine appointment.", ru: "Самопомощь или плановый приём.", hy: "Ինքնախնամք կամ պլանային ընդունելություն։" },
};
