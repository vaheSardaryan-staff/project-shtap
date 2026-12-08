"""Verify the SNOMED CT subset against the International Edition and extract its IS-A hierarchy.

    python -m scripts.snomed_sync            # fetch, verify, write app/knowledge/data/snomed_ct_hierarchy.yaml
    python -m scripts.snomed_sync --check    # fetch and verify only; exit 1 on any drift from the stored file

For every concept and comorbidity in ``snomed_ct_subset.yaml`` (and the root) it asks a FHIR R4
terminology server:

  * ``CodeSystem/$lookup`` (properties ``parent``, ``inactive``, designations): the concept must be
    active and its Fully Specified Name must equal the one in the subset;
  * ``ValueSet/$expand`` with the ECL constraint ``>> sctid`` (ancestors-or-self): the transitive
    IS-A closure up to "SNOMED CT Concept".

The result is stored, so the app and its tests never need the network. The default server is HL7's public
terminology server, which serves the SNOMED CT International Edition; any FHIR server with SNOMED CT
(Snowstorm, Ontoserver, a national release centre) can be used with ``--server``. Only public concept
identifiers are sent.
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import date
from pathlib import Path
from typing import Dict, List, Tuple

import httpx
import yaml

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "app" / "knowledge" / "data"
SUBSET = DATA / "snomed_ct_subset.yaml"
OUT = DATA / "snomed_ct_hierarchy.yaml"
SCT = "http://snomed.info/sct"
FSN_USE = "900000000000003001"
TOP = "138875005"   # SNOMED CT Concept (SNOMED RT+CTV3)


def _lookup(client: httpx.Client, server: str, code: str) -> Tuple[str, str, bool, Dict[str, str]]:
    """Return (version, FSN, active, {parent_id: term}) for one concept."""
    params = [("system", SCT), ("code", code), ("property", "parent"), ("property", "inactive"),
              ("property", "designation")]
    r = client.get(f"{server}/CodeSystem/$lookup", params=params)
    r.raise_for_status()
    version, fsn, active, parents = "", "", True, {}
    for p in r.json().get("parameter", []):
        if p["name"] == "version":
            version = p["valueString"]
        elif p["name"] == "designation":
            parts = {x["name"]: x for x in p.get("part", [])}
            use = parts.get("use", {}).get("valueCoding", {}).get("code")
            if use == FSN_USE and parts.get("status", {}).get("valueCode") != "inactive":
                fsn = parts["value"]["valueString"]
        elif p["name"] == "property":
            parts = {x["name"]: x for x in p.get("part", [])}
            prop = parts["code"]["valueCode"]
            if prop == "inactive":
                active = not parts["value"].get("valueBoolean", False)
            elif prop == "parent":
                parents[parts["value"]["valueCode"]] = parts.get("description", {}).get("valueString", "")
    return version, fsn, active, parents


def _ancestors(client: httpx.Client, server: str, code: str) -> Dict[str, str]:
    """Return {ancestor_id: preferred term} for every proper ancestor of ``code``."""
    params = {"url": f"{SCT}?fhir_vs=ecl/>>{code}", "count": "1000"}
    r = client.get(f"{server}/ValueSet/$expand", params=params)
    r.raise_for_status()
    expansion = r.json()["expansion"]
    contains = expansion.get("contains", [])
    if expansion.get("total", len(contains)) != len(contains):
        raise RuntimeError(f"Ancestor expansion of {code} was truncated")
    return {c["code"]: c.get("display", "") for c in contains if c["code"] != code}


def fetch(server: str) -> Tuple[dict, List[str]]:
    subset = yaml.safe_load(SUBSET.read_text(encoding="utf-8"))
    wanted = [(str(c["sctid"]), c["fsn"]) for c in subset["concepts"] + subset.get("comorbidities", [])]
    wanted.append((str(subset["root"]), "Clinical finding (finding)"))
    problems: List[str] = []
    concepts: Dict[str, dict] = {}
    names: Dict[str, str] = {}
    edition = ""
    headers = {"Accept": "application/fhir+json", "User-Agent": "snomed-subset-sync/1.0"}
    with httpx.Client(timeout=60, headers=headers) as client:
        for sctid, fsn in wanted:
            version, release_fsn, active, parents = _lookup(client, server, sctid)
            ancestors = _ancestors(client, server, sctid)
            edition = edition or version
            if not active:
                problems.append(f"{sctid} {fsn!r} is INACTIVE in {version}")
            if release_fsn != fsn:
                problems.append(f"{sctid}: subset FSN {fsn!r} != release FSN {release_fsn!r}")
            missing = set(parents) - set(ancestors)
            if missing:
                problems.append(f"{sctid}: parents {sorted(missing)} missing from its ancestor closure")
            names.update(ancestors)
            concepts[sctid] = {
                "fsn": release_fsn,
                "parents": sorted(parents),
                "ancestors": sorted(ancestors, key=int),
            }
            print(f"  {sctid:>10}  {release_fsn:<55} {len(parents)} parent(s), {len(ancestors)} ancestors",
                  file=sys.stderr)
            time.sleep(0.1)   # be polite to a public server
    data = {
        "edition": edition,
        "source": server,
        "retrieved": date.today().isoformat(),
        "concepts": concepts,
        "names": {k: names[k] for k in sorted(names, key=int)},
    }
    return data, problems


HEADER = """\
# ---------------------------------------------------------------------------
# SNOMED CT IS-A hierarchy for the triage subset. GENERATED, do not edit.
# ---------------------------------------------------------------------------
# Written by `python -m scripts.snomed_sync` from a FHIR R4 terminology server
# (CodeSystem/$lookup + ValueSet/$expand with ECL `>> sctid`). For every
# concept in snomed_ct_subset.yaml it records the Fully Specified Name in the
# release (a test requires it to equal the subset's), its direct parents and
# its transitive ancestors up to 138875005 |SNOMED CT Concept|. `names` holds
# the preferred term of every ancestor. Re-run the script to move to a new
# edition; `--check` reports drift without writing.
#
# SNOMED CT is licensed by SNOMED International; see snomed_ct_subset.yaml.
# ---------------------------------------------------------------------------
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--server", default="https://tx.fhir.org/r4")
    ap.add_argument("--check", action="store_true", help="verify only; exit 1 on drift from the stored file")
    args = ap.parse_args()

    data, problems = fetch(args.server.rstrip("/"))
    for p in problems:
        print(f"PROBLEM: {p}", file=sys.stderr)
    if args.check:
        stored = yaml.safe_load(OUT.read_text(encoding="utf-8"))
        drift = [k for k in ("concepts", "names") if stored.get(k) != data[k]]
        if stored.get("edition") != data["edition"]:
            print(f"Edition: stored {stored.get('edition')} vs server {data['edition']}", file=sys.stderr)
        for k in drift:
            print(f"DRIFT in {k!r} against {data['edition']}", file=sys.stderr)
        ok = not problems and not drift
        print("OK: subset matches the release" if ok else "FAILED", file=sys.stderr)
        return 0 if ok else 1
    if problems:
        print("Not writing: fix the subset first.", file=sys.stderr)
        return 1
    body = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120)
    OUT.write_text(HEADER + body, encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)}: {len(data['concepts'])} concepts, {len(data['names'])} ancestors "
          f"({data['edition']})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
