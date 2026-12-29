"use client";

import { useState } from "react";
import type { components } from "@fm01/api";
import {
  Field,
  fieldBox,
  FolderIcon,
  NumberStepper,
  RolePill,
  Section,
  Select,
  TextArea,
  TextInput,
  Toggle,
  ToggleRow,
  useField,
} from "@/components/ui";
import type { Dictionary } from "@/lib/i18n";

type S = components["schemas"];
type Copy = Dictionary["pages"]["moderation"];
export type PanelDefaults = { title: string; description: string; button: string };
type Common = Dictionary["common"];

export const ticketForm = (config: S["TicketConfig"]) => ({
  enabled: config.enabled ?? true,
  panel_channel_id: config.panel_channel_id ?? null,
  panel_title: config.panel_title ?? null,
  panel_description: config.panel_description ?? null,
  panel_button: config.panel_button ?? null,
  category_id: config.category_id ?? null,
  log_channel_id: config.log_channel_id ?? null,
  support_role_id: config.support_role_id ?? null,
  max_tickets: config.max_tickets ?? 1,
  dm_transcript: config.dm_transcript ?? true,
  topic_min_length: config.topic_min_length ?? 3,
  topic_max_length: config.topic_max_length ?? 100,
  description_min_length: config.description_min_length ?? 10,
  description_max_length: config.description_max_length ?? 1800,
});

export function Tickets({
  draft,
  change,
  panelDefaults,
  channels,
  roles,
  copy,
  common,
  children,
}: {
  channels: S["GuildChannel"][];
  /** Without `@everyone`. */
  roles: S["GuildRole"][];
  copy: Copy;
  common: Common;
  draft: ReturnType<typeof ticketForm>;
  change: (patch: Partial<ReturnType<typeof ticketForm>>) => void;
  /** What the bot posts for the texts left empty. */
  panelDefaults: PanelDefaults;
  children: React.ReactNode;
}) {
  // A saved ID that's gone still has to show, so it can be seen and cleared.
  const withSaved = <T extends { value: string; label: string }>(options: T[], id: string | null) =>
    id && !options.some((o) => o.value === id) ? [...options, { value: id, label: id }] : options;
  const categories = channels
    .filter((c) => c.type === "category")
    .map((c) => ({
      value: c.id,
      label: c.name,
      content: (
        <span className="inline-flex items-center gap-1.5">
          <FolderIcon className="size-3.5" />
          {c.name}
        </span>
      ),
    }));
  const textChannels = channels
    .filter((c) => c.type === "text" || c.type === "news")
    .map((c) => ({ value: c.id, label: `# ${c.name}` }));
  const roleOptions = roles.map((r) => ({ value: r.id, label: r.name, content: <RolePill role={r} /> }));

  // The API refuses blank texts. `null` is fm01's default.
  const text = (value: string) => (value.trim() ? value : null);

  return (
    <Section
      id="tickets"
      title={copy.tickets}
      description={copy.ticketsDescription}
      action={<Toggle aria-label={copy.tickets} checked={draft.enabled} onChange={(enabled) => change({ enabled })} />}
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Field label={copy.panelChannel}>
          <Select
            clearable
            options={withSaved(textChannels, draft.panel_channel_id)}
            value={draft.panel_channel_id}
            onChange={(panel_channel_id) => change({ panel_channel_id })}
            placeholder={common.selectChannel}
          />
        </Field>
        <Field label={copy.category}>
          <Select
            clearable
            options={withSaved(categories, draft.category_id)}
            value={draft.category_id}
            onChange={(category_id) => change({ category_id })}
          />
        </Field>
        <Field label={copy.logChannel}>
          <Select
            clearable
            options={withSaved(textChannels, draft.log_channel_id)}
            value={draft.log_channel_id}
            onChange={(log_channel_id) => change({ log_channel_id })}
            placeholder={common.selectChannel}
          />
        </Field>
        <Field label={copy.supportRole}>
          <Select
            clearable
            options={withSaved(roleOptions, draft.support_role_id)}
            value={draft.support_role_id}
            onChange={(support_role_id) => change({ support_role_id })}
            placeholder={common.selectRole}
          />
        </Field>
        <Field label={copy.maxOpen}>
          <NumberStepper min={0} value={draft.max_tickets} onChange={(n) => n !== null && change({ max_tickets: n })} />
        </Field>
        <Field label={copy.topicLength}>
          <LengthRange
            min={draft.topic_min_length}
            max={draft.topic_max_length}
            onMin={(topic_min_length) => change({ topic_min_length })}
            onMax={(topic_max_length) => change({ topic_max_length })}
            copy={copy}
          />
        </Field>
        <Field label={copy.descriptionLength}>
          <LengthRange
            min={draft.description_min_length}
            max={draft.description_max_length}
            onMin={(description_min_length) => change({ description_min_length })}
            onMax={(description_max_length) => change({ description_max_length })}
            copy={copy}
          />
        </Field>
      </div>
      {draft.panel_channel_id && (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Field label={copy.panelTitle}>
              <TextInput value={draft.panel_title ?? ""} onChange={(value) => change({ panel_title: text(value) })} maxLength={256} placeholder={panelDefaults.title} />
            </Field>
            <Field label={copy.panelButton}>
              <TextInput value={draft.panel_button ?? ""} onChange={(value) => change({ panel_button: text(value) })} maxLength={80} placeholder={panelDefaults.button} />
            </Field>
          </div>
          <Field label={copy.panelText}>
            <TextArea
              value={draft.panel_description ?? ""}
              onChange={(value) => change({ panel_description: text(value) })}
              maxLength={3000}
              placeholder={panelDefaults.description}
            />
          </Field>
        </>
      )}
      <ToggleRow title={copy.transcript} checked={draft.dm_transcript} onChange={(dm_transcript) => change({ dm_transcript })} />
      {children}
    </Section>
  );
}

/** "5 – 100" in one box. The API rejects a minimum above the maximum. */
function LengthRange({
  min,
  max,
  onMin,
  onMax,
  copy,
}: {
  min: number;
  max: number;
  onMin: (value: number) => void;
  onMax: (value: number) => void;
  copy: Copy;
}) {
  const field = useField();
  return (
    <div className={`flex h-[2.375rem] items-center gap-1.5 px-3 ${fieldBox}`}>
      <LengthInput id={field?.id} label={copy.minLength} value={min} lowest={0} onChange={onMin} />
      <span className="text-text-muted">–</span>
      <LengthInput label={copy.maxLength} value={max} lowest={1} onChange={onMax} />
    </div>
  );
}

function LengthInput({
  id,
  label,
  value,
  lowest,
  onChange,
}: {
  id?: string;
  label: string;
  value: number;
  lowest: number;
  onChange: (value: number) => void;
}) {
  // What is being typed. `null` shows the value.
  const [text, setText] = useState<string | null>(null);
  const clamp = (n: number) => Math.min(4000, Math.max(lowest, n));
  const shown = text ?? String(value);
  return (
    <input
      id={id}
      aria-label={label}
      inputMode="numeric"
      value={shown}
      // As wide as the digits, so the dash stays next to them.
      style={{ width: `${Math.max(shown.length, 1) + 1}ch` }}
      onChange={(event) => {
        const digits = event.target.value.replace(/\D/g, "").slice(0, 4);
        setText(digits);
        if (digits && clamp(Number(digits)) === Number(digits)) onChange(Number(digits));
      }}
      onBlur={() => {
        if (text) onChange(clamp(Number(text)));
        setText(null);
      }}
      className="min-w-0 bg-transparent outline-none"
    />
  );
}
