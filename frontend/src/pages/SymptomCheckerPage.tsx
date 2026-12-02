import {
  Accordion, Alert, Badge, Button, Card, Chip, Grid, Group, NumberInput, SegmentedControl, Select, SimpleGrid,
  Stack, Text, Textarea, ThemeIcon, Title,
} from "@mantine/core";
import { IconAlertCircle, IconCalendarPlus, IconHistory, IconStethoscope, IconUser, IconWaveSine } from "@tabler/icons-react";
import { useRef, useState } from "react";
import { api } from "../api/client";
import type { BookingResponse, Lang, PatientInfo, TriageResponse } from "../api/types";
import { ResultCard } from "../components/ResultCard";
import { EXAMPLES, LANG_NAMES, RESULT_TEXT, t } from "../i18n/patient";

const COMORBIDITIES = [
  { key: "diabetes", label: "Diabetes" },
  { key: "heart_disease", label: "Heart disease" },
  { key: "hypertension", label: "High blood pressure" },
  { key: "asthma", label: "Asthma" },
  { key: "copd", label: "COPD" },
  { key: "immunocompromised", label: "Weakened immunity" },
];

function newPatientId(): string {
  return `WEB-${crypto.getRandomValues(new Uint32Array(1))[0]!.toString(36).toUpperCase()}`;
}

