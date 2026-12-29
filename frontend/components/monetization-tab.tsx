"use client";

import type { ReactNode } from "react";
import { fmtMoney } from "@/lib/format";
import { monetizationTotals, otherRevenueBreakdown, OtherRevenueLine } from "@/lib/revenue";
import { PeriodEntry, Snapshot } from "@/lib/snapshot";

interface Props {
  snapshot: Snapshot;
  period: PeriodEntry;
}

interface Row {
  source: string;
  detail: string;
  revenue: number;
  /** Shown right after the source name (the "Other" line's breakdown). */
  extra?: ReactNode;
}

/** The "i" beside "Other": hover it, or focus it by keyboard or tap, to see what those charges are. */
function OtherBreakdown({ lines, start, end }: { lines: OtherRevenueLine[] | null; start: string; end: string }) {
  return (
    <div className="group relative ml-1.5 inline-block align-middle">
      <button
        type="button"
        aria-label="What the Other charges are"
        className="flex h-4 w-4 cursor-help items-center justify-center rounded-full border border-zinc-300 dark:border-zinc-600 text-[10px] font-semibold leading-none text-zinc-500 dark:text-zinc-400 hover:border-zinc-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-500"
      >
        i
      </button>
      {/* The padding below the card keeps the pointer inside the group on its way from the "i" to the card. */}
      <div
        role="tooltip"
        className="invisible absolute bottom-full left-0 z-20 w-80 max-w-[70vw] pb-2 opacity-0 transition-opacity group-hover:visible group-hover:opacity-100 group-focus-within:visible group-focus-within:opacity-100"
      >
        <div className="rounded-lg border border-zinc-200 dark:border-zinc-700 bg-white dark:bg-zinc-900 p-3 text-xs font-normal text-zinc-700 dark:text-zinc-300 shadow-lg">
          <p className="font-semibold text-zinc-900 dark:text-zinc-100">What &quot;Other&quot; is made of</p>
          <p className="mb-2 text-zinc-500 dark:text-zinc-400">
            {start} → {end}
          </p>
          {lines === null ? (
            <p>The breakdown is not available for this period yet. It arrives with the next data refresh.</p>
          ) : lines.length === 0 ? (
            <p>No such charge in this period.</p>
          ) : (
            <ul className="space-y-1">
              {lines.map((line) => (
                <li key={line.label} className="flex items-baseline justify-between gap-3">
                  <span>
                    {line.label}{" "}
                    <span className="text-zinc-400 dark:text-zinc-500">
                      ({line.count} {line.count === 1 ? "charge" : "charges"})
                    </span>
                  </span>
                  <span className="whitespace-nowrap tabular-nums">{fmtMoney(line.amount)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}

// The table's box is not clipped (the breakdown card has to reach outside it), so the shaded cells in
// its four corners carry the rounding themselves.
const HEAD_CELL = "px-4 py-3 font-medium bg-zinc-50 dark:bg-zinc-900";
const TOTAL_CELL = "px-4 py-3 bg-zinc-50 dark:bg-zinc-900/40";

export function MonetizationTab({ snapshot, period }: Props) {
  const cat = period.current.revenue_cat;

  const stripeRows: Row[] = [
    {
      source: "Revenue from Subscriptions",
      detail: "Stripe: invoice-attached charges + descriptions starting with 'Subscription'",
      revenue: cat.subscriptions,
    },
    {
      source: "Revenue from Personality Test PDF",
      detail: "Stripe: $9.00 charges (excl. subscriptions)",
      revenue: cat.pdf,
    },
    {
      source: "Revenue from Cognitive Assessment",
      detail: "Stripe: $35.00 or $17.50 charges (excl. subscriptions)",
      revenue: cat.cognitive,
    },
    {
      source: "Tip Jar",
      detail:
        "Stripe: tips left through the tip jar in newsletters and articles (any amount, told apart by its payment link), net of refunds",
      revenue: cat.tips,
    },
    {
      source: "Other",
      detail:
        "Stripe: all other successful charges, net of refunds (excl. subscriptions, $9 PDF, $35/$17.50 cognitive, tips, and the sponsor and affiliate payments counted in the manual lines). Hover the \"i\" to see what they are.",
      revenue: cat.other,
      extra: <OtherBreakdown lines={otherRevenueBreakdown(snapshot, period.start, period.end)} start={period.start} end={period.end} />,
    },
  ];

  const manualRows: Row[] = Object.entries(snapshot.manual_revenue.lines).map(([label, items]) => ({
    source: label,
    detail: `Manual: ${items.map((i) => `${i.source}: ${fmtMoney(i.amount)}`).join("; ")}`,
    revenue: items.reduce((s, i) => s + i.amount, 0),
  }));

  const all = [...stripeRows, ...manualRows].sort((a, b) => b.revenue - a.revenue);
  const { total } = monetizationTotals(snapshot, period); // same rows as above, one definition
  const sources = Object.keys(snapshot.manual_revenue.lines).join(", ");

  return (
    <div className="space-y-3">
      <h3 className="text-lg font-semibold">Monetization Breakdown</h3>
      <p className="text-sm text-zinc-500 dark:text-zinc-400">
        Stripe lines scoped to <strong>{period.start} → {period.end}</strong>. Manual lines are absolute totals (not
        window-scoped).
      </p>

      <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-950 shadow-sm">
        <table className="w-full text-sm">
          <thead className="text-zinc-600 dark:text-zinc-400">
            <tr>
              <th className={`${HEAD_CELL} rounded-tl-xl text-left`}>Source</th>
              <th className={`${HEAD_CELL} text-left`}>Detail</th>
              <th className={`${HEAD_CELL} rounded-tr-xl text-right`}>Revenue</th>
            </tr>
          </thead>
          <tbody>
            {all.map((r) => (
              <tr key={r.source} className="border-t border-zinc-100 dark:border-zinc-800/60">
                <td className="px-4 py-2 font-medium">
                  {r.source}
                  {r.extra}
                </td>
                <td className="px-4 py-2 text-zinc-600 dark:text-zinc-400">{r.detail}</td>
                <td className="px-4 py-2 text-right tabular-nums">{fmtMoney(r.revenue)}</td>
              </tr>
            ))}
            <tr className="border-t border-zinc-300 dark:border-zinc-700 font-semibold">
              <td className={`${TOTAL_CELL} rounded-bl-xl`}>Total revenue</td>
              <td className={TOTAL_CELL} />
              <td className={`${TOTAL_CELL} rounded-br-xl text-right tabular-nums`}>{fmtMoney(total)}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <p className="text-xs text-zinc-500 dark:text-zinc-400">
        Manual values (<strong>{sources}</strong>) last updated by Igor:{" "}
        <strong>{snapshot.manual_revenue.last_updated}</strong>. Update via the <code>MANUAL_REVENUE</code> constant in{" "}
        <code>fetch_snapshot.py</code>.
      </p>
    </div>
  );
}
