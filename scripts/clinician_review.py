"""Independent clinician review: blind rating sheets for physicians, then scoring of their ratings.

    python -m scripts.clinician_review sheets                                  # writes docs/clinician-review/
    python -m scripts.clinician_review score ratings-rater1.csv --lang hy
    python -m scripts.clinician_review score ratings-rater1.csv ratings-rater2.csv --lang ru

Part A: the held-out vignettes (tests/data/heldout_cases.yaml) are rated P1–P5 blind, under neutral codes
C01–C25 in a fixed shuffled order. Scenario ids (which name the diagnosis), the authors' levels and Shtap's
output never appear on a sheet.
Part B: every red-flag rule in app/knowledge/data/inference_rules.yaml, read when the sheets are generated,
with the minimum level it forces, to agree with or change.

The code → scenario key is a seeded shuffle of the sorted scenario ids, so scoring derives it again. It is
also written to key.json for transparency; key.json is never sent to a rater.
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
import random
import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import Settings  # noqa: E402
from app.domain.triage import PatientInfo, TriageInput  # noqa: E402
from app.engine.triage_service import TriageService  # noqa: E402
from app.knowledge import get_knowledge_base  # noqa: E402

HELDOUT = ROOT / "tests" / "data" / "heldout_cases.yaml"
RULES = ROOT / "app" / "knowledge" / "data" / "inference_rules.yaml"
KIT_DIR = ROOT / "docs" / "clinician-review"
LANGS = ("en", "ru", "hy")
LEVELS = (1, 2, 3, 4, 5)
SEED = 2026
BOOTSTRAP_ROUNDS = 2000
MIN_N_FOR_CI = 10
# The waiting times written on the sheets. load_rules() fails if the app's levels no longer match them.
LEVEL_WAIT_MINUTES = {1: 0, 2: 10, 3: 60, 4: 240, 5: 1440}


class KitError(ValueError):
    """The data files do not match what the sheets say."""


class RatingsError(ValueError):
    """A ratings file that cannot be scored; the message says what to fix."""


# --------------------------------------------------------------------------- inputs
@dataclass(frozen=True)
class Scenario:
    id: str
    level: int
    texts: Mapping[str, str]


@dataclass(frozen=True)
class Heldout:
    version: str
    scenarios: Tuple[Scenario, ...]

    @property
    def by_id(self) -> Dict[str, Scenario]:
        return {s.id: s for s in self.scenarios}


@dataclass(frozen=True)
class RedFlagRule:
    id: str
    title: str
    floor: Optional[int]
    rationale: str


@dataclass(frozen=True)
class RuleTable:
    version: str
    red_flags: Tuple[RedFlagRule, ...]


def load_heldout(path: Path = HELDOUT) -> Heldout:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    scenarios = tuple(Scenario(str(sc["id"]), int(sc["level"]), {lang: str(sc["texts"][lang]) for lang in LANGS})
                      for sc in data["scenarios"])
    return Heldout(str(data["version"]), scenarios)


def load_rules(path: Path = RULES) -> RuleTable:
    """The red-flag rules in file order. Read at run time: the rule table changes between releases."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    waits = {int(lv["level"]): int(lv["max_wait_minutes"]) for lv in data["levels"]}
    if waits != LEVEL_WAIT_MINUTES:
        raise KitError(f"{path.name} now gives the waiting times {waits}, but the sheets say "
                       f"{LEVEL_WAIT_MINUTES}: update LEVEL_WAIT_MINUTES and the level texts in {Path(__file__).name}")
    flags = tuple(RedFlagRule(str(r["id"]), str(r["title"]), (r.get("then") or {}).get("floor"),
                              str(r.get("rationale", "")).strip())
                  for r in data["rules"] if r.get("category") == "red_flag")
    return RuleTable(str(data["version"]), flags)


def make_key(ids: Iterable[str], seed: int = SEED) -> Dict[str, str]:
    """Neutral code → scenario id, in sheet order: a seeded shuffle of the sorted ids."""
    order = sorted(ids)
    random.Random(seed).shuffle(order)
    return {f"C{i:02d}": sid for i, sid in enumerate(order, 1)}


# --------------------------------------------------------------------------- sheet texts
@dataclass(frozen=True)
class SheetText:
    language_name: str
    quote: Tuple[str, str]
    title: str
    subtitle: str
    intro: str
    fields: Tuple[str, str, str, str, str]          # name, specialty, years of practice, date, language rated
    levels_heading: str
    levels_columns: Tuple[str, str, str, str]
    levels: Mapping[int, Tuple[str, str, str]]      # level → (name, seen within, description)
    part_a: str                                     # {n} = number of messages
    part_a_items: Tuple[str, ...]
    case_columns: Tuple[str, str, str, str]
    part_b: str
    part_b_items: Tuple[str, ...]
    rule_columns: Tuple[str, str, str, str, str]
    rules_version: str                              # {v} = rule table version
    missing: str
    thanks: str