export function SymptomCheckerPage() {
  const [lang, setLang] = useState<Lang>("en");
  const [text, setText] = useState("");
  const [age, setAge] = useState<number | string>("");
  const [sex, setSex] = useState<string | null>(null);
  const [pregnant, setPregnant] = useState(false);
  const [postpartum, setPostpartum] = useState(false);
  const [conditions, setConditions] = useState<string[]>([]);
  const [busy, setBusy] = useState<"triage" | "book" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<TriageResponse | null>(null);
  const [booking, setBooking] = useState<BookingResponse | null>(null);
  const [resultText, setResultText] = useState("");
  const resultRef = useRef<HTMLDivElement>(null);

  const patient = (): PatientInfo => ({
    comorbidities: conditions,
    ...(age !== "" && { age_years: Number(age) }),
    ...(sex && { sex: sex as "female" | "male" }),
    ...(pregnant && { pregnant: true }),
    ...(postpartum && { postpartum: true }),
  });

  const run = async (kind: "triage" | "book") => {
    setBusy(kind);
    setError(null);
    try {
      const submitted = text.trim();
      const body = { text: submitted, language: lang, patient: patient() };
      if (kind === "triage") {
        setResult(await api.triage(body));
        setBooking(null);
      } else {
        const b = await api.book({ ...body, patient_id: newPatientId() });
        setResult(b.triage);
        setBooking(b);
      }
      setResultText(submitted);
      requestAnimationFrame(() => {
        if (window.innerWidth < 1200) resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const canSubmit = text.trim().length >= 2 && busy === null;
  const stale = result !== null && busy === null && (error !== null || text.trim() !== resultText);
  const detailCount = [age !== "", sex, pregnant, postpartum].filter(Boolean).length + conditions.length;

  return (
    <Grid gap="lg">
      <Grid.Col span={{ base: 12, lg: 5 }}>
        <Card component="section" aria-labelledby="checker-title">
          <Group justify="space-between" align="flex-start" mb="md" wrap="wrap" gap="sm">
            <Group gap="sm" wrap="nowrap">
              <ThemeIcon size={44} radius="md" variant="light"><IconStethoscope size={26} /></ThemeIcon>
              <div>
                <Title order={2} id="checker-title" fz={22}>{t("title", lang)}</Title>
                <Text size="sm" c="dimmed">{t("subtitle", lang)}</Text>
              </div>
            </Group>
          </Group>
          <SegmentedControl fullWidth mb="md" value={lang} onChange={(v) => setLang(v as Lang)} aria-label="Interface language"
            data={(Object.keys(LANG_NAMES) as Lang[]).map((l) => ({ value: l, label: LANG_NAMES[l] }))} />

          <form onSubmit={(e) => { e.preventDefault(); void run("triage"); }}>
            <Textarea label={t("symptoms", lang)} id="symptoms" placeholder={t("placeholder", lang)} value={text}
              onChange={(e) => setText(e.currentTarget.value)} autosize minRows={4} maxRows={10} maxLength={4000}
              size="md" description={`${text.length} / 4000 · Ctrl/⌘ + Enter`}
              onKeyDown={(e) => {
                if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && canSubmit) { e.preventDefault(); void run("triage"); }
              }} />

            <Text size="xs" c="dimmed" mt="md" mb={6}>{t("examples", lang)}</Text>
            <Group gap={6}>
              {EXAMPLES.map((ex) => (
                <Button key={ex.text} variant="default" size="compact-sm" radius="xl" title={ex.text}
                  onClick={() => setText(ex.text)}>{ex.label[lang]}</Button>
              ))}
            </Group>

            <Accordion variant="contained" radius="md" mt="lg">
              <Accordion.Item value="details">
                <Accordion.Control icon={<IconUser size={18} />}>
                  <Group gap={8}>{t("details", lang)}{detailCount > 0 && <Badge size="sm" variant="light">{detailCount}</Badge>}</Group>
                </Accordion.Control>
                <Accordion.Panel>
                  <SimpleGrid cols={{ base: 1, xs: 2 }} spacing="sm">
                    <NumberInput label={t("age", lang)} description={t("ageHelp", lang)} min={0} max={120} decimalScale={2}
                      value={age} onChange={setAge} id="age" />
                    <Select label={t("sex", lang)} placeholder={t("notSpecified", lang)} clearable value={sex} onChange={setSex}
                      data={[{ value: "female", label: t("female", lang) }, { value: "male", label: t("male", lang) }]} />
                  </SimpleGrid>
                  <Text size="sm" fw={500} mt="md" mb={6}>{t("conditions", lang)}</Text>
                  <Group gap={6}>
                    <Chip size="sm" checked={pregnant} onChange={setPregnant}>{t("pregnant", lang)}</Chip>
                    <Chip size="sm" checked={postpartum} onChange={setPostpartum}>{t("postpartum", lang)}</Chip>
                    <Chip.Group multiple value={conditions} onChange={setConditions}>
                      {COMORBIDITIES.map((c) => <Chip key={c.key} value={c.key} size="sm">{c.label}</Chip>)}
                    </Chip.Group>
                  </Group>
                </Accordion.Panel>
              </Accordion.Item>
            </Accordion>

            <SimpleGrid cols={{ base: 1, sm: 2, lg: 1 }} mt="lg" spacing="sm">
              <Stack gap={4}>
                <Button type="submit" size="lg" fullWidth disabled={!canSubmit} loading={busy === "triage"}
                  leftSection={<IconWaveSine size={20} />}>
                  {t("check", lang)}
                </Button>
                <Text size="xs" c="dimmed" ta="center">{t("checkHint", lang)}</Text>
              </Stack>
              <Stack gap={4}>
                <Button size="lg" variant="outline" fullWidth disabled={!canSubmit} loading={busy === "book"}
                  onClick={() => void run("book")} leftSection={<IconCalendarPlus size={20} />}>
                  {t("book", lang)}
                </Button>
                <Text size="xs" c="dimmed" ta="center">{t("bookHint", lang)}</Text>
              </Stack>
            </SimpleGrid>
            {error && <Alert color="red" mt="md" icon={<IconAlertCircle size={18} />} role="alert">{error}</Alert>}
          </form>
        </Card>
      </Grid.Col>

      <Grid.Col span={{ base: 12, lg: 7 }} ref={resultRef}>
        <Card component="section" aria-labelledby="result-title" aria-live="polite" mih={300}>
          <Title order={3} id="result-title" mb="md" fz={18}>{t("result", lang)}</Title>
          {result && stale && (
            <Alert color="gray" variant="light" mb="md" icon={<IconHistory size={18} />} title={RESULT_TEXT.previous[lang]}
              data-testid="stale-result">
              {error !== null ? RESULT_TEXT.previousFailed[lang] : RESULT_TEXT.previousEdited[lang]}
            </Alert>
          )}
          {result ? <div className={stale ? "result-stale" : undefined}><ResultCard result={result} booking={booking} lang={lang} /></div> : (
            <Stack align="center" justify="center" gap="xs" py={60}>
              <ThemeIcon size={64} radius="xl" variant="light" color="gray"><IconStethoscope size={34} /></ThemeIcon>
              <Text fw={600}>No assessment yet</Text>
              <Text size="sm" c="dimmed" ta="center" maw={380}>{t("subtitle", lang)}</Text>
              <Badge color="red" variant="light" size="lg" mt="sm">{t("emergency", lang)} 911 / 103</Badge>
            </Stack>
          )}
        </Card>
      </Grid.Col>
    </Grid>
  );
}
