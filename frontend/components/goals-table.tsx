"use client";

import { Snapshot } from "@/lib/snapshot";
import { fmtInt, fmtMoney } from "@/lib/format";
import { GOAL_YEAR, GoalFigure, goalFigures, progressPct, trackedWithoutTarget } from "@/lib/goals";

interface Props {
  snapshot: Snapshot;
}

const AWAITING = "awaiting next data refresh";

function detail(f: GoalFigure): string | undefined {
  if (f.parts) return `${fmtMoney(f.parts.stripe)} Stripe + ${fmtMoney(f.parts.manual)} manual, since January 1`;
  return f.note;
}

/** The year's goals (targets and rules in lib/goals.ts), each as current value, target and a progress bar. */
export function GoalsTable({ snapshot }: Props) {
  const figures = goalFigures(snapshot);
  const tracked = trackedWithoutTarget(snapshot);
  const generated = new Date(snapshot.generated_at);
  const show = (f: GoalFigure, v: number) => (f.money ? fmtMoney(v) : fmtInt(v));

  return (
    <div className="overflow-hidden rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-950 shadow-sm">
      <table className="w-full text-sm">
        <thead className="bg-zinc-50 dark:bg-zinc-900 text-zinc-600 dark:text-zinc-400">
          <tr>
            <th className="text-left px-4 py-3 font-medium">{GOAL_YEAR} goal</th>
            <th className="text-left px-4 py-3 font-medium">Current</th>
            <th className="text-left px-4 py-3 font-medium">Target</th>
            <th className="text-left px-4 py-3 font-medium w-[40%]">Progress</th>
          </tr>
        </thead>
        <tbody>
          {figures.map((f) => {
            const pct = progressPct(f.current, f.target);
            const sub = f.current == null ? undefined : detail(f);
            return (
              <tr key={f.key} className="border-t border-zinc-100 dark:border-zinc-800/60">
                <td className="px-4 py-3">{f.goal}</td>
                <td className="px-4 py-3 font-medium">
                  {f.current == null ? <span className="font-normal text-zinc-400 dark:text-zinc-500">{AWAITING}</span> : show(f, f.current)}
                  {sub ? (
                    <span className="block text-xs font-normal text-zinc-400 dark:text-zinc-500">{sub}</span>
                  ) : null}
                </td>
                <td className="px-4 py-3 text-zinc-600 dark:text-zinc-400">{show(f, f.target)}</td>
                <td className="px-4 py-3">
                  <div className="flex items-center gap-3">
                    <div className="flex-1 h-2 bg-zinc-100 dark:bg-zinc-800 rounded-full overflow-hidden">
                      <div
                        className="h-full bg-green-500 dark:bg-green-400 rounded-full transition-all"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <span className="text-xs tabular-nums text-zinc-600 dark:text-zinc-400 w-12 text-right">
                      {pct.toFixed(0)}%
                    </span>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className="px-4 py-2 text-xs text-zinc-500 dark:text-zinc-400 border-t border-zinc-100 dark:border-zinc-800/60 bg-zinc-50/50 dark:bg-zinc-900/30" suppressHydrationWarning>
        As of {generated.toLocaleString()} · revenue counts from January 1, {GOAL_YEAR}, whatever period is selected
        above; the other four are today&apos;s values. Also followed, without a {GOAL_YEAR} target:{" "}
        {tracked.map((t) => `${t.label} ${t.value}`).join(" · ")}.
      </div>
    </div>
  );
}
