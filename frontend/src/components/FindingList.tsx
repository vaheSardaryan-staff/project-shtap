import { Badge, Group, Text, Tooltip } from "@mantine/core";
import type { Finding } from "../api/types";

type Variant = "present" | "negated" | "historical";

export function FindingList({ findings, variant = "present" }: { findings: Finding[]; variant?: Variant }) {
  return (
    <Group gap={8}>
      {findings.map((f) => {
        const tip = variant === "negated" ? `Negated by “${f.negation_cue}”`
          : variant === "historical" ? `Past history: “${f.temporal_cue}”`
          : `SNOMED CT ${f.sctid} · ${f.fsn} · “${f.evidence}”`;
        return (
          <Tooltip key={f.key} label={tip} multiline maw={320} withArrow>
            <Badge size="lg" radius="md" tt="none" fw={500}
              variant={variant === "present" ? "light" : "outline"}
              color={variant === "present" ? "brand" : "gray"}
              td={variant === "negated" ? "line-through" : undefined}
              rightSection={variant === "historical" ? <Text span size="xs">{f.temporal_cue}</Text>
                : f.modifiers.length ? <Text span size="xs" c="dimmed">{f.modifiers.join(" · ")}</Text>
                : f.source === "semantic" ? <Text span size="xs" className="text-warning">approx.</Text> : null}>
              {f.term}
            </Badge>
          </Tooltip>
        );
      })}
    </Group>
  );
}
