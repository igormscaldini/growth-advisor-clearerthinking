import { test } from "node:test";
import assert from "node:assert/strict";
import { manualRevenueTotal, monetizationTotals, otherRevenueBreakdown } from "./revenue.ts";
import type { PeriodEntry, Snapshot } from "./snapshot.ts";

// Only the parts of a snapshot these functions read.
function snapshot(otherRevenue?: { date: string; label: string; amount: number; count: number }[]): Snapshot {
  return {
    daily_window: { start: "2026-01-01", end: "2026-12-29", other_revenue: otherRevenue },
    manual_revenue: {
      last_updated: "2026-12-29",
      lines: { Affiliates: [{ source: "A", amount: 350 }, { source: "B", amount: 500 }], MLA: [{ source: "C", amount: 2500 }] },
    },
  } as unknown as Snapshot;
}

const period = {
  start: "2026-12-01",
  end: "2026-12-29",
  current: { revenue_cat: { subscriptions: 1000, pdf: 90, cognitive: 35, tips: 30, other: 407.17 } },
} as unknown as PeriodEntry;

test("total revenue = the five Stripe lines, tips included, plus every manual line", () => {
  const snap = snapshot();
  assert.equal(manualRevenueTotal(snap), 3350); // 350 + 500 + 2500
  const totals = monetizationTotals(snap, period);
  assert.equal(totals.stripe, 1562.17); // 1000 + 90 + 35 + 30 + 407.17
  assert.equal(totals.manual, 3350);
  assert.equal(totals.total, 4912.17);
});

test("a period fetched before the tip jar line existed still adds up", () => {
  const old = { current: { revenue_cat: { subscriptions: 10, pdf: 9, cognitive: 0, other: 1 } } } as unknown as PeriodEntry;
  assert.equal(monetizationTotals(snapshot(), old).stripe, 20);
});

const ROWS = [
  { date: "2026-11-27", label: "Personalised principles poster", amount: 5, count: 1 },
  { date: "2026-12-08", label: "Donations (one-time contribution link)", amount: 100, count: 1 },
  { date: "2026-12-17", label: "Donations (one-time contribution link)", amount: 125, count: 2 },
  { date: "2026-12-20", label: "Donations (one-time contribution link)", amount: 82.17, count: 2 },
  { date: "2026-12-06", label: "Other one-off payments", amount: 198, count: 1 },
];

test("the Other breakdown sums each label inside the range, largest first", () => {
  // December: donations 100 + 125 + 82.17 = 307.17 from 5 charges; one $198 payment; the Nov 27 poster is out.
  assert.deepEqual(otherRevenueBreakdown(snapshot(ROWS), "2026-12-01", "2026-12-29"), [
    { label: "Donations (one-time contribution link)", amount: 307.17, count: 5 },
    { label: "Other one-off payments", amount: 198, count: 1 },
  ]);
  // both ends of the range count
  assert.deepEqual(otherRevenueBreakdown(snapshot(ROWS), "2026-11-27", "2026-12-06"), [
    { label: "Other one-off payments", amount: 198, count: 1 },
    { label: "Personalised principles poster", amount: 5, count: 1 },
  ]);
});

test("a range with no such charge gives an empty list, not null", () => {
  assert.deepEqual(otherRevenueBreakdown(snapshot(ROWS), "2026-10-01", "2026-10-31"), []);
});

test("the breakdown is null when it cannot be told", () => {
  assert.equal(otherRevenueBreakdown(snapshot(undefined), "2026-12-01", "2026-12-29"), null); // old snapshot
  assert.equal(otherRevenueBreakdown(snapshot(ROWS), "2025-12-15", "2026-01-15"), null); // starts before the window
});
