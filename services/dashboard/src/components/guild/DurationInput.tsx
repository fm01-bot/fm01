"use client";

import { useState } from "react";
import { NumberStepper, Select } from "@/components/ui";
import { amountRange, pickUnit, toAmount, toSeconds, UNIT_SECONDS, type DurationUnit } from "@/lib/duration";
import type { Dictionary } from "@/lib/i18n";

export const MAX_MUTE_SECONDS = 28 * 86_400;
export const MAX_WINDOW_SECONDS = 365 * 86_400;
export const WINDOW_UNITS: readonly DurationUnit[] = ["minutes", "hours", "days", "weeks"];
export const MUTE_UNITS: readonly DurationUnit[] = ["minutes", "hours", "days"];

export function DurationInput({
  seconds,
  onChange,
  units,
  maxSeconds,
  nullable,
  placeholder,
  defaultUnit,
  labels,
}: {
  seconds: number | null;
  onChange: (next: number | null) => void;
  units: readonly DurationUnit[];
  maxSeconds: number;
  nullable: boolean;
  placeholder?: string;
  defaultUnit: DurationUnit;
  labels: Dictionary["pages"]["moderation"]["units"];
}) {
  // A saved duration opens in its largest whole unit: 12 hours, not 0.5 days.
  const [chosen, setChosen] = useState<DurationUnit>(
    () => (seconds !== null && units.findLast((u) => seconds % UNIT_SECONDS[u] === 0)) || defaultUnit,
  );
  const unit = pickUnit(seconds, units, units.includes(chosen) ? chosen : defaultUnit);
  const amount = seconds === null ? null : toAmount(seconds, unit);

  return (
    <div className="grid grid-cols-[minmax(0,1fr)_7.5rem] gap-2">
      <NumberStepper
        {...amountRange(unit, maxSeconds)}
        precision={2}
        trimZeros
        nullable={nullable}
        placeholder={placeholder}
        value={amount}
        onChange={(next) => onChange(next === null ? null : toSeconds(next, unit))}
      />
      <Select
        options={units.map((u) => ({ value: u, label: labels[u] }))}
        value={unit}
        onChange={(next) => {
          if (!next) return;
          setChosen(next);
          if (amount === null) return;
          const { min, max } = amountRange(next, maxSeconds);
          onChange(toSeconds(Math.min(max, Math.max(min, amount)), next));
        }}
      />
    </div>
  );
}
