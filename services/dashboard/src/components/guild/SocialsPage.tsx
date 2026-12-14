"use client";

import type { components } from "@fm01/api";
import { useState, useTransition } from "react";
import {
  Button,
  DataTable,
  Divider,
  Field,
  InlineNotice,
  PageTitle,
  Section,
  Select,
  TextInput,
  Toggle,
  useUiCopy,
  XIcon,
} from "@/components/ui";
import type { Dictionary } from "@/lib/i18n";
import { createAlertAction, deleteAlertAction, toggleAlertAction, type ActionResult } from "@/lib/guild-actions";

type S = components["schemas"];
type Platform = S["DashboardAlertCreate"]["platform"];

const MAX_ALERTS = 5;
const PLATFORMS: Record<Platform, string> = { youtube: "YouTube", twitch: "Twitch", tiktok: "TikTok" };

/** One server action at a time, with its error. */
function useAction() {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  function run<T>(action: () => Promise<ActionResult<T>>, onOk?: (data: T) => void) {
    setError(null);
    start(async () => {
      const result = await action();
      if (result.ok) onOk?.(result.data);
      else setError(result.error);
    });
  }
  return { pending, error, run };
}

export default function SocialsPage({
  guildId,
  title,
  copy,
  common,
  alerts,
  channels,
}: {
  guildId: string;
  title: string;
  copy: Dictionary["pages"]["socials"];
  common: Dictionary["common"];
  alerts: S["MediaAlert"][];
  channels: S["GuildChannel"][];
}) {
  const ui = useUiCopy();
  const table = useAction();
  const form = useAction();
  const [platform, setPlatform] = useState<Platform>("youtube");
  const [channelId, setChannelId] = useState<string | null>(null);
  const [account, setAccount] = useState("");
  const canAdd = alerts.length < MAX_ALERTS && !!channelId && !!account.trim() && !form.pending;

  const platformName = (value: string) => PLATFORMS[value as Platform] ?? value;
  const accountName = (alert: S["MediaAlert"]) => alert.account_name ?? alert.channel_account;

  function add() {
    if (!canAdd || !channelId) return;
    form.run(
      () => createAlertAction(guildId, { platform, channel_account: account.trim(), target_channel_id: channelId }),
      () => {
        setAccount("");
        setChannelId(null);
      },
    );
  }

  return (
    <>
      <PageTitle>{title}</PageTitle>
      <Section title={copy.alerts} description={copy.alertsDescription}>
        <DataTable
          aria-label={copy.alerts}
          rows={alerts}
          rowKey={(alert) => alert.id}
          empty={copy.noAlerts}
          columns={[
            { key: "platform", header: copy.platform, cell: (alert) => platformName(alert.platform) },
            { key: "account", header: copy.account, cell: accountName, className: "max-w-40 truncate" },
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
                      disabled={table.pending}
                      onChange={(enabled) => table.run(() => toggleAlertAction(guildId, alert.id, enabled))}
                    />
                    <button
                      type="button"
                      aria-label={ui.remove.replace("{name}", name)}
                      disabled={table.pending}
                      onClick={() => table.run(() => deleteAlertAction(guildId, alert.id))}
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
        <p className="text-[11px] text-text-muted">
          {copy.used.replace("{count}", String(alerts.length)).replace("{total}", String(MAX_ALERTS))}
        </p>
        {table.error && <InlineNotice>{table.error}</InlineNotice>}
      </Section>
      <Divider />
      <Section title={copy.newAlert} description={copy.newAlertDescription}>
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
                options={channels
                  .filter((channel) => channel.type === "text")
                  .map((channel) => ({ value: channel.id, label: `# ${channel.name}` }))}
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
          {form.error && <InlineNotice>{form.error}</InlineNotice>}
        </form>
      </Section>
    </>
  );
}
