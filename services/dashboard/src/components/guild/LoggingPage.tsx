"use client";

import { useState, useTransition } from "react";
import type { components } from "@fm01/api";
import {
  AddButton,
  Button,
  Checkbox,
  DataTable,
  Divider,
  Field,
  InlineNotice,
  MultiSelect,
  PageTitle,
  SearchIcon,
  Section,
  Select,
  TextInput,
  Toggle,
  UnsavedChangesBar,
  useDirtyState,
  XIcon,
  type UnsavedCopy,
} from "@/components/ui";
import {
  resetLogConfigAction,
  saveLogConfigAction,
  saveLogModulesAction,
  setLogEventChannelAction,
} from "@/lib/guild-actions";
import { format, type Dictionary } from "@/lib/i18n";
import {
  ALL_LOG_EVENTS,
  ALL_LOG_MODULES,
  computeModulesDiff,
  expandEnabledModules,
  LOG_EVENT_CATEGORIES,
  logEventLabel,
} from "@/lib/log-events";

type S = components["schemas"];

type Props = {
  guildId: string;
  title: string;
  config: S["LogConfig"];
  channels: S["GuildChannel"][];
  copy: Dictionary["pages"]["logging"];
  common: Dictionary["common"];
  unsaved: UnsavedCopy;
  removeLabel: string;
};

const TEXT_TYPES = ["text", "news"];
const IGNORABLE_TYPES = ["text", "news", "voice", "forum", "category"];

const formOf = (config: S["LogConfig"]) => ({
  enabled: config.enabled ?? true,
  channelId: config.channel_id ?? null,
  webhook: config.webhook_url ?? "",
  ignored: config.excluded_channels ?? [],
});

