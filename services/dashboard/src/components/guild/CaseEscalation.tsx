"use client";

import type { components } from "@fm01/api";
import {
  DurationInput,
  MAX_MUTE_SECONDS,
  MAX_WINDOW_SECONDS,
  MUTE_UNITS,
  WINDOW_UNITS,
} from "@/components/guild/DurationInput";
import {
  Button,
  Card,
  Field,
  Limit,
  MultiSelect,
  NumberStepper,
  Section,
  Select,
  TemplateTextArea,
  Toggle,
  useUiCopy,
  XIcon,
} from "@/components/ui";
import type { Dictionary } from "@/lib/i18n";

type S = components["schemas"];
type Copy = Dictionary["pages"]["moderation"];

type EscalationRule = {
  threshold: number;
  trigger_types: number[];
  window_seconds: number | null;
  action_type: number;
  action_duration_seconds: number | null;
  action_reason: string | null;
};

export type EscalationDraft = { enabled: boolean; rules: EscalationRule[] };

const MAX_ESCALATION_RULES = 20;

const normalizeRule = (rule: S["CaseEscalationRule"]): EscalationRule => ({
  threshold: rule.threshold,
  trigger_types: [...new Set(rule.trigger_types ?? [])].sort((a, b) => a - b),
  window_seconds: rule.window_seconds ?? null,
  action_type: rule.action_type,
  action_duration_seconds: rule.action_duration_seconds ?? null,
  action_reason: rule.action_reason?.trim() || null,
});

export const normalizeEscalation = (config: S["CaseEscalationConfig"]): EscalationDraft => ({
  enabled: config.enabled ?? false,
  rules: (config.rules ?? []).map(normalizeRule),
});

const CASE_TYPE_OPTIONS = [
  { value: 1, key: "warn" },
  { value: 2, key: "mute" },
  { value: 3, key: "kick" },
  { value: 4, key: "ban" },
  { value: 5, key: "softban" },
] as const;

const DEFAULT_ESCALATION_RULE: EscalationRule = {
  threshold: 3,
  trigger_types: [1],
  window_seconds: 86_400,
  action_type: 2,
  action_duration_seconds: 3_600,
  action_reason: null,
};

export function CaseEscalation({
  draft,
  onChange,
  copy,
}: {
  draft: EscalationDraft;
  onChange: (next: EscalationDraft) => void;
  copy: Copy;
}) {
  const ui = useUiCopy();
  const typeOptions = CASE_TYPE_OPTIONS.map((item) => ({ value: item.value as number, label: copy.types[item.key] }));

  function updateRule(index: number, patch: Partial<EscalationRule>) {
    onChange({
      ...draft,
      rules: draft.rules.map((rule, i) => (i === index ? { ...rule, ...patch } : rule)),
    });
  }

  function changeActionType(index: number, actionType: number) {
    const current = draft.rules[index];
    let duration = current.action_duration_seconds;
    if (actionType === 2) {
      duration = duration === null ? 3_600 : Math.min(MAX_MUTE_SECONDS, duration);
    } else if (actionType === 3 || actionType === 5) {
      duration = null;
    }
    updateRule(index, { action_type: actionType, action_duration_seconds: duration });
  }

  return (
    <Section
      id="case-escalation"
      title={<>{copy.caseEscalation}<Limit count={draft.rules.length} max={MAX_ESCALATION_RULES} /></>}
      description={copy.caseEscalationDescription}
      action={
        <Toggle
          aria-label={copy.caseEscalation}
          checked={draft.enabled}
          onChange={(enabled) => onChange({ ...draft, enabled })}
        />
      }
    >
      {draft.rules.length === 0 && <p className="text-sm text-text-muted">{copy.escalationNoRules}</p>}
      {draft.rules.map((rule, index) => {
        const title = copy.escalationRuleTitle.replace("{number}", String(index + 1));
        const hasDuration = rule.action_type === 1 || rule.action_type === 2 || rule.action_type === 4;
        const isMute = rule.action_type === 2;
        return (
          <Card key={index}>
            <div className="flex items-center justify-between gap-3">
              <h3 className="text-sm font-semibold">{title}</h3>
              <button
                type="button"
                aria-label={ui.remove.replace("{name}", title)}
                onClick={() => onChange({ ...draft, rules: draft.rules.filter((_, i) => i !== index) })}
                className="text-text-muted hover:text-text"
              >
                <XIcon />
              </button>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label={copy.escalationThreshold}>
                <NumberStepper
                  min={1}
                  max={100}
                  value={rule.threshold}
                  onChange={(n) => n !== null && updateRule(index, { threshold: n })}
                />
              </Field>
              <Field label={copy.escalationWindow}>
                <DurationInput
                  seconds={rule.window_seconds}
                  onChange={(window_seconds) => updateRule(index, { window_seconds })}
                  units={WINDOW_UNITS}
                  maxSeconds={MAX_WINDOW_SECONDS}
                  nullable
                  placeholder={copy.escalationAnyTime}
                  defaultUnit="hours"
                  labels={copy.units}
                />
              </Field>
            </div>
            <Field label={copy.escalationTriggerTypes}>
              <MultiSelect
                options={typeOptions}
                value={rule.trigger_types}
                onChange={(trigger_types) => updateRule(index, { trigger_types })}
                placeholder={copy.escalationAnyType}
              />
            </Field>
            <div className={`grid grid-cols-1 gap-3 ${hasDuration ? "sm:grid-cols-2" : ""}`}>
              <Field label={copy.escalationAction}>
                <Select
                  options={typeOptions}
                  value={rule.action_type}
                  onChange={(value) => value !== null && changeActionType(index, value)}
                />
              </Field>
              {hasDuration && (
                <Field label={copy.escalationDuration}>
                  <DurationInput
                    key={`${index}-${rule.action_type}`}
                    seconds={rule.action_duration_seconds}
                    onChange={(action_duration_seconds) => updateRule(index, { action_duration_seconds })}
                    units={isMute ? MUTE_UNITS : WINDOW_UNITS}
                    maxSeconds={isMute ? MAX_MUTE_SECONDS : MAX_WINDOW_SECONDS}
                    nullable={!isMute}
                    placeholder={rule.action_type === 4 ? copy.escalationPermanent : copy.escalationNoExpiry}
                    defaultUnit={isMute ? "hours" : "days"}
                    labels={copy.units}
                  />
                </Field>
              )}
            </div>
            <Field label={copy.escalationReason}>
              <TemplateTextArea
                singleLine
                value={rule.action_reason ?? ""}
                onChange={(value) => updateRule(index, { action_reason: value || null })}
                maxLength={500}
                placeholder={copy.escalationReasonPlaceholder}
                placeholders={copy.escalationPlaceholders}
              />
            </Field>
          </Card>
        );
      })}
      {draft.rules.length < MAX_ESCALATION_RULES && (
        <Button
          variant="outline"
          size="sm"
          className="self-start"
          onClick={() => onChange({ ...draft, rules: [...draft.rules, { ...DEFAULT_ESCALATION_RULE }] })}
        >
          {copy.escalationAddRule}
        </Button>
      )}
    </Section>
  );
}
