import { Badge, Card, Code, Group, Progress, ScrollArea, Select, Stack, Table, Tabs, Text, TextInput, Title } from "@mantine/core";
import { IconBook2, IconListCheck, IconSearch } from "@tabler/icons-react";
import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { Concept, Lang, RulesResponse } from "../api/types";
import { humanize, LEVEL_COLOR } from "../theme/theme";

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
    .filter((c) => !q || [c.sctid, c.key, c.fsn, c.body_system, ...Object.values(c.terms)].some((s) => s.toLowerCase().includes(q)))
    .sort((a, b) => b.acuity_weight - a.acuity_weight), [concepts, q]);
  const filteredRules = useMemo(() => (rules?.rules ?? [])
    .filter((r) => !q || [r.id, r.title, r.category, r.rationale, ...r.concepts].some((s) => s.toLowerCase().includes(q))), [rules, q]);

  return (
    <Stack gap="md">
      <div>
        <Title order={2} fz={24}>Knowledge base</Title>
        <Text size="sm" c="dimmed">
          Curated SNOMED CT subset and clinical inference rules, loaded from versioned YAML and validated at start-up.
          {rules && <> Rules <Code>{rules.version}</Code>.</>}
        </Text>
      </div>
      <Group>
        <TextInput leftSection={<IconSearch size={16} />} placeholder="Search code, term, rule…" value={query}
          onChange={(e) => setQuery(e.currentTarget.value)} style={{ flex: "1 1 260px" }} aria-label="Search" />
        <Select w={190} value={lang} onChange={(v) => setLang((v ?? "en") as Lang)} aria-label="Term language" allowDeselect={false}
          data={[{ value: "en", label: "English terms" }, { value: "ru", label: "Русские термины" }, { value: "hy", label: "Հայերեն տերմիններ" }]} />
      </Group>
      {error && <Text className="text-danger">{error}</Text>}
      <Card padding={0}>
        <Tabs defaultValue="concepts">
          <Tabs.List px="md" pt="xs">
            <Tabs.Tab value="concepts" leftSection={<IconBook2 size={16} />}>Concepts <Badge size="sm" variant="light" ml={4}>{filteredConcepts.length}</Badge></Tabs.Tab>
            <Tabs.Tab value="rules" leftSection={<IconListCheck size={16} />}>Rules <Badge size="sm" variant="light" ml={4}>{filteredRules.length}</Badge></Tabs.Tab>
          </Tabs.List>
          <Tabs.Panel value="concepts" p="md">
            <ScrollArea>
              <Table striped highlightOnHover verticalSpacing="xs" miw={720}>
                <Table.Thead><Table.Tr><Table.Th>SCTID</Table.Th><Table.Th>Term</Table.Th><Table.Th>Fully specified name</Table.Th><Table.Th>Body system</Table.Th><Table.Th w={170}>Acuity weight</Table.Th></Table.Tr></Table.Thead>
                <Table.Tbody>
                  {filteredConcepts.map((c) => (
                    <Table.Tr key={c.key}>
                      <Table.Td><Code>{c.sctid}</Code></Table.Td>
                      <Table.Td fw={500}>{c.term}</Table.Td>
                      <Table.Td c="dimmed">{c.fsn}</Table.Td>
                      <Table.Td><Badge variant="default" tt="none">{humanize(c.body_system)}</Badge></Table.Td>
                      <Table.Td>
                        <Group gap={8} wrap="nowrap">
                          <Progress aria-hidden value={c.acuity_weight} w={100} color={c.acuity_weight >= 70 ? "red" : c.acuity_weight >= 40 ? "orange" : "teal"} />
                          <Text size="sm" fw={600}>{c.acuity_weight}</Text>
                        </Group>
                      </Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </ScrollArea>
          </Tabs.Panel>
          <Tabs.Panel value="rules" p="md">
            <Stack gap={0}>
              {filteredRules.map((r) => (
                <div key={r.id} style={{ padding: "12px 0", borderBottom: "1px solid var(--mantine-color-default-border)" }}>
                  <Group gap={6} mb={4}>
                    <Text fw={600}>{r.title}</Text>
                    <Badge variant="default" tt="none">{humanize(r.category)}</Badge>
                    {r.floor && <Badge color={LEVEL_COLOR[r.floor as 1]} variant="light">at least P{r.floor}</Badge>}
                    {r.add > 0 && <Badge color="orange" variant="light">+{r.add}</Badge>}
                    {r.flags.map((f) => <Badge key={f} variant="outline" color="brand" tt="none">{humanize(f)}</Badge>)}
                  </Group>
                  <Text size="sm">{r.rationale}</Text>
                  <Text size="xs" c="dimmed" mt={2}><Code fz="xs">{r.id}</Code>{r.concepts.length > 0 && <> · {r.concepts.join(", ")}</>}</Text>
                </div>
              ))}
            </Stack>
          </Tabs.Panel>
        </Tabs>
      </Card>
    </Stack>
  );
}
