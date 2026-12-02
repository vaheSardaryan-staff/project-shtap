import { Avatar, Badge, Card, Group, Stack, Switch, Text, Title } from "@mantine/core";
import { useState } from "react";
import { api } from "../api/client";
import type { StaffMember, User } from "../api/types";
import { initials } from "./Layout";

const RANK_LABEL: Record<number, string> = { 1: "First response · nurses", 2: "Physicians", 3: "Senior on-call" };

export function RosterPanel({ roster, user, onChange }: { roster: StaffMember[]; user: User; onChange: (m: StaffMember) => void }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const toggle = async (m: StaffMember) => {
    setBusy(m.staff_id);
    setError(null);
    try {
      onChange(await api.setDuty(m.staff_id, !m.on_duty));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const ranks = [...new Set(roster.map((m) => m.escalation_rank))];
  return (
    <Card component="section" aria-labelledby="roster-title">
      <Title order={4} id="roster-title">On-duty roster</Title>
      <Text size="xs" c="dimmed" mb="sm">Alerts start at rank 1 and escalate upwards if nobody responds. Critical alerts go to physicians first, and to a nurse if no physician is on duty.</Text>
      <Stack gap="md">
        {ranks.map((rank) => (
          <div key={rank}>
            <Text size="xs" tt="uppercase" fw={700} c="dimmed" mb={6}>{RANK_LABEL[rank] ?? `Rank ${rank}`}</Text>
            <Stack gap={8}>
              {roster.filter((m) => m.escalation_rank === rank).map((m) => {
                const canEdit = user.role === "admin" || user.staff_id === m.staff_id;
                const me = user.staff_id === m.staff_id;
                return (
                  <Group key={m.staff_id} justify="space-between" wrap="nowrap">
                    <Group gap="sm" wrap="nowrap" style={{ minWidth: 0 }}>
                      <Avatar color={m.on_duty ? "brand" : "gray"} radius="xl" size={36}>{initials(m.name)}</Avatar>
                      <div style={{ minWidth: 0 }}>
                        <Group gap={4} wrap="nowrap">
                          <Text size="sm" fw={500} truncate c={m.on_duty ? undefined : "dimmed"}>{m.name.replace(/ \(.*\)/, "")}</Text>
                          {me && <Badge size="xs" variant="light">you</Badge>}
                        </Group>
                        <Group gap={4}>{m.languages.map((l) => <Badge key={l} size="xs" variant="default" tt="uppercase">{l}</Badge>)}</Group>
                      </div>
                    </Group>
                    <Switch checked={m.on_duty} disabled={!canEdit || busy === m.staff_id} onChange={() => toggle(m)}
                      aria-label={`${m.on_duty ? "End" : "Start"} shift for ${m.name}`} color="teal" size="md" />
                  </Group>
                );
              })}
            </Stack>
          </div>
        ))}
      </Stack>
      {error && <Text className="text-danger" size="sm" mt="sm" role="alert">{error}</Text>}
    </Card>
  );
}
