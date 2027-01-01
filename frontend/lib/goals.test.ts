import { test } from "node:test";
import assert from "node:assert/strict";
import { ENGAGED_STALE_DAYS, GOAL_TARGETS, GOAL_YEAR, countedOn, daysSinceCount, goalFigures, progressPct, trackedWithoutTarget } from "./goals.ts";
import { normalizeSnapshot } from "./normalize.ts";
import type { Snapshot } from "./snapshot.ts";

// 2027-01-01 14:53:14 UTC, the first count of the engaged segment.
const COUNTED = 1798815194;

// Only the parts of a snapshot the goals read.
function snapshot(snapshots: Record<string, unknown>, generatedAt = "2027-01-02T09:00:00+00:00"): Snapshot {
  return { generated_at: generatedAt, snapshots } as unknown as Snapshot;
}

const full = snapshot({
  current_mrr: 5200,
  active_subscribers: 92,
  total_subscribers: 650_000,
  engaged_readers: { engaged: 155_000, segment_name: "x", last_calculated: COUNTED, error: null },
  revenue_ytd: { year: GOAL_YEAR, stripe_gross_usd: 40_000, manual_usd: 5_000, error: null },
  avg_unique_opens_per_campaign: { avg_unique_opens: 90_000, campaigns_count: 12, window_days: 90, min_recipients: 100_000, error: null },
  keyword_overall: { position: 6.84, clicks: 1, impressions: 1, keyword: "personality test" },
});

test("each goal is its current value against its target, by hand", () => {
  const rows = goalFigures(full);
  assert.deepEqual(rows.map((r) => r.key), Object.keys(GOAL_TARGETS));
  const byKey = Object.fromEntries(rows.map((r) => [r.key, r]));
  // 40,000 + 5,000 = 45,000 of 180,000 = 25%
  assert.equal(byKey.gross_revenue_ytd_usd.current, 45_000);
  assert.deepEqual(byKey.gross_revenue_ytd_usd.parts, { stripe: 40_000, manual: 5_000 });
  assert.equal(progressPct(byKey.gross_revenue_ytd_usd.current, byKey.gross_revenue_ytd_usd.target), 25);
  // 5,200 of 10,000 = 52%; 650,000 of 1,000,000 = 65%; 90,000 of 200,000 = 45%; 155,000 of 310,000 = 50%
  assert.equal(progressPct(byKey.mrr_usd.current, byKey.mrr_usd.target), 52);
  assert.equal(progressPct(byKey.newsletter_subscribers.current, byKey.newsletter_subscribers.target), 65);
  assert.equal(progressPct(byKey.avg_unique_opens_per_campaign.current, byKey.avg_unique_opens_per_campaign.target), 45);
  assert.equal(progressPct(byKey.engaged_subscribers.current, byKey.engaged_subscribers.target), 50);
  assert.match(byKey.avg_unique_opens_per_campaign.note ?? "", /average of 12 regular editions .* in the last 90 days/);
  assert.match(byKey.engaged_subscribers.note ?? "", /; counted 2027-01-01$/);
  assert.equal(rows.filter((r) => r.money).length, 2);
});

test("the targets are the 2027 goals", () => {
  assert.equal(GOAL_YEAR, 2027);
  assert.deepEqual(GOAL_TARGETS, {
    gross_revenue_ytd_usd: 180_000, mrr_usd: 10_000, newsletter_subscribers: 1_000_000,
    avg_unique_opens_per_campaign: 200_000, engaged_subscribers: 310_000,
  });
});

test("progress is held between 0 and 100 and is 0 without a value", () => {
  assert.equal(progressPct(null, 100), 0);
  assert.equal(progressPct(250, 100), 100);
  assert.equal(progressPct(-5, 100), 0);
  assert.equal(progressPct(50, 0), 0);
  assert.ok(Math.abs(progressPct(1, 3) - 100 / 3) < 1e-9);
});

