import { Accordion, Badge, Code, Group, Progress, ScrollArea, Table, Text, Tooltip } from "@mantine/core";
import { IconBinaryTree, IconCodeCircle2, IconListCheck } from "@tabler/icons-react";
import type { TriageResponse } from "../api/types";
import { LEVEL_COLOR } from "../theme/theme";

const COMPONENT_COLOR = { finding: "brand", modifier: "grape", burden: "gray", rule: "orange" } as const;

export function ReasoningPanel({ result }: { result: TriageResponse }) {
  const positive = result.score_breakdown.filter((c) => c.points > 0);
  const total = positive.reduce((s, c) => s + c.points, 0) || 1;
  return (
    <Accordion variant="separated" radius="md" multiple>
      <Accordion.Item value="codes">
        <Accordion.Control icon={<IconCodeCircle2 size={18} />}>SNOMED CT codes ({result.findings.length})</Accordion.Control>
        <Accordion.Panel>
          <ScrollArea>
            <Table verticalSpacing={6} fz="sm">
              <Table.Thead><Table.Tr><Table.Th>SCTID</Table.Th><Table.Th>Concept</Table.Th><Table.Th>Patient’s words</Table.Th><Table.Th>Source</Table.Th></Table.Tr></Table.Thead>
              <Table.Tbody>
                {result.findings.length === 0 && <Table.Tr><Table.Td colSpan={4}><Text c="dimmed" size="sm">none</Text></Table.Td></Table.Tr>}
                {result.findings.map((f) => (
                  <Table.Tr key={f.key}>
                    <Table.Td><Code>{f.sctid}</Code></Table.Td>
                    <Table.Td>{f.fsn}</Table.Td>
                    <Table.Td>“{f.evidence}”</Table.Td>
                    <Table.Td><Badge variant="light" color={f.source === "semantic" ? "yellow" : "gray"}>{f.source} · {f.confidence}</Badge></Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </ScrollArea>
        </Accordion.Panel>
      </Accordion.Item>

      <Accordion.Item value="rules">
        <Accordion.Control icon={<IconListCheck size={18} />}>Rules that fired ({result.fired_rules.length})</Accordion.Control>
        <Accordion.Panel>
          {result.fired_rules.length === 0 ? <Text c="dimmed" size="sm">None: the level comes from the score alone.</Text> : (
            result.fired_rules.map((r) => (
              <div key={r.id} style={{ marginBottom: 12 }}>
                <Group gap={6} mb={2}>
                  <Text fw={600} size="sm">{r.title}</Text>
                  {r.floor && <Badge size="sm" color={LEVEL_COLOR[r.floor as 1]} variant="light">at least P{r.floor}</Badge>}
                  {r.add > 0 && <Badge size="sm" variant="light" color="orange">+{r.add}</Badge>}
                </Group>
                <Text size="sm" c="dimmed">{r.rationale}</Text>
                <Code fz="xs">{r.id}</Code>
              </div>
            ))
          )}
        </Accordion.Panel>
      </Accordion.Item>

      <Accordion.Item value="score">
        <Accordion.Control icon={<IconBinaryTree size={18} />}>Score breakdown: {result.priority.score} / 100</Accordion.Control>
        <Accordion.Panel>
          <Progress.Root size={22} mb="sm">
            {positive.map((c, i) => (
              <Tooltip key={`${c.reference}-${i}`} label={`${c.component}: ${c.reference} +${c.points}`}>
                <Progress.Section value={(c.points / total) * 100} color={COMPONENT_COLOR[c.component]}>
                  <Progress.Label>{c.points}</Progress.Label>
                </Progress.Section>
              </Tooltip>
            ))}
          </Progress.Root>
          <Table verticalSpacing={4} fz="sm">
            <Table.Tbody>
              {result.score_breakdown.map((c, i) => (
                <Table.Tr key={`${c.reference}-${i}`}>
                  <Table.Td><Badge variant="dot" color={COMPONENT_COLOR[c.component]}>{c.component}</Badge></Table.Td>
                  <Table.Td><Code>{c.reference}</Code></Table.Td>
                  <Table.Td ta="right" fw={600}>{c.points > 0 ? "+" : ""}{c.points}</Table.Td>
                  <Table.Td c="dimmed">{c.detail}</Table.Td>
                </Table.Tr>
              ))}
              <Table.Tr>
                <Table.Td colSpan={2} fw={700}>Final score{result.priority.raised_by_rule ? " (raised by a safety rule)" : ""}</Table.Td>
                <Table.Td ta="right" fw={800}>{result.priority.score}</Table.Td>
                <Table.Td c="dimmed">clamped to 0–100</Table.Td>
              </Table.Tr>
            </Table.Tbody>
          </Table>
          <Text size="xs" c="dimmed" mt="xs">
            Knowledge base: {Object.entries(result.versions).map(([k, v]) => `${k} ${v}`).join(" · ")}
          </Text>
        </Accordion.Panel>
      </Accordion.Item>
    </Accordion>
  );
}