TEXT: Dict[str, SheetText] = {
    "en": SheetText(
        language_name="English",
        quote=("“", "”"),
        title="Shtap: independent clinician review",
        subtitle="Rating sheet · English",
        intro="Thank you for helping us. Shtap is a student research prototype: when a patient books at a clinic "
              "online and describes their symptoms, it suggests how urgently they should be seen. We will compare "
              "your independent ratings with the levels we assigned and with the software's output. It takes "
              "about 40 minutes in total.",
        fields=("Name", "Specialty", "Years of practice", "Date", "Language rated"),
        levels_heading="Urgency levels",
        levels_columns=("Level", "Name", "Seen", "Description"),
        levels={
            1: ("Emergency", "immediately", "Immediate threat to life; needs emergency care right now."),
            2: ("Very urgent", "within 10 minutes",
                "Could quickly become life-threatening; needs a clinician within minutes."),
            3: ("Urgent", "within 1 hour", "Needs assessment within the hour; no immediate threat to life."),
            4: ("Standard", "within 4 hours", "Should be seen today; can safely wait a few hours."),
            5: ("Non-urgent", "within 24 hours", "Not urgent; a routine appointment is appropriate."),
        },
        part_a="Part A. Rate {n} messages (about 20 minutes)",
        part_a_items=(
            "Each message below was typed by a patient into a clinic's online booking form.",
            "Rate how urgently a clinician should see this patient, as you would at triage, and mark one level "
            "from P1 to P5.",
            "Rate from the text alone. Nothing else is known about the patient (age, sex, vital signs) unless "
            "the message says so.",
            "You do not see the authors' or the software's answers.",
            "There are no trick questions. Use your clinical judgement; if you are unsure, mark the level you "
            "would act on and add a comment. Comments are optional.",
            "Please finish Part A before moving on to Part B, and do not change your Part A answers afterwards.",
        ),
        case_columns=("Code", "Patient's message", "Level", "Comment"),
        part_b="Part B. Review the emergency rules (about 15 minutes)",
        part_b_items=(
            "When the software recognises certain symptoms, these rules set a minimum urgency level, whatever "
            "else the message says. The rules can only make a case more urgent, never less.",
            "A minimum of P2 means the case is always P2 or P1, never P3–P5.",
            "For each rule, tick “Agree” if the minimum level is right; if not, write the level you would "
            "set. A short comment is welcome, especially if a rule seems too broad or too narrow.",
            "Rule names and reasons are in English, exactly as they appear in the software.",
        ),
        rule_columns=("Rule and reason", "Minimum level", "Agree", "Change to", "Comment"),
        rules_version="Rules version {v}",
        missing="Which emergencies are missing from this list?",
        thanks="Thank you. Please return the completed sheet to the authors. We will publish your name only with "
               "your permission.",
    ),
    "ru": SheetText(
        language_name="русский",
        quote=("«", "»"),
        title="Shtap: независимая оценка врачом",
        subtitle="Лист оценки · русский язык",
        intro="Благодарим Вас за помощь. Shtap — студенческий исследовательский прототип. Когда пациент "
              "записывается в клинику онлайн и описывает свои жалобы, программа предлагает, насколько срочно его "
              "нужно осмотреть. Мы сравним Ваши независимые оценки с уровнями, которые присвоили мы, и с ответами "
              "программы. Всё займёт около 40 минут.",
        fields=("Ф. И. О.", "Специальность", "Стаж работы (лет)", "Дата", "Язык оценки"),
        levels_heading="Уровни срочности",
        levels_columns=("Уровень", "Название", "Осмотр", "Описание"),
        levels={
            1: ("Неотложно", "немедленно", "Непосредственная угроза жизни; нужна экстренная помощь прямо сейчас."),
            2: ("Очень срочно", "в течение 10 минут",
                "Состояние может быстро стать угрожающим жизни; нужен осмотр врача в течение нескольких минут."),
            3: ("Срочно", "в течение 1 часа", "Нужен осмотр в течение часа; непосредственной угрозы жизни нет."),
            4: ("Стандартно", "в течение 4 часов", "Нужен осмотр сегодня; можно безопасно подождать несколько часов."),
            5: ("Не срочно", "в течение 24 часов", "Срочности нет; подходит плановый приём."),
        },
        part_a="Часть А. Оцените {n} сообщений (около 20 минут)",
        part_a_items=(
            "Каждое сообщение ниже пациент написал в форме онлайн-записи на приём в клинику.",
            "Оцените, насколько срочно врач должен осмотреть этого пациента, как при медицинской сортировке "
            "(триаже), и отметьте один уровень от P1 до P5.",
            "Оценивайте только по тексту. Больше о пациенте ничего не известно (возраст, пол, показатели "
            "жизненно важных функций), если это не сказано в сообщении.",
            "Ответы авторов и программы Вам не показаны.",
            "Вопросов с подвохом нет. Опирайтесь на своё клиническое суждение; если сомневаетесь, отметьте "
            "уровень, в соответствии с которым Вы бы действовали, и оставьте комментарий. Комментарии "
            "необязательны.",
            "Пожалуйста, закончите часть А, прежде чем переходить к части Б, и после этого не меняйте ответы "
            "в части А.",
        ),
        case_columns=("Код", "Сообщение пациента", "Уровень", "Комментарий"),
        part_b="Часть Б. Проверьте правила для неотложных состояний (около 15 минут)",
        part_b_items=(
            "Когда программа распознаёт определённые симптомы, эти правила устанавливают минимальный уровень "
            "срочности независимо от остального текста сообщения. Правила могут только повысить срочность, но "
            "никогда её не понижают.",
            "Если минимальный уровень P2, случай всегда получает P2 или P1, но никогда P3–P5.",
            "Для каждого правила отметьте «Верно», если минимальный уровень правильный; если нет, укажите "
            "уровень, который установили бы Вы. Будем благодарны за короткий комментарий, особенно если правило "
            "кажется Вам слишком широким или слишком узким.",
            "Названия правил и обоснования приведены на английском языке — так, как они записаны в программе.",
        ),
        rule_columns=("Правило и обоснование", "Минимальный уровень", "Верно", "Изменить на", "Комментарий"),
        rules_version="Версия правил: {v}",
        missing="Каких неотложных состояний не хватает в этом списке?",
        thanks="Спасибо! Пожалуйста, верните заполненный лист авторам. Ваше имя будет опубликовано только "
               "с Вашего согласия.",
    ),
    "hy": SheetText(
        language_name="հայերեն",
        quote=("«", "»"),
        title="Shtap․ բժշկի անկախ գնահատում",
        subtitle="Գնահատման թերթիկ · հայերեն",
        intro="Շնորհակալություն Ձեր օգնության համար։ Shtap-ն ուսանողական հետազոտական նախատիպ է․ երբ պացիենտն "
              "առցանց հերթագրվում է կլինիկայում և նկարագրում իր գանգատները, ծրագիրն առաջարկում է, թե որքան "
              "շտապ պետք է նրան զննել։ Ձեր անկախ գնահատականները կհամեմատենք մեր նշած մակարդակների և ծրագրի "
              "պատասխանների հետ։ Ընդհանուր առմամբ այն կտևի մոտ 40 րոպե։",
        fields=("Անուն, ազգանուն", "Մասնագիտացում", "Աշխատանքային փորձ (տարի)", "Ամսաթիվ", "Գնահատման լեզու"),
        levels_heading="Շտապության մակարդակներ",
        levels_columns=("Մակարդակ", "Անվանում", "Զննում", "Նկարագրություն"),
        levels={
            1: ("Շտապ վիճակ", "անհապաղ", "Կյանքին անմիջական վտանգ է սպառնում․ շտապ օգնություն է պետք հենց հիմա։"),
            2: ("Շատ շտապ", "10 րոպեի ընթացքում",
                "Վիճակը կարող է արագ դառնալ կյանքին վտանգավոր․ բժիշկը պետք է զննի մի քանի րոպեի ընթացքում։"),
            3: ("Հրատապ", "1 ժամվա ընթացքում", "Զննում է պետք մեկ ժամվա ընթացքում․ կյանքին անմիջական վտանգ չկա։"),
            4: ("Ստանդարտ", "4 ժամվա ընթացքում", "Պետք է զննել այսօր․ կարելի է անվտանգ սպասել մի քանի ժամ։"),
            5: ("Ոչ շտապ", "24 ժամվա ընթացքում", "Շտապություն չկա․ բավական է պլանային ընդունելությունը։"),
        },
        part_a="Ա մաս․ գնահատեք {n} հաղորդագրություն (մոտ 20 րոպե)",
        part_a_items=(
            "Ստորև բերված յուրաքանչյուր հաղորդագրություն պացիենտը գրել է կլինիկայի առցանց հերթագրման ձևում։",
            "Գնահատեք, թե որքան շտապ պետք է բժիշկը զննի այս պացիենտին, ինչպես տրիաժի ժամանակ, և նշեք մեկ "
            "մակարդակ՝ P1-ից մինչև P5։",
            "Գնահատեք միայն տեքստի հիման վրա։ Պացիենտի մասին այլ տվյալներ (տարիք, սեռ, կենսական ցուցանիշներ) "
            "հայտնի չեն, եթե դրանք նշված չեն հաղորդագրության մեջ։",
            "Հեղինակների և ծրագրի պատասխանները Ձեզ ցույց չեն տրվում։",
            "Թակարդով հարցեր չկան։ Հենվեք Ձեր կլինիկական դատողության վրա․ եթե կասկածում եք, նշեք այն "
            "մակարդակը, որի համաձայն կգործեիք, և թողեք մեկնաբանություն։ Մեկնաբանությունները պարտադիր չեն։",
            "Խնդրում ենք ավարտել Ա մասը՝ նախքան Բ մասին անցնելը, և դրանից հետո չփոխել Ա մասի պատասխանները։",
        ),
        case_columns=("Կոդ", "Պացիենտի հաղորդագրությունը", "Մակարդակ", "Մեկնաբանություն"),
        part_b="Բ մաս․ ստուգեք շտապ վիճակների կանոնները (մոտ 15 րոպե)",
        part_b_items=(
            "Երբ ծրագիրը ճանաչում է որոշակի ախտանիշներ, այս կանոնները սահմանում են շտապության նվազագույն "
            "մակարդակ՝ անկախ հաղորդագրության մնացած բովանդակությունից։ Կանոնները կարող են միայն բարձրացնել "
            "շտապությունը և երբեք չեն իջեցնում այն։",
            "Եթե նվազագույն մակարդակը P2 է, դեպքը միշտ ստանում է P2 կամ P1, երբեք՝ P3–P5։",
            "Յուրաքանչյուր կանոնի համար նշեք «Համաձայն եմ», եթե նվազագույն մակարդակը ճիշտ է, իսկ եթե ոչ՝ "
            "գրեք այն մակարդակը, որը կսահմանեիք Դուք։ Կարճ մեկնաբանությունը ողջունելի է, հատկապես եթե կանոնը "
            "չափազանց լայն է կամ չափազանց նեղ։",
            "Կանոնների անվանումներն ու հիմնավորումները տրված են անգլերենով՝ այնպես, ինչպես գրված են ծրագրում։",
        ),
        rule_columns=("Կանոն և հիմնավորում", "Նվազագույն մակարդակ", "Համաձայն եմ", "Փոխել", "Մեկնաբանություն"),
        rules_version="Կանոնների տարբերակ՝ {v}",
        missing="Ի՞նչ շտապ վիճակներ են բացակայում այս ցանկից։",
        thanks="Շնորհակալություն։ Խնդրում ենք լրացված թերթիկը վերադարձնել հեղինակներին։ Ձեր անունը "
               "կհրապարակենք միայն Ձեր համաձայնությամբ։",
    ),
}