test("a snapshot from before these figures existed, or with failed sources, leaves rows without a value", () => {
  const old = snapshot({ current_mrr: 5200, active_subscribers: 92, total_subscribers: 0, keyword_overall: { position: null } });
  const rows = Object.fromEntries(goalFigures(old).map((r) => [r.key, r]));
  assert.equal(rows.gross_revenue_ytd_usd.current, null);
  assert.equal(rows.gross_revenue_ytd_usd.parts, undefined);
  assert.equal(rows.newsletter_subscribers.current, null);
  assert.equal(rows.avg_unique_opens_per_campaign.current, null);
  assert.equal(rows.engaged_subscribers.current, null);
  assert.equal(rows.mrr_usd.current, 5200);
  assert.deepEqual(trackedWithoutTarget(old).map((t) => t.value), ["92", "no impressions"]);
});

test("revenue of another year is not counted toward this year's goal", () => {
  const lastYear = snapshot({ revenue_ytd: { year: GOAL_YEAR - 1, stripe_gross_usd: 99_000, manual_usd: 40_000, error: null } });
  assert.equal(goalFigures(lastYear)[0].current, null);
});

test("error blocks written by fetch_snapshot become rows without a value and a banner line", () => {
  const broken = {
    generated_at: "2027-01-02T09:00:00+00:00", today: "2027-01-02",
    snapshots: { current_mrr: 1, active_subscribers: 1, total_subscribers: 1, engaged_readers: { error: "HTTP 500" },
                 revenue_ytd: { error: "stripe down" }, keyword_overall: { position: 2 }, new_subscribers_monthly_alltime: [] },
    periods: {}, daily_window: { start: "a", end: "b", kpi: {}, channel: [], campaign: [], revenue_category: [], funnel_by_page: [] },
    manual_revenue: { last_updated: "", lines: {} },
  } as unknown as Snapshot;
  const out = normalizeSnapshot(broken);
  assert.equal(out.errors?.["snapshots.engaged_readers"], "HTTP 500");
  assert.equal(out.errors?.["snapshots.revenue_ytd"], "stripe down");
  const rows = Object.fromEntries(goalFigures(out).map((r) => [r.key, r]));
  assert.equal(rows.engaged_subscribers.current, null);
  assert.equal(rows.gross_revenue_ytd_usd.current, null);
});

test("the engaged count says when beehiiv last counted it, and when that is too long ago", () => {
  assert.equal(countedOn(COUNTED), "2027-01-01");
  assert.equal(countedOn(undefined), null);
  assert.equal(countedOn(0), null);
  // counted Jan 1 14:53 UTC; snapshot of Jan 2 09:00 is under a day later, of Jan 4 15:00 three whole days later
  assert.equal(daysSinceCount(COUNTED, "2027-01-02T09:00:00+00:00"), 0);
  assert.equal(daysSinceCount(COUNTED, "2027-01-04T15:00:00+00:00"), 3);
  assert.equal(daysSinceCount(COUNTED, "not a date"), null);
  assert.equal(daysSinceCount(null, "2027-01-04T15:00:00+00:00"), null);
  assert.equal(ENGAGED_STALE_DAYS, 3);
  const engaged = { engaged: 155_000, segment_name: "x", last_calculated: COUNTED, error: null };
  const fresh = goalFigures(snapshot({ engaged_readers: engaged }, "2027-01-04T14:00:00+00:00"))[4];
  assert.match(fresh.note ?? "", /; counted 2027-01-01$/);
  const stale = goalFigures(snapshot({ engaged_readers: engaged }, "2027-01-04T15:00:00+00:00"))[4];
  assert.match(stale.note ?? "", /; beehiiv has not recounted since 2027-01-01$/);
  const undated = goalFigures(snapshot({ engaged_readers: { engaged: 5, segment_name: "x", error: null } }))[4];
  assert.doesNotMatch(undated.note ?? "", /counted/);
});

test("the two 2026 goals without a 2027 target keep their values", () => {
  assert.deepEqual(trackedWithoutTarget(full), [
    { label: "active paying subscribers", value: "92" },
    { label: 'Google position for "personality test"', value: "6.8" },
  ]);
});
