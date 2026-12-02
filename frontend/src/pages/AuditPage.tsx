import { Badge, Button, Card, Code, Group, ScrollArea, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { IconRefresh, IconSearch } from "@tabler/icons-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { AuditEntry } from "../api/types";

const ACTION_COLOR: Record<string, string> = {
  auth: "blue", booking: "teal", alert: "orange", staff: "grape",
};

export function AuditPage() {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("");

  const load = useCallback(() => { api.audit(500).then(setEntries, (e: Error) => setError(e.message)); }, []);
  useEffect(load, [load]);

  const f = filter.trim().toLowerCase();
  const shown = f ? entries.filter((e) => [e.actor, e.action, e.entity_id, e.detail].some((s) => s.toLowerCase().includes(f))) : entries;

  return (
    <Stack gap="md">
      <Group justify="space-between" align="flex-end">
        <div>
          <Title order={2} fz={24}>Audit log</Title>
          <Text size="sm" c="dimmed">Append-only record of logins, bookings, alert dispatch, escalation, acknowledgement and duty changes.</Text>
        </div>
        <Button variant="default" leftSection={<IconRefresh size={16} />} onClick={load}>Refresh</Button>
      </Group>
      <TextInput leftSection={<IconSearch size={16} />} placeholder="Filter by actor, action, id…" value={filter}
        onChange={(e) => setFilter(e.currentTarget.value)} aria-label="Filter" />
      {error && <Text className="text-danger">{error}</Text>}
      <Card padding={0}>
        <ScrollArea>
          <Table striped highlightOnHover verticalSpacing="xs" miw={760}>
            <Table.Thead><Table.Tr><Table.Th>Time</Table.Th><Table.Th>Actor</Table.Th><Table.Th>Action</Table.Th><Table.Th>Entity</Table.Th><Table.Th>Detail</Table.Th></Table.Tr></Table.Thead>
            <Table.Tbody>
              {shown.map((e) => (
                <Table.Tr key={e.id ?? `${e.at}-${e.action}`}>
                  <Table.Td style={{ whiteSpace: "nowrap" }}>{new Date(e.at).toLocaleString()}</Table.Td>
                  <Table.Td fw={500}>{e.actor}</Table.Td>
                  <Table.Td><Badge variant="light" tt="none" color={ACTION_COLOR[e.action.split(".")[0] ?? ""] ?? "gray"}>{e.action}</Badge></Table.Td>
                  <Table.Td style={{ whiteSpace: "nowrap" }}>{e.entity_type} <Code>{e.entity_id}</Code></Table.Td>
                  <Table.Td c="dimmed">{e.detail}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </ScrollArea>
      </Card>
    </Stack>
  );
}