export default function LoggingPage(props: Props) {
  const { guildId, config, channels, copy, common } = props;

  const channelOptions = (types: string[]) =>
    channels.filter((c) => types.includes(c.type)).map((c) => ({ value: c.id, label: `# ${c.name}` }));
  const textChannels = channelOptions(TEXT_TYPES);
  const channelName = (id: string) => `# ${channels.find((c) => c.id === id)?.name ?? id}`;
  // A saved channel that's gone (or of another type) still has to show, so it can be seen and cleared.
  const withSaved = (id: string | null) =>
    id && !textChannels.some((o) => o.value === id) ? [...textChannels, { value: id, label: channelName(id) }] : textChannels;

  // Channel settings, saved by the section's own button.
  const form = useDirtyState(formOf(config));
  const [formError, setFormError] = useState<string | null>(null);
  const [formPending, startForm] = useTransition();
  const [confirmReset, setConfirmReset] = useState(false);
  const change = (patch: Partial<ReturnType<typeof formOf>>) => form.setDraft((draft) => ({ ...draft, ...patch }));

  // Events, saved from the unsaved-changes bar.
  const events = useDirtyState(expandEnabledModules(config.modules ?? [ALL_LOG_MODULES]));
  const [eventsError, setEventsError] = useState<string | null>(null);
  const [eventsPending, startEvents] = useTransition();
  const [query, setQuery] = useState("");

  const [newEvent, setNewEvent] = useState<string | null>(null);
  const [newChannel, setNewChannel] = useState<string | null>(null);
  const [overrideError, setOverrideError] = useState<string | null>(null);
  const [overridePending, startOverride] = useTransition();

  function saveForm() {
    const sent = form.draft;
    setFormError(null);
    startForm(async () => {
      const result = await saveLogConfigAction(guildId, {
        enabled: sent.enabled,
        channel_id: sent.channelId,
        webhook_url: sent.webhook.trim() || null,
        excluded_channels: sent.ignored,
      });
      if (result.ok) form.markSaved(formOf(result.data), sent);
      else setFormError(result.error);
    });
  }

  function reset() {
    if (!confirmReset) return setConfirmReset(true);
    setConfirmReset(false);
    setFormError(null);
    startForm(async () => {
      const result = await resetLogConfigAction(guildId);
      if (!result.ok) return setFormError(result.error);
      // What the API answers for a server without a configuration.
      form.markSaved({ enabled: false, channelId: null, webhook: "", ignored: [] });
      events.markSaved(new Set(ALL_LOG_EVENTS));
    });
  }

  function saveEvents() {
    const sent = events.draft;
    setEventsError(null);
    startEvents(async () => {
      const result = await saveLogModulesAction(guildId, computeModulesDiff(events.saved, sent));
      if (result.ok) events.markSaved(expandEnabledModules(result.data.modules ?? []), sent);
      else setEventsError(result.error);
    });
  }

  function setOverride(event: string, channelId: string | null) {
    setOverrideError(null);
    startOverride(async () => {
      const result = await setLogEventChannelAction(guildId, event, channelId);
      if (!result.ok) return setOverrideError(result.error);
      if (channelId) {
        setNewEvent(null);
        setNewChannel(null);
      }
    });
  }

  function toggleEvent(event: string, checked: boolean) {
    events.setDraft((draft) => {
      const next = new Set(draft);
      if (checked) next.add(event);
      else next.delete(event);
      return next;
    });
  }

  const allSelected = ALL_LOG_EVENTS.every((event) => events.draft.has(event));
  const needle = query.trim().toLowerCase();
  const shown = LOG_EVENT_CATEGORIES.map((category) => ({
    ...category,
    matches: category.events.filter((event) => logEventLabel(event).toLowerCase().includes(needle)),
  })).filter((category) => category.matches.length > 0);
  const overrides = Object.entries(config.channels ?? {});

  return (
    <>
      <PageTitle>{props.title}</PageTitle>

      <Section
        title={copy.logging}
        description={copy.loggingDescription}
        action={<Toggle aria-label={copy.logging} checked={form.draft.enabled} onChange={(enabled) => change({ enabled })} />}
      >
        <Field label={copy.logChannel}>
          <Select
            clearable
            options={withSaved(form.draft.channelId)}
            value={form.draft.channelId}
            onChange={(channelId) => change({ channelId })}
            placeholder={common.selectChannel}
          />
        </Field>
        <Field label={copy.webhook}>
          <TextInput
            value={form.draft.webhook}
            onChange={(webhook) => change({ webhook })}
            onClear={() => change({ webhook: "" })}
            placeholder={copy.webhookAuto}
          />
        </Field>
        <Field label={copy.ignoredChannels} hint={copy.ignoredHint}>
          <MultiSelect
            options={channelOptions(IGNORABLE_TYPES)}
            value={form.draft.ignored}
            onChange={(ignored) => change({ ignored })}
            placeholder={common.addChannel}
          />
        </Field>
        <div className="flex gap-2.5">
          <Button onClick={saveForm} disabled={formPending}>
            {formPending ? props.unsaved.saving : common.save}
          </Button>
          <Button
            variant={confirmReset ? "danger" : "outline"}
            onClick={reset}
            onBlur={() => setConfirmReset(false)}
            disabled={formPending}
          >
            {confirmReset ? `${copy.reset}?` : copy.reset}
          </Button>
        </div>
        {formError && <InlineNotice>{formError}</InlineNotice>}
      </Section>

      <Divider />

      <Section title={copy.events} description={copy.eventsDescription}>
        <div className="flex items-center gap-2.5">
          <Button onClick={() => events.setDraft(new Set(allSelected ? [] : ALL_LOG_EVENTS))}>
            {allSelected ? copy.deselectAll : copy.selectAll}
          </Button>
          <span className="text-xs text-text-muted">
            {format(copy.selected, {
              count: ALL_LOG_EVENTS.filter((event) => events.draft.has(event)).length,
              total: ALL_LOG_EVENTS.length,
            })}
          </span>
        </div>
        <div className="rounded-lg border border-field-border bg-field-fill p-3">
          <TextInput
            value={query}
            onChange={setQuery}
            placeholder={copy.searchEvents}
            aria-label={copy.searchEvents}
            suffix={<SearchIcon />}
          />
          <div className="mt-2 flex max-h-[380px] flex-col gap-2 overflow-y-auto">
            {shown.map((category) => (
              <fieldset key={category.key} className="flex flex-col items-start gap-1.5">
                <legend className="mb-1.5 flex w-full justify-between pr-1 text-[11px] font-semibold text-text-muted">
                  <span>{copy.categories[category.key]}</span>
                  <span>
                    {category.events.filter((event) => events.draft.has(event)).length} / {category.events.length}
                  </span>
                </legend>
                {category.matches.map((event) => (
                  <Checkbox key={event} checked={events.draft.has(event)} onChange={(checked) => toggleEvent(event, checked)}>
                    {logEventLabel(event)}
                  </Checkbox>
                ))}
              </fieldset>
            ))}
          </div>
        </div>
      </Section>

      <Divider />

      <Section title={copy.perEvent} description={copy.perEventDescription}>
        <DataTable
          aria-label={copy.perEvent}
          rows={overrides}
          rowKey={([event]) => event}
          empty={copy.noOverrides}
          columns={[
            { key: "event", header: copy.event, cell: ([event]) => logEventLabel(event) },
            { key: "channel", header: common.channel, cell: ([, id]) => channelName(id) },
            {
              key: "remove",
              header: null,
              className: "w-10 text-right",
              cell: ([event]) => (
                <button
                  type="button"
                  aria-label={format(props.removeLabel, { name: logEventLabel(event) })}
                  disabled={overridePending}
                  onClick={() => setOverride(event, null)}
                  className="text-text-nav hover:text-text disabled:opacity-40"
                >
                  <XIcon />
                </button>
              ),
            },
          ]}
        />
        <div className="grid grid-cols-[1fr_1fr_auto] items-end gap-2.5">
          <Field label={copy.event}>
            <Select
              searchable
              options={ALL_LOG_EVENTS.filter((event) => !config.channels?.[event]).map((event) => ({
                value: event as string,
                label: logEventLabel(event),
              }))}
              value={newEvent}
              onChange={setNewEvent}
              placeholder={copy.selectEvent}
            />
          </Field>
          <Field label={common.channel}>
            <Select options={textChannels} value={newChannel} onChange={setNewChannel} placeholder={common.selectChannel} />
          </Field>
          <AddButton
            disabled={!newEvent || !newChannel || overridePending}
            onClick={() => newEvent && newChannel && setOverride(newEvent, newChannel)}
          />
        </div>
        {overrideError && <InlineNotice>{overrideError}</InlineNotice>}
      </Section>

      <UnsavedChangesBar
        dirty={events.isDirty}
        saving={eventsPending}
        error={eventsError}
        copy={props.unsaved}
        onReset={() => {
          events.reset();
          setEventsError(null);
        }}
        onSave={saveEvents}
      />
    </>
  );
}
