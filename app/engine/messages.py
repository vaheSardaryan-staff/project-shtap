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
        "en": "Your symptoms need urgent medical attention. The on-duty clinician has been alerted and will contact you within 10 minutes. If you get worse, call {num}.",
        "ru": "Ваши симптомы требуют срочной медицинской помощи. Дежурный врач уведомлён и свяжется с вами в течение 10 минут. При ухудшении звоните {num}.",
        "hy": "Ձեր ախտանիշները պահանջում են շտապ բժշկական օգնություն։ Հերթապահ բժիշկը տեղեկացված է և կկապվի ձեզ հետ 10 րոպեի ընթացքում։ Վիճակի վատացման դեպքում զանգահարեք {num}։",
    },
    3: {
        "en": "You should be seen today. A same-day urgent appointment is being reserved for you.",
        "ru": "Вас необходимо осмотреть сегодня. Для вас резервируется срочный приём в тот же день.",
        "hy": "Ձեզ անհրաժեշտ է այսօր զննվել։ Ձեզ համար ամրագրվում է նույն օրվա հրատապ ընդունելություն։",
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
