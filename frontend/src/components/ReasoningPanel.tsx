import { IconBinaryTree, IconCodeCircle2, IconListCheck } from "@tabler/icons-react";
import { MPAccordion, MPAccordionItem, MPTable } from "material-plus-ui";
import type { Lang, TriageResponse } from "../api/types";
import { COMPONENT_TEXT, REASONING, SOURCE_TEXT } from "../i18n/reasoning";
import { Tag, type Tone } from "./ui";

const COMPONENT_TONE: Record<string, Tone> = { finding: "blue", modifier: "purple", burden: "neutral", rule: "orange" };
const FLOOR_TONE: Record<number, Tone> = { 1: "red", 2: "orange", 3: "yellow", 4: "green", 5: "blue" };

/**
 * The clinician-facing explanation. Its labels follow the result's language; rule titles, rationales and
 * score details come from the knowledge base, which is written in English, and the panel says so.
 */
export function ReasoningPanel({ result, lang = "en" }: { result: TriageResponse; lang?: Lang }) {
  const positive = result.score_breakdown.filter((c) => c.points > 0);
  const total = positive.reduce((s, c) => s + c.points, 0) || 1;
  const component = (c: string) => COMPONENT_TEXT[c]?.[lang] ?? c;
  const note = REASONING.englishNote[lang];
  return (
    <MPAccordion multiple variant="outlined" headingLevel={4}>
      <MPAccordionItem value="codes" startIcon={<IconCodeCircle2 size={18} />} title={`${REASONING.codes[lang]} (${result.findings.length})`}>
        <div className="scroll-x">
          <MPTable size="sm" items={result.findings} getRowKey={(f) => f.key} empty={REASONING.none[lang]}
            headers={[
              { key: "sctid", label: "SCTID", render: (f) => <code>{f.sctid}</code> },
              { key: "fsn", label: REASONING.concept[lang], render: (f) => (
                lang === "en" ? f.fsn : <>{f.term}<span className="xs muted" style={{ display: "block" }}>{f.fsn}</span></>
              ) },
              { key: "evidence", label: REASONING.words[lang], render: (f) => `“${f.evidence}”` },
              { key: "source", label: REASONING.source[lang], render: (f) => (
                <Tag tone={f.source === "semantic" ? "yellow" : "neutral"}>{SOURCE_TEXT[f.source]?.[lang] ?? f.source} · {f.confidence}</Tag>
              ) },
            ]} />
        </div>
      </MPAccordionItem>

      <MPAccordionItem value="rules" startIcon={<IconListCheck size={18} />} title={`${REASONING.rules[lang]} (${result.fired_rules.length})`}>
        {result.fired_rules.length === 0 ? <p className="small muted">{REASONING.noRules[lang]}</p> : (
          <div className="stack">
            {note && <p className="xs muted" data-testid="kb-language-note">{note}</p>}
            {result.fired_rules.map((r) => (
              <div key={r.id}>
                <div className="row" style={{ marginBottom: 2 }}>
                  <span className="small semibold" lang="en">{r.title}</span>
                  {r.floor && <Tag tone={FLOOR_TONE[r.floor]}>{REASONING.atLeast[lang].replace("{n}", String(r.floor))}</Tag>}
                  {r.add > 0 && <Tag tone="orange">+{r.add}</Tag>}
                </div>
                <p className="small muted" lang="en">{r.rationale}</p>
                <code>{r.id}</code>
              </div>
            ))}
          </div>
        )}
      </MPAccordionItem>

      <MPAccordionItem value="score" startIcon={<IconBinaryTree size={18} />} title={`${REASONING.score[lang]}: ${result.priority.score} / 100`}>
        <div className="score-bar" aria-hidden>
          {positive.map((c, i) => (
            <span key={`${c.reference}-${i}`} className={`seg-${c.component}`} style={{ width: `${(c.points / total) * 100}%` }}
              title={`${component(c.component)}: ${c.reference} +${c.points}`}>{c.points}</span>
          ))}
        </div>
        <div className="scroll-x">
          <table className="tbl">
            <tbody>
              {result.score_breakdown.map((c, i) => (
                <tr key={`${c.reference}-${i}`}>
                  <td><Tag tone={COMPONENT_TONE[c.component]}>{component(c.component)}</Tag></td>
                  <td><code>{c.reference}</code></td>
                  <td style={{ textAlign: "right", fontWeight: 600 }}>{c.points > 0 ? "+" : ""}{c.points}</td>
                  <td className="muted" lang="en">{c.detail}</td>
                </tr>
              ))}
              <tr>
                <td colSpan={2} className="bold">{REASONING.finalScore[lang]}{result.priority.raised_by_rule ? REASONING.raised[lang] : ""}</td>
                <td style={{ textAlign: "right", fontWeight: 800 }}>{result.priority.score}</td>
                <td className="muted">{REASONING.clamped[lang]}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p className="xs muted" style={{ marginTop: 8 }}>
          {REASONING.kb[lang]}: {Object.entries(result.versions).map(([k, v]) => `${k} ${v}`).join(" · ")}
        </p>
      </MPAccordionItem>
    </MPAccordion>
  );
}
