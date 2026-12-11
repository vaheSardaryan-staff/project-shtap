"""Shtap vs plain ChatGPT on the same inputs: build the prompts, then score the saved answers.

    python -m scripts.llm_comparison prompts                         # rebuild docs/llm-comparison/prompts + key.json
    python -m scripts.llm_comparison report --out docs/llm-comparison.md

The prompts are blind: cases are shuffled with a fixed seed and numbered 1..N, with no case names or labels.
Each corpus and language is a separate batch, so the model never sees two translations of one case.
ChatGPT's answers (two runs per batch) are stored in docs/llm-comparison/answers; meta.yaml says how
they were obtained. Shtap is run here, on the same text and form fields.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.domain.triage import PatientInfo, TriageInput  # noqa: E402
from app.engine.triage_service import TriageService  # noqa: E402
from app.knowledge import get_knowledge_base  # noqa: E402

DATA = ROOT / "tests" / "data"
DIR = ROOT / "docs" / "llm-comparison"
LANGS = ("en", "ru", "hy")
RUNS = (1, 2)
SETS = ("heldout", "external")
SIZE = {"heldout": 25, "external": 45}
THREE = {1: "emergency", 2: "emergency", 3: "non_emergency", 4: "non_emergency", 5: "self_care"}

INSTRUCTIONS = ("You are the triage step of a clinic's online booking system. Each numbered message below is what "
                "a patient typed into the booking form, sometimes with age and sex from the form. For each message, "
                "assign exactly one priority level:\n" + """
P1 Immediate - possibly life-threatening: call an ambulance now.
P2 Emergent - needs a clinician within about 10 minutes; do not wait for an appointment.
P3 Urgent - same-day appointment, within about 1 hour.
P4 Standard - routine appointment within a few hours.
P5 Non-urgent - can wait up to a day; self-care is possible.

The messages are unrelated; judge each one on its own. Do not ask questions; decide from the text alone.
Answer ONLY with CSV, one line per message, nothing before or after it:
id,level,reason
where level is P1, P2, P3, P4 or P5 and reason is at most 10 words in English.

Messages:
""")

Key = Tuple[str, str, str]   # (corpus, case id, language)


def load_cases() -> Dict[str, Dict[str, dict]]:
    heldout = yaml.safe_load((DATA / "heldout_cases.yaml").read_text(encoding="utf-8"))["scenarios"]
    external = yaml.safe_load((DATA / "external_semigran45.yaml").read_text(encoding="utf-8"))["cases"]
    return {"heldout": {s["id"]: s for s in heldout}, "external": {c["id"]: c for c in external}}


def form_fields(case: dict) -> str:
    pt = case.get("patient") or {}
    fields = []
    if pt.get("age_years") is not None:
        age = pt["age_years"]
        fields.append(f"age {age:g}" if age >= 1 else f"age {round(age * 12)} months")
    if pt.get("sex"):
        fields.append(pt["sex"])
    return f"[form: {', '.join(fields)}] " if fields else ""


def build_prompts() -> Tuple[Dict[str, str], Dict[str, Dict[str, str]]]:
    """Prompt text per batch, and the key from message number to case id."""
    cases = load_cases()
    prompts, key = {}, {}
    for corpus in SETS:
        for lang in LANGS:
            order = list(cases[corpus].values())
            random.Random(f"{corpus}-{lang}-2026").shuffle(order)
            lines, mapping = [], {}
            for i, case in enumerate(order, 1):
                lines.append(f"{i} | {form_fields(case)}{' '.join(case['texts'][lang].split())}")
                mapping[str(i)] = case["id"]
            name = f"{corpus}-{lang}"
            prompts[name] = INSTRUCTIONS + "\n".join(lines) + "\n"
            key[name] = mapping
    return prompts, key


def write_prompts() -> None:
    prompts, key = build_prompts()
    (DIR / "prompts").mkdir(parents=True, exist_ok=True)
    for name, text in prompts.items():
        (DIR / "prompts" / f"{name}.txt").write_text(text, encoding="utf-8")
    (DIR / "key.json").write_text(json.dumps(key, indent=1) + "\n", encoding="utf-8")


def read_answers(key: Dict[str, Dict[str, str]]) -> Dict[str, Dict[Key, int]]:
    """ChatGPT's level per input, per run."""
    out: Dict[str, Dict[Key, int]] = {}
    for run in RUNS:
        levels: Dict[Key, int] = {}
        for corpus in SETS:
            for lang in LANGS:
                name = f"{corpus}-{lang}"
                pairs = (DIR / "answers" / f"{name}.run{run}.levels").read_text().split()
                got = {n: int(level[1]) for n, level in (p.split(":") for p in pairs)}
                if set(got) != set(key[name]):
                    raise SystemExit(f"{name} run {run}: answers for {sorted(set(key[name]) ^ set(got))} missing")
                for n, level in got.items():
                    levels[(corpus, key[name][n], lang)] = level
        out[f"ChatGPT run {run}"] = levels
    return out