CSS = """
@page { size: A4; margin: 14mm 12mm 14mm; }
* { box-sizing: border-box; }
html { color-scheme: light; }
body { margin: 0 auto; max-width: 186mm; padding: 10mm 0; background: #fff; color: #111;
       font: 10pt/1.4 "Noto Sans", "Noto Sans Armenian", "Segoe UI", Arial, "Helvetica Neue", sans-serif; }
h1 { font-size: 16pt; margin: 0; }
h2 { font-size: 12.5pt; margin: 6mm 0 2mm; padding-bottom: 1mm; border-bottom: 1.5pt solid #111; }
h3 { font-size: 10.5pt; margin: 5mm 0 1mm; }
.subtitle { margin: 0 0 3mm; color: #444; }
p, ul { margin: 0 0 2mm; }
ul { padding-left: 5mm; }
li { margin-bottom: 0.8mm; }
.fields { display: grid; grid-template-columns: 1fr 1fr; gap: 3mm 8mm; margin: 4mm 0; }
.field { display: flex; gap: 2mm; align-items: flex-end; }
.field .label { white-space: nowrap; color: #333; }
.field .value { flex: 1; min-height: 6mm; border-bottom: 0.75pt solid #555; }
table { width: 100%; border-collapse: collapse; margin-top: 2mm; }
th, td { border: 0.75pt solid #777; padding: 1.4mm 1.8mm; vertical-align: top; text-align: left; }
th { font-size: 8.5pt; background: #f1f1f1; }
thead { display: table-header-group; }
tr { break-inside: avoid; page-break-inside: avoid; }
.levels td:first-child, .code, .floor { font-weight: 700; white-space: nowrap; }
.case td { padding-top: 2.2mm; padding-bottom: 2.2mm; }
.boxes { white-space: nowrap; }
.box { display: inline-block; min-width: 6.6mm; margin-right: 0.8mm; padding: 0.3mm 0; text-align: center;
       border: 0.75pt solid #333; border-radius: 1mm; font-size: 8.5pt; }
.tick { display: inline-block; width: 4.5mm; height: 4.5mm; border: 0.75pt solid #333; }
.floor, .agree { text-align: center; }
.change { white-space: nowrap; }
.rule-title { font-weight: 700; }
.rule-reason { font-size: 8.5pt; color: #333; }
.rule-id { font: 7pt ui-monospace, Menlo, Consolas, monospace; color: #666; }
.part-b { break-before: page; page-break-before: always; }
.version { font-size: 8.5pt; color: #555; }
.line { height: 8mm; border-bottom: 0.75pt solid #777; }
.thanks { margin-top: 6mm; }
@media print { body { max-width: none; padding: 0; } th { background: none; } }
"""


