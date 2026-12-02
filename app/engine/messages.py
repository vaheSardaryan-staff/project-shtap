"""Localised patient-facing messages (en / ru / hy)."""
from __future__ import annotations

from typing import Dict

LEVEL_LABELS: Dict[int, Dict[str, str]] = {
    1: {"en": "Immediate", "ru": "Немедленно", "hy": "Անհապաղ"},
    2: {"en": "Emergent", "ru": "Экстренно", "hy": "Շտապ"},
    3: {"en": "Urgent", "ru": "Срочно", "hy": "Հրատապ"},
    4: {"en": "Standard", "ru": "Стандартно", "hy": "Ստանդարտ"},
    5: {"en": "Non-urgent", "ru": "Не срочно", "hy": "Ոչ շտապ"},
}

RECOMMENDATIONS: Dict[int, Dict[str, str]] = {
    1: {
        "en": "Possible life-threatening emergency. Call an ambulance now ({num}). Do not wait for an appointment.",
        "ru": "Возможна угрожающая жизни ситуация. Немедленно вызовите скорую помощь ({num}). Не ждите записи на приём.",
        "hy": "Հնարավոր է կյանքին սպառնացող վիճակ։ Անմիջապես զանգահարեք շտապ օգնություն ({num})։ Մի սպասեք հերթագրմանը։",
    },
    2: {
        "en": "Your symptoms need urgent medical attention. Do not wait for a routine appointment: contact a doctor now. If you get worse, call {num}.",
        "ru": "Ваши симптомы требуют срочной медицинской помощи. Не ждите плановой записи: обратитесь к врачу сейчас. При ухудшении звоните {num}.",
        "hy": "Ձեր ախտանիշները պահանջում են շտապ բժշկական օգնություն։ Մի սպասեք պլանային հերթագրմանը․ դիմեք բժշկի հենց հիմա։ Վիճակի վատացման դեպքում զանգահարեք {num}։",
    },
    3: {
        "en": "You should be seen by a doctor today. If you get worse, call {num}.",
        "ru": "Вас должен осмотреть врач сегодня. При ухудшении звоните {num}.",
        "hy": "Ձեզ անհրաժեշտ է այսօր զննվել բժշկի մոտ։ Վիճակի վատացման դեպքում զանգահարեք {num}։",
    },
    4: {
        "en": "A standard appointment is appropriate. Seek help sooner if your symptoms get worse.",
        "ru": "Подходит обычная запись на приём. Обратитесь раньше, если симптомы усилятся.",
        "hy": "Համապատասխանում է սովորական ընդունելությունը։ Ախտանիշների վատացման դեպքում դիմեք ավելի շուտ։",
    },
    5: {
        "en": "Non-urgent. Self-care or a routine / telemedicine appointment is appropriate.",
        "ru": "Не срочно. Подойдёт самопомощь или плановая / телемедицинская консультация.",
        "hy": "Ոչ շտապ։ Հարմար է ինքնախնամքը կամ պլանային / հեռաբժշկական խորհրդատվությունը։",
    },
}

# A booked request held for review (BookingService): here a nurse really will look at it.
HUMAN_REVIEW: Dict[str, str] = {
    "en": "We could not interpret your description with confidence; a triage nurse will review your request.",
    "ru": "Мы не смогли уверенно интерпретировать ваше описание — ваш запрос проверит медсестра.",
    "hy": "Մենք չկարողացանք վստահորեն մեկնաբանել ձեր նկարագրությունը․ ձեր հայտը կվերանայի բուժքույրը։",
}

# Appended to the advice of an assessment that needs human review. Neutral on purpose: a triage check on
# its own sends nothing to staff, so it must not promise that a nurse will review anything.
REVIEW_NOTE: Dict[str, str] = {
    "en": "Part of the description could not be interpreted with confidence, so this result should be confirmed by a nurse.",
    "ru": "Часть описания не удалось уверенно распознать, поэтому этот результат должна подтвердить медсестра.",
    "hy": "Նկարագրության մի մասը հնարավոր չեղավ վստահորեն մեկնաբանել, ուստի այս արդյունքը պետք է հաստատի բուժքույրը։",
}
# Held only because the patient details contradict each other (e.g. male and a recent birth).
CONFLICT_NOTE: Dict[str, str] = {
    "en": "Some of the patient details contradict each other, so this result should be confirmed by a nurse.",
    "ru": "Некоторые данные пациента противоречат друг другу, поэтому этот результат должна подтвердить медсестра.",
    "hy": "Պացիենտի որոշ տվյալներ հակասում են միմյանց, ուստի այս արդյունքը պետք է հաստատի բուժքույրը։",
}

# No current symptom recognised: the score is only its floor, so no level-based advice is given at all
# ("Non-urgent, self-care is appropriate" would be a verdict about text that was not understood).
NOT_UNDERSTOOD: Dict[str, str] = {
    "en": "No current symptoms were recognised in this description, so its urgency could not be assessed. "
          "Describe what you feel in a sentence or two: for example where it hurts, since when, and whether you "
          "have a fever or trouble breathing. If you feel very unwell, call {num}.",
    "ru": "В этом описании не удалось распознать текущие симптомы, поэтому срочность не оценена. "
          "Опишите своё состояние одним-двумя предложениями: например, где болит, с какого времени, есть ли "
          "температура или трудности с дыханием. Если вам очень плохо, звоните {num}.",
    "hy": "Այս նկարագրության մեջ ընթացիկ ախտանիշներ չճանաչվեցին, ուստի շտապությունը չի գնահատվել։ "
          "Նկարագրեք ձեր վիճակը մեկ-երկու նախադասությամբ՝ օրինակ՝ որտեղ է ցավում, երբվանից, կա՞ ջերմություն "
          "կամ շնչառության դժվարություն։ Եթե ձեզ շատ վատ եք զգում, զանգահարեք {num}։",
}

DISCLAIMER = (
    "Clinical decision-support prototype. Not a medical device and not a substitute for "
    "professional judgement; outputs must be reviewed by qualified staff."
)


def localized(table: Dict[str, str], lang: str) -> str:
    return table.get(lang) or table["en"]
