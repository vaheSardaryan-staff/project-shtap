import { IconBook2, IconListCheck, IconSearch } from "@tabler/icons-react";
import { MPBox, MPSelect, MPTab, MPTable, MPTabPanel, MPTabs, MPTextField } from "material-plus-ui";
import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { Concept, Lang, Level, RulesResponse } from "../api/types";
import { PageHead, Tag, type Tone } from "../components/ui";
import { humanize } from "../theme/theme";

const FLOOR_TONE: Record<number, Tone> = { 1: "red", 2: "orange", 3: "yellow", 4: "green", 5: "blue" };
const acuityLevel = (w: number): Level => (w >= 70 ? 1 : w >= 40 ? 2 : 4);

export function KnowledgePage() {
  const [concepts, setConcepts] = useState<Concept[]>([]);
  const [rules, setRules] = useState<RulesResponse | null>(null);
  const [lang, setLang] = useState<Lang>("en");
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { api.concepts(lang).then(setConcepts, (e: Error) => setError(e.message)); }, [lang]);
  useEffect(() => { api.rules().then(setRules, (e: Error) => setError(e.message)); }, []);

  const q = query.trim().toLowerCase();
  const filteredConcepts = useMemo(() => concepts
    .filter((c) => !q || [c.sctid, c.key, c.fsn, c.body_system, ...Object.values(c.terms), ...c.is_a.map((p) => p.term)]
      .some((s) => s.toLowerCase().includes(q)))
    .sort((a, b) => b.acuity_weight - a.acuity_weight), [concepts, q]);
  const filteredRules = useMemo(() => (rules?.rules ?? [])
    .filter((r) => !q || [r.id, r.title, r.category, r.rationale, ...r.concepts, ...r.snomed_constraints]
      .some((s) => s.toLowerCase().includes(q))), [rules, q]);

  return (
    <div className="stack" style={{ ["--gap" as string]: "16px" }}>
      <PageHead title="Knowledge base" subtitle={<>
        Curated SNOMED CT subset, checked against the International Edition with its IS-A hierarchy, and clinical
        inference rules, loaded from versioned YAML and validated at start-up.
        {rules && <> Rules <code>{rules.version}</code>.</>}
      </>} />
      <div className="row top" style={{ ["--gap" as string]: "12px" }}>
        <div style={{ flex: "1 1 260px" }}>
          <MPTextField type="search" aria-label="Search" placeholder="Search code, term, rule…" value={query} onChange={setQuery}
            startIcon={<IconSearch size={16} />} fullWidth />
        </div>
        <div style={{ width: 220 }}>
          <MPSelect label="Term language" value={lang} onValueChange={(v) => setLang((v ?? "en") as Lang)} fullWidth
            items={[{ value: "en", label: "English terms" }, { value: "ru", label: "Русские термины" }, { value: "hy", label: "Հայերեն տերմիններ" }]} />
        </div>
      </div>
      {error && <p className="text-danger">{error}</p>}
      <MPBox padded={false}>
        <MPTabs defaultValue="concepts" aria-label="Knowledge base sections">
          <MPTab value="concepts" icon={<IconBook2 size={16} />}>Concepts <Tag tone="brand" small>{filteredConcepts.length}</Tag></MPTab>
          <MPTab value="rules" icon={<IconListCheck size={16} />}>Rules <Tag tone="brand" small>{filteredRules.length}</Tag></MPTab>
          <MPTabPanel value="concepts">
            <div className="scroll-x" style={{ padding: 16 }}>
              <MPTable striped hoverable size="sm" items={filteredConcepts} getRowKey={(c) => c.key} style={{ minWidth: 880 }}
                headers={[
                  { key: "sctid", label: "SCTID", render: (c) => <code className="sctid">{c.sctid}</code> },
                  { key: "term", label: "Term", render: (c) => <span className="semibold">{c.term}</span> },
                  { key: "fsn", label: "Fully specified name", render: (c) => <span className="muted">{c.fsn}</span> },
                  { key: "is_a", label: "Is a (SNOMED CT)", render: (c) => (
                    <span className="xs muted">{c.is_a.map((p, i) => (
                      <span key={p.sctid}>{i > 0 && " · "}<span title={p.sctid}>{p.term}</span></span>
                    ))}</span>
                  ) },
                  { key: "body", label: "Body system", render: (c) => <Tag outline>{humanize(c.body_system)}</Tag> },
                  { key: "weight", label: "Acuity weight", width: 170, render: (c) => (
                    <span className="row nowrap" style={{ ["--gap" as string]: "8px" }}>
                      <span className="acuity" data-level={acuityLevel(c.acuity_weight)} aria-hidden><span style={{ width: `${c.acuity_weight}%` }} /></span>
                      <span className="small semibold">{c.acuity_weight}</span>
                    </span>
                  ) },
                ]} />
            </div>
          </MPTabPanel>
          <MPTabPanel value="rules">
            <div style={{ padding: "0 16px 8px" }}>
              {filteredRules.map((r) => (
                <div key={r.id} className="rule-item">
                  <div className="row" style={{ ["--gap" as string]: "6px", marginBottom: 4 }}>
                    <span className="semibold">{r.title}</span>
                    <Tag outline>{humanize(r.category)}</Tag>
                    {r.floor && <Tag tone={FLOOR_TONE[r.floor]}>at least P{r.floor}</Tag>}
                    {r.add > 0 && <Tag tone="orange">+{r.add}</Tag>}
                    {r.flags.map((f) => <Tag key={f} tone="brand">{humanize(f)}</Tag>)}
                  </div>
                  <p className="small">{r.rationale}</p>
                  {r.snomed_constraints.length > 0 && (
                    <p className="xs" style={{ marginTop: 2 }}>
                      SNOMED CT subsumption: {r.snomed_constraints.map((c) => <code key={c} style={{ marginRight: 6 }}>{c}</code>)}
                    </p>
                  )}
                  <p className="xs muted" style={{ marginTop: 2 }}><code>{r.id}</code>{r.concepts.length > 0 && <> · {r.concepts.join(", ")}</>}</p>
                </div>
              ))}
            </div>
          </MPTabPanel>
        </MPTabs>
      </MPBox>
    </div>
  );
}
