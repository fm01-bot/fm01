"use client";

import { useState } from "react";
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
  useAction,
  useDirtyState,
  XIcon,
  type UnsavedCopy,
} from "@/components/ui";
import { isEqual } from "@/lib/equal";
import { resetLogConfigAction, saveLoggingPageAction } from "@/lib/guild-actions";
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

const draftOf = (config: S["LogConfig"]) => ({
  config: formOf(config),
  modules: expandEnabledModules(config.modules ?? [ALL_LOG_MODULES]),
  eventChannels: config.channels ?? {},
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

  const form = useDirtyState(draftOf(config), (draft) => ({
    ...draft,
    config: { ...draft.config, webhook: draft.config.webhook.trim(), ignored: new Set(draft.config.ignored) },
  }));
  const saving = useAction();
  const resetting = useAction();
  const [confirmReset, setConfirmReset] = useState(false);
  const [query, setQuery] = useState("");
  const [newEvent, setNewEvent] = useState<string | null>(null);
  const [newChannel, setNewChannel] = useState<string | null>(null);

  const change = (patch: Partial<ReturnType<typeof formOf>>) =>
    form.setDraft((draft) => ({ ...draft, config: { ...draft.config, ...patch } }));
  const setModules = (modules: Set<string>) => form.setDraft((draft) => ({ ...draft, modules }));

  function save() {
    const sent = form.draft;
    const { saved } = form;
    const webhook = sent.config.webhook.trim();
    const events = new Set([...Object.keys(saved.eventChannels), ...Object.keys(sent.eventChannels)]);
    saving.run(
      () =>
        saveLoggingPageAction(guildId, {
          config: isEqual(saved.config, sent.config)
            ? undefined
            : {
                enabled: sent.config.enabled,
                channel_id: sent.config.channelId,
                webhook_url: webhook || null,
                excluded_channels: sent.config.ignored,
              },
          modules: isEqual(saved.modules, sent.modules) ? undefined : computeModulesDiff(saved.modules, sent.modules),
          eventChannels: [...events]
            .filter((event) => saved.eventChannels[event] !== sent.eventChannels[event])
            .map((event) => ({ event, channelId: sent.eventChannels[event] ?? null })),
        }),
      () => form.markSaved({ ...sent, config: { ...sent.config, webhook } }, sent),
    );
  }

  function reset() {
    if (!confirmReset) return setConfirmReset(true);
    setConfirmReset(false);
    saving.clearError();
    resetting.run(
      () => resetLogConfigAction(guildId),
      // What the API answers for a server without a configuration.
      () => form.markSaved(draftOf({ enabled: false, channels: {}, excluded_channels: [], modules: [ALL_LOG_MODULES] })),
    );
  }

  function setEventChannel(event: string, channelId: string | null) {
    form.setDraft((draft) => {
      const eventChannels = { ...draft.eventChannels };
      if (channelId) eventChannels[event] = channelId;
      else delete eventChannels[event];
      return { ...draft, eventChannels };
    });
  }

  function toggleEvent(event: string, checked: boolean) {
    const next = new Set(form.draft.modules);
    if (checked) next.add(event);
    else next.delete(event);
    setModules(next);
  }

  const allSelected = ALL_LOG_EVENTS.every((event) => form.draft.modules.has(event));
  const needle = query.trim().toLowerCase();
  const shown = LOG_EVENT_CATEGORIES.map((category) => ({
    ...category,
    matches: category.events.filter((event) => logEventLabel(event).toLowerCase().includes(needle)),
  })).filter((category) => category.matches.length > 0);
  const overrides = Object.entries(form.draft.eventChannels);

  return (
    <>
      <PageTitle>{props.title}</PageTitle>

      <Section
        id="logging"
        title={copy.logging}
        description={copy.loggingDescription}
        action={<Toggle aria-label={copy.logging} checked={form.draft.config.enabled} onChange={(enabled) => change({ enabled })} />}
      >
        <Field label={copy.logChannel}>
          <Select
            clearable
            options={withSaved(form.draft.config.channelId)}
            value={form.draft.config.channelId}
            onChange={(channelId) => change({ channelId })}
            placeholder={common.selectChannel}
          />
        </Field>
        <Field label={copy.webhook}>
          <TextInput
            value={form.draft.config.webhook}
            onChange={(webhook) => change({ webhook })}
            onClear={() => change({ webhook: "" })}
            placeholder={copy.webhookAuto}
          />
        </Field>
        <Field label={copy.ignoredChannels} hint={copy.ignoredHint}>
          <MultiSelect
            options={channelOptions(IGNORABLE_TYPES)}
            value={form.draft.config.ignored}
            onChange={(ignored) => change({ ignored })}
            placeholder={common.addChannel}
          />
        </Field>
        <Button
          variant={confirmReset ? "danger" : "outline"}
          className="self-start"
          onClick={reset}
          onBlur={() => setConfirmReset(false)}
          disabled={saving.pending || resetting.pending}
        >
          {confirmReset ? `${copy.reset}?` : copy.reset}
        </Button>
        {resetting.error && <InlineNotice>{resetting.error}</InlineNotice>}
      </Section>

      <Divider />

      <Section id="events" title={copy.events} description={copy.eventsDescription}>
        <div className="flex items-center gap-2.5">
          <Button onClick={() => setModules(new Set(allSelected ? [] : ALL_LOG_EVENTS))}>
            {allSelected ? copy.deselectAll : copy.selectAll}
          </Button>
          <span className="text-xs text-text-muted">
            {format(copy.selected, {
              count: ALL_LOG_EVENTS.filter((event) => form.draft.modules.has(event)).length,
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
          <div className="mt-2 flex max-h-[23.75rem] flex-col gap-2 overflow-y-auto">
            {shown.map((category) => (
              <fieldset key={category.key} className="flex flex-col items-start gap-1.5">
                <legend className="mb-1.5 flex w-full justify-between pr-1 text-[0.6875rem] font-semibold text-text-muted">
                  <span>{copy.categories[category.key]}</span>
                  <span>
                    {category.events.filter((event) => form.draft.modules.has(event)).length} / {category.events.length}
                  </span>
                </legend>
                {category.matches.map((event) => (
                  <Checkbox key={event} checked={form.draft.modules.has(event)} onChange={(checked) => toggleEvent(event, checked)}>
                    {logEventLabel(event)}
                  </Checkbox>
                ))}
              </fieldset>
            ))}
          </div>
        </div>
      </Section>

      <Divider />

      <Section id="per-event" title={copy.perEvent} description={copy.perEventDescription}>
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
                  onClick={() => setEventChannel(event, null)}
                  className="text-text-nav hover:text-text"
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
              options={ALL_LOG_EVENTS.filter((event) => !form.draft.eventChannels[event]).map((event) => ({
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
            disabled={!newEvent || !newChannel}
            onClick={() => {
              if (!newEvent || !newChannel) return;
              setEventChannel(newEvent, newChannel);
              setNewEvent(null);
              setNewChannel(null);
            }}
          />
        </div>
      </Section>

      <UnsavedChangesBar
        dirty={form.isDirty}
        saving={saving.pending}
        error={saving.error}
        copy={props.unsaved}
        onReset={() => {
          form.reset();
          saving.clearError();
        }}
        onSave={save}
      />
    </>
  );
}
