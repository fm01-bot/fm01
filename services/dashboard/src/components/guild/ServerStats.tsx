"use client";

import { useRef, useState } from "react";
import type { components } from "@fm01/api";
import { AddButton, DataTable, Field, Limit, Section, Select, TemplateTextArea, useUiCopy, VolumeIcon, XIcon } from "@/components/ui";
import { channelOptions } from "@/components/guild/HomePage";
import type { Dictionary } from "@/lib/i18n";

type S = components["schemas"];
type Copy = Dictionary["pages"]["config"];
type Common = Dictionary["common"];

export type StatsEntry = {
  key: string;
  channel_id: string | null;
  metric: S["StatsChannel"]["metric"];
  template: string;
};

const METRICS = ["members", "humans", "bots", "roles", "channels", "boosts"] as const;

// The API's limits (`shared/schemas/api`).
const MAX_STATS_CHANNELS = 5;

export const toStatsEntry = (stat: S["StatsChannel"]): StatsEntry => ({
  key: stat.channel_id,
  channel_id: stat.channel_id,
  metric: stat.metric,
  template: stat.template,
});

export function ServerStats({
  stats,
  onChange,
  channels,
  copy,
  common,
}: {
  stats: StatsEntry[];
  onChange: (stats: StatsEntry[]) => void;
  channels: S["GuildChannel"][];
  copy: Copy;
  common: Common;
}) {
  const ui = useUiCopy();
  const nextKey = useRef(0);
  const [picked, setPicked] = useState<S["StatsChannel"]["metric"] | null>(null);
  const [template, setTemplate] = useState("");
  const [channelId, setChannelId] = useState<string | null>(null);

  const metric = picked ?? METRICS.find((item) => !stats.some((stat) => stat.metric === item)) ?? "members";
  const full = stats.length >= MAX_STATS_CHANNELS;
  const defaultTemplate = (m: S["StatsChannel"]["metric"]) => `${copy.metrics[m]}: {count}`;
  const channelLabel = (stat: StatsEntry) => {
    if (stat.channel_id) {
      const existing = channels.find((channel) => channel.id === stat.channel_id);
      if (existing) return existing.name;
    }
    return stat.template.replace("{count}", "…");
  };
  const trimmedTemplate = template.trim();
  const missingCount = trimmedTemplate.length > 0 && !trimmedTemplate.includes("{count}");
  const canAdd = !full && !missingCount;

  function add() {
    if (!canAdd) return;
    nextKey.current += 1;
    onChange([
      ...stats,
      { key: channelId ?? `new:${nextKey.current}`, channel_id: channelId, metric, template: trimmedTemplate || defaultTemplate(metric) },
    ]);
    setPicked(null);
    setChannelId(null);
    setTemplate("");
  }

  return (
    <Section id="server-stats" title={<>{copy.serverStats}<Limit count={stats.length} max={MAX_STATS_CHANNELS} /></>} description={copy.serverStatsDescription}>
      {stats.length > 0 && (
        <DataTable
          aria-label={copy.serverStats}
          rows={stats}
          rowKey={(stat) => stat.key}
          columns={[
            {
              key: "channel",
              header: common.channel,
              cell: (stat) => (
                <span className="flex items-center gap-1.5">
                  <VolumeIcon className="size-3.5 text-text-muted" />
                  <span>{channelLabel(stat)}</span>
                  {!stat.channel_id && (
                    <span className="rounded bg-fill px-1.5 py-0.5 text-[0.6875rem] text-text-muted">{copy.newChannelBadge}</span>
                  )}
                </span>
              ),
            },
            { key: "metric", header: copy.metric, cell: (stat) => copy.metrics[stat.metric] },
            { key: "template", header: copy.template, cell: (stat) => stat.template },
            {
              key: "remove",
              header: <span className="sr-only">{common.delete}</span>,
              className: "w-10 text-right",
              cell: (stat) => (
                <button
                  type="button"
                  aria-label={ui.remove.replace("{name}", channelLabel(stat))}
                  onClick={() => onChange(stats.filter((other) => other.key !== stat.key))}
                  className="text-text-muted hover:text-text"
                >
                  <XIcon />
                </button>
              ),
            },
          ]}
        />
      )}
      <div className="grid grid-cols-1 items-start gap-2.5 sm:grid-cols-2">
        <Field label={copy.metric}>
          <Select
            options={METRICS.map((item) => ({ value: item, label: copy.metrics[item] }))}
            value={metric}
            onChange={setPicked}
            disabled={full}
          />
        </Field>
        <Field label={common.channel}>
          <Select
            options={channelOptions(
              channels.filter((channel) => !stats.some((stat) => stat.channel_id === channel.id)),
              ["voice"],
            )}
            value={channelId}
            onChange={setChannelId}
            placeholder={copy.newStatsChannel}
            clearable
            disabled={full}
          />
        </Field>
      </div>
      <div>
        <Field label={copy.template} error={missingCount ? copy.templateCountError : undefined}>
          {/* The button sits in the input's row, so an error below doesn't move it. */}
          <div className="flex gap-2">
            <div className="min-w-0 flex-1">
              <TemplateTextArea
                singleLine
                value={template}
                onChange={setTemplate}
                onKeyDown={(event) => event.key === "Enter" && add()}
                maxLength={100}
                placeholder={defaultTemplate(metric)}
                placeholders={copy.statsPlaceholders}
                disabled={full}
              />
            </div>
            <AddButton onClick={add} disabled={!canAdd} />
          </div>
        </Field>
      </div>
    </Section>
  );
}
