"use client";

import type { components } from "@fm01/api";
import { useState } from "react";
import {
  Button,
  DataTable,
  Divider,
  Field,
  PageTitle,
  Section,
  Select,
  TextInput,
  Toggle,
  UnsavedChangesBar,
  useAction,
  useDirtyState,
  useUiCopy,
  XIcon,
  type UnsavedCopy,
} from "@/components/ui";
import { channelOptions } from "@/components/guild/HomePage";
import type { Dictionary } from "@/lib/i18n";
import { saveSocialsPageAction } from "@/lib/guild-actions";

type S = components["schemas"];
type Platform = S["DashboardAlertCreate"]["platform"];

const MAX_ALERTS = 5;
const PLATFORMS: Record<Platform, string> = { youtube: "YouTube", twitch: "Twitch", tiktok: "TikTok" };

export default function SocialsPage({
  guildId,
  title,
  copy,
  common,
  unsaved,
  alerts,
  channels,
}: {
  guildId: string;
  title: string;
  copy: Dictionary["pages"]["socials"];
  common: Dictionary["common"];
  unsaved: UnsavedCopy;
  alerts: S["MediaAlert"][];
  channels: S["GuildChannel"][];
}) {
  const ui = useUiCopy();
  const save = useAction();
  // A staged alert has a negative `tempId` until the server gives it an id.
  // Explicit `deletedIds` keeps alerts created on the server (by another admin or an earlier partial save) from being removed on retry.
  const { draft, setDraft, saved, isDirty, reset, markSaved } = useDirtyState({
    alerts,
    pendingCreates: [] as (S["DashboardAlertCreate"] & { tempId: number })[],
    deletedIds: [] as number[],
  });
  const [platform, setPlatform] = useState<Platform>("youtube");
  const [channelId, setChannelId] = useState<string | null>(null);
  const [account, setAccount] = useState("");
  const rows: { id: number; platform: string; channel_account: string; account_id?: string | null; account_name?: string | null; target_channel_id: string; enabled: boolean }[] = [
    ...draft.alerts,
    ...draft.pendingCreates.map(({ tempId, ...alert }) => ({ ...alert, id: tempId, enabled: true })),
  ];
  // Edits are locked while saving: a staged alert edited then would be created twice.
  const canAdd = rows.length < MAX_ALERTS && !!channelId && !!account.trim() && !save.pending;

  const platformName = (value: string) => PLATFORMS[value as Platform] ?? value;
  const accountName = (alert: (typeof rows)[number]) => alert.account_name ?? alert.channel_account;

  function add() {
    if (!canAdd || !channelId) return;
    setDraft((d) => ({
      ...d,
      pendingCreates: [
        ...d.pendingCreates,
        {
          tempId: Math.min(0, ...d.pendingCreates.map((alert) => alert.tempId)) - 1,
          platform,
          channel_account: account.trim(),
          target_channel_id: channelId,
        },
      ],
    }));
    setAccount("");
    setChannelId(null);
  }

  function remove(id: number) {
    setDraft((d) => ({
      alerts: d.alerts.filter((alert) => alert.id !== id),
      pendingCreates: d.pendingCreates.filter((alert) => alert.tempId !== id),
      deletedIds: id > 0 && !d.deletedIds.includes(id) ? [...d.deletedIds, id] : d.deletedIds,
    }));
  }

  function savePage() {
    const sent = draft;
    const kept = new Map(sent.alerts.map((alert) => [alert.id, alert]));
    const deletedSet = new Set(sent.deletedIds);
    const alreadySaved = (c: S["DashboardAlertCreate"]) =>
      saved.alerts.some(
        (alert) =>
          !deletedSet.has(alert.id) &&
          alert.platform === c.platform &&
          alert.target_channel_id === c.target_channel_id &&
          alert.channel_account.toLowerCase() === c.channel_account.toLowerCase(),
      );
    save.run(
      () =>
        saveSocialsPageAction(guildId, {
          deleted: saved.alerts.filter((alert) => deletedSet.has(alert.id)).map((alert) => alert.id),
          toggled: saved.alerts.flatMap(({ id, enabled }) => {
            const next = kept.get(id);
            return next && next.enabled !== enabled ? [{ id, enabled: next.enabled }] : [];
          }),
          created: sent.pendingCreates
            .filter((alert) => !alreadySaved(alert))
            .map(({ platform, channel_account, target_channel_id }) => ({
              platform,
              channel_account,
              target_channel_id,
            })),
        }),
      // Staged alerts are dropped here: adding one that already exists may leave the server's list unchanged.
      () => markSaved({ alerts: sent.alerts, pendingCreates: [], deletedIds: [] }, sent),
    );
  }

  return (
    <>
      <PageTitle>{title}</PageTitle>
      <Section id="alerts" title={copy.alerts} description={copy.alertsDescription}>
        <DataTable
          aria-label={copy.alerts}
          rows={rows}
          rowKey={(alert) => alert.id}
          empty={copy.noAlerts}
          columns={[
            { key: "platform", header: copy.platform, cell: (alert) => platformName(alert.platform) },
            {
              key: "account",
              header: copy.account,
              className: "max-w-40",
              cell: (alert) => (
                <>
                  <div className="truncate">{accountName(alert)}</div>
                  {/* The bot looks a new alert's account up after it is saved. */}
                  {alert.id > 0 && alert.enabled && !alert.account_id && (
                    <div className="text-text-muted">{copy.accountPending}</div>
                  )}
                </>
              ),
            },
            {
              key: "channel",
              header: common.channel,
              cell: (alert) => `# ${channels.find((channel) => channel.id === alert.target_channel_id)?.name ?? alert.target_channel_id}`,
            },
            {
              key: "on",
              header: common.on,
              className: "w-20",
              cell: (alert) => {
                const name = `${platformName(alert.platform)} ${accountName(alert)}`;
                return (
                  <div className="flex items-center gap-3">
                    <Toggle
                      aria-label={`${name}: ${common.on}`}
                      checked={alert.enabled}
                      // A new alert has no `enabled` field to send.
                      disabled={save.pending || alert.id < 0}
                      onChange={(enabled) =>
                        setDraft((d) => ({ ...d, alerts: d.alerts.map((a) => (a.id === alert.id ? { ...a, enabled } : a)) }))
                      }
                    />
                    <button
                      type="button"
                      aria-label={ui.remove.replace("{name}", name)}
                      disabled={save.pending}
                      onClick={() => remove(alert.id)}
                      className="text-text-muted hover:text-text disabled:opacity-40"
                    >
                      <XIcon />
                    </button>
                  </div>
                );
              },
            },
          ]}
        />
        <p className="text-[0.6875rem] text-text-muted">
          {copy.used.replace("{count}", String(rows.length)).replace("{total}", String(MAX_ALERTS))}
        </p>
      </Section>
      <Divider />
      <Section id="new-alert" title={copy.newAlert} description={copy.newAlertDescription}>
        <form
          className="flex flex-col gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            add();
          }}
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={copy.platform}>
              <Select
                options={(Object.keys(PLATFORMS) as Platform[]).map((value) => ({ value, label: PLATFORMS[value] }))}
                value={platform}
                onChange={(value) => value && setPlatform(value)}
              />
            </Field>
            <Field label={common.channel}>
              <Select
                options={channelOptions(channels, ["text", "news", "voice"])}
                value={channelId}
                onChange={setChannelId}
                placeholder={common.selectChannel}
                searchable
              />
            </Field>
          </div>
          <Field label={copy.account}>
            <TextInput value={account} onChange={setAccount} maxLength={256} placeholder={copy.accountPlaceholder} />
          </Field>
          <Button type="submit" className="self-start" disabled={!canAdd}>
            {copy.addAlert}
          </Button>
        </form>
      </Section>
      <UnsavedChangesBar
        dirty={isDirty}
        saving={save.pending}
        error={save.error}
        copy={unsaved}
        onReset={() => {
          reset();
          save.setError(null);
        }}
        onSave={savePage}
      />
    </>
  );
}
