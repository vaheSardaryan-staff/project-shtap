import { Alert, Anchor, Badge, Button, Card, Code, Group, PasswordInput, SimpleGrid, Stack, Text, TextInput, ThemeIcon, Title } from "@mantine/core";
import { IconAlertCircle, IconLock } from "@tabler/icons-react";
import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";

const DEMO_USERS = [
  ["dr.grigoryan", "ED physician", "physician"],
  ["nurse.hakobyan", "Triage nurse", "nurse"],
  ["dr.sargsyan", "Senior on-call", "physician"],
  ["admin", "Administrator · audit log", "admin"],
] as const;

export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/staff";
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (user) return <Navigate to={from} replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username.trim(), password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <SimpleGrid cols={{ base: 1, md: 2 }} maw={860} mx="auto" mt="xl" spacing="lg">
      <Card padding="xl" component="section" aria-labelledby="login-title">
        <ThemeIcon size={48} radius="md" variant="light" mb="md"><IconLock size={26} /></ThemeIcon>
        <Title order={2} id="login-title">Staff sign in</Title>
        <Text c="dimmed" size="sm" mb="lg">Alerts, roster and audit log are for clinical staff only. Patients never need to sign in.</Text>
        <form onSubmit={submit}>
          <Stack>
            <TextInput label="Username" autoComplete="username" value={username} onChange={(e) => setUsername(e.currentTarget.value)} required />
            <PasswordInput label="Password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.currentTarget.value)} required />
            <Button type="submit" loading={busy} size="md" fullWidth>Sign in</Button>
            {error && <Alert color="red" icon={<IconAlertCircle size={18} />} role="alert">{error}</Alert>}
          </Stack>
        </form>
      </Card>
      <Card padding="xl" bg="var(--mantine-color-default-hover)">
        <Title order={4}>Demo accounts</Title>
        <Text size="sm" c="dimmed" mb="md">Seeded in development only, refused in production. Password <Code>demo1234</Code>. Click one to fill the form.</Text>
        <Stack gap="sm">
          {DEMO_USERS.map(([u, role, kind]) => (
            <Group key={u} justify="space-between">
              <Anchor component="button" type="button" fw={600} onClick={() => { setUsername(u); setPassword("demo1234"); }}>{u}</Anchor>
              <Badge variant="light" color={kind === "admin" ? "grape" : kind === "nurse" ? "teal" : "blue"}>{role}</Badge>
            </Group>
          ))}
        </Stack>
      </Card>
    </SimpleGrid>
  );
}
