import {
  ActionIcon, AppShell, Avatar, Badge, Box, Burger, Button, Group, Menu, NavLink as MNavLink, Stack, Text, Tooltip,
  UnstyledButton, useComputedColorScheme, useMantineColorScheme,
} from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import {
  IconBook2, IconChevronDown, IconHeartbeat, IconLayoutDashboard, IconLogout, IconMoon, IconShieldCheck, IconSun,
} from "@tabler/icons-react";
import { useEffect, useState, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";

function ServerStatus() {
  const [state, setState] = useState<"checking" | "ok" | "down">("checking");
  useEffect(() => {
    let alive = true;
    const check = () => api.health().then(
      (h) => alive && setState(h.status === "ok" ? "ok" : "down"),
      () => alive && setState("down"),
    );
    void check();
    const id = setInterval(check, 30_000);
    return () => { alive = false; clearInterval(id); };
  }, []);
  const color = { checking: "gray", ok: "teal", down: "red" }[state];
  const label = { checking: "Connecting…", ok: "Online", down: "Server unreachable" }[state];
  return (
    <Badge variant="dot" color={color} size="lg" role="status" visibleFrom="sm">{label}</Badge>
  );
}

function ThemeToggle() {
  const { setColorScheme } = useMantineColorScheme();
  const scheme = useComputedColorScheme("light");
  return (
    <Tooltip label={scheme === "dark" ? "Light mode" : "Dark mode"}>
      <ActionIcon variant="default" size="lg" aria-label="Toggle colour scheme"
        onClick={() => setColorScheme(scheme === "dark" ? "light" : "dark")}>
        {scheme === "dark" ? <IconSun size={18} /> : <IconMoon size={18} />}
      </ActionIcon>
    </Tooltip>
  );
}

const LINKS = [
  { to: "/", label: "Symptom checker", icon: IconHeartbeat },
  { to: "/staff", label: "Staff dashboard", icon: IconLayoutDashboard },
  { to: "/knowledge", label: "Knowledge base", icon: IconBook2 },
];

export function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [opened, { toggle, close }] = useDisclosure(false);
  const links = [...LINKS, ...(user?.role === "admin" ? [{ to: "/audit", label: "Audit log", icon: IconShieldCheck }] : [])];
  const active = (to: string) => (to === "/" ? location.pathname === "/" : location.pathname.startsWith(to));

  useEffect(close, [location.pathname, close]);

  return (
    <AppShell header={{ height: 64 }} navbar={{ width: 260, breakpoint: "md", collapsed: { desktop: true, mobile: !opened } }}
      padding="md" className="app-bg">
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap" maw={1360} mx="auto">
          <Group gap="lg" wrap="nowrap">
            <Burger opened={opened} onClick={toggle} hiddenFrom="md" size="sm" aria-label="Open menu" />
            <UnstyledButton component={NavLink} to="/" aria-label="Shtap home">
              <Group gap={10} wrap="nowrap">
                <Box className="brand-mark" w={34} h={34} style={{ borderRadius: 9, display: "grid", placeItems: "center" }}>
                  <IconHeartbeat size={20} color="white" stroke={2.2} />
                </Box>
                <div>
                  <Text fw={800} size="lg" lh={1.1}>Shtap</Text>
                  <Text size="xs" c="dimmed" lh={1.1}>շտապ · clinical triage</Text>
                </div>
              </Group>
            </UnstyledButton>
            <Group gap={4} visibleFrom="md" component="nav" aria-label="Main">
              {links.map((l) => (
                <Button key={l.to} component={NavLink} to={l.to} variant={active(l.to) ? "light" : "subtle"}
                  color={active(l.to) ? "brand" : "gray"} leftSection={<l.icon size={17} />} size="sm">
                  {l.label}
                </Button>
              ))}
            </Group>
          </Group>
          <Group gap="sm" wrap="nowrap">
            <ServerStatus />
            <ThemeToggle />
            {user ? (
              <Menu position="bottom-end" width={240}>
                <Menu.Target>
                  <UnstyledButton aria-label="Account menu">
                    <Group gap={8} wrap="nowrap">
                      <Avatar color="brand" radius="xl" size={34}>{initials(user.display_name)}</Avatar>
                      <Box visibleFrom="sm">
                        <Text size="sm" fw={600} lh={1.2} maw={180} truncate>{user.display_name}</Text>
                        <Text size="xs" c="dimmed" lh={1.2} tt="capitalize">{user.role}</Text>
                      </Box>
                      <IconChevronDown size={14} />
                    </Group>
                  </UnstyledButton>
                </Menu.Target>
                <Menu.Dropdown>
                  <Menu.Label>Signed in as {user.username}</Menu.Label>
                  <Menu.Item leftSection={<IconLogout size={16} />} color="red" onClick={() => { logout(); navigate("/"); }}>
                    Sign out
                  </Menu.Item>
                </Menu.Dropdown>
              </Menu>
            ) : (
              <Button component={NavLink} to="/login" variant="default" size="sm">Staff sign in</Button>
            )}
          </Group>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="md">
        {opened && (
          <Stack gap={4} component="nav" aria-label="Mobile">
            {links.map((l) => (
              <MNavLink key={l.to} component={NavLink} to={l.to} label={l.label} active={active(l.to)}
                leftSection={<l.icon size={18} />} className="nav-link" />
            ))}
          </Stack>
        )}
      </AppShell.Navbar>

      <AppShell.Main>
        <Box maw={1360} mx="auto" id="main">{children}</Box>
        <Text ta="center" size="xs" c="dimmed" mt="xl" pb="md">
          Clinical decision-support prototype, not a certified medical device. In an emergency call 911 / 103.
        </Text>
      </AppShell.Main>
    </AppShell>
  );
}

export function initials(name: string): string {
  const words = name.replace(/\(.*\)/, "").replace(/^(Dr\.|Triage Nurse)\s*/i, "").trim().split(/\s+/);
  return words.slice(-2).map((w) => w[0] ?? "").join("").toUpperCase() || "?";
}