def _boxes() -> str:
    return "".join(f'<span class="box">P{n}</span>' for n in LEVELS)


def render_sheet(lang: str, heldout: Heldout, key: Mapping[str, str], rules: RuleTable) -> str:
    """One self-contained printable page: no scripts, fonts, images or links."""
    t, e = TEXT[lang], html.escape
    by_id = heldout.by_id
    open_q, close_q = t.quote
    out = [
        "<!doctype html>", f'<html lang="{lang}">', "<head>", '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{e(t.title)} · {e(t.language_name)}</title>", f"<style>{CSS}</style>", "</head>", "<body>",
        f"<h1>{e(t.title)}</h1>", f'<p class="subtitle">{e(t.subtitle)}</p>', f"<p>{e(t.intro)}</p>",
        '<div class="fields">',
    ]
    for i, label in enumerate(t.fields):
        value = e(t.language_name) if i == len(t.fields) - 1 else ""
        out.append(f'<div class="field"><span class="label">{e(label)}</span><span class="value">{value}</span></div>')
    out += ["</div>", f"<h2>{e(t.levels_heading)}</h2>", '<table class="levels">',
            '<colgroup><col style="width:11%"><col style="width:17%"><col style="width:21%"><col></colgroup>',
            "<thead><tr>" + "".join(f"<th>{e(c)}</th>" for c in t.levels_columns) + "</tr></thead><tbody>"]
    for n in LEVELS:
        name, seen, description = t.levels[n]
        out.append(f"<tr><td>P{n}</td><td>{e(name)}</td><td>{e(seen)}</td><td>{e(description)}</td></tr>")
    out += ["</tbody></table>", f"<h2>{e(t.part_a.format(n=len(key)))}</h2>", "<ul>"]
    out += [f"<li>{e(item)}</li>" for item in t.part_a_items]
    out += ["</ul>", '<table class="cases">',
            '<colgroup><col style="width:7%"><col style="width:43%"><col style="width:24%"><col></colgroup>',
            "<thead><tr>" + "".join(f"<th>{e(c)}</th>" for c in t.case_columns) + "</tr></thead><tbody>"]
    for code, sid in key.items():
        text = e(open_q + by_id[sid].texts[lang] + close_q)
        out.append(f'<tr class="case" id="{code}"><td class="code">{code}</td><td class="message">{text}</td>'
                   f'<td class="boxes">{_boxes()}</td><td class="comment"></td></tr>')
    out += ["</tbody></table>", '<section class="part-b">', f"<h2>{e(t.part_b)}</h2>", "<ul>"]
    out += [f"<li>{e(item)}</li>" for item in t.part_b_items]
    out += ["</ul>", f'<p class="version">{e(t.rules_version.format(v=rules.version))}</p>', '<table class="rules">',
            '<colgroup><col style="width:47%"><col style="width:11%"><col style="width:10%"><col style="width:11%">'
            "<col></colgroup>",
            "<thead><tr>" + "".join(f"<th>{e(c)}</th>" for c in t.rule_columns) + "</tr></thead><tbody>"]
    for rule in rules.red_flags:
        floor = f"P{rule.floor}" if rule.floor else "—"
        out.append(f'<tr class="rule"><td><div class="rule-title" lang="en">{e(rule.title)}</div>'
                   f'<div class="rule-reason" lang="en">{e(rule.rationale)}</div>'
                   f'<div class="rule-id">{e(rule.id)}</div></td><td class="floor">{floor}</td>'
                   '<td class="agree"><span class="tick"></span></td><td class="change">P ___</td>'
                   '<td class="comment"></td></tr>')
    out += ["</tbody></table>", f"<h3>{e(t.missing)}</h3>"]
    out += ['<div class="line"></div>'] * 4
    out += [f'<p class="thanks">{e(t.thanks)}</p>', "</section>", "</body>", "</html>", ""]
    return "\n".join(out)


