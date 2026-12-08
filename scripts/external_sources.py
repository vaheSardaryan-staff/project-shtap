"""Check the external benchmark file against its public sources.

    python -m scripts.external_sources        # download the sources; exit 1 if the data file differs from them

What it re-derives and compares with tests/data/external_semigran45.yaml:
  * the English text of each vignette: the lay-language version in Schmieding et al. 2021, Multimedia
    Appendix 1 (JMIR 23(3):e24475, CC BY 4.0), fetched through the Europe PMC supplementary-files API;
  * the gold triage level: Semigran et al. 2015, as recorded in the 2020 app dataset (Zenodo 6054093);
  * the advice counts per vignette of the 22 apps (Zenodo 6054093) and of 91 laypeople (Zenodo 4454538).

Only public URLs are requested; nothing is sent.
"""
from __future__ import annotations

import csv
import io
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List

import httpx
import yaml

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "tests" / "data" / "external_semigran45.yaml"
APPENDIX = "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC7991983/supplementaryFiles"
APPS = "https://zenodo.org/api/records/6054093/files/Triage_Accuracy_Symptom_Checker_Apps_2020.xlsx/content"
LAY = "https://zenodo.org/api/records/4454538/files/participants_open_data_21-01-2021.csv/content"
APP_CODES = {"Em": "emergency", "NE": "non_emergency", "Sc": "self_care", "Non-Em": "not_emergency"}
LAY_CODES = {"Emergency care": "emergency", "Non-emergency care": "non_emergency", "Self-care": "self_care"}


def _cell_text(fragment: str) -> str:
    paras = re.findall(r"<w:p\b(?:(?!<w:p\b).)*?</w:p>", fragment, flags=re.S) or [fragment]
    parts = ("".join(re.findall(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>", p)).strip() for p in paras)
    return " ".join(p for p in parts if p)


def clean(text: str) -> str:
    """Drop the quotes around the vignette, closing quotes with no opening quote (table-cell artefacts),
    and repeated spaces."""
    out, open_q = [], False
    for ch in text.strip().strip('“”"').strip():
        if ch == "“":
            open_q = True
        elif ch == "”":
            if not open_q:
                continue
            open_q = False
        out.append(ch)
    return re.sub(r"\s+", " ", "".join(out)).strip()


def lay_texts(client: httpx.Client) -> Dict[int, str]:
    z = zipfile.ZipFile(io.BytesIO(client.get(APPENDIX).content))
    name = next(n for n in z.namelist() if n.endswith("_app1.docx"))
    xml = zipfile.ZipFile(io.BytesIO(z.read(name))).read("word/document.xml").decode("utf-8")
    texts = {}
    for tr in re.findall(r"<w:tr\b.*?</w:tr>", xml, flags=re.S):
        cells = [_cell_text(tc) for tc in re.findall(r"<w:tc\b.*?</w:tc>", tr, flags=re.S)]
        if len(cells) >= 4 and re.fullmatch(r"\d{1,2}", cells[0].strip()):
            texts[int(cells[0])] = clean(cells[3])
    return texts


def _xlsx_rows(blob: bytes) -> List[List[str]]:
    z = zipfile.ZipFile(io.BytesIO(blob))
    shared = ["".join(re.findall(r"<t[^>]*>([^<]*)</t>", si))
              for si in re.findall(r"<si>.*?</si>", z.read("xl/sharedStrings.xml").decode(), flags=re.S)]
    rows = []
    for r in re.findall(r"<row[^>]*>(.*?)</row>", z.read("xl/worksheets/sheet1.xml").decode(), flags=re.S):
        vals = []
        for attrs, inner in re.findall(r"<c ([^>]*?)(?:/>|>(.*?)</c>)", r, flags=re.S):
            m = re.search(r"<v>([^<]*)</v>", inner or "")
            v = m.group(1) if m else ""
            vals.append(shared[int(v)] if 't="s"' in attrs and v else v)
        rows.append(vals)
    return rows


def app_data(client: httpx.Client) -> tuple[Dict[int, str], Dict[int, Dict[str, int]]]:
    rows = _xlsx_rows(client.get(APPS).content)
    header, gold = rows[0], {}
    advice: Dict[int, Counter] = defaultdict(Counter)
    for r in rows[1:]:
        if not r or not r[0]:
            continue
        d = dict(zip(header, r, strict=False))
        n = int(float(d["Vignette_id"]))
        gold[n] = APP_CODES[d["Goldstandard_solution_triage_level"]]
        advice[n][APP_CODES[d["Triage_advice_from_app"]]] += 1
    return gold, {n: dict(c) for n, c in advice.items()}


def lay_data(client: httpx.Client) -> Dict[int, Dict[str, int]]:
    advice: Dict[int, Counter] = defaultdict(Counter)
    for r in csv.DictReader(io.StringIO(client.get(LAY).text)):
        advice[int(r["vignette_id"])][LAY_CODES[r["triage_recommendation"]]] += 1
    return {n: dict(c) for n, c in advice.items()}


def main() -> int:
    stored = {c["vignette"]: c for c in yaml.safe_load(DATA_FILE.read_text(encoding="utf-8"))["cases"]}
    headers = {"User-Agent": "external-benchmark-check/1.0"}
    with httpx.Client(timeout=60, follow_redirects=True, headers=headers) as client:
        texts, (gold, apps), lay = lay_texts(client), app_data(client), lay_data(client)
    problems = []
    if sorted(stored) != sorted(texts) or len(stored) != 45:
        problems.append(f"vignette numbers differ: stored {sorted(stored)} vs source {sorted(texts)}")
    for n, c in sorted(stored.items()):
        if c["texts"]["en"] != texts.get(n):
            problems.append(f"#{n}: English text differs from the appendix")
        if c["gold"] != gold.get(n):
            problems.append(f"#{n}: gold {c['gold']!r} vs source {gold.get(n)!r}")
        if c["comparators"]["apps_2020"] != apps.get(n):
            problems.append(f"#{n}: app advice counts differ")
        if c["comparators"]["laypeople"] != lay.get(n):
            problems.append(f"#{n}: layperson advice counts differ")
    for p in problems:
        print(f"PROBLEM: {p}", file=sys.stderr)
    print("OK: data file matches its public sources" if not problems else "FAILED", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
