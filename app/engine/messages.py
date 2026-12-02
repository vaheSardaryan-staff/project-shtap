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

HUMAN_REVIEW: Dict[str, str] = {
    "en": "We could not confidently interpret every symptom; a triage nurse will review your request.",
    "ru": "Мы не смогли уверенно распознать все симптомы — ваш запрос проверит медсестра.",
    "hy": "Մենք չկարողացանք վստահորեն մեկնաբանել բոլոր ախտանիշները․ ձեր հայտը կվերանայի բուժքույրը։",
}

DISCLAIMER = (
    "Clinical decision-support prototype. Not a medical device and not a substitute for "
    "professional judgement; outputs must be reviewed by qualified staff."
)


def localized(table: Dict[str, str], lang: str) -> str:
    return table.get(lang) or table["en"]
