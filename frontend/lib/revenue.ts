/**
 * One definition of "total revenue" shared by the Monetization table and the Overview card:
 * the window's Stripe revenue by category (net of refunds, without the payments a manual line
 * already counts) plus every manual line (absolute totals, not window-scoped).
 */

import type { PeriodEntry, Snapshot } from "./snapshot";

export function manualRevenueTotal(snapshot: Snapshot): number {
  return Object.values(snapshot.manual_revenue.lines)
    .flat()
    .reduce((s, i) => s + i.amount, 0);
}

export function monetizationTotals(snapshot: Snapshot, period: PeriodEntry): { stripe: number; manual: number; total: number } {
  const cat = period.current.revenue_cat;
  const stripe =
    (cat?.subscriptions || 0) + (cat?.pdf || 0) + (cat?.cognitive || 0) + (cat?.tips || 0) + (cat?.other || 0);
  const manual = manualRevenueTotal(snapshot);
  return { stripe, manual, total: stripe + manual };
}

export interface OtherRevenueLine {
  label: string;
  amount: number;
  count: number;
}

/**
 * What the Stripe "Other" line of [start, end] is made of, largest first. Built from the daily rows, so
 * it works for the presets and for any custom range alike. null when it cannot be told: the snapshot
 * carries no breakdown (fetched before 2026-12-29, or Stripe failed) or the range starts before the
 * daily window does.
 */
export function otherRevenueBreakdown(snapshot: Snapshot, start: string, end: string): OtherRevenueLine[] | null {
  const rows = snapshot.daily_window.other_revenue;
  if (!rows || start < snapshot.daily_window.start) return null;
  const byLabel = new Map<string, OtherRevenueLine>();
  for (const row of rows) {
    if (row.date < start || row.date > end) continue;
    const line = byLabel.get(row.label) || { label: row.label, amount: 0, count: 0 };
    line.amount += row.amount;
    line.count += row.count;
    byLabel.set(row.label, line);
  }
  return [...byLabel.values()].sort((a, b) => b.amount - a.amount || a.label.localeCompare(b.label));
}