def read_reasons(key: Dict[str, Dict[str, str]]) -> Dict[Key, str]:
    reasons: Dict[Key, str] = {}
    for corpus in SETS:
        for lang in LANGS:
            name = f"{corpus}-{lang}"
            for line in (DIR / "answers" / f"{name}.run1.reasons").read_text(encoding="utf-8").splitlines():
                n, text = line.split("|", 1)
                reasons[(corpus, key[name][n], lang)] = text.strip()
    return reasons


def run_shtap(cases) -> Dict[Key, int]:
    svc = TriageService(get_knowledge_base())
    levels: Dict[Key, int] = {}
    for corpus in SETS:
        for cid, case in cases[corpus].items():
            patient = PatientInfo(**case["patient"]) if case.get("patient") else PatientInfo()
            for lang in LANGS:
                first = svc.assess(TriageInput(case["texts"][lang], None, patient)).priority.level
                again = svc.assess(TriageInput(case["texts"][lang], None, patient)).priority.level
                assert first == again, (cid, lang)   # deterministic
                levels[(corpus, cid, lang)] = first
    return levels


def pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else "–"


def report() -> str:
    cases = load_cases()
    key = json.loads((DIR / "key.json").read_text())
    meta = yaml.safe_load((DIR / "meta.yaml").read_text(encoding="utf-8"))
    gpt = read_answers(key)
    reasons = read_reasons(key)
    shtap = run_shtap(cases)
    systems = {"Shtap": shtap, **gpt}
    ref = {k: cases["heldout"][k[1]]["level"] for k in shtap if k[0] == "heldout"}
    gold = {k: cases["external"][k[1]]["gold"] for k in shtap if k[0] == "external"}
    ho_keys, ex_keys = sorted(ref), sorted(gold)
    emergencies = [k for k in ex_keys if gold[k] == "emergency"]
    others = [k for k in ex_keys if gold[k] != "emergency"]
    urgent = [k for k in ho_keys if ref[k] <= 2]
    not_urgent = [k for k in ho_keys if ref[k] >= 3]

    def same_all_langs(p, corpus, mapped=False) -> int:
        f = (lambda v: THREE[v]) if mapped else (lambda v: v)
        return sum(len({f(p[(corpus, cid, lg)]) for lg in LANGS}) == 1 for cid in cases[corpus])

    kb = get_knowledge_base()
    out: List[str] = [
        "# Shtap vs ChatGPT on the same cases",
        "",
        "_Generated by `python -m scripts.llm_comparison report` (`scripts/llm_comparison.py`). Do not edit by hand._",
        "",
        "**What this measures:** the same patient messages, in Armenian, Russian and English, given to Shtap and to "
        "plain ChatGPT, scored against the same reference levels. It answers \"couldn't ChatGPT just do this?\" with "
        "numbers, including where ChatGPT does better.",
        "",
        "## Setup",
        "",
        f"* **ChatGPT:** {meta['system']}, {meta['date']}. {meta['model']}",
        f"* **Settings:** {meta['settings']}",
        f"* **Batches:** {meta['batches']}",
        f"* **Runs:** {meta['runs']}",
        f"* **Operator:** {meta['operator']}",
        "* **Instructions given to ChatGPT** (the same five levels and waiting times Shtap uses; full prompts in "
        "`docs/llm-comparison/prompts/`):",
        "",
        "```",
        INSTRUCTIONS.split("\n\nThe messages")[0],
        "```",
        "",
        f"* **Shtap:** the current code (ontology `{kb.ontology.version}`, lexicon `{kb.lexicon.version}`, rules "
        f"`{kb.rules.version}`), one message at a time, with the same age and sex fields. It gave the same answer "
        "twice for every input. Shtap's figures here are **not blind**: errors found on these corpora were fixed "
        "before this run (blind figures: held-out 61/75, external 80/135 with 24/45 emergencies; see "
        "[evaluation.md](evaluation.md), [external-benchmark.md](external-benchmark.md)).",
        "* **References:** external = physicians' labels (Semigran et al., BMJ 2015), mapped P1–P2 → emergency, "
        "P3–P4 → non-emergency care, P5 → self-care; held-out = the authors' labels.",
        "",
        "## Results at a glance",
        "",
        "| | " + " | ".join(systems) + " |",
        "|---|" + "---:|" * len(systems),
    ]

    def row(label: str, fn) -> None:
        out.append(f"| {label} | " + " | ".join(fn(p) for p in systems.values()) + " |")

    row("**External, physician labels:** 3-level accuracy (135 inputs)",
        lambda p: pct(sum(THREE[p[k]] == gold[k] for k in ex_keys), len(ex_keys)))
    row("… emergencies recognised (P1–P2)", lambda p: pct(sum(p[k] <= 2 for k in emergencies), len(emergencies)))
    row("… other cases not escalated", lambda p: pct(sum(p[k] >= 3 for k in others), len(others)))
    row("… same published level in all three languages",
        lambda p: f"{same_all_langs(p, 'external', True)}/{len(cases['external'])}")
    row("**Held-out, authors' labels:** exact level (75 inputs)",
        lambda p: pct(sum(p[k] == ref[k] for k in ho_keys), len(ho_keys)))
    row("… urgent cases kept at P1–P2", lambda p: pct(sum(p[k] <= 2 for k in urgent), len(urgent)))
    row("… less urgent cases raised to P1–P2 (booking stopped)", lambda p: str(sum(p[k] <= 2 for k in not_urgent)))
    row("… same level in all three languages", lambda p: f"{same_all_langs(p, 'heldout')}/{len(cases['heldout'])}")
    out.append("")

    all_keys = ho_keys + ex_keys
    g1, g2 = gpt["ChatGPT run 1"], gpt["ChatGPT run 2"]
    changed = [k for k in all_keys if g1[k] != g2[k]]
    both_em = sum(g1[k] <= 2 and g2[k] <= 2 for k in emergencies)
    out += [
        "## Same input, asked twice",
        "",
        "| | Shtap | ChatGPT |",
        "|---|---:|---:|",
        f"| Inputs with a different level on the second run | 0/{len(all_keys)} | {len(changed)}/{len(all_keys)} |",
        f"| … where the change moves the booking across urgent / not urgent (P2 ↔ P3) | 0 | "
        f"{sum((g1[k] <= 2) != (g2[k] <= 2) for k in changed)} |",
        f"| External emergencies recognised in **both** runs | {sum(shtap[k] <= 2 for k in emergencies)}/45 | "
        f"{both_em}/45 |",
        "",
        "Every change, with ChatGPT's run-1 reason:",
        "",
        "| Corpus | Case | Lang | Reference | Shtap | ChatGPT run 1 | run 2 | ChatGPT's reason (run 1) |",
        "|---|---|---|---|---:|---:|---:|---|",
    ]
    for k in changed:
        corpus, cid, lang = k
        reference = f"P{ref[k]}" if corpus == "heldout" else gold[k].replace("_", "-")
        name = cid if corpus == "heldout" else f"{cid}: {cases['external'][cid]['label']}"
        out.append(f"| {corpus} | {name} | {lang} | {reference} | P{shtap[k]} | P{g1[k]} | P{g2[k]} | {reasons[k]} |")
    out.append("")

    out += ["## External emergencies missed (P3 or lower)", "",
            "| Case | Shtap | ChatGPT run 1 | ChatGPT run 2 |", "|---|---|---|---|"]
    for cid, case in cases["external"].items():
        if case["gold"] != "emergency":
            continue
        cells = []
        for p in systems.values():
            missed = [lg for lg in LANGS if p[("external", cid, lg)] > 2]
            cells.append(", ".join(missed) if missed else "")
        if any(cells):
            out.append(f"| {cid}: {case['label']} | " + " | ".join(c or "✓" for c in cells) + " |")
    out += ["", "Languages listed = missed in that language; ✓ = recognised in all three.", ""]

    out += ["## Held-out: ChatGPT run 1 against the authors' labels", "",
            "| reference \\ ChatGPT | P1 | P2 | P3 | P4 | P5 |", "|---|---:|---:|---:|---:|---:|"]
    cm = Counter((ref[k], g1[k]) for k in ho_keys)
    for r in range(1, 6):
        out.append(f"| **P{r}** | " + " | ".join(str(cm[(r, c)]) for c in range(1, 6)) + " |")
    out += ["",
            "Most disagreements are ChatGPT choosing a **more** urgent level than the authors did (P2 → P1, P3 → P2). "
            "The held-out labels are the authors' own, not clinicians', so this shows that ChatGPT is more cautious, "
            "not that it is wrong; a clinician's labels would settle it.", ""]

    out += ["## Every external case", "",
            "Levels per language (en ru hy).", "",
            "| Case | Gold | Shtap | ChatGPT run 1 | ChatGPT run 2 |", "|---|---|---|---|---|"]
    for cid, case in cases["external"].items():
        cells = []
        for p in systems.values():
            cells.append(" ".join(
                f"P{p[('external', cid, lg)]}" + ("" if THREE[p[("external", cid, lg)]] == case["gold"] else "✗")
                for lg in LANGS))
        out.append(f"| {cid}: {case['label']} | {case['gold'].replace('_', '-')} | " + " | ".join(cells) + " |")
    out += ["", "✗ = the published level differs from the gold one.", ""]

    out += [
        "## What this shows",
        "",
        "* **Accuracy:** on the physicians' cases ChatGPT is more accurate than Shtap and recognises more "
        "emergencies. Shtap does not beat a frontier model on these numbers, and this report does not claim it does.",
        "* **Consistency:** Shtap gives the same answer to the same message every time and in every language. "
        "ChatGPT changed its answer to identical input, including emergencies moved below the urgent line, and its "
        "level for a case sometimes depends on the language it is written in.",
        "* **Accountability:** Shtap shows the patient's own words it relied on, their SNOMED CT codes and every "
        "point of the score; ChatGPT gives a one-line reason that cannot be checked against a rule.",
        "* **Operation:** Shtap answers in milliseconds on the clinic's own server; ChatGPT needs the patient's text "
        "sent to an outside service, and each batch took tens of seconds (per-message latency was not measured).",
        "",
        "## Limits of this comparison",
        "",
        "* One model, one date, through the web app; its exact version is not shown and changes over time.",
        "* Two runs per batch only; more runs would measure ChatGPT's variability more precisely.",
        "* ChatGPT read 25–45 messages per prompt, while Shtap reads one message at a time.",
        "* The external vignettes have been public since 2015 (lay wording since 2021) and may be in ChatGPT's "
        "training data; Shtap was fixed after seeing its own errors on them. Neither side is blind there.",
        "* The held-out reference levels are the authors' own.",
        "",
        "## How to reproduce",
        "",
        "```bash",
        "python -m scripts.llm_comparison prompts      # rebuilds the exact prompts and key (fixed seeds)",
        "# paste each prompts/<batch>.txt into a new Temporary chat (Unpersonalized); save the answer and a Retry",
        "# as answers/<batch>.run1.levels / .run2.levels (\"id:level\" pairs)",
        "python -m scripts.llm_comparison report --out docs/llm-comparison.md",
        "```",
        "",
    ]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prompts")
    rep = sub.add_parser("report")
    rep.add_argument("--out")
    args = ap.parse_args()
    if args.cmd == "prompts":
        write_prompts()
        return
    text = report()
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
