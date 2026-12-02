import { Alert, Badge, Card, Grid, Group, SegmentedControl, SimpleGrid, Stack, Text, ThemeIcon, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { IconAlertTriangle, IconBellRinging, IconInbox, IconUserOff } from "@tabler/icons-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import type { Alert as AlertT } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { AlertCard } from "../components/AlertCard";
import { RosterPanel } from "../components/RosterPanel";
import { useLiveAlerts } from "../hooks/useLiveAlerts";

type Filter = "open" | "mine" | "all";

const CONNECTION = {
  connecting: { label: "Connecting…", color: "gray" },
  open: { label: "Live", color: "teal" },
  reconnecting: { label: "Reconnecting…", color: "yellow" },
  closed: { label: "Offline", color: "red" },
} as const;

function Kpi({ value, label, color, icon: Icon }: { value: number; label: string; color: string; icon: typeof IconInbox }) {
  return (
    <Card padding="md" style={{ borderTop: `4px solid var(--mantine-color-${color}-6)` }}>
      <Group justify="space-between" wrap="nowrap">
        <div>
          <Text fz={28} fw={800} lh={1}>{value}</Text>
          <Text size="xs" c="dimmed" tt="uppercase" fw={700} mt={4}>{label}</Text>
        </div>
        <ThemeIcon size={40} radius="md" variant="light" color={color}><Icon size={22} /></ThemeIcon>
      </Group>
    </Card>
  );
}

export function StaffDashboardPage() {
  const { user } = useAuth();
  const { alerts, staff, roster, connection, error, fresh, upsertAlert, upsertStaff } = useLiveAlerts();
  const [filter, setFilter] = useState<Filter>("open");
  const announced = useRef<Set<string>>(new Set());

  const open = useMemo(() => alerts.filter((a) => a.status !== "ACKNOWLEDGED"), [alerts]);
  const mine = open.filter((a) => a.assigned_to && a.assigned_to === user?.staff_id);
  const count = (p: string) => open.filter((a) => a.priority === p).length;
  const unassigned = open.filter((a) => a.status === "UNASSIGNED").length;
  const shown = filter === "open" ? open : filter === "mine" ? mine : alerts;

  useEffect(() => {
    const base = "Shtap";
    document.title = open.length ? `(${open.length}) ${base}` : base;
    return () => { document.title = base; };
  }, [open.length]);

  useEffect(() => {
    for (const id of fresh) {
      const a = alerts.find((x) => x.alert_id === id);
      if (!a || announced.current.has(id) || a.priority === "NORMAL") continue;
      announced.current.add(id);
      notifications.show({ title: `${a.priority} alert`, message: a.title, color: a.priority === "CRITICAL" ? "red" : "orange",
        icon: <IconBellRinging size={18} />, autoClose: 8000 });
    }
  }, [fresh, alerts]);

  const acknowledge = async (alert: AlertT, note: string) => {
    upsertAlert(await api.acknowledge(alert.alert_id, note.trim() || undefined));
  };

  if (!user) return null;
  const conn = CONNECTION[connection];
  return (
    <Grid gap="lg">
      <Grid.Col span={{ base: 12, lg: 8 }}>
        <Stack gap="md">
          <Group justify="space-between" align="flex-end" wrap="wrap">
            <div>
              <Title order={2} fz={24}>Staff alerts</Title>
              <Text size="sm" c="dimmed">Urgent appointment requests are intercepted and routed here. Unacknowledged alerts escalate up the on-call chain.</Text>
            </div>
            <Badge variant="dot" color={conn.color} size="lg" role="status" aria-live="polite"
              className={connection === "open" ? undefined : "pulse"}>{conn.label}</Badge>
          </Group>

          <SimpleGrid cols={{ base: 2, sm: 4 }} spacing="sm" aria-label="Open alerts by priority">
            <Kpi value={count("CRITICAL")} label="Critical" color="red" icon={IconAlertTriangle} />
            <Kpi value={count("HIGH")} label="High" color="orange" icon={IconBellRinging} />
            <Kpi value={count("NORMAL")} label="Normal" color="yellow" icon={IconInbox} />
            <Kpi value={unassigned} label="Unassigned" color={unassigned ? "red" : "gray"} icon={IconUserOff} />
          </SimpleGrid>

          <SegmentedControl value={filter} onChange={(v) => setFilter(v as Filter)} aria-label="Filter alerts" w="fit-content"
            data={[{ value: "open", label: `Waiting (${open.length})` }, { value: "mine", label: `Mine (${mine.length})` },
              { value: "all", label: `All (${alerts.length})` }]} />

          {error && <Alert color="red" role="alert">{error}</Alert>}
          {unassigned > 0 && (
            <Alert color="red" variant="light" role="alert" icon={<IconUserOff size={20} />} data-testid="duty-banner"
              title={roster.some((s) => s.on_duty) ? "No eligible clinician is on duty" : "No clinician is on duty"}>
              {unassigned === 1 ? "1 alert is" : `${unassigned} alerts are`} waiting and will be delivered as soon as someone
              starts a shift in the roster.
            </Alert>
          )}
          {!user.staff_id && <Alert color="blue" variant="light">Signed in as administrator: only rostered clinicians can acknowledge alerts.</Alert>}

          {shown.length === 0 ? (
            <Card padding="xl">
              <Stack align="center" gap="xs" py="lg">
                <ThemeIcon size={56} radius="xl" variant="light" color="teal"><IconInbox size={30} /></ThemeIcon>
                <Text fw={600}>{alerts.length === 0 ? "No alerts yet" : "Nothing waiting here"}</Text>
                <Text size="sm" c="dimmed" ta="center" maw={420}>
                  {alerts.length === 0
                    ? "Open the Symptom checker in another tab and click Request appointment with an urgent example such as “Possible stroke”. The alert appears here instantly."
                    : "All alerts in this view have been handled."}
                </Text>
              </Stack>
            </Card>
          ) : shown.map((a) => (
            <AlertCard key={a.alert_id} alert={a} staff={staff} canAcknowledge={Boolean(user.staff_id)}
              isMine={a.assigned_to === user.staff_id} fresh={fresh.has(a.alert_id)} onAcknowledge={acknowledge} />
          ))}
        </Stack>
      </Grid.Col>
      <Grid.Col span={{ base: 12, lg: 4 }}>
        <div style={{ position: "sticky", top: 80 }}>
          <RosterPanel roster={roster} user={user} onChange={upsertStaff} />
        </div>
      </Grid.Col>
    </Grid>
  );
}