def _write_csv(path: Path, header: Sequence[str], rows: Iterable[Sequence[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def write_kit(out_dir: Path = KIT_DIR, heldout_path: Path = HELDOUT, rules_path: Path = RULES) -> List[Path]:
    heldout, rules = load_heldout(heldout_path), load_rules(rules_path)
    key = make_key(s.id for s in heldout.scenarios)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for lang in LANGS:
        path = out_dir / f"rating-sheet-{lang}.html"
        path.write_text(render_sheet(lang, heldout, key, rules), encoding="utf-8")
        written.append(path)
    _write_csv(out_dir / "ratings-template.csv", ("code", "level", "comment"), ((c, "", "") for c in key))
    _write_csv(out_dir / "rules-template.csv", ("rule_id", "agree", "suggested_floor", "comment"),
               ((r.id, "", "", "") for r in rules.red_flags))
    key_doc = {"note": "Neutral case code on the rating sheets -> held-out scenario id. Derived by "
                       "scripts/clinician_review.py (seeded shuffle of the sorted ids). Never send this to a rater.",
               "seed": SEED, "heldout_version": heldout.version, "codes": key}
    (out_dir / "key.json").write_text(json.dumps(key_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    written += [out_dir / n for n in ("ratings-template.csv", "rules-template.csv", "key.json")]
    return written


def load_key(kit_dir: Path, heldout: Heldout) -> Dict[str, str]:
    """The derived key, checked against the key.json written with the sheets (if there is one)."""
    derived = make_key(s.id for s in heldout.scenarios)
    stored_path = kit_dir / "key.json"
    if stored_path.exists():
        stored = json.loads(stored_path.read_text(encoding="utf-8")).get("codes")
        if stored != derived:
            raise RatingsError(f"{stored_path} does not match the key derived from {HELDOUT.name}: the sheets were "
                               "made from other data, so codes cannot be mapped back safely")
    return derived


# --------------------------------------------------------------------------- statistics
def weighted_kappa(pairs: Sequence[Tuple[int, int]], k: int = 5) -> float:
    """Cohen's kappa with linear weights, |i - j| / (k - 1).

    Same formula as scripts.evaluate.weighted_kappa, which takes engine Outcome objects instead of pairs.
    """
    n = len(pairs)
    obs = [[0.0] * k for _ in range(k)]
    for a, b in pairs:
        obs[a - 1][b - 1] += 1
    row = [sum(r) for r in obs]
    col = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    w = [[abs(i - j) / (k - 1) for j in range(k)] for i in range(k)]
    observed = sum(w[i][j] * obs[i][j] for i in range(k) for j in range(k)) / n
    expected = sum(w[i][j] * row[i] * col[j] for i in range(k) for j in range(k)) / (n * n)
    return 1 - observed / expected if expected else 1.0


def bootstrap_ci(pairs: Sequence[Tuple[int, int]], rounds: int = BOOTSTRAP_ROUNDS,
                 seed: int = SEED) -> Optional[Tuple[float, float]]:
    """95% percentile CI of the weighted kappa, resampling vignettes; None below MIN_N_FOR_CI vignettes."""
    if len(pairs) < MIN_N_FOR_CI:
        return None
    rng = random.Random(seed)
    values = sorted(weighted_kappa(rng.choices(pairs, k=len(pairs))) for _ in range(rounds))
    return values[int(0.025 * rounds)], values[int(0.975 * rounds) - 1]


@dataclass(frozen=True)
class Agreement:
    n: int
    exact: int
    kappa: float
    ci: Optional[Tuple[float, float]]

    @property
    def exact_rate(self) -> float:
        return self.exact / self.n


def agreement(a: Mapping[str, int], b: Mapping[str, int]) -> Agreement:
    common = sorted(set(a) & set(b))
    if not common:
        raise RatingsError("no case was rated in both files")
    pairs = [(a[c], b[c]) for c in common]
    return Agreement(len(pairs), sum(x == y for x, y in pairs), weighted_kappa(pairs), bootstrap_ci(pairs))


# --------------------------------------------------------------------------- scoring
@dataclass(frozen=True)
class Rating:
    level: Optional[int]
    comment: str


_LEVEL = re.compile(r"^[Pp]?\s*(\d+)$")


def read_ratings(path: Path, codes: Sequence[str]) -> Dict[str, Rating]:
    """code → rating. Every code needs a row; an empty level means the case was not rated."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise RatingsError(f"{path}: file not found") from None
    except UnicodeDecodeError:
        raise RatingsError(f"{path}: not UTF-8 text; save it as 'CSV UTF-8'") from None
    first = text.splitlines()[0] if text.strip() else ""
    reader = csv.DictReader(io.StringIO(text), delimiter=";" if first.count(";") > first.count(",") else ",")
    columns = {(name or "").strip().lower(): name for name in reader.fieldnames or ()}
    if "code" not in columns or "level" not in columns:
        raise RatingsError(f"{path}: the first line must be the header code,level,comment (found {first!r})")

    def cell(row: Dict[str, Optional[str]], column: str) -> str:
        return (row.get(columns[column]) or "").strip() if column in columns else ""

    known, span = set(codes), f"{codes[0]}–{codes[-1]}"
    ratings: Dict[str, Rating] = {}
    errors: List[str] = []
    for line, row in enumerate(reader, start=2):
        code, raw, comment = cell(row, "code").upper(), cell(row, "level"), cell(row, "comment")
        if not (code or raw or comment):
            continue
        if code not in known:
            errors.append(f"line {line}: unknown code {code!r} (the codes are {span})")
            continue
        if code in ratings:
            errors.append(f"line {line}: {code} appears more than once")
            continue
        level = None
        if raw:
            m = _LEVEL.match(raw)
            if m and int(m.group(1)) in LEVELS:
                level = int(m.group(1))
            else:
                errors.append(f"line {line}: {code} has level {raw!r}; use 1–5 (or P1–P5), or leave it empty")
        ratings[code] = Rating(level, comment)
    missing = [c for c in codes if c not in ratings]
    if missing:
        errors.append(f"missing codes: {', '.join(missing)} (keep every row; leave the level empty if the case "
                      "was not rated)")
    if not errors and all(r.level is None for r in ratings.values()):
        errors.append("no levels entered")
    if errors:
        raise RatingsError(f"{path}:\n  " + "\n  ".join(errors))
    return ratings


@dataclass(frozen=True)
class RaterResult:
    name: str
    path: Path
    ratings: Dict[str, Rating]
    vs_authors: Agreement
    vs_shtap: Agreement
    under_triage: List[str]          # codes where Shtap is less urgent than this physician
    far_from_authors: List[str]      # codes where this physician and the authors are ≥ 2 levels apart

    @property
    def levels(self) -> Dict[str, int]:
        return {c: r.level for c, r in self.ratings.items() if r.level is not None}


@dataclass(frozen=True)
class ScoreResult:
    lang: str
    heldout: Heldout
    key: Dict[str, str]
    authors: Dict[str, int]
    shtap: Dict[str, int]
    engine: str
    raters: List[RaterResult]
    authors_vs_shtap: Agreement
    inter_rater: Optional[Agreement]


def current_shtap() -> Tuple[Callable[[str], int], str]:
    """Shtap's current engine, configured as scripts/evaluate.py runs it, and a line describing it."""
    kb = get_knowledge_base()
    svc = TriageService(kb, Settings(env="test"))

    def level(text: str) -> int:
        return svc.assess(TriageInput(text=text, patient=PatientInfo())).priority.level

    versions = ", ".join(f"{k} `{v}`" for k, v in kb.versions.items())
    return level, f"{versions}, semantic backend `{svc.semantic_backend}`"


def _rater_names(paths: Sequence[Path]) -> List[str]:
    names = [p.stem.removeprefix("ratings-") or p.stem for p in paths]
    return names if len(set(names)) == len(names) else [f"{n} ({i})" for i, n in enumerate(names, 1)]


def score(paths: Sequence[Path], lang: str = "en", kit_dir: Path = KIT_DIR, heldout_path: Path = HELDOUT,
          shtap: Optional[Callable[[str], int]] = None) -> ScoreResult:
    """Score one or two physicians' ratings against the authors' labels and Shtap's current output."""
    if not 1 <= len(paths) <= 2:
        raise RatingsError("give one or two ratings files")
    if lang not in LANGS:
        raise RatingsError(f"unknown language {lang!r}; use one of {', '.join(LANGS)}")
    heldout = load_heldout(heldout_path)
    key = load_key(kit_dir, heldout)
    codes = list(key)
    all_ratings = [read_ratings(p, codes) for p in paths]      # validate every file before running the engine
    by_id = heldout.by_id
    run, engine = (shtap, "supplied by the caller") if shtap else current_shtap()
    authors = {c: by_id[key[c]].level for c in codes}
    shtap_levels = {c: run(by_id[key[c]].texts[lang]) for c in codes}

    raters = []
    for name, path, ratings in zip(_rater_names(paths), paths, all_ratings, strict=True):
        levels = {c: r.level for c, r in ratings.items() if r.level is not None}
        raters.append(RaterResult(
            name, path, ratings, agreement(levels, authors), agreement(levels, shtap_levels),
            under_triage=[c for c in codes if c in levels and shtap_levels[c] > levels[c]],
            far_from_authors=[c for c in codes if c in levels and abs(levels[c] - authors[c]) >= 2]))
    inter = agreement(raters[0].levels, raters[1].levels) if len(raters) == 2 else None
    return ScoreResult(lang, heldout, key, authors, shtap_levels, engine, raters,
                       agreement(authors, shtap_levels), inter)


# --------------------------------------------------------------------------- report
LANG_NAMES = {"en": "English", "ru": "Russian", "hy": "Armenian"}


def _md(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def _row(label: str, a: Agreement) -> str:
    ci = f"{a.ci[0]:.2f} to {a.ci[1]:.2f}" if a.ci else f"not computed (n < {MIN_N_FOR_CI})"
    return f"| {label} | {a.n} | {a.exact}/{a.n} ({a.exact_rate:.0%}) | {a.kappa:.2f} | {ci} |"


def render_report(r: ScoreResult, today: Optional[date] = None) -> str:
    n_cases, lang = len(r.key), LANG_NAMES[r.lang]
    out = [
        "# Clinician review: results", "",
        f"Generated {(today or date.today()).isoformat()} by `scripts/clinician_review.py`. Held-out corpus "
        f"`{r.heldout.version}` ({n_cases} vignettes). Shtap was run on the **{lang}** texts, the language the "
        f"physicians rated in ({r.engine}).", "",
        "## How to read this", "",
        f"Each physician rated the {n_cases} held-out messages without seeing the scenario ids, the authors' "
        "levels or Shtap's output, in a fixed shuffled order. **Exact agreement** is the share of vignettes given "
        "the same level. **Weighted κ** is Cohen's kappa with linear weights, suited to an ordered scale: 1 is "
        "perfect agreement and 0 is what chance alone would give; a one-level disagreement counts a quarter as "
        f"much as a four-level one. The **95% CI** is a percentile bootstrap over the vignettes ({BOOTSTRAP_ROUNDS} "
        f"resamples, seed {SEED}). With so few vignettes it is wide; an interval that collapses to a point (for "
        "example 1.00 to 1.00) only means that every resample agreed, and no interval is given below "
        f"{MIN_N_FOR_CI} rated vignettes. **Shtap less urgent than the physician** is under-triage, the "
        "clinically important direction. Physician–author differences of two or more levels point at reference "
        "labels to discuss; the frozen held-out labels are not edited. Shtap's levels are recomputed from the "
        "current engine every time this report is generated.", "",
        "## Summary", "",
        "| Comparison | Vignettes | Exact agreement | Weighted κ (linear) | 95% CI |",
        "|---|---:|---:|---:|---:|",
    ]
    for rater in r.raters:
        out += [_row(f"{rater.name} vs authors", rater.vs_authors), _row(f"{rater.name} vs Shtap", rater.vs_shtap)]
    if r.inter_rater:
        out.append(_row(f"{r.raters[0].name} vs {r.raters[1].name} (inter-rater)", r.inter_rater))
    out.append(_row("Authors vs Shtap (for comparison)", r.authors_vs_shtap))

    def message(code: str) -> str:
        return _md(r.heldout.by_id[r.key[code]].texts[r.lang])

    for rater in r.raters:
        levels = rater.levels
        unrated = [c for c in r.key if c not in levels]
        out += ["", f"## {rater.name} (`{rater.path.name}`)", "",
                f"Rated {len(levels)}/{n_cases}." + (f" Not rated: {', '.join(unrated)}." if unrated else ""), "",
                f"### Shtap less urgent than the physician ({len(rater.under_triage)})", ""]
        if rater.under_triage:
            out += [f"| Code | Scenario | Message ({r.lang}) | Physician | Shtap | Authors |",
                    "|---|---|---|---:|---:|---:|"]
            out += [f"| {c} | `{r.key[c]}` | {message(c)} | P{levels[c]} | P{r.shtap[c]} | P{r.authors[c]} |"
                    for c in rater.under_triage]
        else:
            out.append("None.")
        out += ["", f"### Physician and authors two or more levels apart ({len(rater.far_from_authors)})", ""]
        if rater.far_from_authors:
            out += [f"| Code | Scenario | Message ({r.lang}) | Physician | Authors | Shtap |",
                    "|---|---|---|---:|---:|---:|"]
            out += [f"| {c} | `{r.key[c]}` | {message(c)} | P{levels[c]} | P{r.authors[c]} | P{r.shtap[c]} |"
                    for c in rater.far_from_authors]
        else:
            out.append("None.")
        comments = [(c, rt) for c, rt in rater.ratings.items() if rt.comment]
        if comments:
            out += ["", "### Comments", "", "| Code | Scenario | Physician | Comment |", "|---|---|---:|---|"]
            out += [f"| {c} | `{r.key[c]}` | {f'P{rt.level}' if rt.level else '—'} | {_md(rt.comment)} |"
                    for c, rt in sorted(comments)]
    return "\n".join(out) + "\n"


def summary(r: ScoreResult) -> str:
    def fmt(a: Agreement) -> str:
        ci = f" [{a.ci[0]:.2f}, {a.ci[1]:.2f}]" if a.ci else ""
        return f"exact {a.exact}/{a.n} ({a.exact_rate:.0%}), weighted kappa {a.kappa:.2f}{ci}"

    lines = [f"Clinician review: {len(r.raters)} rater(s), Shtap run on the {LANG_NAMES[r.lang]} texts"]
    for rater in r.raters:
        lines += [f"  {rater.name}: rated {len(rater.levels)}/{len(r.key)}",
                  f"    vs authors: {fmt(rater.vs_authors)}",
                  f"    vs Shtap:   {fmt(rater.vs_shtap)}",
                  f"    Shtap less urgent than the physician: {len(rater.under_triage)}"
                  + (f" ({', '.join(rater.under_triage)})" if rater.under_triage else ""),
                  f"    physician and authors >= 2 levels apart: {len(rater.far_from_authors)}"
                  + (f" ({', '.join(rater.far_from_authors)})" if rater.far_from_authors else "")]
    if r.inter_rater:
        lines.append(f"  inter-rater: {fmt(r.inter_rater)}")
    lines.append(f"  authors vs Shtap: {fmt(r.authors_vs_shtap)}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- CLI
def _shown(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sheets = sub.add_parser("sheets", help="write the rating sheets, CSV templates and code key")
    sheets.add_argument("--out-dir", type=Path, default=KIT_DIR)
    sc = sub.add_parser("score", help="score one or two physicians' ratings")
    sc.add_argument("ratings", nargs="+", type=Path, help="one or two ratings CSV files (code,level,comment)")
    sc.add_argument("--lang", choices=LANGS, default="en", help="language of the sheet the physicians rated")
    sc.add_argument("--out", type=Path, default=KIT_DIR / "results.md")
    sc.add_argument("--kit-dir", type=Path, default=KIT_DIR, help="where key.json was written with the sheets")
    args = parser.parse_args(argv)

    if args.command == "sheets":
        for path in write_kit(args.out_dir):
            print(f"wrote {_shown(path)}")
        return 0
    if len(args.ratings) > 2:
        parser.error("give one or two ratings files")
    try:
        result = score(args.ratings, args.lang, args.kit_dir)
    except RatingsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_report(result), encoding="utf-8")
    print(summary(result))
    print(f"report: {_shown(args.out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
