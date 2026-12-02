import { IconBinaryTree, IconCodeCircle2, IconListCheck } from "@tabler/icons-react";
import { MPAccordion, MPAccordionItem, MPTable } from "material-plus-ui";
import type { TriageResponse } from "../api/types";
import { Tag, type Tone } from "./ui";

const COMPONENT_TONE: Record<string, Tone> = { finding: "blue", modifier: "purple", burden: "neutral", rule: "orange" };
const FLOOR_TONE: Record<number, Tone> = { 1: "red", 2: "orange", 3: "yellow", 4: "green", 5: "blue" };

export function ReasoningPanel({ result }: { result: TriageResponse }) {
  const positive = result.score_breakdown.filter((c) => c.points > 0);
  const total = positive.reduce((s, c) => s + c.points, 0) || 1;
  return (
    <MPAccordion multiple variant="outlined" headingLevel={4}>
      <MPAccordionItem value="codes" startIcon={<IconCodeCircle2 size={18} />} title={`SNOMED CT codes (${result.findings.length})`}>
        <div className="scroll-x">
          <MPTable size="sm" items={result.findings} getRowKey={(f) => f.key} empty="none"
            headers={[
              { key: "sctid", label: "SCTID", render: (f) => <code>{f.sctid}</code> },
              { key: "fsn", label: "Concept" },
              { key: "evidence", label: "Patient’s words", render: (f) => `“${f.evidence}”` },
              { key: "source", label: "Source", render: (f) => <Tag tone={f.source === "semantic" ? "yellow" : "neutral"}>{f.source} · {f.confidence}</Tag> },
            ]} />
        </div>
      </MPAccordionItem>

      <MPAccordionItem value="rules" startIcon={<IconListCheck size={18} />} title={`Rules that fired (${result.fired_rules.length})`}>
        {result.fired_rules.length === 0 ? <p className="small muted">None: the level comes from the score alone.</p> : (
          <div className="stack">
            {result.fired_rules.map((r) => (
              <div key={r.id}>
                <div className="row" style={{ marginBottom: 2 }}>
                  <span className="small semibold">{r.title}</span>
                  {r.floor && <Tag tone={FLOOR_TONE[r.floor]}>at least P{r.floor}</Tag>}
                  {r.add > 0 && <Tag tone="orange">+{r.add}</Tag>}
                </div>
                <p className="small muted">{r.rationale}</p>
                <code>{r.id}</code>
              </div>
            ))}
          </div>
        )}
      </MPAccordionItem>

      <MPAccordionItem value="score" startIcon={<IconBinaryTree size={18} />} title={`Score breakdown: ${result.priority.score} / 100`}>
        <div className="score-bar" aria-hidden>
          {positive.map((c, i) => (
            <span key={`${c.reference}-${i}`} className={`seg-${c.component}`} style={{ width: `${(c.points / total) * 100}%` }}
              title={`${c.component}: ${c.reference} +${c.points}`}>{c.points}</span>
          ))}
        </div>
        <div className="scroll-x">
          <table className="tbl">
            <tbody>
              {result.score_breakdown.map((c, i) => (
                <tr key={`${c.reference}-${i}`}>
                  <td><Tag tone={COMPONENT_TONE[c.component]}>{c.component}</Tag></td>
                  <td><code>{c.reference}</code></td>
                  <td style={{ textAlign: "right", fontWeight: 600 }}>{c.points > 0 ? "+" : ""}{c.points}</td>
                  <td className="muted">{c.detail}</td>
                </tr>
              ))}
              <tr>
                <td colSpan={2} className="bold">Final score{result.priority.raised_by_rule ? " (raised by a safety rule)" : ""}</td>
                <td style={{ textAlign: "right", fontWeight: 800 }}>{result.priority.score}</td>
                <td className="muted">clamped to 0–100</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p className="xs muted" style={{ marginTop: 8 }}>
          Knowledge base: {Object.entries(result.versions).map(([k, v]) => `${k} ${v}`).join(" · ")}
        </p>
      </MPAccordionItem>
    </MPAccordion>
  );
}
